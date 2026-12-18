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
from openpcb.kicad_runner import inspect_board_pcbnew, run_kicad_drc, strip_tracks_for_routing
from openpcb.routers import run_freerouting, run_kct_router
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

    # 5. P0-4 & P0-R1 LIVE TEST: Stale outputs are NEVER reused in KiCad DRC, kct router, or Freerouting
    with tempfile.TemporaryDirectory(dir=ROOT, prefix=".tmp_drc_test_") as td:
        td_path = Path(td)
        tmp_pcb = td_path / "stale_test.kicad_pcb"
        tmp_drc = td_path / "stale_test.drc.json"
        shutil.copy2(val_dir / "kg1_4l_mixed_clean.kicad_pcb", tmp_pcb)
        r_good = run_kicad_drc(tmp_pcb, output_json=tmp_drc)
        assert r_good["ok"] is True and tmp_drc.exists()
        for _ in range(3):
            repeat = run_kicad_drc(tmp_pcb, output_json=tmp_drc)
            assert repeat["ok"] and repeat["canonical_hash"] == r_good["canonical_hash"]
            assert tmp_drc.exists(), "Repeated DRC failed to publish a fresh report"
        # Corrupt the board file while stale tmp_drc exists on disk
        tmp_pcb.write_text("(kicad_pcb CORRUPTED_INVALID_SYNTAX", encoding="utf-8")
        r_bad = run_kicad_drc(tmp_pcb, output_json=tmp_drc)
        assert r_bad["ok"] is False, f"Stale DRC JSON reuse bug! Got ok=True on corrupted board: {r_bad}"
        assert not tmp_drc.exists(), "Stale DRC JSON should have been unlinked!"

        # P0-R1 Live: kct router must NEVER reuse a stale valid routed board when input is corrupted
        kct_dir = td_path / "kct_stale"
        kct_dir.mkdir()
        stale_kct = kct_dir / "stale_test_kct.kicad_pcb"
        shutil.copy2(val_dir / "kg1_4l_mixed_clean.kicad_pcb", stale_kct)
        rk_bad = run_kct_router(tmp_pcb, kct_dir, strategy="negotiated", timeout_s=20)
        assert rk_bad["status"] != "OK" and rk_bad["routed_pcb"] is None, f"kct reused stale board: {rk_bad}"
        assert not stale_kct.exists(), "Stale kct output board was not unlinked!"

        # P0-R1 Live: Freerouting must NEVER reuse a stale valid routed board when input is corrupted
        fr_dir = td_path / "fr_stale"
        fr_dir.mkdir()
        stale_fr = fr_dir / "stale_test_freerouting.kicad_pcb"
        shutil.copy2(val_dir / "kg1_4l_mixed_clean.kicad_pcb", stale_fr)
        rf_bad = run_freerouting(tmp_pcb, fr_dir, max_passes=2, timeout_s=20)
        assert rf_bad["status"] != "OK" and rf_bad["routed_pcb"] is None, f"Freerouting reused stale board: {rf_bad}"
        assert not stale_fr.exists(), "Stale Freerouting output board was not unlinked!"

        # Final Audit Live: strip_tracks_for_routing must NEVER reuse a stale unrouted board when input is corrupted
        stale_unrouted = td_path / "stale_unrouted.kicad_pcb"
        shutil.copy2(val_dir / "kg1_4l_mixed_clean.kicad_pcb", stale_unrouted)
        st_bad = strip_tracks_for_routing(tmp_pcb, stale_unrouted)
        assert st_bad["ok"] is False, f"strip_tracks_for_routing returned ok=True on corrupted input: {st_bad}"
        assert not stale_unrouted.exists(), "Stale unrouted board was not unlinked!"
    print("[PASS] P0-4 & P0-R1 Live: Stale outputs NEVER reused in run_kicad_drc, strip_tracks, run_kct_router, or run_freerouting")

    # 6. P1-2 & P1-R1 LIVE TEST: Pure CF4 edge-rate perturbation (no Z0/ref-plane confounding!)
    cf0_dir = ROOT / "data" / "signature_counterfactual" / "CF0_Baseline_Nominal"
    cf4_dir = ROOT / "data" / "signature_counterfactual" / "CF4_FastEdge_Crosstalk_05ns"
    same_board = cf0_dir / "CF0_Baseline_Nominal_naive.kicad_pcb"
    spec_50ns = json.loads((cf0_dir / "CF0_Baseline_Nominal_spec.json").read_text(encoding="utf-8"))
    spec_05ns = json.loads((cf4_dir / "CF4_FastEdge_Crosstalk_05ns_spec.json").read_text(encoding="utf-8"))
    assert spec_05ns["high_speed_nets"][0]["target_z0_ohm"] is None, "CF4 must NOT add confounding Z0 constraint!"
    assert spec_05ns["high_speed_nets"][0]["require_solid_ref_plane"] is False, "CF4 must NOT add confounding ref-plane constraint!"
    v_slow = evaluate_board(same_board, "test::cf_50ns", electrical_spec=spec_50ns)
    v_fast = evaluate_board(same_board, "test::cf_05ns", electrical_spec=spec_05ns)
    assert v_slow["joint_passed"] is True, f"Expected 50ns PASS on base geometry, got {v_slow['findings']}"
    assert v_fast["joint_passed"] is False and v_fast["efdp_case"] is True
    assert [f["rule_id"] for f in v_fast["findings"] if f["status"] == "FAIL"] == ["E5_CROSSTALK_NEXT_PROXY"]
    print("[PASS] P1-2 & P1-R1 Live: Pure CF4 (no Z0 confounding) PASSES at 50ns and FAILS ONLY E5_CROSSTALK_NEXT_PROXY at 0.5ns")

    # 7. P1-R2 LIVE TEST: D2 unannotated mode STILL blocks net deletion via reference_manifest
    v_d2_del = evaluate_board(val_dir / "mut12_adv_net_deletion.kicad_pcb", "test::d2_net_del", electrical_spec=None, reference_manifest=kg1_manifest)
    assert v_d2_del["drc_passed"] is False and v_d2_del["joint_passed"] is False
    assert "L1_REF_NETLIST_TAMPERED" in [f["rule_id"] for f in v_d2_del["findings"] if f["status"] == "FAIL"]
    print("[PASS] P1-R2 Live: Unannotated D2 path blocks net deletion at L1_REF_NETLIST_TAMPERED (cannot inflate upper bound)")

    # 8. P1-R3 & Final Audit Static Guards: scripts, kct status semantics, copy/version alignment
    d1_script = (ROOT / "scripts" / "01_data_funnel_audit.py").read_text(encoding="utf-8")
    d2_script = (ROOT / "scripts" / "02_router_ceiling.py").read_text(encoding="utf-8")
    d4_script = (ROOT / "scripts" / "04_signature_counterfactual.py").read_text(encoding="utf-8")
    routers_src = (ROOT / "openpcb" / "routers.py").read_text(encoding="utf-8")
    pyproject_src = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    readme_src = (ROOT / "README.md").read_text(encoding="utf-8")
    for banned in ("license laundering", "57.4%", "100% deterministic"):
        assert banned not in d1_script.lower(), f"Retracted phrase '{banned}' still present in 01_data_funnel_audit.py!"
    assert "zero differentiation" not in d2_script.lower(), "Retracted phrase still present in 02_router_ceiling.py!"
    assert "p.returncode == 0" in d1_script, "01_data_funnel_audit.py must check kicad-cli DRC returncode == 0!"
    assert 'if not st["ok"]:' in d4_script, "04_signature_counterfactual.py must check strip_tracks_for_routing return status!"
    assert "5 controlled single-variable" not in d4_script, "Legacy single-variable blanket note still in 04_signature_counterfactual.py!"
    assert "PARTIAL_NONZERO_EXIT" in routers_src and '"router_succeeded": router_ok' in routers_src, "kct status must distinguish non-zero exit!"
    assert 'version = "0.2.1"' in pyproject_src, "pyproject.toml version must be 0.2.1!"
    assert "electrical-judge-v0.2.1" in readme_src and "electrical-judge-v0.2.0" not in readme_src, "README judge version mismatch!"
    print("[PASS] P1-R3 & Final Audit Guards: scripts, strip_tracks check, kct status semantics, and versions all aligned")

    # 9. P2-1 LIVE TEST: Maze Current J1 pin header drill pitch == 2.54mm
    maze_geom = inspect_board_pcbnew(ROOT / "data" / "showcase_maze" / "maze_current_valid.kicad_pcb")
    j1_pads = sorted([p for p in maze_geom["pads"] if p["ref"] == "J1"], key=lambda x: x["pad"])
    assert len(j1_pads) == 2
    j1_pitch = math.hypot(j1_pads[1]["x_mm"] - j1_pads[0]["x_mm"], j1_pads[1]["y_mm"] - j1_pads[0]["y_mm"])
    assert abs(j1_pitch - 2.54) < 0.01, f"J1 pitch should be 2.54mm, got {j1_pitch}mm"
    print(f"[PASS] P2-1 Live: Maze J1 HDR_1x2_2.54 verified pitch = {j1_pitch:.2f} mm")

    # 10. Static leaderboard, English-only & no path leak check
    html = (ROOT / "docs" / "index.html").read_text(encoding="utf-8")
    data_txt = (ROOT / "docs" / "data.json").read_text(encoding="utf-8")
    assert "UNSEALED PUBLIC PREVIEW" in html
    assert "INDEPENDENT_META_BENCHMARK_AUDIT_LAYER" in data_txt
    assert home_prefix not in html and home_prefix not in data_txt
    assert "5 controlled single-variable" not in data_txt, "Legacy pilot_scope_note still in docs/data.json!"

    print("\nALL LIVE ADVERSARIAL, DETERMINISM, AND RED-LINE CHECKS PASSED!")


if __name__ == "__main__":
    main()
