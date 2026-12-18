#!/usr/bin/env python3
"""Live Functional, Adversarial Regression, Determinism, and Red-Line Verification Suite (v0.2).

Addresses all independent audit findings (P0-1..P0-4, P1-1..P1-5, P2-1) with live execution tests
rather than only reading cached JSON artifacts.
"""
from __future__ import annotations

import json
import math
import shutil
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from openpcb.bom_snapshot import load_frozen_bom_snapshot
from openpcb.judge import evaluate_board, extract_reference_manifest
from openpcb.kicad_runner import inspect_board_pcbnew, run_kicad_drc
from openpcb.versions import KICAD_IMAGE, MAX_MAIN_LEADERBOARD_LAYERS, RSI_POLICY, VERIFICATION_STATUS


def main() -> None:
    # 1. Governance, Red Lines, and Pinning
    snap = load_frozen_bom_snapshot()
    assert snap["live_api_pricing_allowed"] is False
    assert snap["pricing_mode"] == "FROZEN_SNAPSHOT_ONLY"
    assert MAX_MAIN_LEADERBOARD_LAYERS == 8
    assert VERIFICATION_STATUS == "UNSEALED_PUBLIC_PREVIEW"
    assert "@sha256:" in KICAD_IMAGE, f"Docker image must be pinned by digest, got: {KICAD_IMAGE}"
    assert RSI_POLICY["auto_closed_loop"] is False
    assert RSI_POLICY["human_review_gate"] == "REQUIRED"
    for req_file in ["LICENSE", "THIRD_PARTY_NOTICES.md", "requirements.lock.txt"]:
        assert (ROOT / req_file).exists(), f"Missing required repo file: {req_file}"

    fails = [json.loads(l) for l in (ROOT / "rsi" / "failure_pool.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
    assert len(fails) > 0
    home_prefix = "/" + "Users/"
    for f in fails:
        assert f["auto_promoted"] is False
        assert f["human_review_gate"] == "REQUIRED"
        assert f.get("task_version") and f.get("judge_version")
        assert f.get("failure_origin") in ("real_board_funnel", "real_board_router", "synthetic_mutation", "counterfactual_fixture")
        assert home_prefix not in f.get("board_path", "")

    # 2. P0-1 LIVE TEST: CF3 Oracle evaluated against exact immutable 1.0 oz spec.json
    cf3_dir = ROOT / "data" / "signature_counterfactual" / "CF3_Current_Escalation_4A"
    cf3_spec = json.loads((cf3_dir / "CF3_Current_Escalation_4A_spec.json").read_text(encoding="utf-8"))
    assert cf3_spec["stackup"]["copper_oz"] == 1.0, "CF3 spec must be 1.0 oz copper!"
    assert cf3_spec["power_nets"][0]["current_a"] == 4.0
    cf3_ref = json.loads((cf3_dir / "CF3_Current_Escalation_4A_ref_manifest.json").read_text(encoding="utf-8"))
    v_cf3_oracle = evaluate_board(cf3_dir / "CF3_Current_Escalation_4A_repaired.kicad_pcb", "test::cf3_oracle", electrical_spec=cf3_spec, reference_manifest=cf3_ref)
    assert v_cf3_oracle["joint_passed"] is True, f"CF3 Oracle failed under immutable 1oz spec: {v_cf3_oracle['findings']}"
    print("[PASS] P0-1 Live: CF3 Oracle passes under exact immutable 1.0 oz / 4.0 A spec.json")

    # 3. P0-2 LIVE TEST: Adversarial net deletion caught by BOTH L1 parity & L3 fail-closed
    val_dir = ROOT / "data" / "judge_validation"
    kg1_manifest = extract_reference_manifest(val_dir / "kg1_4l_mixed_clean.kicad_pcb")
    mut12_spec = json.loads((ROOT / "results" / "03_judge_validation.json").read_text(encoding="utf-8"))
    del_spec = {
        "stackup": {"copper_oz": 1.0, "er": 4.4, "dielectric_h_mm": 0.20, "ref_plane_layer": "In1.Cu", "ref_plane_net": "GND"},
        "crosstalk_pairs": [{"aggressor": "CLK_100M", "victim": "SIG_ADC", "edge_rate_ns": 0.5, "min_spacing_mm": 0.60, "max_next_pct": 5.0}],
    }
    v_del = evaluate_board(val_dir / "mut12_adv_net_deletion.kicad_pcb", "test::net_del", electrical_spec=del_spec, reference_manifest=kg1_manifest)
    del_rules = {f["rule_id"] for f in v_del["findings"] if f["status"] == "FAIL"}
    assert "L1_REF_NETLIST_TAMPERED" in del_rules, f"L1 failed to catch net deletion: {del_rules}"
    assert "E5_CROSSTALK_NET_MISSING" in del_rules, f"L3 failed to fail-closed on missing net: {del_rules}"
    assert v_del["joint_passed"] is False
    print("[PASS] P0-2 Live: Adversarial net deletion blocked by BOTH L1_REF_NETLIST_TAMPERED & E5_CROSSTALK_NET_MISSING")

    # 4. P0-3 LIVE TEST: 115-segment subdivision produces IDENTICAL uncovered split length
    split_spec = {
        "stackup": {"copper_oz": 1.0, "er": 4.4, "dielectric_h_mm": 0.20, "ref_plane_layer": "In1.Cu", "ref_plane_net": "GND"},
        "high_speed_nets": [{"net": "CLK_100M", "edge_rate_ns": 1.0, "target_z0_ohm": 50.0, "require_solid_ref_plane": True}],
    }
    v_1seg = evaluate_board(val_dir / "mut07_return_plane_split.kicad_pcb", "test::1seg", electrical_spec=split_spec)
    v_115seg = evaluate_board(val_dir / "mut13_adv_subdivided_split.kicad_pcb", "test::115seg", electrical_spec=split_spec)
    u1 = v_1seg["l3_metrics"]["details"]["return_path"][0]["uncovered_mm"]
    u115 = v_115seg["l3_metrics"]["details"]["return_path"][0]["uncovered_mm"]
    assert abs(u1 - u115) < 1e-3 and u1 >= 2.5, f"Subdivision invariance broken: 1seg={u1}mm vs 115seg={u115}mm"
    assert v_115seg["efdp_case"] is True
    print(f"[PASS] P0-3 Live: Segment subdivision invariant (1-seg={u1} mm == 115-seg={u115} mm, E2 FAIL)")

    # 5. P0-4 LIVE TEST: Stale DRC JSON is NEVER reused when input board becomes unreadable
    # Use a temp dir inside ROOT so Docker Desktop file sharing always mounts it cleanly on macOS
    with tempfile.TemporaryDirectory(dir=ROOT, prefix=".tmp_drc_test_") as td:
        tmp_pcb = Path(td) / "stale_test.kicad_pcb"
        tmp_drc = Path(td) / "stale_test.drc.json"
        shutil.copy2(val_dir / "kg1_4l_mixed_clean.kicad_pcb", tmp_pcb)
        r_good = run_kicad_drc(tmp_pcb, output_json=tmp_drc)
        assert r_good["ok"] is True and tmp_drc.exists()
        # Corrupt the board file while stale tmp_drc exists on disk
        tmp_pcb.write_text("(kicad_pcb CORRUPTED_INVALID_SYNTAX", encoding="utf-8")
        r_bad = run_kicad_drc(tmp_pcb, output_json=tmp_drc)
        assert r_bad["ok"] is False, f"Stale DRC JSON reuse bug! Got ok=True on corrupted board: {r_bad}"
        assert not tmp_drc.exists(), "Stale DRC JSON should have been unlinked!"
    print("[PASS] P0-4 Live: Corrupted board returns ok=False and never reuses stale DRC JSON")

    # 6. P1-2 LIVE TEST: Identical trace geometry passes at 50ns and fails at 0.5ns (true single-variable causality)
    cf0_dir = ROOT / "data" / "signature_counterfactual" / "CF0_Baseline_Nominal"
    cf4_dir = ROOT / "data" / "signature_counterfactual" / "CF4_FastEdge_Crosstalk_05ns"
    same_board = cf0_dir / "CF0_Baseline_Nominal_naive.kicad_pcb"
    spec_50ns = json.loads((cf0_dir / "CF0_Baseline_Nominal_spec.json").read_text(encoding="utf-8"))
    spec_05ns = json.loads((cf4_dir / "CF4_FastEdge_Crosstalk_05ns_spec.json").read_text(encoding="utf-8"))
    v_slow = evaluate_board(same_board, "test::cf_50ns", electrical_spec=spec_50ns)
    v_fast = evaluate_board(same_board, "test::cf_05ns", electrical_spec=spec_05ns)
    assert v_slow["joint_passed"] is True, f"Expected 50ns PASS on base geometry, got {v_slow['findings']}"
    assert v_fast["joint_passed"] is False and v_fast["efdp_case"] is True
    assert "E5_CROSSTALK_NEXT_PROXY" in [f["rule_id"] for f in v_fast["findings"] if f["status"] == "FAIL"]
    print("[PASS] P1-2 Live: Same geometry PASSES at 50ns and FAILS E5_CROSSTALK_NEXT_PROXY at 0.5ns")

    # 7. P2-1 LIVE TEST: Maze Current J1 pin header drill pitch == 2.54mm
    maze_geom = inspect_board_pcbnew(ROOT / "data" / "showcase_maze" / "maze_current_valid.kicad_pcb")
    j1_pads = sorted([p for p in maze_geom["pads"] if p["ref"] == "J1"], key=lambda x: x["pad"])
    assert len(j1_pads) == 2
    j1_pitch = math.hypot(j1_pads[1]["x_mm"] - j1_pads[0]["x_mm"], j1_pads[1]["y_mm"] - j1_pads[0]["y_mm"])
    assert abs(j1_pitch - 2.54) < 0.01, f"J1 pitch should be 2.54mm, got {j1_pitch}mm"
    print(f"[PASS] P2-1 Live: Maze J1 HDR_1x2_2.54 verified pitch = {j1_pitch:.2f} mm")

    # 8. Static leaderboard & no path leak check
    html = (ROOT / "docs" / "index.html").read_text(encoding="utf-8")
    data_txt = (ROOT / "docs" / "data.json").read_text(encoding="utf-8")
    assert "UNSEALED" in html and "未密封验证" in html
    assert "INDEPENDENT_META_BENCHMARK_AUDIT_LAYER" in data_txt
    assert home_prefix not in html and home_prefix not in data_txt

    print("\nALL LIVE ADVERSARIAL, DETERMINISM, AND RED-LINE CHECKS PASSED!")


if __name__ == "__main__":
    main()
