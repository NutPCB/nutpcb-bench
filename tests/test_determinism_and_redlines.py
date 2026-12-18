#!/usr/bin/env python3
"""Automated verification of OpenPCB v0 Red Lines, Determinism, and RSI v0 Governance."""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from openpcb.bom_snapshot import load_frozen_bom_snapshot
from openpcb.kicad_runner import run_kicad_drc
from openpcb.versions import MAX_MAIN_LEADERBOARD_LAYERS, RSI_POLICY, VERIFICATION_STATUS


def main() -> None:
    # 1. Frozen BOM snapshot policy (no live pricing)
    snap = load_frozen_bom_snapshot()
    assert snap["live_api_pricing_allowed"] is False, "Live BOM pricing must be disabled!"
    assert snap["pricing_mode"] == "FROZEN_SNAPSHOT_ONLY"

    # 2. Max layers red line (no 70-80L boards in main leaderboard)
    assert MAX_MAIN_LEADERBOARD_LAYERS == 8

    # 3. Public leaderboard unsealed verification marker
    assert VERIFICATION_STATUS == "UNSEALED_PUBLIC_PREVIEW"

    # 4. RSI v0 governance: no automatic closed loop, human review gate required
    assert RSI_POLICY["auto_closed_loop"] is False
    assert RSI_POLICY["human_review_gate"] == "REQUIRED"

    fails = [json.loads(l) for l in (ROOT / "rsi" / "failure_pool.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
    assert len(fails) > 0, "RSI failure pool should contain real ingested failure cases"
    for f in fails:
        assert f["auto_promoted"] is False
        assert f["human_review_gate"] == "REQUIRED"
        assert f.get("task_version") and f.get("judge_version")

    # 5. Judge validation guarantees (0% FPR, 100% MDR)
    jv = json.loads((ROOT / "results" / "03_judge_validation.json").read_text(encoding="utf-8"))
    assert jv["summary"]["false_positive_rate"] == 0.0, f"Unexpected FPR: {jv['summary']['false_positive_rate']}"
    assert jv["summary"]["mutation_detection_rate"] == 1.0, f"Unexpected MDR: {jv['summary']['mutation_detection_rate']}"

    # 6. Counterfactual Physics Oracle == 5/5 (100%) & EFDP demonstrated
    cf = json.loads((ROOT / "results" / "04_signature_counterfactual.json").read_text(encoding="utf-8"))
    assert cf["aggregate"]["physics_oracle"]["joint_pass_definite"] == 5, "Physics Oracle should pass 5/5"
    assert cf["aggregate"]["freerouting"]["meta_audit_efdp"]["efdp_failures_n"] >= 4, "Freerouting should exhibit high EFDP"

    # 7. Showcase Maze Current valid board passes all 3 layers & catches both short and open mutants
    mz = json.loads((ROOT / "results" / "05_showcase_maze.json").read_text(encoding="utf-8"))
    assert mz["verifications"]["valid_board"]["joint_passed"] is True
    assert mz["verifications"]["shorted_mutant_caught"] is True
    assert mz["verifications"]["broken_mutant_caught"] is True
    assert (ROOT / "data" / "showcase_maze" / "maze_current_gerbers.zip").exists()

    # 8. Static leaderboard HTML checks
    html = (ROOT / "docs" / "index.html").read_text(encoding="utf-8")
    assert "UNSEALED" in html
    assert "未密封验证" in html
    assert "INDEPENDENT_META_BENCHMARK_AUDIT_LAYER" in (ROOT / "docs" / "data.json").read_text(encoding="utf-8")

    # 9. Determinism check: run KiCad 9.0.9 DRC twice on Maze Current valid board -> identical canonical hash
    maze_pcb = ROOT / "data" / "showcase_maze" / "maze_current_valid.kicad_pcb"
    d1 = run_kicad_drc(maze_pcb)
    d2 = run_kicad_drc(maze_pcb)
    assert d1["ok"] and d2["ok"]
    assert d1["canonical_hash"] == d2["canonical_hash"], f"Non-deterministic DRC hash: {d1['canonical_hash']} vs {d2['canonical_hash']}"

    print("ALL 9 RED-LINE, DETERMINISM, AND GOVERNANCE CHECKS PASSED!")


if __name__ == "__main__":
    main()
