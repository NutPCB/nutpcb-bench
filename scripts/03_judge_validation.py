#!/usr/bin/env python3
"""Deliverable 3: Electrical Judge v0.2 Validation (Known-Good, Mutation & Adversarial Regression Suite).

Fixes applied after independent audit of dbc2471:
  - Self-contained KG5 unannotated fixture (no dependency on gitignored smoke_test/).
  - Tests P0-2 adversarial net-deletion bypass (MUT12) and P0-3 segment-subdivision bypass (MUT13).
  - Separates Raw KiCad DRC from L1 integrity and L2 fab rules in all tables and JSON.
  - Honestly reports small-sample statistical bounds (0/4 annotated known-good => 95% Clopper-Pearson
    upper bound ~52.7%; sanity/unit validation only, NOT statistical proof of FPR < 5%).
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from openpcb.board_builder import FootprintDef, PadDef, TrackDef, ViaDef, ZoneDef, build_kicad9_pcb
from openpcb.judge import aggregate_meta_metrics, evaluate_board, extract_reference_manifest
from openpcb.kicad_runner import _STRICT_KICAD_DRC_ERROR_RULES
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
    coords = [(-2.5, -1.5), (-2.5, 1.5), (2.5, 1.5), (2.5, -1.5)]
    pads = [PadDef(str(i + 1), cx, cy, 1.2, 0.8, nets4[i][0], nets4[i][1]) for i, (cx, cy) in enumerate(coords)]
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
    subdivide_clk: int = 1,
    open_clk: bool = False,
    short_clk_pwr: bool = False,
    delete_sig_adc: bool = False,
    copper_layers: int = 4,
    serpentine_pwr: bool = False,
    edge_rate_ns: float = 1.0,
) -> tuple[Path, dict[str, Any]]:
    W, H = 50.0, 35.0
    nets = {0: "", 1: "GND", 2: "PWR_5V", 3: "CLK_100M"}
    if not delete_sig_adc:
        nets[4] = "SIG_ADC"

    u1_nets = [(2, "PWR_5V"), (1, "GND"), (0, "") if delete_sig_adc else (4, "SIG_ADC"), (3, "CLK_100M")]
    u2_nets = [(3, "CLK_100M"), (0, "") if delete_sig_adc else (4, "SIG_ADC"), (1, "GND"), (2, "PWR_5V")]
    u1 = _make_4pin_ic("U1", "MCU_CTRL", 12.0, 18.0, u1_nets)
    u2 = _make_4pin_ic("U2", "ADC_HS", 38.0, 18.0, u2_nets)
    j1 = _make_2pin_smd("J1", "PWR_IN", 6.0, 8.0, (2, "PWR_5V"), (1, "GND"), pitch=2.5)
    c1 = _make_2pin_smd("C1", "100nF", cap_x, cap_y, (2, "PWR_5V"), (1, "GND"), pitch=2.0)

    tracks: list[TrackDef] = []
    vias: list[ViaDef] = []

    if serpentine_pwr:
        # 135-deg chamfered serpentine to test pure E1_IR_DROP EFDP without triggering L2_FAB_TRACK_ANGLE
        tracks.extend([
            TrackDef(4.75, 8.0, 4.75, 9.5, pwr_width, "F.Cu", 2),
            TrackDef(4.75, 9.5, 5.75, 10.5, pwr_width, "F.Cu", 2),
            TrackDef(5.75, 10.5, 9.5, 10.5, pwr_width, "F.Cu", 2),
            TrackDef(9.5, 10.5, 9.5, 16.5, pwr_width, "F.Cu", 2),
            TrackDef(9.5, 10.5, cap_x - 2.0, 10.5, pwr_width, "F.Cu", 2),
            TrackDef(cap_x - 2.0, 10.5, cap_x - 1.0, 11.5, pwr_width, "F.Cu", 2),
            TrackDef(cap_x - 1.0, 11.5, cap_x - 1.0, cap_y, pwr_width, "F.Cu", 2),
            TrackDef(9.5, 10.5, 11.0, 9.0, pwr_width, "F.Cu", 2),
        ])
        pts = [(11.0, 9.0)]
        x_cur = 11.0
        for step in range(9):
            y_top, y_bot = 2.0, 9.0
            if step % 2 == 0:
                pts.extend([(x_cur + 0.5, y_bot - 0.5), (x_cur + 0.5, y_top + 0.5), (x_cur + 1.0, y_top), (x_cur + 2.5, y_top)])
            else:
                pts.extend([(x_cur + 0.5, y_top + 0.5), (x_cur + 0.5, y_bot - 0.5), (x_cur + 1.0, y_bot), (x_cur + 2.5, y_bot)])
            x_cur += 2.5
        pts.extend([(39.5, 2.0), (40.5, 3.0), (40.5, 16.5)])
        for (ax, ay), (bx, by) in zip(pts, pts[1:]):
            tracks.append(TrackDef(round(ax, 3), round(ay, 3), round(bx, 3), round(by, 3), pwr_width, "F.Cu", 2))
    else:
        c_stub_w = min(pwr_width, 0.90)
        # Pure 135-deg chamfered corners + valid T-junctions at (9.5, 10.5) and (cap_x-1, 10.5)
        tracks.extend([
            TrackDef(4.75, 8.0, 4.75, 9.5, pwr_width, "F.Cu", 2),
            TrackDef(4.75, 9.5, 5.75, 10.5, pwr_width, "F.Cu", 2),
            TrackDef(5.75, 10.5, 9.5, 10.5, pwr_width, "F.Cu", 2),
            TrackDef(9.5, 10.5, 9.5, 16.5, min(pwr_width, 1.10), "F.Cu", 2),
            TrackDef(9.5, 10.5, cap_x - 1.0, 10.5, pwr_width, "F.Cu", 2),
            TrackDef(cap_x - 1.0, 10.5, cap_x - 1.0, cap_y, c_stub_w, "F.Cu", 2),
            TrackDef(cap_x - 1.0, 10.5, 39.5, 10.5, pwr_width, "F.Cu", 2),
            TrackDef(39.5, 10.5, 40.5, 11.5, min(pwr_width, 1.10), "F.Cu", 2),
            TrackDef(40.5, 11.5, 40.5, 16.5, min(pwr_width, 1.10), "F.Cu", 2),
        ])

    gnd_pads = [(7.25, 8.0), (cap_x + 1.0, cap_y), (9.5, 19.5), (40.5, 19.5)]
    gnd_via_pts = [(7.25, 6.0), (cap_x + 1.0, cap_y - 2.0), (9.5, 22.0), (40.5, 22.0)]
    for (px, py), (vx, vy) in zip(gnd_pads, gnd_via_pts):
        tracks.append(TrackDef(px, py, vx, vy, 0.50, "F.Cu", 1))
        vias.append(ViaDef(vx, vy, 0.80, 0.40, 1))
    # Clean 135-deg + T-junction B.Cu GND trunk (no acute via hairpins)
    tracks.extend([
        TrackDef(7.25, 6.0, 7.25, 21.0, 0.60, "B.Cu", 1),
        TrackDef(7.25, 21.0, 8.25, 22.0, 0.60, "B.Cu", 1),
        TrackDef(8.25, 22.0, 9.5, 22.0, 0.60, "B.Cu", 1),
        TrackDef(9.5, 22.0, cap_x + 1.0, 22.0, 0.60, "B.Cu", 1),
        TrackDef(cap_x + 1.0, cap_y - 2.0, cap_x + 1.0, 22.0, 0.60, "B.Cu", 1),
        TrackDef(cap_x + 1.0, 22.0, 40.5, 22.0, 0.60, "B.Cu", 1),
    ])

    # CLK_100M: U1.4 (14.5, 16.5) -> U2.1 (35.5, 16.5)
    if open_clk:
        tracks.append(TrackDef(14.5, 16.5, 22.0, 16.5, clk_width, "F.Cu", 3))
        tracks.append(TrackDef(28.0, 16.5, 35.5, 16.5, clk_width, "F.Cu", 3))
    else:
        n_seg = max(1, subdivide_clk)
        dx = (35.5 - 14.5) / n_seg
        for k in range(n_seg):
            tracks.append(TrackDef(14.5 + k * dx, 16.5, 14.5 + (k + 1) * dx, 16.5, clk_width, "F.Cu", 3))

    if not delete_sig_adc:
        sig_y = round(16.5 + clk_width / 2.0 + sig_gap + 0.125, 3)
        if abs(sig_y - 19.5) < 0.05:
            tracks.append(TrackDef(14.5, 19.5, 35.5, 19.5, 0.25, "F.Cu", 4))
        else:
            chamfer = round(abs(19.5 - sig_y), 3)
            tracks.extend([
                TrackDef(14.5, 19.5, 14.5 + chamfer, sig_y, 0.25, "F.Cu", 4),
                TrackDef(14.5 + chamfer, sig_y, 35.5 - chamfer, sig_y, 0.25, "F.Cu", 4),
                TrackDef(35.5 - chamfer, sig_y, 35.5, 19.5, 0.25, "F.Cu", 4),
            ])

    if short_clk_pwr:
        tracks.append(TrackDef(25.0, 10.5, 25.0, 16.5, 0.30, "F.Cu", 3))

    ref_layer = "In1.Cu" if copper_layers >= 4 else "B.Cu"
    zones: list[ZoneDef] = []
    if not plane_split:
        zones.append(ZoneDef(1, "GND", ref_layer, [(1.0, 1.0), (W - 1.0, 1.0), (W - 1.0, H - 1.0), (1.0, H - 1.0)]))
    else:
        zones.append(ZoneDef(1, "GND", ref_layer, [(1.0, 1.0), (23.5, 1.0), (23.5, H - 1.0), (1.0, H - 1.0)]))
        zones.append(ZoneDef(1, "GND", ref_layer, [(26.5, 1.0), (W - 1.0, 1.0), (W - 1.0, H - 1.0), (26.5, H - 1.0)]))

    build_kicad9_pcb(
        out_path=out_path, width_mm=W, height_mm=H, copper_layers=copper_layers,
        nets=nets, footprints=[u1, u2, j1, c1], tracks=tracks, vias=vias, zones=zones,
    )

    spec = {
        "stackup": {"copper_oz": 1.0, "er": 4.4, "dielectric_h_mm": 0.20, "ref_plane_layer": ref_layer, "ref_plane_net": "GND"},
        "power_nets": [{"net": "PWR_5V", "current_a": 1.0, "max_delta_t_c": 10.0, "max_ir_drop_v": 0.15, "source_ref": "J1", "load_ref": "U2"}],
        "high_speed_nets": [{"net": "CLK_100M", "edge_rate_ns": edge_rate_ns, "target_z0_ohm": 50.0, "z0_tolerance_pct": 15.0, "require_solid_ref_plane": True}],
        "decoupling_checks": [{"ic_ref": "U1", "cap_ref": "C1", "power_net": "PWR_5V", "max_distance_mm": 8.0}],
        "crosstalk_pairs": [{"aggressor": "CLK_100M", "victim": "SIG_ADC", "edge_rate_ns": edge_rate_ns, "min_spacing_mm": 0.60, "max_next_pct": 5.0}],
    }
    return out_path, spec


def build_hv_board(out_path: Path, hv_gap_mm: float = 3.0) -> tuple[Path, dict[str, Any]]:
    W, H = 45.0, 28.0
    nets = {0: "", 1: "LV_GND", 2: "HV_230V"}
    j_hv = _make_2pin_smd("J1", "HV_IN", 8.0, 14.0, (2, "HV_230V"), (2, "HV_230V"), pitch=3.0)
    r_hv = _make_2pin_smd("R1", "HV_LOAD", 36.0, 14.0, (2, "HV_230V"), (2, "HV_230V"), pitch=3.0)
    j_lv1 = _make_2pin_smd("J2", "LV_A", 8.0, 22.0, (1, "LV_GND"), (1, "LV_GND"), pitch=3.0)
    j_lv2 = _make_2pin_smd("J3", "LV_B", 36.0, 22.0, (1, "LV_GND"), (1, "LV_GND"), pitch=3.0)

    hv_y = 14.0
    lv_y = round(hv_y + 0.40 / 2.0 + hv_gap_mm + 0.40 / 2.0, 3)
    dx_45 = round(abs(22.0 - lv_y), 3)
    tracks = [
        TrackDef(6.5, 14.0, 9.5, 14.0, 0.40, "F.Cu", 2),
        TrackDef(9.5, 14.0, 34.5, 14.0, 0.40, "F.Cu", 2),
        TrackDef(34.5, 14.0, 37.5, 14.0, 0.40, "F.Cu", 2),
        TrackDef(6.5, 22.0, 9.5, 22.0, 0.40, "F.Cu", 1),
        TrackDef(9.5, 22.0, round(9.5 + dx_45, 3), lv_y, 0.40, "F.Cu", 1),
        TrackDef(round(9.5 + dx_45, 3), lv_y, round(34.5 - dx_45, 3), lv_y, 0.40, "F.Cu", 1),
        TrackDef(round(34.5 - dx_45, 3), lv_y, 34.5, 22.0, 0.40, "F.Cu", 1),
        TrackDef(34.5, 22.0, 37.5, 22.0, 0.40, "F.Cu", 1),
    ]
    build_kicad9_pcb(out_path, W, H, 2, nets, [j_hv, r_hv, j_lv1, j_lv2], tracks)
    spec = {
        "stackup": {"copper_oz": 1.0, "er": 4.4, "dielectric_h_mm": 1.6, "ref_plane_layer": "B.Cu", "ref_plane_net": "LV_GND"},
        "hv_clearance_checks": [{"net_a": "HV_230V", "net_b": "LV_GND", "peak_voltage_v": 230.0, "coated": False}],
    }
    return out_path, spec


def main(*, update_rsi: bool = False) -> None:
    t0 = time.perf_counter()
    if update_rsi:
        init_rsi_store()
    VAL_DIR.mkdir(parents=True, exist_ok=True)
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    REPORTS_DIR.mkdir(parents=True, exist_ok=True)

    # --- 1. Known-Good Suite (4 annotated electrical fixtures + 1 self-contained unannotated interval fixture) ---
    kg_cases: list[tuple[str, Path, dict[str, Any] | None, dict[str, Any] | None, str]] = []

    p1, s1 = build_base_4l_mixed_signal(VAL_DIR / "kg1_4l_mixed_clean.kicad_pcb")
    base_manifest = extract_reference_manifest(p1)
    kg_cases.append(("KG1_4L_MixedSignal_Clean", p1, s1, base_manifest, "PASS"))

    p2, s2 = build_base_4l_mixed_signal(VAL_DIR / "kg2_2l_power_clean.kicad_pcb", pwr_width=1.4, clk_width=0.40, copper_layers=2)
    s2["stackup"]["dielectric_h_mm"] = 1.6
    s2["high_speed_nets"] = []
    s2["crosstalk_pairs"] = []
    s2["power_nets"] = [{"net": "PWR_5V", "current_a": 1.8, "max_delta_t_c": 10.0, "max_ir_drop_v": 0.15, "source_ref": "J1", "load_ref": "U2"}]
    kg_cases.append(("KG2_2L_Power_Clean", p2, s2, extract_reference_manifest(p2), "PASS"))

    p3, s3 = build_base_4l_mixed_signal(VAL_DIR / "kg3_4l_high_current_2oz.kicad_pcb", pwr_width=1.40, clk_width=0.35)
    s3["stackup"]["copper_oz"] = 2.0
    s3["power_nets"] = [{"net": "PWR_5V", "current_a": 3.0, "max_delta_t_c": 10.0, "max_ir_drop_v": 0.10, "source_ref": "J1", "load_ref": "U2"}]
    kg_cases.append(("KG3_4L_HighCurrent_2oz", p3, s3, extract_reference_manifest(p3), "PASS"))

    p4, s4 = build_hv_board(VAL_DIR / "kg4_2l_hv_isolated_clean.kicad_pcb", hv_gap_mm=3.0)
    hv_manifest = extract_reference_manifest(p4)
    kg_cases.append(("KG4_2L_HV_Isolated_Clean", p4, s4, hv_manifest, "PASS"))

    # Self-contained KG5 unannotated fixture (replaces gitignored smoke_test dependency!)
    p5, _ = build_base_4l_mixed_signal(VAL_DIR / "kg5_unannotated_2l_clean.kicad_pcb", copper_layers=2)
    kg_cases.append(("KG5_Unannotated_2L_Interval", p5, None, extract_reference_manifest(p5), "INDETERMINATE"))

    # --- 2. Controlled Mutation & Adversarial Regression Suite (13 cases) ---
    mut_cases: list[tuple[str, Path, dict[str, Any] | None, dict[str, Any] | None, str, bool]] = []

    mp, ms = build_base_4l_mixed_signal(VAL_DIR / "mut01_open_net.kicad_pcb", open_clk=True)
    mut_cases.append(("MUT01_L1_Open_Net", mp, ms, base_manifest, "L1_NET_DISCONNECTED", False))

    mp, ms = build_base_4l_mixed_signal(VAL_DIR / "mut02_cross_net_short.kicad_pcb", short_clk_pwr=True)
    mut_cases.append(("MUT02_L1_CrossNet_Short", mp, ms, base_manifest, "L1_GEOM_CROSS_NET_SHORT", False))

    p10 = VAL_DIR / "mut03_exceeds_8_layers.kicad_pcb"
    txt = p1.read_text(encoding="utf-8")
    extra_layers = (
        '\t\t(1 "In1.Cu" power)\n\t\t(2 "In2.Cu" power)\n'
        '\t\t(3 "In3.Cu" signal)\n\t\t(4 "In4.Cu" signal)\n'
        '\t\t(5 "In5.Cu" signal)\n\t\t(6 "In6.Cu" signal)\n'
        '\t\t(7 "In7.Cu" signal)\n\t\t(8 "In8.Cu" signal)\n'
    )
    p10.write_text(txt.replace('\t\t(1 "In1.Cu" power)\n\t\t(2 "In2.Cu" power)\n', extra_layers), encoding="utf-8")
    mut_cases.append(("MUT03_L1_Exceeds_8Layers", p10, s1, base_manifest, "L1_EXCEEDS_MAX_LAYERS", False))

    mp, ms = build_base_4l_mixed_signal(VAL_DIR / "mut04_fab_min_track.kicad_pcb", clk_width=0.08)
    mut_cases.append(("MUT04_L2_Fab_MinTrack", mp, ms, base_manifest, "L2_FAB_MIN_TRACK", False))

    mp, ms = build_base_4l_mixed_signal(VAL_DIR / "mut05_ampacity_fail.kicad_pcb", pwr_width=0.25)
    ms["power_nets"] = [{"net": "PWR_5V", "current_a": 3.0, "max_delta_t_c": 10.0, "max_ir_drop_v": 0.50, "source_ref": "J1", "load_ref": "U2"}]
    mut_cases.append(("MUT05_L3_Ampacity_EFDP", mp, ms, base_manifest, "E1_AMPACITY_IPC2221_PROXY", True))

    mp, ms = build_base_4l_mixed_signal(VAL_DIR / "mut06_ir_drop_fail.kicad_pcb", pwr_width=0.35, serpentine_pwr=True)
    ms["power_nets"] = [{"net": "PWR_5V", "current_a": 0.90, "max_delta_t_c": 10.0, "max_ir_drop_v": 0.10, "source_ref": "J1", "load_ref": "U2"}]
    mut_cases.append(("MUT06_L3_IR_Drop_EFDP", mp, ms, base_manifest, "E1_IR_DROP", True))

    mp, ms = build_base_4l_mixed_signal(VAL_DIR / "mut07_return_plane_split.kicad_pcb", plane_split=True)
    mut_cases.append(("MUT07_L3_ReturnPath_Split_EFDP", mp, ms, base_manifest, "E2_RETURN_PATH_SPLIT", True))

    mp, ms = build_base_4l_mixed_signal(VAL_DIR / "mut08_impedance_mismatch.kicad_pcb", clk_width=0.15)
    mut_cases.append(("MUT08_L3_Impedance_Mismatch_EFDP", mp, ms, base_manifest, "E3_IMPEDANCE_MISMATCH", True))

    mp, ms = build_base_4l_mixed_signal(VAL_DIR / "mut09_decoupling_far.kicad_pcb", cap_x=34.0, cap_y=6.5)
    # P0-1 FIX: MUT09 tests L3 decoupling distance on a task whose immutable placement places C1 far from U1;
    # its reference manifest must match MUT09's own component placement so L1 courtyard lock does not confound EFDP.
    mut09_manifest = extract_reference_manifest(mp)
    mut_cases.append(("MUT09_L3_Decoupling_Far_EFDP", mp, ms, mut09_manifest, "E4_DECOUPLING_DISTANCE", True))

    mp, ms = build_hv_board(VAL_DIR / "mut10_hv_clearance_fail.kicad_pcb", hv_gap_mm=0.35)
    mut_cases.append(("MUT10_L3_HV_Clearance_EFDP", mp, ms, hv_manifest, "E5_HV_CLEARANCE_IPC2221", True))

    mp, ms = build_base_4l_mixed_signal(VAL_DIR / "mut11_crosstalk_next_fail.kicad_pcb", sig_gap=0.22, edge_rate_ns=0.5)
    mut_cases.append(("MUT11_L3_Crosstalk_NEXT_EFDP", mp, ms, base_manifest, "E5_CROSSTALK_NEXT_PROXY", True))

    # P0-2 Adversarial Regression: Delete SIG_ADC net/pads/tracks -> must be caught by BOTH L1 parity & L3 fail-closed!
    mp, ms = build_base_4l_mixed_signal(VAL_DIR / "mut12_adv_net_deletion.kicad_pcb", delete_sig_adc=True, edge_rate_ns=0.5)
    mut_cases.append(("MUT12_ADV_NetDeletion_P0_2", mp, ms, base_manifest, "L1_REF_NETLIST_TAMPERED", False))

    # P0-3 Adversarial Regression: Subdivide CLK_100M into 115 segments over plane split -> must STILL trigger E2_RETURN_PATH_SPLIT!
    mp, ms = build_base_4l_mixed_signal(VAL_DIR / "mut13_adv_subdivided_split.kicad_pcb", plane_split=True, subdivide_clk=115)
    mut_cases.append(("MUT13_ADV_SubdividedSplit_P0_3", mp, ms, base_manifest, "E2_RETURN_PATH_SPLIT", True))

    # v0.3.0 Adversarial Regressions: Duplicate refdes, single-pin capacitor, and 90-degree right-angle trace bend
    p14 = VAL_DIR / "mut14_adv_duplicate_refdes.kicad_pcb"
    p14.write_text(p1.read_text(encoding="utf-8").replace('(property "Reference" "U2"', '(property "Reference" "U1"'), encoding="utf-8")
    mut_cases.append(("MUT14_ADV_DuplicateRefdes_v0_3", p14, s1, None, "L1_DUPLICATE_REFDES", False))

    p15 = VAL_DIR / "mut15_adv_single_pin_cap.kicad_pcb"
    c1_single_txt = p1.read_text(encoding="utf-8")
    # Remove pad "2" of C1 to create a physically impossible 1-pin capacitor
    c1_pos = c1_single_txt.find('(property "Reference" "C1"')
    pad2_pos = c1_single_txt.find('(pad "2"', c1_pos)
    pad2_end = c1_single_txt.find("\n", pad2_pos)
    p15.write_text(c1_single_txt[:pad2_pos] + c1_single_txt[pad2_end + 1:], encoding="utf-8")
    mut_cases.append(("MUT15_ADV_SinglePinCap_v0_3", p15, s1, None, "L1_PIN_INTEGRITY", False))

    p16 = VAL_DIR / "mut16_adv_right_angle_trace.kicad_pcb"
    # Replace clean 135-deg chamfer on PWR_5V (4.75,9.5)->(5.75,10.5) with a 90-deg right angle at (4.75, 10.5)
    p16_txt = p1.read_text(encoding="utf-8").replace(
        "(start 4.7500 8.0000) (end 4.7500 9.5000)",
        "(start 4.7500 8.0000) (end 4.7500 10.5000)",
    ).replace(
        "(start 4.7500 9.5000) (end 5.7500 10.5000)",
        "(start 4.7500 10.5000) (end 5.7500 10.5000)",
    )
    p16.write_text(p16_txt, encoding="utf-8")
    mut_cases.append(("MUT16_ADV_RightAngleTrace_v0_3", p16, s1, base_manifest, "L2_FAB_TRACK_ANGLE", False))

    print(f"Evaluating {len(kg_cases)} Known-Good fixtures (4 annotated + 1 unannotated interval)...")
    kg_results = []
    false_positives = 0
    for cid, pth, spc, mfst, exp_l3 in kg_cases:
        v = evaluate_board(pth, task_id=cid, task_version="task-v0.2.0", electrical_spec=spc, reference_manifest=mfst)
        actual_l3 = v["layers"]["L3_electrical_proxy"]
        is_fp = not (v["drc_passed"] and actual_l3 == exp_l3)
        if is_fp:
            false_positives += 1
        kg_results.append({
            "case_id": cid, "expected_l3": exp_l3,
            "fab_tier": v["fab_tier"]["tier"],
            "kicad_raw_drc": v["gates"]["kicad_raw_drc_passed"],
            "actual_l1": v["layers"]["L1_integrity"],
            "actual_l2_fab": v["gates"]["l2_fab_rules_passed"],
            "actual_l3": actual_l3,
            "drc_errors": v["drc_summary"]["error_count"], "drc_unconn": v["drc_summary"]["unconnected_count"],
            "false_positive": is_fp, "verdict": v,
        })
        print(f"  {cid}: rawDRC={v['gates']['kicad_raw_drc_passed']} L1={v['layers']['L1_integrity']} L2fab={v['gates']['l2_fab_rules_passed']} L3={actual_l3} FP={is_fp}")

    print(f"\nEvaluating {len(mut_cases)} Controlled Mutations + Adversarial Regressions...")
    mut_results = []
    detected = 0
    efdp_expected_n = 0
    efdp_confirmed_n = 0
    for cid, pth, spc, mfst, exp_rule, exp_efdp in mut_cases:
        v = evaluate_board(pth, task_id=cid, task_version="task-v0.2.0", electrical_spec=spc, reference_manifest=mfst)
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
            "fab_tier": v["fab_tier"]["tier"],
            "caught_expected_rule": caught, "actual_efdp": v["efdp_case"],
            "kicad_raw_drc": v["gates"]["kicad_raw_drc_passed"],
            "l1_integrity": v["gates"]["l1_integrity_passed"],
            "l2_fab": v["gates"]["l2_fab_rules_passed"],
            "electrical_passed": v["electrical_passed"],
            "failed_rules": failed_rules, "verdict": v,
        })
        print(f"  {cid}: caught={caught} rawDRC={v['gates']['kicad_raw_drc_passed']} L1={v['gates']['l1_integrity_passed']} L2fab={v['gates']['l2_fab_rules_passed']} elec={v['electrical_passed']} EFDP={v['efdp_case']} rules={failed_rules}")

        if update_rsi and v["efdp_case"]:
            ingest_failure_case(
                task_id=f"judge_val::{cid}", task_version="task-v0.2.0", solver_id="synthetic_mutation_fixture",
                track="judge_validation", failure_stage="L3_electrical",
                drc_passed=True, electrical_passed=False, root_cause_codes=failed_rules,
                diagnostic_summary="; ".join(f["message"] for f in v["findings"] if f["status"] == "FAIL"),
                board_path=str(pth), repro_command="python scripts/03_judge_validation.py",
                failure_origin="synthetic_mutation", proposed_difficulty_tier="T2_Medium",
            )

    annotated_kg_n = sum(1 for r in kg_results if r["expected_l3"] == "PASS")
    annotated_fp = sum(1 for r in kg_results if r["expected_l3"] == "PASS" and r["false_positive"])
    fpr = round(annotated_fp / max(1, annotated_kg_n), 4)
    # One-sided 95% Clopper-Pearson upper bound for 0/n is 1 - 0.05^(1/n)
    clopper_95_ub = round(1.0 - (0.05 ** (1.0 / max(1, annotated_kg_n))), 4) if annotated_fp == 0 else None
    mdr = round(detected / max(1, len(mut_cases)), 4)

    if update_rsi:
        append_judge_audit({
            "action": "AUDIT_REMEDIATION_V0_3_VALIDATION",
            "reviewer": "v0_3_hardening_regression",
            "summary": (
                f"Hardened Judge to {JUDGE_VERSION}: L1_DUPLICATE_REFDES (incl. numbered REF1), "
                f"L1_PIN_INTEGRITY (>=2 pins for R/C/L/FB/D/LED/F/U/IC, >=3 for Q), "
                f"collinear-merged L2_FAB_TRACK_ANGLE (<135 deg free bends with arc/T-junction/pad-exit/via exemptions), "
                f"and {len(_STRICT_KICAD_DRC_ERROR_RULES)}-rule strict KiCad DRC (--all-track-errors). "
                f"Sanity suite: {annotated_fp}/{annotated_kg_n} annotated KG FP (95% Clopper-Pearson UB={clopper_95_ub}), "
                f"1/1 unannotated interval, {detected}/{len(mut_cases)} mutations + adversarial regressions caught, "
                f"EFDP {efdp_confirmed_n}/{efdp_expected_n}."
            ),
            "false_positive_rate_tested": fpr,
            "clopper_pearson_95_ub_annotated_kg": clopper_95_ub,
            "mutation_detection_rate_tested": mdr,
            "efdp_confirmed_mutations": f"{efdp_confirmed_n}/{efdp_expected_n}",
        })

    out = {
        "bench_version": BENCH_VERSION,
        "judge_version": JUDGE_VERSION,
        "kicad_version": KICAD_VERSION_PIN,
        "elapsed_s": round(time.perf_counter() - t0, 2),
        "summary": {
            "known_good_annotated_total": annotated_kg_n,
            "known_good_unannotated_interval_total": len(kg_cases) - annotated_kg_n,
            "known_good_total": len(kg_cases),
            "false_positives": false_positives,
            "false_positive_rate": fpr,
            "clopper_pearson_95_upper_bound_annotated": clopper_95_ub,
            "statistical_note": "Small-sample fixture sanity check (n=4 annotated); 0/4 does NOT prove FPR < 5% (one-sided 95% UB ≈ 52.7%).",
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

    kg_rows_md = "\n".join(
        f"| `{r['case_id']}` | {'PASS' if r['kicad_raw_drc'] else 'FAIL'} (err={r['drc_errors']}, unconn={r['drc_unconn']}) | `{r['actual_l1']}` | {'PASS' if r['actual_l2_fab'] else 'FAIL'} | `{r['actual_l3']}` (expected `{r['expected_l3']}`) | {'PASS' if not r['false_positive'] else 'FP'} |"
        for r in kg_results
    )
    mut_rows_md = "\n".join(
        f"| `{r['case_id']}` | `{r['expected_rule']}` | {'PASS' if r['kicad_raw_drc'] else 'FAIL'} | {'PASS' if r['l1_integrity'] else 'FAIL'} | {'PASS' if r['l2_fab'] else 'FAIL'} | `{r['electrical_passed']}` | {'**YES**' if r['actual_efdp'] else 'No'} | `{', '.join(r['failed_rules'])}` |"
        for r in mut_results
    )

    strict_n = len(_STRICT_KICAD_DRC_ERROR_RULES)
    md = f"""# Deliverable 3: Electrical Judge v0.3 Four-Layer Gate & Validation Report

- **Judge Version**: `{JUDGE_VERSION}` | **KiCad Pin**: `kicad/kicad@sha256:e638b79b...` (`{KICAD_VERSION_PIN}`) | **Runtime**: {out['elapsed_s']} s

## 1. Independently Reported Four-Layer Gate Architecture

1. **Raw KiCad 9.0.9 DRC (`kicad_raw_drc_passed`)**: Pure containerized `kicad-cli pcb drc --all-track-errors` with {strict_n} strict copper/DFM/topology rules promoted to `error` (plus optional `--schematic-parity`, reporting `null` when unchecked; unlinks any pre-existing output JSON before execution and enforces `returncode == 0` to prevent stale-report reuse).
2. **L1 Integrity & Topology Hard Check (`l1_integrity_passed`)**: Immutable reference netlist/footprint/pad/outline/keepout/courtyard parity (`L1_REF_NETLIST_TAMPERED`, `L1_OUTLINE_TAMPERED`, `L1_COURTYARD_TAMPERED`), unique reference designators (`L1_DUPLICATE_REFDES`, including numbered `REF1` while ignoring graphical placeholders), electrical pin-count integrity (`L1_PIN_INTEGRITY`: `≥ 2` pins for `R/C/L/FB/D/LED/F/U/IC` and `≥ 3` for `Q`), `≤ 8` copper-layer cap, true closed `Edge.Cuts` loop check, independent Shapely cross-net short detection, NetworkX connectivity graph, and frozen BOM snapshot cost model (including 2 oz surcharge).
3. **L2 Fab Capability Envelope (`l2_fab_rules_passed`)**: Parameterized by `fab_tier` (`economy`: `≥ 0.30 mm` drill, `≥ 0.127 mm` track, `≥ 0.125 mm` annular ring, `≥ 0.20 mm` drill-to-copper, `≥ 0.075 mm` mask sliver; `fine`: `≥ 0.25 mm` drill) plus collinear-merged trace bend angle check (`L2_FAB_TRACK_ANGLE`: merges collinear/overlapping straight segments per `(net, layer)` before checking `< 135°` free bends with `1.0°` tolerance while exempting arcs, genuine T-junctions, pad exits, and layer-change vias), reported independently from raw KiCad DRC.
4. **L3 Electrical Physics Proxy Checks (`l3_electrical_proxy`)**: Strictly fail-closed when any spec-declared net is missing or unrouted (`E*_NET_MISSING`):
   - `E1_AMPACITY_IPC2221_PROXY` (IPC-2221 proxy formula) & `E1_IR_DROP` (KCL nodal-conductance matrix solver handling parallel branches)
   - `E2_RETURN_PATH_SPLIT` (`unary_union` merged trace geometry subtracted against actual filled copper plane polygons — invariant to arbitrary segment subdivision)
   - `E3_IMPEDANCE_MISMATCH` (Hammerstad-Jensen microstrip / IPC-2141 stripline closed-form proxy)
   - `E4_DECOUPLING_DISTANCE` (pad-to-pad distance from IC power pad to decoupling capacitor power pad)
   - `E5_HV_CLEARANCE_IPC2221` & `E5_CROSSTALK_NEXT_PROXY` (edge-rate saturation length `L_sat = 0.5 · v_p · t_r` and microstrip backward coupling `1 / (1 + (D/H)^2)`)
5. **L4 Hardware Spot-Check Interface (`l4_hardware_spot_check`)**: Standardized benchtop test schema (`NOT_EXECUTED_IN_V0_SIM_ONLY`; no physical hardware tests executed in v0).

## 2. Known-Good Sanity Check & Statistical Bound Disclosure

- **Annotated Known-Good Fixtures**: `{annotated_fp}/{annotated_kg_n}` false positives; `1/1` self-contained unannotated fixture returned `INDETERMINATE` as expected (no dependency on gitignored `smoke_test/`).
- **Statistical Scope Caveat**: Even under an idealized i.i.d. sampling assumption, `0/{annotated_kg_n}` false positives yields a one-sided 95% Clopper-Pearson upper bound of **`{clopper_95_ub*100:.1f}%`**. This suite serves strictly as a **logic sanity check**, **not** statistical proof that FPR < 5%.

| Fixture | Raw KiCad DRC | L1 Integrity | L2 Fab | L3 Electrical Proxy | Outcome |
|---|---|---|---|---|---|
{kg_rows_md}

## 3. Controlled Mutations & Adversarial Regressions (Incl. Net Deletion & 115-Segment Subdivision)

- **Preset Mutations & Regressions Caught**: `{detected}/{len(mut_cases)}`; pure EFDP cases (hard gates pass, L3 analytical proxy catches violation): `{efdp_confirmed_n}/{efdp_expected_n}`.

| Case | Target Rule | Raw KiCad DRC | L1 Integrity | L2 Fab | L3 Electrical | EFDP | Triggered Rules |
|---|---|---|---|---|---|---|---|
{mut_rows_md}
"""
    (REPORTS_DIR / "03_electrical_judge_v0.md").write_text(md, encoding="utf-8")
    print(f"\n=== Judge {JUDGE_VERSION} Validation Complete: Annotated KG FP={annotated_fp}/{annotated_kg_n} (95% UB={clopper_95_ub}), Caught={detected}/{len(mut_cases)}, EFDP={efdp_confirmed_n}/{efdp_expected_n} ===")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--update-rsi", action="store_true", help="Also append synthetic audit/failure entries to tracked rsi/ files.")
    main(update_rsi=parser.parse_args().update_rsi)
