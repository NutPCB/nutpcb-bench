#!/usr/bin/env python3
"""Build the independent S2 SHADOW observation board (v0.4).

Separate cohort / linkage keys from S1. Does not read or write S1 leaderboard data.
All thresholds in the v1 backfill are INFERRED, so every rule is observation-only and
gate_eligible=false. S2 rule verifiers are not implemented yet; each rule is reported
BLOCKED (missing verifier) with no fabricated metric, never as contestant FAIL/zero.
"""
from __future__ import annotations

import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from openpcb.contract import (  # noqa: E402
    build_report,
    canonical_json_sha256,
    compile_contract,
    load_bundle,
    make_rule_result,
)
from openpcb.versions import JUDGE_V04_VERSION  # noqa: E402

SPEC_ROOT = ROOT / "specs" / "s2-shadow-v1"
CATALOG = ROOT / "docs" / "data" / "routing-tasks.json"
RERUN = ROOT / "results" / "v0.4" / "freerouting_rerun.json"
OUT_RESULTS = ROOT / "results" / "v0.4" / "s2-shadow-leaderboard.json"
OUT_DOCS = ROOT / "docs" / "data" / "s2-shadow.json"
COHORT = "s2-shadow-v1"


def effective_grade(rule_id: str, compiled: dict) -> str:
    grades = [x["grade"] for x in compiled["threshold_index"] if x["rule"] == rule_id]
    if "INFERRED" in grades:
        return "INFERRED"
    if "PROCESS" in grades:
        return "PROCESS"
    return "MANUAL" if grades else "INFERRED"


def main() -> None:
    catalog = json.loads(CATALOG.read_text(encoding="utf-8"))
    rerun_rows = {r["id"]: r for r in json.loads(RERUN.read_text(encoding="utf-8"))["tasks"]}

    task_rows = []
    total_thresholds = 0
    total_inferred = 0
    grade_totals = {"MANUAL": 0, "PROCESS": 0, "INFERRED": 0}
    status_totals = {"PASS": 0, "FAIL": 0, "BLOCKED": 0, "EVALUATOR_ERROR": 0}
    rules_total = 0
    inferred_task_count = 0

    for entry in catalog["tasks"]:
        task = entry["id"]
        base = SPEC_ROOT / task
        bundle = load_bundle(
            base / "physical-contract.json", base / "sources.json", base / "s2-rules.json"
        )
        compiled = compile_contract(bundle)
        spec_sha = canonical_json_sha256(bundle)
        physical = bundle["physical"]
        rules = []
        for rid in compiled["required_rules"]:
            grade = effective_grade(rid, compiled)
            rules.append(make_rule_result(
                rid, "BLOCKED", metrics=None,
                reason="S2_VERIFIER_NOT_IMPLEMENTED (spec backfill only; no observed metric)",
                evidence=[], source_grade=grade, gate_eligible=False,
            ))

        rr = rerun_rows[task]
        craft = rr.get("track_angle_craft") or {}
        s1_ref = {
            "router": rr.get("router"),
            "status": rr.get("status"),
            "raw_drc": rr.get("raw_drc"),
            "hard": rr.get("hard"),
            "l1": rr.get("l1"),
            "l2": rr.get("l2"),
            "opens": rr.get("opens"),
            "initial_opens": rr.get("initial_opens"),
            "drc_errors": rr.get("drc_errors"),
            "failures": rr.get("failures"),
            "routed_sha256": rr.get("routed_sha256"),
            "craft_score_100": craft.get("score_100"),
            "craft_deduction_points": craft.get("deduction_points"),
            "craft_violations": craft.get("total_violations"),
            "craft_by_severity": craft.get("by_severity"),
        }
        report = build_report(
            task=task,
            scenario=physical["scenario"],
            spec_sha256=spec_sha,
            integrity="BLOCKED",  # not evaluated in this spec-only SHADOW pass
            hard_gates=("PASS" if rr.get("hard") else "FAIL"),
            original_l3="INDETERMINATE",
            rules=rules,
            required_ids=compiled["required_rules"],
            qualification="APPROXIMATE",
            use="SHADOW",
            mode="SHADOW_OBSERVATION",
            continuous_metrics={
                "integrity_note": "NOT_EVALUATED_IN_SPEC_ONLY_SHADOW_PASS",
                "s2_verifier_note": "S2 rule verifiers not implemented; rules BLOCKED with no fabricated values",
                "s1_reference": s1_ref,
            },
        )
        row = {
            "task_id": task,
            "link": {
                "cohort": COHORT,
                "task_id": task,
                "revision": compiled["revision"],
                "scenario": compiled["scenario"],
                "input_sha256": entry["stripped_sha256"],
                "judge_revision": JUDGE_V04_VERSION,
                "spec_sha256": spec_sha,
            },
            "contract": {
                "qualification": compiled["qualification"],
                "authority": compiled["authority"],
                "use": compiled["use"],
                "fab_tier": physical["fab_tier"],
                "required_rules": compiled["required_rules"],
                "threshold_count": compiled["threshold_count"],
                "threshold_grade_counts": compiled["threshold_grade_counts"],
                "inferred_threshold_share": compiled["inferred_threshold_share"],
                "inferred_rules": compiled["inferred_rules"],
                "gate_eligible_inferred_rule": False,
            },
            "report": report,
            "s1_reference": s1_ref,
        }
        task_rows.append(row)

        total_thresholds += compiled["threshold_count"]
        total_inferred += compiled["threshold_grade_counts"]["INFERRED"]
        for g in grade_totals:
            grade_totals[g] += compiled["threshold_grade_counts"][g]
        for s in status_totals:
            status_totals[s] += report["counts"][s]
        rules_total += len(compiled["required_rules"])
        if compiled["inferred_threshold_share"] > 0:
            inferred_task_count += 1

    hard_pass = sum(1 for r in task_rows if r["s1_reference"]["hard"] is True)
    payload = {
        "schema": "nutpcb.s2-shadow-leaderboard/1",
        "cohort": COHORT,
        "judge_revision": JUDGE_V04_VERSION,
        "generated_from": {
            "spec_catalog": "specs/s2-shadow-v1/catalog.json",
            "rerun_reference": "results/v0.4/freerouting_rerun.json",
        },
        "qualification": "APPROXIMATE",
        "authority": "BENCHMARK_SCENARIO",
        "use": "SHADOW",
        "mode": "SHADOW_OBSERVATION",
        "merged_with_s1": False,
        "note": (
            "Independent S2 SHADOW observation board. Not merged with S1 rankings, not a hard gate, "
            "not a datasheet/fab requirement. All v1 backfill thresholds are INFERRED and gate-ineligible. "
            "S2 rule verifiers are not implemented yet, so rules are BLOCKED with zero observed coverage; "
            "no PASS/FAIL or continuous metric is fabricated."
        ),
        "summary": {
            "n_tasks": len(task_rows),
            "tasks_with_compiled_contract": len(task_rows),
            "rules_total": rules_total,
            "threshold_total": total_thresholds,
            "threshold_grade_counts": grade_totals,
            "inferred_threshold_total": total_inferred,
            "inferred_threshold_share_weighted": round(total_inferred / total_thresholds, 6),
            "tasks_with_any_inferred": inferred_task_count,
            "rule_status_counts": status_totals,
            "s2_evaluated": status_totals["PASS"] + status_totals["FAIL"],
            "s2_coverage": {"num": status_totals["PASS"] + status_totals["FAIL"], "den": rules_total},
            "baseline_freerouting_hard_gates_pass": hard_pass,
            "all_inferred_gate_eligible": False,
        },
        "baseline_rows": [{
            "solver_id": "freerouting",
            "router_version": "2.6.0",
            "cohort": COHORT,
            "n_tasks": len(task_rows),
            "s1_hard_gates_pass": hard_pass,
            "s2_status_counts": status_totals,
            "s2_evaluated": status_totals["PASS"] + status_totals["FAIL"],
            "ranking_eligible": False,
            "note": "Reference baseline only; S2 verifiers not implemented, no SHADOW ranking produced.",
        }],
        "tasks": task_rows,
    }
    text = json.dumps(payload, ensure_ascii=False, indent=2) + "\n"
    OUT_RESULTS.parent.mkdir(parents=True, exist_ok=True)
    OUT_RESULTS.write_text(text, encoding="utf-8")
    OUT_DOCS.write_text(text, encoding="utf-8")
    print(json.dumps(payload["summary"], ensure_ascii=False, indent=2))
    print(f"wrote {OUT_RESULTS} and {OUT_DOCS}")


if __name__ == "__main__":
    main()
