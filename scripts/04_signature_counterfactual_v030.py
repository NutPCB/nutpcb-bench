#!/usr/bin/env python3
"""Deliverable 4 (v0.3.0): Clean 135°-Mitered Counterfactual Physics Baseline.

Preserves historical v0.2.2 results in `results/04_signature_counterfactual.json` untouched while
upgrading the counterfactual reference boards (Oracle & Naive) to clean 135° chamfered corners so
the counterfactual suite cleanly isolates electrical physics under `electrical-judge-v0.3.0`
(strict 42-rule KiCad DRC + L1 refdes/pin integrity + L2 >=135° trace bend gate).

All 4 solvers (Naive, Physics Oracle, Freerouting v2.6.0, kct v0.30.0) are evaluated against ONE
immutable `spec.json` and ONE immutable `ref_manifest.json` per scenario.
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
from openpcb.judge import aggregate_meta_metrics, evaluate_board, extract_reference_manifest
from openpcb.kicad_runner import _STRICT_KICAD_DRC_ERROR_RULES, strip_tracks_for_routing
from openpcb.routers import require_routers, run_freerouting, run_kct_router
from openpcb.versions import (
    BENCH_VERSION,
    BOM_SNAPSHOT_VERSION,
    FREEROUTING_VERSION,
    JUDGE_VERSION,
    KCT_VERSION,
    KICAD_VERSION_PIN,
)

SIG_DIR = ROOT / "data" / "signature_counterfactual_v030"
RESULTS_DIR = ROOT / "results"
REPORTS_DIR = ROOT / "reports"


def _make_2pin_power(ref: str, val: str, x: float, y: float, n1: tuple[int, str], n2: tuple[int, str], pitch: float = 4.4) -> FootprintDef:
    return FootprintDef(
        ref=ref, value=val, lib_id="OpenPCB:PWR_2PIN", x=x, y=y,
        courtyard_w=pitch + 2.4, courtyard_h=2.8,
        pads=[
            PadDef("1", -pitch / 2, 0.0, 1.6, 1.8, n1[0], n1[1]),
            PadDef("2", +pitch / 2, 0.0, 1.6, 1.8, n2[0], n2[1]),
        ],
    )


def _make_4pin_ic_spacious(ref: str, val: str, x: float, y: float, nets4: list[tuple[int, str]]) -> FootprintDef:
    coords = [(-3.0, -2.5), (-3.0, 2.5), (3.0, 2.5), (3.0, -2.5)]
    pads = [PadDef(str(i + 1), cx, cy, 1.6, 1.2, nets4[i][0], nets4[i][1]) for i, (cx, cy) in enumerate(coords)]
    return FootprintDef(ref=ref, value=val, lib_id="OpenPCB:SOIC4_Power", x=x, y=y, courtyard_w=8.5, courtyard_h=7.2, pads=pads)


def build_cf_board_v030(
    out_path: Path,
    *,
    pwr_width: float = 0.60,
    clk_width: float = 0.38,
    sig_gap_mm: float = 0.25,
    plane_split: bool = False,
    reroute_around_split: bool = False,
) -> Path:
    """Build 4L counterfactual board with clean 135° chamfered bends (zero <135° free corners)."""
    W, H = 62.0, 44.0
    nets = {0: "", 1: "GND", 2: "PWR_5V", 3: "CLK_100M", 4: "SIG_ADC"}

    u1 = _make_4pin_ic_spacious("U1", "MCU_CTRL", 14.0, 21.0, [(2, "PWR_5V"), (1, "GND"), (4, "SIG_ADC"), (3, "CLK_100M")])
    u2 = _make_4pin_ic_spacious("U2", "ADC_HS", 48.0, 21.0, [(3, "CLK_100M"), (4, "SIG_ADC"), (1, "GND"), (2, "PWR_5V")])
    j1 = _make_2pin_power("J1", "PWR_IN", 8.5, 6.0, (2, "PWR_5V"), (1, "GND"), pitch=4.4)
    c1 = _make_2pin_power("C1", "100nF", 18.5, 13.8, (2, "PWR_5V"), (1, "GND"), pitch=4.4)

    tracks: list[TrackDef] = []
    vias: list[ViaDef] = []

    # PWR_5V rail at y = 10.0 with 135° chamfers at J1/U2 turns and valid degree-3 T-junctions at U1/C1 taps
    pwr_y = 10.0
    tracks.extend([
        TrackDef(6.3, 6.0, 6.3, 8.5, pwr_width, "F.Cu", 2),
        TrackDef(6.3, 8.5, 7.8, pwr_y, pwr_width, "F.Cu", 2),
        TrackDef(7.8, pwr_y, 11.0, pwr_y, pwr_width, "F.Cu", 2),
        TrackDef(11.0, pwr_y, 11.0, 18.5, pwr_width, "F.Cu", 2),
        TrackDef(11.0, pwr_y, 16.3, pwr_y, pwr_width, "F.Cu", 2),
        TrackDef(16.3, pwr_y, 16.3, 13.8, pwr_width, "F.Cu", 2),
        TrackDef(16.3, pwr_y, 49.5, pwr_y, pwr_width, "F.Cu", 2),
        TrackDef(49.5, pwr_y, 51.0, 11.5, pwr_width, "F.Cu", 2),
        TrackDef(51.0, 11.5, 51.0, 18.5, pwr_width, "F.Cu", 2),
    ])

    # GND connections: F.Cu pad-to-via fanouts + clean 135°-chamfered B.Cu spine (zero acute via hubs)
    gnd_pads = [(10.7, 6.0), (20.7, 13.8), (11.0, 23.5), (51.0, 23.5)]
    gnd_vias = [(10.7, 3.2), (24.0, 13.8), (11.0, 27.5), (51.0, 27.5)]
    for (px, py), (vx, vy) in zip(gnd_pads, gnd_vias):
        tracks.append(TrackDef(px, py, vx, vy, 0.55, "F.Cu", 1))
        vias.append(ViaDef(vx, vy, 0.85, 0.40, 1))
    tracks.extend([
        TrackDef(10.7, 3.2, 11.0, 3.5, 0.65, "B.Cu", 1),
        TrackDef(11.0, 3.5, 11.0, 13.8, 0.65, "B.Cu", 1),
        TrackDef(11.0, 13.8, 24.0, 13.8, 0.65, "B.Cu", 1),
        TrackDef(11.0, 13.8, 11.0, 25.5, 0.65, "B.Cu", 1),
        TrackDef(11.0, 25.5, 13.0, 27.5, 0.65, "B.Cu", 1),
        TrackDef(11.0, 27.5, 13.0, 27.5, 0.65, "B.Cu", 1),
        TrackDef(13.0, 27.5, 51.0, 27.5, 0.65, "B.Cu", 1),
    ])

    # CLK_100M: U1.4 (17.0, 18.5) -> U2.1 (45.0, 18.5)
    if plane_split and reroute_around_split:
        tracks.extend([
            TrackDef(17.0, 18.5, 20.0, 18.5, clk_width, "F.Cu", 3),
            TrackDef(20.0, 18.5, 22.0, 20.5, clk_width, "F.Cu", 3),
            TrackDef(22.0, 20.5, 22.0, 32.0, clk_width, "F.Cu", 3),
            TrackDef(22.0, 32.0, 24.0, 34.0, clk_width, "F.Cu", 3),
            TrackDef(24.0, 34.0, 38.0, 34.0, clk_width, "F.Cu", 3),
            TrackDef(38.0, 34.0, 40.0, 32.0, clk_width, "F.Cu", 3),
            TrackDef(40.0, 32.0, 40.0, 20.5, clk_width, "F.Cu", 3),
            TrackDef(40.0, 20.5, 42.0, 18.5, clk_width, "F.Cu", 3),
            TrackDef(42.0, 18.5, 45.0, 18.5, clk_width, "F.Cu", 3),
        ])
    else:
        tracks.append(TrackDef(17.0, 18.5, 45.0, 18.5, clk_width, "F.Cu", 3))

    # SIG_ADC: U1.3 (17.0, 23.5) -> U2.2 (45.0, 23.5)
    if plane_split and reroute_around_split:
        tracks.extend([
            TrackDef(17.0, 23.5, 18.5, 23.5, 0.25, "F.Cu", 4),
            TrackDef(18.5, 23.5, 19.5, 24.5, 0.25, "F.Cu", 4),
            TrackDef(19.5, 24.5, 19.5, 36.0, 0.25, "F.Cu", 4),
            TrackDef(19.5, 36.0, 21.0, 37.5, 0.25, "F.Cu", 4),
            TrackDef(21.0, 37.5, 41.0, 37.5, 0.25, "F.Cu", 4),
            TrackDef(41.0, 37.5, 42.5, 36.0, 0.25, "F.Cu", 4),
            TrackDef(42.5, 36.0, 42.5, 24.5, 0.25, "F.Cu", 4),
            TrackDef(42.5, 24.5, 43.5, 23.5, 0.25, "F.Cu", 4),
            TrackDef(43.5, 23.5, 45.0, 23.5, 0.25, "F.Cu", 4),
        ])
    else:
        sig_y = round(18.5 + clk_width / 2.0 + sig_gap_mm + 0.125, 3)
        dy = round(abs(23.5 - sig_y), 3)
        if dy < 0.15:
            tracks.append(TrackDef(17.0, 23.5, 45.0, 23.5, 0.25, "F.Cu", 4))
        else:
            x1 = round(18.0 + dy, 3)
            x2 = round(44.0 - dy, 3)
            tracks.extend([
                TrackDef(17.0, 23.5, 18.0, 23.5, 0.25, "F.Cu", 4),
                TrackDef(18.0, 23.5, x1, sig_y, 0.25, "F.Cu", 4),
                TrackDef(x1, sig_y, x2, sig_y, 0.25, "F.Cu", 4),
                TrackDef(x2, sig_y, 44.0, 23.5, 0.25, "F.Cu", 4),
                TrackDef(44.0, 23.5, 45.0, 23.5, 0.25, "F.Cu", 4),
            ])

    zones: list[ZoneDef] = []
    if not plane_split:
        zones.append(ZoneDef(1, "GND", "In1.Cu", [(1.0, 1.0), (W - 1.0, 1.0), (W - 1.0, H - 1.0), (1.0, H - 1.0)]))
    else:
        u_poly = [
            (1.0, 1.0), (29.5, 1.0), (29.5, 30.0),
            (32.5, 30.0), (32.5, 1.0), (W - 1.0, 1.0),
            (W - 1.0, H - 1.0), (1.0, H - 1.0),
        ]
        zones.append(ZoneDef(1, "GND", "In1.Cu", u_poly))

    return build_kicad9_pcb(
        out_path=out_path, width_mm=W, height_mm=H, copper_layers=4,
        nets=nets, footprints=[u1, u2, j1, c1], tracks=tracks, vias=vias, zones=zones,
    )


def make_immutable_spec(
    *,
    dielectric_h_mm: float = 0.20,
    copper_oz: float = 1.0,
    current_a: float = 0.40,
    edge_rate_ns: float = 50.0,
    target_z0_ohm: float | None = None,
    require_solid_ref: bool = False,
    plane_split: bool = False,
) -> dict[str, Any]:
    return {
        "spec_immutable": True,
        "stackup": {
            "copper_oz": copper_oz,
            "er": 4.4,
            "dielectric_h_mm": dielectric_h_mm,
            "ref_plane_layer": "In1.Cu",
            "ref_plane_net": "GND",
            "plane_split_slots_mm": [[29.5, 1.0, 32.5, 30.0]] if plane_split else [],
        },
        "power_nets": [
            {"net": "PWR_5V", "current_a": current_a, "max_delta_t_c": 10.0, "max_ir_drop_v": 0.15, "source_ref": "J1", "load_ref": "U2"},
        ],
        "high_speed_nets": [
            {"net": "CLK_100M", "edge_rate_ns": edge_rate_ns, "target_z0_ohm": target_z0_ohm, "z0_tolerance_pct": 15.0, "require_solid_ref_plane": require_solid_ref},
        ],
        "decoupling_checks": [
            {"ic_ref": "U1", "cap_ref": "C1", "power_net": "PWR_5V", "max_distance_mm": 8.0},
        ],
        "crosstalk_pairs": [
            {"aggressor": "CLK_100M", "victim": "SIG_ADC", "edge_rate_ns": edge_rate_ns, "min_spacing_mm": 3.0 * dielectric_h_mm, "max_next_pct": 5.0},
        ],
    }


def main() -> None:
    require_routers()
    t0 = time.perf_counter()
    SIG_DIR.mkdir(parents=True, exist_ok=True)
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    REPORTS_DIR.mkdir(parents=True, exist_ok=True)

    NAIVE_BASE = dict(pwr_width=0.60, clk_width=0.38, sig_gap_mm=0.25, reroute_around_split=False)

    scenarios = [
        {
            "id": "CF0_Baseline_Nominal",
            "perturbation_type": "Nominal Baseline",
            "perturbation": "Nominal low-stress 4L FR4 (H=0.20mm, 1oz, solid GND, 0.40A PWR, slow 50ns edge, no controlled Z0)",
            "spec": make_immutable_spec(dielectric_h_mm=0.20, copper_oz=1.0, current_a=0.40, edge_rate_ns=50.0, target_z0_ohm=None, require_solid_ref=False, plane_split=False),
            "naive_geom": {**NAIVE_BASE, "plane_split": False},
            "oracle_geom": {**NAIVE_BASE, "plane_split": False},
            "repair_action": "Nominal 135°-chamfered baseline (passes v0.3.0 hard gates + L3)",
        },
        {
            "id": "CF1_Stackup_ThickCore_H080",
            "perturbation_type": "Compound Regime Activation (H + Z0 Spec)",
            "perturbation": "Stackup H: 0.20 -> 0.80mm AND activate 50Ω ±15% controlled-impedance spec (1oz, 0.40A, 50ns)",
            "spec": make_immutable_spec(dielectric_h_mm=0.80, copper_oz=1.0, current_a=0.40, edge_rate_ns=50.0, target_z0_ohm=50.0, require_solid_ref=False, plane_split=False),
            "naive_geom": {**NAIVE_BASE, "plane_split": False},
            "oracle_geom": dict(pwr_width=0.60, clk_width=1.45, sig_gap_mm=2.50, plane_split=False, reroute_around_split=False),
            "repair_action": "Widen CLK_100M 0.38 -> 1.45mm to match Z0≈50.8Ω on H=0.80mm (135° chamfered)",
        },
        {
            "id": "CF2_RefPlane_Split_Slot",
            "perturbation_type": "Compound Regime Activation (Plane Split + Fast Return Spec)",
            "perturbation": "In1.Cu 3mm GND slot at x=[29.5,32.5], y=[1,30] AND activate 1.0ns return-path check",
            "spec": make_immutable_spec(dielectric_h_mm=0.20, copper_oz=1.0, current_a=0.40, edge_rate_ns=1.0, target_z0_ohm=None, require_solid_ref=True, plane_split=True),
            "naive_geom": {**NAIVE_BASE, "plane_split": True},
            "oracle_geom": dict(pwr_width=0.60, clk_width=0.38, sig_gap_mm=2.50, plane_split=True, reroute_around_split=True),
            "repair_action": "Reroute CLK_100M & SIG_ADC south via continuous y>30mm GND bridge using 135° chamfers",
        },
        {
            "id": "CF3_Current_Escalation_4A",
            "perturbation_type": "Pure Single-Variable Perturbation (Current Only)",
            "perturbation": "Perturb ONLY load current PWR_5V: 0.40A -> 4.0A at IMMUTABLE 1.0 oz copper",
            "spec": make_immutable_spec(dielectric_h_mm=0.20, copper_oz=1.0, current_a=4.0, edge_rate_ns=50.0, target_z0_ohm=None, require_solid_ref=False, plane_split=False),
            "naive_geom": {**NAIVE_BASE, "plane_split": False},
            "oracle_geom": dict(pwr_width=2.25, clk_width=0.38, sig_gap_mm=0.25, plane_split=False, reroute_around_split=False),
            "repair_action": "Widen PWR_5V 0.60 -> 2.25mm at IMMUTABLE 1.0 oz copper with 135° chamfers",
        },
        {
            "id": "CF4_FastEdge_Crosstalk_05ns",
            "perturbation_type": "Pure Single-Variable Perturbation (Edge Rate Only)",
            "perturbation": "Perturb ONLY signal edge rate: 50ns -> 0.5ns on identical CF0 naive geometry",
            "spec": make_immutable_spec(dielectric_h_mm=0.20, copper_oz=1.0, current_a=0.40, edge_rate_ns=0.5, target_z0_ohm=None, require_solid_ref=False, plane_split=False),
            "naive_geom": {**NAIVE_BASE, "plane_split": False},
            "oracle_geom": dict(pwr_width=0.60, clk_width=0.38, sig_gap_mm=2.50, plane_split=False, reroute_around_split=False),
            "repair_action": "Increase CLK_100M <-> SIG_ADC spacing 0.25 -> 2.50mm with exact 45°/135° jogs",
        },
    ]

    naive_verdicts, fr_verdicts, kct_verdicts, oracle_verdicts = [], [], [], []
    scenario_records = []

    for sc in scenarios:
        sid = sc["id"]
        sdir = SIG_DIR / sid
        sdir.mkdir(parents=True, exist_ok=True)
        spec = sc["spec"]
        (sdir / f"{sid}_spec.json").write_text(json.dumps(spec, indent=2), encoding="utf-8")

        print(f"\n=== Counterfactual Scenario (v0.3.0): {sid} ===")
        naive_pcb = build_cf_board_v030(sdir / f"{sid}_naive.kicad_pcb", **sc["naive_geom"])
        ref_manifest = extract_reference_manifest(naive_pcb)
        (sdir / f"{sid}_ref_manifest.json").write_text(json.dumps(ref_manifest, indent=2), encoding="utf-8")

        v_naive = evaluate_board(naive_pcb, task_id=f"{sid}::naive", task_version="task-v0.3.0", electrical_spec=spec, reference_manifest=ref_manifest)
        naive_verdicts.append(v_naive)
        print(f"  [Naive Unadapted] hard={v_naive['drc_passed']} Elec={v_naive['electrical_passed']} Joint={v_naive['joint_passed']} EFDP={v_naive['efdp_case']} fail={[f['rule_id'] for f in v_naive['findings'] if f['status']=='FAIL']}")

        rep_pcb = build_cf_board_v030(sdir / f"{sid}_repaired.kicad_pcb", **sc["oracle_geom"])
        v_oracle = evaluate_board(rep_pcb, task_id=f"{sid}::oracle", task_version="task-v0.3.0", electrical_spec=spec, reference_manifest=ref_manifest)
        oracle_verdicts.append(v_oracle)
        print(f"  [Physics Oracle ] hard={v_oracle['drc_passed']} Elec={v_oracle['electrical_passed']} Joint={v_oracle['joint_passed']} EFDP={v_oracle['efdp_case']} fail={[f['rule_id'] for f in v_oracle['findings'] if f['status']=='FAIL']}")

        unrouted = sdir / f"{sid}_unrouted.kicad_pcb"
        for ext in (".kicad_dru", ".kicad_pro"):
            unrouted.with_suffix(ext).unlink(missing_ok=True)
        st = strip_tracks_for_routing(naive_pcb, unrouted)
        if not st["ok"]:
            raise RuntimeError(f"strip_tracks_for_routing failed for {sid}: {st.get('stderr')}")

        fr_run = run_freerouting(unrouted, sdir / "freerouting", max_passes=15, timeout_s=45)
        if fr_run.get("routed_pcb"):
            v_fr = evaluate_board(Path(fr_run["routed_pcb"]), task_id=f"{sid}::freerouting", task_version="task-v0.3.0", electrical_spec=spec, reference_manifest=ref_manifest)
        else:
            v_fr = {"task_id": f"{sid}::freerouting", "kicad_raw_drc_passed": False, "drc_passed": False, "electrical_passed": False, "joint_passed": False, "efdp_case": False, "findings": []}
        fr_verdicts.append(v_fr)
        print(f"  [Freerouting    ] hard={v_fr['drc_passed']} Elec={v_fr['electrical_passed']} Joint={v_fr['joint_passed']} EFDP={v_fr['efdp_case']} fail={[f['rule_id'] for f in v_fr['findings'] if f['status']=='FAIL']}")

        kct_run = run_kct_router(unrouted, sdir / "kct", strategy="negotiated", timeout_s=45)
        if kct_run.get("routed_pcb"):
            v_kct = evaluate_board(Path(kct_run["routed_pcb"]), task_id=f"{sid}::kct", task_version="task-v0.3.0", electrical_spec=spec, reference_manifest=ref_manifest)
        else:
            v_kct = {"task_id": f"{sid}::kct", "kicad_raw_drc_passed": False, "drc_passed": False, "electrical_passed": False, "joint_passed": False, "efdp_case": False, "findings": []}
        kct_verdicts.append(v_kct)
        print(f"  [kct negotiated ] hard={v_kct['drc_passed']} Elec={v_kct['electrical_passed']} Joint={v_kct['joint_passed']} EFDP={v_kct['efdp_case']} fail={[f['rule_id'] for f in v_kct['findings'] if f['status']=='FAIL']}")

        def _compact(v: dict[str, Any]) -> dict[str, Any]:
            return {
                "fab_tier": v.get("fab_tier", {}).get("tier", "economy"),
                "kicad_raw_drc_passed": v.get("kicad_raw_drc_passed", False),
                "hard_gates_passed": v.get("drc_passed", False),
                "electrical_passed": v.get("electrical_passed", False),
                "joint_passed": v.get("joint_passed", False),
                "efdp_case": v.get("efdp_case", False),
                "failed_rules": sorted({f["rule_id"] for f in v.get("findings", []) if f["status"] == "FAIL"}),
                "estimated_cost_usd": (v.get("cost_frozen_bom") or {}).get("total_estimated_usd"),
            }

        scenario_records.append({
            "id": sid,
            "perturbation_type": sc["perturbation_type"],
            "perturbation": sc["perturbation"],
            "spec_copper_oz_immutable": spec["stackup"]["copper_oz"],
            "repair_action": sc["repair_action"],
            "naive": _compact(v_naive),
            "freerouting": _compact(v_fr),
            "kct": _compact(v_kct),
            "oracle": _compact(v_oracle),
        })

    agg = {
        "naive_unadapted": aggregate_meta_metrics(naive_verdicts),
        f"freerouting_{FREEROUTING_VERSION}": aggregate_meta_metrics(fr_verdicts),
        f"kct_{KCT_VERSION}": aggregate_meta_metrics(kct_verdicts),
        "physics_oracle_reference": aggregate_meta_metrics(oracle_verdicts),
    }
    out = {
        "bench_version": BENCH_VERSION,
        "judge_version": JUDGE_VERSION,
        "bom_snapshot_version": BOM_SNAPSHOT_VERSION,
        "kicad_version": KICAD_VERSION_PIN,
        "fab_tier": "economy",
        "track": "signature_counterfactual_physics_v030",
        "task_version": "task-v0.3.0",
        "elapsed_s": round(time.perf_counter() - t0, 2),
        "notes": (
            f"Clean 135°-chamfered counterfactual baseline under {JUDGE_VERSION} "
            f"(strict {len(_STRICT_KICAD_DRC_ERROR_RULES)}-rule KiCad DRC + L1 refdes/pin integrity + collinear-merged L2 >=135° trace bend gate). "
            "Historical v0.2.2 results remain preserved verbatim in results/04_signature_counterfactual.json."
        ),
        "solvers": agg,
        "scenarios": scenario_records,
    }
    (RESULTS_DIR / "04_signature_counterfactual_v030.json").write_text(json.dumps(out, indent=2, ensure_ascii=False), encoding="utf-8")

    print("\n=== v0.3.0 Clean 135° Counterfactual Summary ===")
    for k, m in agg.items():
        efdp = m["meta_audit_efdp"]
        raw_n = m["kicad_raw_drc_decided_n"]
        raw = f"{m['kicad_raw_drc_pass_count']}/{raw_n}" if raw_n else "N/A"
        print(
            f"  {k}: RawDRC={raw} "
            f"Hard={m['hard_gate_pass_count']}/{m['n_tasks']} "
            f"Joint={m['joint_pass_definite']}/{m['n_tasks']} "
            f"EFDP={efdp['efdp_failures_n']}/{efdp['drc_passed_n']} ({efdp['efdp_rate_interval']})"
        )


if __name__ == "__main__":
    main()
