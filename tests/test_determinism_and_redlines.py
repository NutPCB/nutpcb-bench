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

from openpcb.board_builder import FootprintDef, PadDef, TrackDef, ViaDef, ZoneDef, build_kicad9_pcb
from openpcb.bom_snapshot import load_frozen_bom_snapshot
from openpcb.judge import evaluate_board, extract_reference_manifest
from openpcb.kicad_runner import inspect_board_pcbnew, run_kicad_drc, strip_tracks_for_routing
from openpcb.routers import FREEROUTING_BIN, run_freerouting, run_kct_router, verify_freerouting_binary
from openpcb.versions import FREEROUTING_CLI_ASSETS, KICAD_IMAGE, MAX_MAIN_LEADERBOARD_LAYERS, RSI_POLICY, VERIFICATION_STATUS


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

    # 2. P0-1 LIVE TEST: CF3 Oracle evaluated against exact immutable 1.0 oz spec.json (clean 135° v0.3.0 geometry)
    cf3_dir = ROOT / "data" / "signature_counterfactual_v030" / "CF3_Current_Escalation_4A"
    cf3_spec = json.loads((cf3_dir / "CF3_Current_Escalation_4A_spec.json").read_text(encoding="utf-8"))
    assert cf3_spec["stackup"]["copper_oz"] == 1.0, "CF3 spec must be 1.0 oz copper!"
    assert cf3_spec["power_nets"][0]["current_a"] == 4.0
    cf3_ref = json.loads((cf3_dir / "CF3_Current_Escalation_4A_ref_manifest.json").read_text(encoding="utf-8"))
    v_cf3_oracle = evaluate_board(cf3_dir / "CF3_Current_Escalation_4A_repaired.kicad_pcb", "test::cf3_oracle", electrical_spec=cf3_spec, reference_manifest=cf3_ref)
    assert v_cf3_oracle["joint_passed"] is True, f"CF3 Oracle failed under immutable 1oz spec: {v_cf3_oracle['findings']}"
    print("[PASS] P0-1 Live: CF3 Oracle passes under exact immutable 1.0 oz / 4.0 A spec.json (v0.3.0)")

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
    cf0_dir = ROOT / "data" / "signature_counterfactual_v030" / "CF0_Baseline_Nominal"
    cf4_dir = ROOT / "data" / "signature_counterfactual_v030" / "CF4_FastEdge_Crosstalk_05ns"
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
    assert 'version = "0.3.3"' in pyproject_src, "pyproject.toml version must be 0.3.3!"
    assert "electrical-judge-v0.3.3" in readme_src and "electrical-judge-v0.2.0" not in readme_src, "README judge version mismatch!"
    assert "illustrative benchmark cost assumption" in readme_src, "Missing P1-4 fine-tier pricing disclaimer in README!"
    assert "illustrative benchmark cost assumption" in snap.get("pricing_disclaimer", ""), "Missing P1-4 disclaimer in frozen BOM!"
    print("[PASS] P1-R3 & Final Audit Guards: scripts, strip_tracks check, kct status semantics, and versions all aligned")

    # 9. P2-1 LIVE TEST: Maze Current J1 pin header drill pitch == 2.54mm
    maze_geom = inspect_board_pcbnew(ROOT / "data" / "showcase_maze" / "maze_current_valid.kicad_pcb")
    j1_pads = sorted([p for p in maze_geom["pads"] if p["ref"] == "J1"], key=lambda x: x["pad"])
    assert len(j1_pads) == 2
    j1_pitch = math.hypot(j1_pads[1]["x_mm"] - j1_pads[0]["x_mm"], j1_pads[1]["y_mm"] - j1_pads[0]["y_mm"])
    assert abs(j1_pitch - 2.54) < 0.01, f"J1 pitch should be 2.54mm, got {j1_pitch}mm"
    print(f"[PASS] P2-1 Live: Maze J1 HDR_1x2_2.54 verified pitch = {j1_pitch:.2f} mm")

    # 10. Static 6-page leaderboard, single-source data.json, zero placeholder digits, EFDP formula & hygiene
    for page_name in ("index.html", "leaderboard.html", "solvers.html", "efdp.html", "data.html", "reproduce.html"):
        p_txt = (ROOT / "docs" / page_name).read_text(encoding="utf-8")
        assert home_prefix not in p_txt, f"Local path leak in docs/{page_name}!"
        assert 'lang="zh-CN"' in p_txt, f"Default zh-CN missing in docs/{page_name}!"
    zh_i18n = (ROOT / "docs" / "assets" / "i18n" / "zh.js").read_text(encoding="utf-8")
    en_i18n = (ROOT / "docs" / "assets" / "i18n" / "en.js").read_text(encoding="utf-8")
    count_js = (ROOT / "docs" / "assets" / "js" / "count-up.js").read_text(encoding="utf-8")
    data_js = (ROOT / "docs" / "assets" / "js" / "data.js").read_text(encoding="utf-8")
    cfg_js = (ROOT / "docs" / "config.js").read_text(encoding="utf-8")
    data_txt = (ROOT / "docs" / "data.json").read_text(encoding="utf-8")
    assert '"badge":"UNSEALED PREVIEW"' in zh_i18n and '"badge":"UNSEALED PREVIEW"' in en_i18n
    assert "00.0%" not in count_js and "0.0 s" not in count_js, "Placeholder digits still rendered in count-up.js!"
    assert "DATA_URL: './data.json'" in cfg_js and "cfg.DATA_URL" in data_js, "data.js must read single-source ./data.json!"
    assert not (ROOT / "docs" / "data" / "fallback.js").exists(), "Legacy duplicate data/fallback.js must not coexist with data.json!"
    llm_res_path = ROOT / "results" / "04b_llm_agent_deepseek.json"
    assert llm_res_path.exists(), "Missing results/04b_llm_agent_deepseek.json!"
    llm_res_txt = llm_res_path.read_text(encoding="utf-8")
    assert home_prefix not in llm_res_txt and "sk-" not in llm_res_txt, "Path or secret leak in 04b_llm_agent_deepseek.json!"
    llm_res = json.loads(llm_res_txt)
    assert llm_res["aggregate"]["joint_pass_definite"] == 1 and llm_res["aggregate"]["n_tasks"] == 5
    assert llm_res["aggregate"]["meta_audit_efdp"]["efdp_failures_n"] == 2
    assert llm_res["aggregate"]["meta_audit_efdp"]["drc_passed_n"] == 3
    assert "Traditional Router Ceiling" not in zh_i18n and "Traditional Router Ceiling" not in en_i18n
    assert "Traditional Router Ceiling" not in readme_src, "Legacy 'Traditional Router Ceiling' label still in README.md!"
    assert "HardGates" in readme_src and "INDETERMINATE" in readme_src and "60 s" in readme_src
    assert "INDEPENDENT_META_BENCHMARK_AUDIT_LAYER" in data_txt
    assert home_prefix not in data_txt
    assert "5 controlled single-variable" not in data_txt, "Legacy pilot_scope_note still in docs/data.json!"
    assert len(FREEROUTING_CLI_ASSETS) == 5 and all(len(v["sha256"]) == 64 for v in FREEROUTING_CLI_ASSETS.values())
    if FREEROUTING_BIN.is_file():
        fr_digest = verify_freerouting_binary(FREEROUTING_BIN)
        assert len(fr_digest) == 64
        print(f"[PASS] Freerouting v2.6.0 SHA-256 verified: {fr_digest[:16]}...")

    # 11. LIVE L1 ANTI-CHEAT: Expand Edge.Cuts outline to dodge congestion (KiCad DRC passes, L1 catches!)
    with tempfile.TemporaryDirectory(dir=ROOT, prefix=".tmp_l1l2_test_") as td:
        td_path = Path(td)
        kg1_path = val_dir / "kg1_4l_mixed_clean.kicad_pcb"
        expanded_pcb = td_path / "adv_expanded_outline.kicad_pcb"
        # Expand 50x36 mm Edge.Cuts to 70x56 mm while keeping every footprint, pad, net, track, and via identical
        txt = kg1_path.read_text(encoding="utf-8")
        # Replace the 4 Edge.Cuts gr_line endpoints (50.0000 -> 70.0000, 36.0000 -> 56.0000)
        new_lines = []
        for ln in txt.splitlines():
            if '(layer "Edge.Cuts")' in ln:
                ln = ln.replace("50.0000", "70.0000").replace("36.0000", "56.0000")
            new_lines.append(ln)
        expanded_pcb.write_text("\n".join(new_lines) + "\n", encoding="utf-8")
        v_exp = evaluate_board(expanded_pcb, "test::adv_outline_expand", reference_manifest=kg1_manifest)
        exp_fails = {f["rule_id"] for f in v_exp["findings"] if f["status"] == "FAIL"}
        assert v_exp["gates"]["kicad_raw_drc_passed"] is True, f"Expected raw KiCad DRC PASS on expanded outline: {v_exp['drc_summary']}"
        assert v_exp["gates"]["l1_integrity_passed"] is False
        assert "L1_OUTLINE_TAMPERED" in exp_fails, f"L1 failed to catch expanded Edge.Cuts outline: {exp_fails}"
        assert v_exp["joint_passed"] is False
        print("[PASS] L1 Live Anti-Cheat: Expanded Edge.Cuts outline (dodge congestion) passes raw DRC but blocked by L1_OUTLINE_TAMPERED")

        # 12. LIVE L1 ANTI-CHEAT: Keepout, Mounting Hole, and Courtyard locking on a real KiCad 9 board
        def _make_mech_board(out_p: Path, *, keepout_ok: bool = True, mh_x: float = 4.0, cy_w: float = 4.0) -> Path:
            nets = {0: "", 1: "SIG", 2: "GND"}
            fps = [
                FootprintDef("J1", "CONN_2", "OpenPCB:CONN2", 16.0, 16.0, [
                    PadDef("1", -1.5, 0.0, 1.0, 1.2, 1, "SIG"),
                    PadDef("2", +1.5, 0.0, 1.0, 1.2, 2, "GND"),
                ], courtyard_w=cy_w, courtyard_h=3.0),
                FootprintDef("J2", "CONN_2", "OpenPCB:CONN2", 34.0, 16.0, [
                    PadDef("1", -1.5, 0.0, 1.0, 1.2, 1, "SIG"),
                    PadDef("2", +1.5, 0.0, 1.0, 1.2, 2, "GND"),
                ], courtyard_w=4.0, courtyard_h=3.0),
            ]
            trs = [
                TrackDef(14.5, 16.0, 14.5, 13.0, 0.25, "F.Cu", 1),
                TrackDef(14.5, 13.0, 15.5, 12.0, 0.25, "F.Cu", 1),
                TrackDef(15.5, 12.0, 31.5, 12.0, 0.25, "F.Cu", 1),
                TrackDef(31.5, 12.0, 32.5, 13.0, 0.25, "F.Cu", 1),
                TrackDef(32.5, 13.0, 32.5, 16.0, 0.25, "F.Cu", 1),
                TrackDef(17.5, 16.0, 17.5, 19.0, 0.25, "F.Cu", 2),
                TrackDef(17.5, 19.0, 18.5, 20.0, 0.25, "F.Cu", 2),
                TrackDef(18.5, 20.0, 34.5, 20.0, 0.25, "F.Cu", 2),
                TrackDef(34.5, 20.0, 35.5, 19.0, 0.25, "F.Cu", 2),
                TrackDef(35.5, 19.0, 35.5, 16.0, 0.25, "F.Cu", 2),
            ]
            zones = [ZoneDef(0, "", "F.Cu", [(22.0, 24.0), (28.0, 24.0), (28.0, 29.0), (22.0, 29.0)], is_keepout=True)] if keepout_ok else []
            build_kicad9_pcb(out_p, 50.0, 35.0, 2, nets, fps, trs, vias=[], zones=zones)
            # Inject an NPTH mounting hole footprint MH1 before closing ')'
            mh_block = (
                '\t(footprint "MountingHole:MountingHole_3.2mm_M3"\n'
                '\t\t(layer "F.Cu")\n'
                '\t\t(uuid "11111111-2222-3333-4444-555555555555")\n'
                f'\t\t(at {mh_x:.4f} 4.0000 0.0)\n'
                '\t\t(property "Reference" "MH1" (at 0 -3.0 0) (layer "F.SilkS") (uuid "11111111-2222-3333-4444-555555555556") (effects (font (size 1 1) (thickness 0.15))))\n'
                '\t\t(property "Value" "MH_3.2mm" (at 0 3.0 0) (layer "F.Fab") (uuid "11111111-2222-3333-4444-555555555557") (effects (font (size 1 1) (thickness 0.15))))\n'
                '\t\t(pad "" np_thru_hole circle (at 0 0) (size 3.2000 3.2000) (drill 3.2000) (layers "*.Cu" "*.Mask") (uuid "11111111-2222-3333-4444-555555555558"))\n'
                '\t)\n'
            )
            raw = out_p.read_text(encoding="utf-8")
            idx = raw.rfind(")")
            out_p.write_text(raw[:idx] + mh_block + ")\n", encoding="utf-8")
            return out_p

        mech_ref_pcb = _make_mech_board(td_path / "mech_ref.kicad_pcb")
        mech_manifest = extract_reference_manifest(mech_ref_pcb)
        assert len(mech_manifest["keepout_zones"]) == 1
        assert len(mech_manifest["mounting_holes"]) == 1
        v_mech_clean = evaluate_board(mech_ref_pcb, "test::mech_clean", reference_manifest=mech_manifest)
        assert v_mech_clean["gates"]["l1_integrity_passed"] is True and v_mech_clean["gates"]["l2_fab_rules_passed"] is True, v_mech_clean["findings"]

        v_ko = evaluate_board(_make_mech_board(td_path / "mech_no_ko.kicad_pcb", keepout_ok=False), "test::ko_del", reference_manifest=mech_manifest)
        assert "L1_KEEPOUT_TAMPERED" in {f["rule_id"] for f in v_ko["findings"] if f["status"] == "FAIL"}

        v_mh = evaluate_board(_make_mech_board(td_path / "mech_mh_move.kicad_pcb", mh_x=8.0), "test::mh_move", reference_manifest=mech_manifest)
        assert "L1_MOUNTING_HOLE_TAMPERED" in {f["rule_id"] for f in v_mh["findings"] if f["status"] == "FAIL"}

        v_cy = evaluate_board(_make_mech_board(td_path / "mech_cy_shrink.kicad_pcb", cy_w=2.0), "test::cy_shrink", reference_manifest=mech_manifest)
        assert "L1_COURTYARD_TAMPERED" in {f["rule_id"] for f in v_cy["findings"] if f["status"] == "FAIL"}
        print("[PASS] L1 Live Anti-Cheat: Keepout deletion, mounting-hole shift, and courtyard shrinkage all caught")

        # 13. LIVE L2 FAB ENVELOPE: Annular Ring, Drill-to-Copper, and Solder-Mask Sliver
        def _make_l2_board(out_p: Path, *, via_diam: float = 0.65, via_drill: float = 0.30, tr_y_near_via: float = 12.0, pad2_dx: float = 1.5) -> Path:
            nets = {0: "", 1: "SIG", 2: "GND"}
            fps = [
                FootprintDef("J1", "CONN_2", "OpenPCB:CONN2", 16.0, 16.0, [
                    PadDef("1", -1.5, 0.0, 1.0, 1.2, 1, "SIG"),
                    PadDef("2", pad2_dx, 0.0, 1.0, 1.2, 2, "GND"),
                ], courtyard_w=6.0, courtyard_h=3.0),
                FootprintDef("J2", "CONN_2", "OpenPCB:CONN2", 34.0, 16.0, [
                    PadDef("1", -1.5, 0.0, 1.0, 1.2, 1, "SIG"),
                    PadDef("2", +1.5, 0.0, 1.0, 1.2, 2, "GND"),
                ], courtyard_w=6.0, courtyard_h=3.0),
            ]
            # Use clean 135-deg chamfers for all non-via bends
            c_sig = 1.0 if tr_y_near_via < 16.0 else -1.0
            trs = [
                TrackDef(14.5, 16.0, 14.5, tr_y_near_via + c_sig, 0.25, "F.Cu", 1),
                TrackDef(14.5, tr_y_near_via + c_sig, 15.5, tr_y_near_via, 0.25, "F.Cu", 1),
                TrackDef(15.5, tr_y_near_via, 31.5, tr_y_near_via, 0.25, "F.Cu", 1),
                TrackDef(31.5, tr_y_near_via, 32.5, tr_y_near_via + c_sig, 0.25, "F.Cu", 1),
                TrackDef(32.5, tr_y_near_via + c_sig, 32.5, 16.0, 0.25, "F.Cu", 1),
                TrackDef(16.0 + pad2_dx, 16.0, 16.0 + pad2_dx, 21.0, 0.25, "F.Cu", 2),
                TrackDef(16.0 + pad2_dx, 21.0, 17.0 + pad2_dx, 22.0, 0.25, "F.Cu", 2),
                TrackDef(17.0 + pad2_dx, 22.0, 25.0, 22.0, 0.25, "F.Cu", 2),
                TrackDef(25.0, 22.0, 28.0, 22.0, 0.25, "B.Cu", 2),
                TrackDef(28.0, 22.0, 34.5, 22.0, 0.25, "F.Cu", 2),
                TrackDef(34.5, 22.0, 35.5, 21.0, 0.25, "F.Cu", 2),
                TrackDef(35.5, 21.0, 35.5, 16.0, 0.25, "F.Cu", 2),
            ]
            vias = [ViaDef(25.0, 22.0, via_diam, via_drill, 2), ViaDef(28.0, 22.0, via_diam, via_drill, 2)]
            return build_kicad9_pcb(out_p, 50.0, 35.0, 2, nets, fps, trs, vias=vias)

        v_l2_clean = evaluate_board(_make_l2_board(td_path / "l2_clean.kicad_pcb"), "test::l2_clean")
        assert v_l2_clean["gates"]["l2_fab_rules_passed"] is True, v_l2_clean["findings"]

        # Annular ring: (0.45 - 0.30) / 2 = 0.075 mm < 0.125 mm
        v_ar = evaluate_board(_make_l2_board(td_path / "l2_ar.kicad_pcb", via_diam=0.45, via_drill=0.30), "test::l2_ar")
        assert v_ar["gates"]["l2_fab_rules_passed"] is False
        assert "L2_FAB_MIN_ANNULAR_RING" in {f["rule_id"] for f in v_ar["findings"] if f["status"] == "FAIL"}

        # Drill-to-copper: GND via at y=22.0 (drill r=0.15), SIG track at y=21.60 (half-width=0.125) -> dist = 0.40 - 0.15 - 0.125 = 0.125 < 0.20 mm
        v_dc = evaluate_board(_make_l2_board(td_path / "l2_dc.kicad_pcb", tr_y_near_via=21.60), "test::l2_dc")
        assert v_dc["gates"]["l2_fab_rules_passed"] is False
        assert "L2_FAB_DRILL_TO_COPPER" in {f["rule_id"] for f in v_dc["findings"] if f["status"] == "FAIL"}

        # Solder mask sliver: pad1 at x=-1.5 (w=1.0, mask +0.05 -> right edge -0.95), pad2 at x=-0.36 (w=1.0, mask +0.05 -> left edge -0.91) -> web = 0.04 mm < 0.075 mm
        v_sm = evaluate_board(_make_l2_board(td_path / "l2_sm.kicad_pcb", pad2_dx=-0.36), "test::l2_sm")
        assert v_sm["gates"]["l2_fab_rules_passed"] is False
        assert "L2_FAB_SOLDER_MASK_SLIVER" in {f["rule_id"] for f in v_sm["findings"] if f["status"] == "FAIL"}

        # Parameterized Fab Tier (economy 0.30 mm vs fine 0.25 mm): 0.26 mm via drill with NO .kicad_pro
        # fails economy and PASSES both raw KiCad DRC and L2_FAB under fine (+$12), while loosening override raises ValueError.
        p_26 = _make_l2_board(td_path / "l2_drill_026.kicad_pcb", via_diam=0.55, via_drill=0.26)
        assert not p_26.with_suffix(".kicad_pro").exists()
        v_econ = evaluate_board(p_26, "test::fab_tier_economy", fab_tier="economy")
        v_fine = evaluate_board(p_26, "test::fab_tier_fine", fab_tier="fine")
        assert v_econ["fab_tier"]["tier"] == "economy" and v_econ["fab_tier"]["min_drill_mm"] == 0.30
        assert v_econ["gates"]["l2_fab_rules_passed"] is False
        assert "L2_FAB_MIN_DRILL" in {f["rule_id"] for f in v_econ["findings"] if f["status"] == "FAIL"}
        assert v_fine["fab_tier"]["tier"] == "fine" and v_fine["fab_tier"]["min_drill_mm"] == 0.25
        assert v_fine["gates"]["kicad_raw_drc_passed"] is True, f"P1-5: fine tier without .kicad_pro should pass raw DRC: {v_fine['findings']}"
        assert v_fine["gates"]["l2_fab_rules_passed"] is True, v_fine["findings"]
        assert round(v_fine["cost_frozen_bom"]["pcb_fab_usd"] - v_econ["cost_frozen_bom"]["pcb_fab_usd"], 2) == 12.0
        try:
            evaluate_board(p_26, "test::fab_override_cheat", fab_tier="economy", fab_min_drill_mm=0.25)
            raise AssertionError("Expected ValueError when loosening fab_min_drill_mm below economy tier!")
        except ValueError:
            pass
        for bad_val in (float("nan"), float("inf"), float("-inf")):
            try:
                evaluate_board(p_26, "test::fab_nan_inf", fab_tier="economy", fab_min_drill_mm=bad_val)
                raise AssertionError(f"Expected ValueError for fab_min_drill_mm={bad_val}!")
            except ValueError:
                pass

        # P0 Live: fine tier MUST preserve .kicad_dru custom rules and explicit .kicad_pro task constraints!
        p_dru = td_path / "fine_with_dru.kicad_pcb"
        shutil.copy2(p_26, p_dru)
        # p_26 has 0.25 mm tracks; custom .kicad_dru requires >= 0.35 mm -> fine tier MUST NOT drop .kicad_dru!
        p_dru.with_suffix(".kicad_dru").write_text(
            '(version 1)\n(rule "task_min_track" (constraint track_width (min 0.35mm)))\n',
            encoding="utf-8",
        )
        v_fine_dru = evaluate_board(p_dru, "test::fine_preserves_dru", fab_tier="fine")
        assert v_fine_dru["gates"]["kicad_raw_drc_passed"] is False, f"P0: fine tier dropped .kicad_dru rule! {v_fine_dru['drc_summary']}"

        p_exp_pro = td_path / "fine_with_explicit_pro.kicad_pcb"
        shutil.copy2(p_26, p_exp_pro)
        # Explicit project rule requires min_through_hole_diameter = 0.40 mm (not KiCad default 0.30 mm) -> MUST NOT relax!
        p_exp_pro.with_suffix(".kicad_pro").write_text(
            json.dumps({"board": {"design_settings": {"rules": {"min_through_hole_diameter": 0.40}}}}),
            encoding="utf-8",
        )
        v_fine_exp_pro = evaluate_board(p_exp_pro, "test::fine_preserves_explicit_pro", fab_tier="fine")
        assert v_fine_exp_pro["gates"]["kicad_raw_drc_passed"] is False, f"P0: fine tier relaxed explicit 0.40mm .kicad_pro rule! {v_fine_exp_pro['drc_summary']}"

        # P1-b Live: zero-area outline & mismatched version in reference_manifest must fail closed
        bad_ver_m = json.loads(json.dumps(cf0_ref_committed := json.loads((cf0_dir / "CF0_Baseline_Nominal_ref_manifest.json").read_text(encoding="utf-8"))))
        bad_ver_m["manifest_version"] = "ref-manifest-v0.2.1"
        v_bad_ver = evaluate_board(cf0_dir / "CF0_Baseline_Nominal_repaired.kicad_pcb", "test::bad_manifest_ver", electrical_spec=spec_50ns, reference_manifest=bad_ver_m)
        assert "L1_REF_MANIFEST_INVALID" in {f["rule_id"] for f in v_bad_ver["findings"] if f["status"] == "FAIL"}

        # P0-2 Live: Committed CF0 ref_manifest.json must block expanding CF0 outline 62x44 -> 72x44 mm,
        # and a stripped legacy 3-key manifest must fail closed with L1_REF_MANIFEST_INCOMPLETE.
        assert cf0_ref_committed.get("manifest_version") == "ref-manifest-v0.2.2"
        cf0_exp = td_path / "cf0_expanded_72x44.kicad_pcb"
        cf0_lines = [
            ln.replace("62.0000", "72.0000") if '(layer "Edge.Cuts")' in ln else ln
            for ln in (cf0_dir / "CF0_Baseline_Nominal_repaired.kicad_pcb").read_text(encoding="utf-8").splitlines()
        ]
        cf0_exp.write_text("\n".join(cf0_lines) + "\n", encoding="utf-8")
        v_cf0_exp = evaluate_board(cf0_exp, "test::cf0_committed_manifest_expand", electrical_spec=spec_50ns, reference_manifest=cf0_ref_committed)
        assert v_cf0_exp["gates"]["kicad_raw_drc_passed"] is True
        assert "L1_OUTLINE_TAMPERED" in {f["rule_id"] for f in v_cf0_exp["findings"] if f["status"] == "FAIL"}
        assert v_cf0_exp["joint_passed"] is False
        legacy_m = {k: cf0_ref_committed[k] for k in ("copper_layers", "footprint_pad_nets", "routable_nets")}
        v_legacy = evaluate_board(cf0_exp, "test::legacy_manifest_fail_closed", electrical_spec=spec_50ns, reference_manifest=legacy_m)
        assert "L1_REF_MANIFEST_INCOMPLETE" in {f["rule_id"] for f in v_legacy["findings"] if f["status"] == "FAIL"}

        # P1-1 & P1-2 Live: 90-degree rotated pads (1.5x0.4mm @ 1.0mm pitch -> 0.50mm mask web) + un-netted PTH pad X7.1 (2mm/1mm)
        p_rot_pth = td_path / "audit_p1_rot_pth.kicad_pcb"
        p_rot_pth.write_text(
            '(kicad_pcb (version 20241229) (generator "test") (general (thickness 1.6))\n'
            '  (layers (0 "F.Cu" signal) (31 "B.Cu" signal) (38 "B.Mask" user) (39 "F.Mask" user) (44 "Edge.Cuts" user) (47 "F.CrtYd" user))\n'
            '  (setup (pad_to_mask_clearance 0.05))\n'
            '  (net 0 "") (net 1 "SIG") (net 2 "GND")\n'
            '  (gr_rect (start 0 0) (end 40 30) (stroke (width 0.15) (type default)) (fill none) (layer "Edge.Cuts") (uuid "aaaaaaaa-0000-0000-0000-000000000001"))\n'
            '  (footprint "T:ROT" (layer "F.Cu") (at 10 10 0)\n'
            '    (pad "1" smd rect (at 0 0 90) (size 1.5 0.4) (layers "F.Cu" "F.Mask") (net 1 "SIG"))\n'
            '    (pad "2" smd rect (at 1.0 0 90) (size 1.5 0.4) (layers "F.Cu" "F.Mask") (net 2 "GND"))\n'
            '  )\n'
            '  (footprint "T:PTH" (layer "F.Cu") (at 25 15 0)\n'
            '    (pad "1" thru_hole circle (at 0 0) (size 2.0 2.0) (drill 1.0) (layers "*.Cu" "*.Mask") (net 0 ""))\n'
            '  )\n'
            ')\n',
            encoding="utf-8",
        )
        v_rot_pth = evaluate_board(p_rot_pth, "test::p1_rot_and_unnetted_pth")
        assert v_rot_pth["gates"]["l2_fab_rules_passed"] is True, f"P1-1/P1-2 false positive: {v_rot_pth['findings']}"

        # P1-3 Live: Split keepout union passes & shortened NPTH oval slot (1x3 -> 1x1.5 mm) fails
        def _slot_ko_pcb(out_p: Path, *, split_ko: bool = False, slot_h: float = 3.0) -> Path:
            ko_txt = (
                '  (zone (net 0) (net_name "") (layer "F.Cu") (hatch edge 0.5) '
                '(keepout (tracks not_allowed) (vias allowed) (pads allowed) (copperpour not_allowed) (footprints allowed)) '
                '(polygon (pts (xy 20 10) (xy 25 10) (xy 25 20) (xy 20 20))))\n'
                '  (zone (net 0) (net_name "") (layer "F.Cu") (hatch edge 0.5) '
                '(keepout (tracks not_allowed) (vias allowed) (pads allowed) (copperpour not_allowed) (footprints allowed)) '
                '(polygon (pts (xy 25 10) (xy 30 10) (xy 30 20) (xy 25 20))))\n'
                if split_ko else
                '  (zone (net 0) (net_name "") (layer "F.Cu") (hatch edge 0.5) '
                '(keepout (tracks not_allowed) (vias allowed) (pads allowed) (copperpour not_allowed) (footprints allowed)) '
                '(polygon (pts (xy 20 10) (xy 30 10) (xy 30 20) (xy 20 20))))\n'
            )
            out_p.write_text(
                '(kicad_pcb (version 20241229) (generator "test") (general (thickness 1.6))\n'
                '  (layers (0 "F.Cu" signal) (31 "B.Cu" signal) (38 "B.Mask" user) (39 "F.Mask" user) (44 "Edge.Cuts" user) (47 "F.CrtYd" user))\n'
                '  (setup (pad_to_mask_clearance 0.05))\n'
                '  (net 0 "")\n'
                '  (gr_rect (start 0 0) (end 40 30) (stroke (width 0.15) (type default)) (fill none) (layer "Edge.Cuts") (uuid "bbbbbbbb-0000-0000-0000-000000000001"))\n'
                '  (footprint "MountingHole:Slot" (layer "F.Cu") (at 8 15 0)\n'
                f'    (pad "" np_thru_hole oval (at 0 0) (size 1.0 {slot_h:.2f}) (drill oval 1.0 {slot_h:.2f}) (layers "*.Cu" "*.Mask"))\n'
                '  )\n'
                + ko_txt + ')\n',
                encoding="utf-8",
            )
            return out_p

        p_sk_ref = _slot_ko_pcb(td_path / "sk_ref.kicad_pcb")
        m_sk = extract_reference_manifest(p_sk_ref)
        v_sk_split = evaluate_board(_slot_ko_pcb(td_path / "sk_split.kicad_pcb", split_ko=True), "test::p1_3_split_ko", reference_manifest=m_sk)
        assert v_sk_split["gates"]["l1_integrity_passed"] is True, f"P1-3a split keepout false positive: {v_sk_split['findings']}"
        v_sk_short = evaluate_board(_slot_ko_pcb(td_path / "sk_short.kicad_pcb", slot_h=1.5), "test::p1_3_short_slot", reference_manifest=m_sk)
        assert "L1_MOUNTING_HOLE_TAMPERED" in {f["rule_id"] for f in v_sk_short["findings"] if f["status"] == "FAIL"}

        # P0-1 & v0.3.0 Check: D3 results JSON must confirm 16/16 mutations & 8/8 pure EFDP, plus human oracles & v0.3.0 CF baseline
        d3_res = json.loads((ROOT / "results" / "03_judge_validation.json").read_text(encoding="utf-8"))
        assert d3_res["summary"]["false_positives"] == 0
        assert d3_res["summary"]["mutations_detected"] == 16
        assert d3_res["summary"]["efdp_mutations_confirmed"] == 8 and d3_res["summary"]["efdp_mutations_expected"] == 8
        cf_v030 = json.loads((ROOT / "results" / "04_signature_counterfactual_v030.json").read_text(encoding="utf-8"))
        assert cf_v030["solvers"]["physics_oracle_reference"]["joint_pass_definite"] == 5
        ho = json.loads((ROOT / "data" / "human_oracles" / "sources.json").read_text(encoding="utf-8"))
        assert len(ho["admitted_human_oracles"]) == 3
        for e in ho["admitted_human_oracles"]:
            assert len(e["commit"]) == 40 and all(len(h) == 64 for h in e["files_sha256"].values())
        print("[PASS] Audit P0-1..P2-2 & v0.3.0 Live: D3 16/16 (8/8 EFDP), v0.3.0 CF Oracle 5/5, 3 Human Oracles pinned, committed CF0 manifest & legacy fail-closed, rotated pads, un-netted PTH, split keepout union, NPTH slot, fine-tier DRC sync & override block all verified")

    print("\nALL LIVE ADVERSARIAL, DETERMINISM, AND RED-LINE CHECKS PASSED!")


if __name__ == "__main__":
    main()
