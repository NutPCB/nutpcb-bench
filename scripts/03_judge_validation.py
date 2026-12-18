#!/usr/bin/env python3
"""Deliverable 3: Electrical Judge v0 Validation (Known-Good False-Positive & Mutation Test Suite).

Tests Electrical Judge v0 against:
  - 5 Known-Good clean boards (target False Positive Rate = 0.0%)
  - 11 Controlled Mutations spanning L1 Integrity, L2 Factory DRC, and L3 Electrical Physics E1-E5
    (including 7 pure EFDP mutations that pass KiCad 9.0.9 DRC with 0 errors yet fail physics!)
Also logs audit results into rsi/judge_audit_log.json (human gate required; no auto closed loop).
"""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from openpcb.board_builder import FootprintDef, PadDef, TrackDef, ViaDef, ZoneDef, build_kicad9_pcb
from openpcb.judge import aggregate_meta_metrics, evaluate_board
from openpcb.rsi import append_judge_audit, ingest_failure_case, init_rsi_store
from openpcb.versions import BENCH_VERSION, JUDGE_VERSION, KICAD_VERSION_PIN

VAL_DIR = ROOT / "data" / "judge_validation"
RESULTS_DIR = ROOT / "results"
REPORTS_DIR = ROOT / "reports"


def _make_2pin_smd(ref: str, val: str, x: float, y: float, n1: tuple[int, str], n2: tuple[int, str], pitch: float = 2.0) -> FootprintDef:
    return FootprintDef(
        ref=ref, value=val, lib_id="OpenPCB:SMD_0805", x=x, y=y,
        courtyard_w=pitch + 1.6, courtyard_h=2.0,
        pads=[
            PadDef("1", -pitch / 2, 0.0, 1.0, 1.2, n1[0], n1[1]),
            PadDef("2", +pitch / 2, 0.0, 1.0, 1.2, n2[0], n2[1]),
        ],
    )


def _make_4pin_ic(ref: str, val: str, x: float, y: float, nets4: list[tuple[int, str]]) -> FootprintDef:
    # 4 pins: (1) top-left, (2) bottom-left, (3) bottom-right, (4) top-right
    coords = [(-2.5, -1.5), (-2.5, 1.5), (2.5, 1.5), (2.5, -1.5)]
    pads = [
        PadDef(str(i + 1), cx, cy, 1.2, 0.8, nets4[i][0], nets4[i][1])
        for i, (cx, cy) in enumerate(coords)
    ]
    return FootprintDef(ref=ref, value=val, lib_id="OpenPCB:SOIC4_Demo", x=x, y=y, courtyard_w=7.0, courtyard_h=5.0, pads=pads)


def build_base_4l_mixed_signal(
    out_path: Path,
    *,
    pwr_width: float = 0.85,
    clk_width: float = 0.38,
    sig_gap: float = 1.6,
    cap_x: float = 15.0,
    cap_y: float = 14.5,
    plane_split: bool = False,
    open_clk: bool = False,
    short_clk_pwr: bool = False,
    copper_layers: int = 4,
    serpentine_pwr: bool = False,
) -> tuple[Path, dict[str, Any]]:
    """Build a clean 4-layer mixed-signal board (or a precisely mutated version)."""
    W, H = 50.0, 35.0
    nets = {0: "", 1: "GND", 2: "PWR_5V", 3: "CLK_100M", 4: "SIG_ADC"}

    # U1 at (12, 18): pin1=PWR_5V (9.5,16.5), pin2=GND (9.5,19.5), pin3=SIG_ADC (14.5,19.5), pin4=CLK_100M (14.5,16.5)
    # U2 at (38, 18): pin1=CLK_100M (35.5,16.5), pin2=SIG_ADC (35.5,19.5), pin3=GND (40.5,19.5), pin4=PWR_5V (40.5,16.5)
    # J1 (power input) at (5, 8): pin1=PWR_5V (4,8), pin2=GND (6,8)
    # C1 (decoupling) at (cap_x, cap_y): pin1=PWR_5V (cap_x-1, cap_y), pin2=GND (cap_x+1, cap_y)
    u1 = _make_4pin_ic("U1", "MCU_CTRL", 12.0, 18.0, [(2, "PWR_5V"), (1, "GND"), (4, "SIG_ADC"), (3, "CLK_100M")])
    u2 = _make_4pin_ic("U2", "ADC_HS", 38.0, 18.0, [(3, "CLK_100M"), (4, "SIG_ADC"), (1, "GND"), (2, "PWR_5V")])
    j1 = _make_2pin_smd("J1", "PWR_IN", 6.0, 8.0, (2, "PWR_5V"), (1, "GND"), pitch=2.5)
    c1 = _make_2pin_smd("C1", "100nF", cap_x, cap_y, (2, "PWR_5V"), (1, "GND"), pitch=2.0)

    tracks: list[TrackDef] = []
    vias: list[ViaDef] = []

    # PWR_5V: J1.1 (4.75,8) -> (4.75,11) -> (cap_x-1, 11) -> (cap_x-1, cap_y) -> U1.1 (9.5,16.5) and to U2.4 (40.5,16.5) via top rail y=10
    if serpentine_pwr:
        # Deliberately long 0.35mm serpentine path (~220mm) to trigger IR drop while passing ampacity & DRC
        tracks.append(TrackDef(4.75, 8.0, 4.75, 11.0, pwr_width, "F.Cu", 2))
        tracks.append(TrackDef(4.75, 11.0, 9.5, 11.0, pwr_width, "F.Cu", 2))
        tracks.append(TrackDef(9.5, 11.0, 9.5, 16.5, pwr_width, "F.Cu", 2))
        tracks.append(TrackDef(9.5, 11.0, cap_x - 1.0, 11.0, pwr_width, "F.Cu", 2))
        tracks.append(TrackDef(cap_x - 1.0, 11.0, cap_x - 1.0, cap_y, pwr_width, "F.Cu", 2))
        # Serpentine along y=2..9 across x=10..42
        x_cur, y_cur = 9.5, 11.0
        tracks.append(TrackDef(9.5, 11.0, 10.0, 9.0, pwr_width, "F.Cu", 2))
        x_cur, y_cur = 10.0, 9.0
        for step in range(10):
            x_next = 10.0 + step * 3.0
            y_hi = 3.0 if step % 2 == 0 else 9.0
            tracks.append(TrackDef(x_cur, y_cur, x_next, y_cur, pwr_width, "F.Cu", 2))
            tracks.append(TrackDef(x_next, y_cur, x_next, y_hi, pwr_width, "F.Cu", 2))
            x_cur, y_cur = x_next, y_hi
        tracks.append(TrackDef(x_cur, y_cur, 40.5, y_cur, pwr_width, "F.Cu", 2))
        tracks.append(TrackDef(40.5, y_cur, 40.5, 16.5, pwr_width, "F.Cu", 2))
    else:
        c_stub_w = min(pwr_width, 0.90)
        tracks.extend([
            TrackDef(4.75, 8.0, 4.75, 10.5, pwr_width, "F.Cu", 2),
            TrackDef(4.75, 10.5, 9.5, 10.5, pwr_width, "F.Cu", 2),
            TrackDef(9.5, 10.5, 9.5, 16.5, min(pwr_width, 1.10), "F.Cu", 2),
            TrackDef(9.5, 10.5, cap_x - 1.0, 10.5, pwr_width, "F.Cu", 2),
            TrackDef(cap_x - 1.0, 10.5, cap_x - 1.0, cap_y, c_stub_w, "F.Cu", 2),
            TrackDef(cap_x - 1.0, 10.5, 40.5, 10.5, pwr_width, "F.Cu", 2),
            TrackDef(40.5, 10.5, 40.5, 16.5, min(pwr_width, 1.10), "F.Cu", 2),
        ])

    # GND connections via solid vias to In1.Cu (or B.Cu for 2L) AND short F.Cu stubs to vias
    gnd_pads = [(7.25, 8.0), (cap_x + 1.0, cap_y), (9.5, 19.5), (40.5, 19.5)]
    gnd_via_pts = [(7.25, 6.0), (cap_x + 1.0, cap_y - 2.0), (9.5, 22.0), (40.5, 22.0)]
    for (px, py), (vx, vy) in zip(gnd_pads, gnd_via_pts):
        tracks.append(TrackDef(px, py, vx, vy, 0.50, "F.Cu", 1))
        vias.append(ViaDef(vx, vy, 0.80, 0.40, 1))
    # Also route a B.Cu GND spine connecting all GND vias so connectivity holds even if zone fill isn't relied on
    for i in range(len(gnd_via_pts) - 1):
        x1, y1 = gnd_via_pts[i]
        x2, y2 = gnd_via_pts[i + 1]
        tracks.append(TrackDef(x1, y1, x2, y2, 0.60, "B.Cu", 1))

    # CLK_100M: U1.4 (14.5, 16.5) -> (35.5, 16.5) U2.1 (21 mm straight run)
    if not open_clk:
        tracks.append(TrackDef(14.5, 16.5, 35.5, 16.5, clk_width, "F.Cu", 3))
    else:
        # Leave 6mm gap in the middle -> open net!
        tracks.append(TrackDef(14.5, 16.5, 22.0, 16.5, clk_width, "F.Cu", 3))
        tracks.append(TrackDef(28.0, 16.5, 35.5, 16.5, clk_width, "F.Cu", 3))

    # SIG_ADC: U1.3 (14.5, 19.5) -> parallel to CLK_100M at y = 16.5 + clk_width/2 + sig_gap + 0.25/2 -> U2.2 (35.5, 19.5)
    sig_y = round(16.5 + clk_width / 2.0 + sig_gap + 0.125, 3)
    if abs(sig_y - 19.5) < 0.05:
        tracks.append(TrackDef(14.5, 19.5, 35.5, 19.5, 0.25, "F.Cu", 4))
    else:
        tracks.extend([
            TrackDef(14.5, 19.5, 16.5, sig_y, 0.25, "F.Cu", 4),
            TrackDef(16.5, sig_y, 33.5, sig_y, 0.25, "F.Cu", 4),
            TrackDef(33.5, sig_y, 35.5, 19.5, 0.25, "F.Cu", 4),
        ])

    if short_clk_pwr:
        # Deliberate copper short between CLK_100M (y=16.5) and PWR_5V (y=11.0) at x=25.0
        tracks.append(TrackDef(25.0, 11.0, 25.0, 16.5, 0.30, "F.Cu", 3))

    # Reference plane on In1.Cu (or B.Cu if 2L)
    ref_layer = "In1.Cu" if copper_layers >= 4 else "B.Cu"
    zones: list[ZoneDef] = []
    if not plane_split:
        zones.append(ZoneDef(1, "GND", ref_layer, [(1.0, 1.0), (W - 1.0, 1.0), (W - 1.0, H - 1.0), (1.0, H - 1.0)]))
    else:
        # Real split GND plane on In1.Cu: two clean non-overlapping copper pours separated by 3.0mm air gap x=[23.5, 26.5]
        # Passes KiCad 9 DRC with 0 errors, yet breaks high-speed return path under CLK_100M!
        zones.append(ZoneDef(1, "GND", ref_layer, [(1.0, 1.0), (23.5, 1.0), (23.5, H - 1.0), (1.0, H - 1.0)]))
        zones.append(ZoneDef(1, "GND", ref_layer, [(26.5, 1.0), (W - 1.0, 1.0), (W - 1.0, H - 1.0), (26.5, H - 1.0)]))

    build_kicad9_pcb(
        out_path=out_path,
        width_mm=W, height_mm=H,
        copper_layers=copper_layers,
        nets=nets,
        footprints=[u1, u2, j1, c1],
        tracks=tracks,
        vias=vias,
        zones=zones,
    )

    spec = {
        "stackup": {
            "copper_oz": 1.0,
            "er": 4.4,
            "dielectric_h_mm": 0.20,
            "ref_plane_layer": ref_layer,
            "ref_plane_net": "GND",
        },
        "power_nets": [
            {"net": "PWR_5V", "current_a": 1.0, "max_delta_t_c": 10.0, "max_ir_drop_v": 0.15},
        ],
        "high_speed_nets": [
            {"net": "CLK_100M", "edge_rate_ns": 1.0, "target_z0_ohm": 50.0, "z0_tolerance_pct": 15.0, "require_solid_ref_plane": True},
        ],
        "decoupling_checks": [
            {"ic_ref": "U1", "cap_ref": "C1", "max_distance_mm": 8.0},
        ],
        "crosstalk_pairs": [
            {"aggressor": "CLK_100M", "victim": "SIG_ADC", "min_spacing_mm": 0.60, "max_parallel_mm": 8.0},
        ],
    }
    return out_path, spec


def build_hv_board(out_path: Path, hv_gap_mm: float = 3.0) -> tuple[Path, dict[str, Any]]:
    """Build a 2-layer 230V AC/DC isolated stage board with controllable HV-to-LV clearance."""
    W, H = 45.0, 28.0
    nets = {0: "", 1: "LV_GND", 2: "HV_230V"}
    j_hv = _make_2pin_smd("J1", "HV_IN", 8.0, 14.0, (2, "HV_230V"), (2, "HV_230V"), pitch=3.0)
    r_hv = _make_2pin_smd("R1", "HV_LOAD", 36.0, 14.0, (2, "HV_230V"), (2, "HV_230V"), pitch=3.0)
    j_lv1 = _make_2pin_smd("J2", "LV_A", 8.0, 22.0, (1, "LV_GND"), (1, "LV_GND"), pitch=3.0)
    j_lv2 = _make_2pin_smd("J3", "LV_B", 36.0, 22.0, (1, "LV_GND"), (1, "LV_GND"), pitch=3.0)

    hv_y = 14.0
    lv_y = round(hv_y + 0.40 / 2.0 + hv_gap_mm + 0.40 / 2.0, 3)
    tracks = [
        TrackDef(6.5, 14.0, 9.5, 14.0, 0.40, "F.Cu", 2),
        TrackDef(9.5, 14.0, 34.5, 14.0, 0.40, "F.Cu", 2),
        TrackDef(34.5, 14.0, 37.5, 14.0, 0.40, "F.Cu", 2),
        TrackDef(6.5, 22.0, 9.5, 22.0, 0.40, "F.Cu", 1),
        TrackDef(9.5, 22.0, 12.0, lv_y, 0.40, "F.Cu", 1),
        TrackDef(12.0, lv_y, 32.0, lv_y, 0.40, "F.Cu", 1),
        TrackDef(32.0, lv_y, 34.5, 22.0, 0.40, "F.Cu", 1),
        TrackDef(34.5, 22.0, 37.5, 22.0, 0.40, "F.Cu", 1),
    ]
    build_kicad9_pcb(out_path, W, H, 2, nets, [j_hv, r_hv, j_lv1, j_lv2], tracks)
    spec = {
        "stackup": {"copper_oz": 1.0, "er": 4.4, "dielectric_h_mm": 1.6, "ref_plane_layer": "B.Cu", "ref_plane_net": "LV_GND"},
        "hv_clearance_checks": [
            {"net_a": "HV_230V", "net_b": "LV_GND", "peak_voltage_v": 230.0, "coated": False},  # requires >= 1.25mm
        ],
    }
    return out_path, spec


def main() -> None:
    t0 = time.perf_counter()
    init_rsi_store()
    VAL_DIR.mkdir(parents=True, exist_ok=True)
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    REPORTS_DIR.mkdir(parents=True, exist_ok=True)

    # --- 1. Build & Evaluate Known-Good Suite (5 boards) ---
    kg_cases: list[tuple[str, Path, dict[str, Any] | None, str]] = []

    p1, s1 = build_base_4l_mixed_signal(VAL_DIR / "kg1_4l_mixed_clean.kicad_pcb")
    kg_cases.append(("KG1_4L_MixedSignal_Clean", p1, s1, "PASS"))

    p2, s2 = build_base_4l_mixed_signal(VAL_DIR / "kg2_2l_power_clean.kicad_pcb", pwr_width=1.4, clk_width=0.40, copper_layers=2)
    s2["stackup"]["dielectric_h_mm"] = 1.6
    s2["high_speed_nets"] = []  # Low-speed 2L board (no controlled Z0)
    s2["power_nets"] = [{"net": "PWR_5V", "current_a": 1.8, "max_delta_t_c": 10.0, "max_ir_drop_v": 0.15}]
    kg_cases.append(("KG2_2L_Power_Clean", p2, s2, "PASS"))

    p3, s3 = build_base_4l_mixed_signal(VAL_DIR / "kg3_4l_high_current_2oz.kicad_pcb", pwr_width=1.40, clk_width=0.35)
    s3["stackup"]["copper_oz"] = 2.0
    s3["power_nets"] = [{"net": "PWR_5V", "current_a": 3.0, "max_delta_t_c": 10.0, "max_ir_drop_v": 0.10}]
    kg_cases.append(("KG3_4L_HighCurrent_2oz", p3, s3, "PASS"))

    p4, s4 = build_hv_board(VAL_DIR / "kg4_2l_hv_isolated_clean.kicad_pcb", hv_gap_mm=3.0)
    kg_cases.append(("KG4_2L_HV_Isolated_Clean", p4, s4, "PASS"))

    # KG5: Real PCBWorld board routed by Freerouting WITHOUT electrical spec -> must return INDETERMINATE (not false FAIL!)
    smoke_fr = ROOT / "smoke_test" / "simple_routed_fr.kicad_pcb"
    if smoke_fr.exists():
        kg_cases.append(("KG5_RealFixture_Unannotated_Interval", smoke_fr, None, "INDETERMINATE"))

    # --- 2. Build & Evaluate Controlled Mutation Suite (11 mutations) ---
    mut_cases: list[tuple[str, Path, dict[str, Any] | None, str, bool]] = []
    # Tuple: (id, path, spec, expected_rule_prefix, expect_efdp)

    mp, ms = build_base_4l_mixed_signal(VAL_DIR / "mut01_open_net.kicad_pcb", open_clk=True)
    mut_cases.append(("MUT01_L1_Open_Net", mp, ms, "L1_NET_DISCONNECTED", False))

    mp, ms = build_base_4l_mixed_signal(VAL_DIR / "mut02_cross_net_short.kicad_pcb", short_clk_pwr=True)
    mut_cases.append(("MUT02_L1_CrossNet_Short", mp, ms, "L1_GEOM_CROSS_NET_SHORT", False))

    # MUT03: >8L red-line scope guard (inject 10-layer declaration into copy of clean board)
    p10 = VAL_DIR / "mut03_exceeds_8_layers.kicad_pcb"
    txt = p1.read_text(encoding="utf-8")
    extra_layers = (
        '\t\t(1 "In1.Cu" power)\n\t\t(2 "In2.Cu" power)\n'
        '\t\t(3 "In3.Cu" signal)\n\t\t(4 "In4.Cu" signal)\n'
        '\t\t(5 "In5.Cu" signal)\n\t\t(6 "In6.Cu" signal)\n'
        '\t\t(7 "In7.Cu" signal)\n\t\t(8 "In8.Cu" signal)\n'
    )
    txt10 = txt.replace('\t\t(1 "In1.Cu" power)\n\t\t(2 "In2.Cu" power)\n', extra_layers)
    p10.write_text(txt10, encoding="utf-8")
    mut_cases.append(("MUT03_L1_Exceeds_8Layers", p10, s1, "L1_EXCEEDS_MAX_LAYERS", False))

    mp, ms = build_base_4l_mixed_signal(VAL_DIR / "mut04_fab_min_track.kicad_pcb", clk_width=0.08)
    mut_cases.append(("MUT04_L2_Fab_MinTrack", mp, ms, "L2_FAB_MIN_TRACK", False))

    mp, ms = build_base_4l_mixed_signal(VAL_DIR / "mut05_ampacity_fail.kicad_pcb", pwr_width=0.25)
    ms["power_nets"] = [{"net": "PWR_5V", "current_a": 3.0, "max_delta_t_c": 10.0, "max_ir_drop_v": 0.50}]
    mut_cases.append(("MUT05_L3_Ampacity_EFDP", mp, ms, "E1_AMPACITY_IPC2152", True))

    mp, ms = build_base_4l_mixed_signal(VAL_DIR / "mut06_ir_drop_fail.kicad_pcb", pwr_width=0.35, serpentine_pwr=True)
    ms["power_nets"] = [{"net": "PWR_5V", "current_a": 0.70, "max_delta_t_c": 10.0, "max_ir_drop_v": 0.10}]
    mut_cases.append(("MUT06_L3_IR_Drop_EFDP", mp, ms, "E1_IR_DROP", True))

    mp, ms = build_base_4l_mixed_signal(VAL_DIR / "mut07_return_plane_split.kicad_pcb", plane_split=True)
    mut_cases.append(("MUT07_L3_ReturnPath_Split_EFDP", mp, ms, "E2_RETURN_PATH_SPLIT", True))

    mp, ms = build_base_4l_mixed_signal(VAL_DIR / "mut08_impedance_mismatch.kicad_pcb", clk_width=0.15)
    mut_cases.append(("MUT08_L3_Impedance_Mismatch_EFDP", mp, ms, "E3_IMPEDANCE_MISMATCH", True))

    mp, ms = build_base_4l_mixed_signal(VAL_DIR / "mut09_decoupling_far.kicad_pcb", cap_x=34.0, cap_y=6.5)
    mut_cases.append(("MUT09_L3_Decoupling_Far_EFDP", mp, ms, "E4_DECOUPLING_DISTANCE", True))

    mp, ms = build_hv_board(VAL_DIR / "mut10_hv_clearance_fail.kicad_pcb", hv_gap_mm=0.35)
    mut_cases.append(("MUT10_L3_HV_Clearance_EFDP", mp, ms, "E5_HV_CLEARANCE_IPC2221", True))

    mp, ms = build_base_4l_mixed_signal(VAL_DIR / "mut11_crosstalk_3w_fail.kicad_pcb", sig_gap=0.22)
    mut_cases.append(("MUT11_L3_Crosstalk_3W_EFDP", mp, ms, "E5_CROSSTALK_3W_PARALLEL", True))

    print(f"Evaluating {len(kg_cases)} Known-Good boards...")
    kg_results = []
    false_positives = 0
    for cid, pth, spc, exp_l3 in kg_cases:
        v = evaluate_board(pth, task_id=cid, task_version="task-v0.1.0", electrical_spec=spc)
        actual_l3 = v["layers"]["L3_electrical_proxy"]
        is_fp = not (v["drc_passed"] and actual_l3 == exp_l3)
        if is_fp:
            false_positives += 1
        kg_results.append({
            "case_id": cid, "expected_l3": exp_l3, "actual_l1": v["layers"]["L1_integrity"],
            "actual_l2": v["layers"]["L2_factory_drc"], "actual_l3": actual_l3,
            "drc_errors": v["drc_summary"]["error_count"], "drc_unconn": v["drc_summary"]["unconnected_count"],
            "false_positive": is_fp, "verdict": v,
        })
        print(f"  {cid}: L1={v['layers']['L1_integrity']} L2={v['layers']['L2_factory_drc']} L3={actual_l3} (expected {exp_l3}) FP={is_fp}")

    print(f"\nEvaluating {len(mut_cases)} Controlled Mutations...")
    mut_results = []
    detected = 0
    efdp_expected_n = 0
    efdp_confirmed_n = 0
    for cid, pth, spc, exp_rule, exp_efdp in mut_cases:
        v = evaluate_board(pth, task_id=cid, task_version="task-v0.1.0", electrical_spec=spc)
        failed_rules = [f["rule_id"] for f in v["findings"] if f["status"] == "FAIL"]
        caught = exp_rule in failed_rules
        if caught:
            detected += 1
        if exp_efdp:
            efdp_expected_n += 1
            if v["efdp_case"]:
                efdp_confirmed_n += 1
        mut_results.append({
            "case_id": cid, "expected_rule": exp_rule, "expected_efdp": exp_efdp,
            "caught_expected_rule": caught, "actual_efdp": v["efdp_case"],
            "drc_passed": v["drc_passed"], "electrical_passed": v["electrical_passed"],
            "failed_rules": failed_rules, "verdict": v,
        })
        print(f"  {cid}: caught={caught} drc_pass={v['drc_passed']} elec_pass={v['electrical_passed']} EFDP={v['efdp_case']} rules={failed_rules}")

        # Ingest pure EFDP mutations as examples into RSI failure pool (human gate required)
        if v["efdp_case"]:
            ingest_failure_case(
                task_id=f"judge_val::{cid}",
                task_version="task-v0.1.0",
                solver_id="drc_only_synthetic_mutation",
                track="judge_validation",
                failure_stage="L3_electrical",
                drc_passed=True,
                electrical_passed=False,
                root_cause_codes=failed_rules,
                diagnostic_summary="; ".join(f["message"] for f in v["findings"] if f["status"] == "FAIL"),
                board_path=str(pth),
                repro_command="python scripts/03_judge_validation.py",
                proposed_difficulty_tier="T2_Medium",
            )

    fpr = round(false_positives / max(1, len(kg_cases)), 4)
    mdr = round(detected / max(1, len(mut_cases)), 4)

    append_judge_audit({
        "action": "VALIDATION_SUITE_RUN",
        "reviewer": "automated_validation_pending_human_signoff",
        "summary": f"Known-good FPR={fpr*100:.1f}% ({false_positives}/{len(kg_cases)}); Mutation Detection={mdr*100:.1f}% ({detected}/{len(mut_cases)}); Pure EFDP confirmed={efdp_confirmed_n}/{efdp_expected_n}.",
        "false_positive_rate_tested": fpr,
        "mutation_detection_rate_tested": mdr,
        "efdp_confirmed_mutations": f"{efdp_confirmed_n}/{efdp_expected_n}",
    })

    out = {
        "bench_version": BENCH_VERSION,
        "judge_version": JUDGE_VERSION,
        "kicad_version": KICAD_VERSION_PIN,
        "elapsed_s": round(time.perf_counter() - t0, 2),
        "summary": {
            "known_good_total": len(kg_cases),
            "false_positives": false_positives,
            "false_positive_rate": fpr,
            "mutations_total": len(mut_cases),
            "mutations_detected": detected,
            "mutation_detection_rate": mdr,
            "efdp_mutations_expected": efdp_expected_n,
            "efdp_mutations_confirmed": efdp_confirmed_n,
            "meta_metrics_mutations": aggregate_meta_metrics([m["verdict"] for m in mut_results]),
        },
        "known_good_results": kg_results,
        "mutation_results": mut_results,
    }
    (RESULTS_DIR / "03_judge_validation.json").write_text(json.dumps(out, indent=2, ensure_ascii=False), encoding="utf-8")

    # Write Deliverable 3 Report
    kg_rows_md = "\n".join(
        f"| `{r['case_id']}` | `{r['actual_l1']}` | `{r['actual_l2']}` (err={r['drc_errors']}, unconn={r['drc_unconn']}) | `{r['actual_l3']}` (期望 `{r['expected_l3']}`) | {'PASS (无误报)' if not r['false_positive'] else 'FALSE POSITIVE'} |"
        for r in kg_results
    )
    mut_rows_md = "\n".join(
        f"| `{r['case_id']}` | `{r['expected_rule']}` | {'PASS' if r['drc_passed'] else 'FAIL'} | `{r['electrical_passed']}` | {'**YES (EFDP)**' if r['actual_efdp'] else 'No'} | `{', '.join(r['failed_rules'])}` | {'PASS' if r['caught_expected_rule'] else 'MISS'} |"
        for r in mut_results
    )

    md = f"""# Deliverable 3: Electrical Judge v0 四层门禁与验证报告

- **Judge Version**: `{JUDGE_VERSION}` | **KiCad Pin**: `kicad/kicad:9.0` (`{KICAD_VERSION_PIN}`) | **总耗时**: {out['elapsed_s']}s

## 1. 四层门禁架构 (Four-Layer Verification Gate)

1. **L1 完整性与拓扑硬校验 (`L1_integrity`)**：KiCad 9.0.9 headless 加载、层数硬上限（`≤ 8` 层，拦截七八十层板）、闭合 `Edge.Cuts` 轮廓、独立 Python/Shapely 同层跨网络短路检测、NetworkX 独立连通性图校验、冻结 BOM 快照估价（禁止实时价格）。
2. **L2 工厂 DRC 硬校验 (`L2_factory_drc`)**：容器化 KiCad 9.0.9 `kicad-cli pcb drc`（UUID 剥离规范化，100% 确定性哈希），叠加标准制板能力底线（线宽 `≥ 0.127 mm`、钻孔 `≥ 0.25 mm`）。
3. **L3 电气代理检查 (`L3_electrical_proxy`)**：保留逐条物理归因日志与坐标：
   - `E1_AMPACITY_IPC2152` / `E1_IR_DROP`：IPC-2152/2221 载流温升（ΔT）与直流压降
   - `E2_RETURN_PATH_SPLIT`：高速边沿信号在参考平面层（`In1.Cu`/`B.Cu`）的连续覆盖率与跨分割检测
   - `E3_IMPEDANCE_MISMATCH`：Hammerstad-Jensen 微带线 / IPC-2141 带状线特征阻抗 `Z0` 与叠层匹配
   - `E4_DECOUPLING_DISTANCE`：去耦电容到 IC 电源引脚的物理回路距离
   - `E5_HV_CLEARANCE_IPC2221` / `E5_CROSSTALK_3W_PARALLEL`：IPC-2221B 高压电气间隙与 3W 串扰并行耦合长度
   - **无法判定报区间**：缺少电气规格书的板子显式返回 `INDETERMINATE`，主榜以 `[lower, upper]` 区间报告，绝不伪造通过。
4. **L4 实物抽检接口 (`L4_hardware_spot_check`)**：定义标准 JSON 协议（飞针连通/绝缘、额定电流红外温升、TDR 阻抗与示波器眼图），v0 标注 `NOT_EXECUTED_IN_V0_SIM_ONLY` 并联动 Gerber 可制造门禁。

## 2. 已知好板假阳性测试 (Known-Good False Positive Test)

- **假阳性率 (FPR)**: **{fpr*100:.1f}% ({false_positives}/{len(kg_cases)})**

| 样本 | L1 完整性 | L2 工厂 DRC | L3 电气代理 | 结果 |
|---|---|---|---|---|
{kg_rows_md}

## 3. 变异测试结果 (Controlled Mutation Testing & EFDP Proof)

- **变异检出率 (Mutation Detection Rate)**: **{mdr*100:.1f}% ({detected}/{len(mut_cases)})**
- **纯 EFDP 变异验证（KiCad 9 DRC 通过但电气判定精准拦截）**: **{efdp_confirmed_n}/{efdp_expected_n}**

| 变异用例 | 目标规则 | KiCad DRC | 电气判定 | EFDP 触发 | 实际触发规则 | 检出 |
|---|---|---|---|---|---|---|
{mut_rows_md}

## 4. 判定器局限与 RSI 审计接口

- L3 属于**物理近似代理检查**（2D/2.5D 闭式公式与几何投影），尚未替代 3D 全波 EM / SPICE 瞬态仿真；因此在高阶高速差分/电源完整性场景需通过 L4 实物抽检或外部场求解器校准。
- 本次验证结果已写入 `rsi/judge_audit_log.json`，且所有 EFDP 样本均写入 `rsi/failure_pool.jsonl`（`auto_closed_loop=false`, `human_review_gate=REQUIRED`）。
"""
    (REPORTS_DIR / "03_electrical_judge_v0.md").write_text(md, encoding="utf-8")
    print(f"\n=== Judge Validation Complete: FPR={fpr*100:.1f}%, MDR={mdr*100:.1f}%, EFDP={efdp_confirmed_n}/{efdp_expected_n} ===")


if __name__ == "__main__":
    main()
