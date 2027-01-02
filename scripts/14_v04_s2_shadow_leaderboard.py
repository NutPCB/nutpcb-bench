#!/usr/bin/env python3
"""Build the independent S2 SHADOW observation board (v0.4).

Separate cohort / linkage keys from S1. Does not read or write S1 leaderboard data
(docs/data.json, docs/data/routing-tasks.json remain untouched).

This pass actually runs the implemented S2 rule verifiers on the routed boards from the
v0.4 Freerouting rerun:
  * A1 ampacity proxy (IPC-2221 steady-state, tracks only)
  * P1 power-branch DC path budget (shortest copper path, track + via resistance)
  * C1 decoupling loop (two-leg copper path + via count)
  * R1 return reference (projected signal path vs filled reference copper + return via)
  * D1 differential pair (3D skew, same-layer parallel coupling, spacing; no fabricated Zdiff)
  * X1 sensitive exposure (same-layer edge clearance exposure length)
All six classes are implemented and executed in trial-run SHADOW mode; where evidence is
missing (e.g. no filled reference copper on the routed 2-layer boards) a rule fails closed
as BLOCKED with a machine-readable reason instead of inventing a PASS/FAIL.

All v1 thresholds are INFERRED, so every rule stays gate_eligible=false and SHADOW-only.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from openpcb.contract import (  # noqa: E402
    build_report,
    canonical_json_sha256,
    compile_contract,
    load_bundle,
)
from openpcb.judge import _compute_routing_metrics  # noqa: E402
from openpcb.kicad_runner import inspect_board_pcbnew  # noqa: E402
from openpcb.s2_verifier import (  # noqa: E402
    IMPLEMENTED_KINDS,
    S2_VERIFIER_VERSION,
    evaluate_s2,
    summarize_rules,
)
from openpcb.versions import FREEROUTING_VERSION, FROZEN_JUDGE_V041, FROZEN_JUDGE_V042, JUDGE_V04_VERSION  # noqa: E402

SPEC_ROOT = ROOT / "specs" / "s2-shadow-v1"
CATALOG = ROOT / "docs" / "data" / "routing-tasks.json"

COHORT = "s2-shadow-v1"

# Six S2 rule classes fixed by the 2026-12-23 design, in presentation order.
RULE_CLASS_ORDER = [
    ("ampacity", "A1", "Ampacity (A1)"),
    ("decoupling_loop", "C1", "Decoupling loop (C1)"),
    ("return_reference", "R1", "Return reference (R1)"),
    ("differential_pair", "D1", "Differential pair (D1)"),
    ("sensitive_exposure", "X1", "Sensitive exposure (X1)"),
    ("power_branch", "P1", "Power branch (P1)"),
]


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def build_rule_classes(task_rows: list[dict], required_counts: dict[str, int]) -> list[dict]:
    classes = []
    for kind, code, label in RULE_CLASS_ORDER:
        implemented = kind in IMPLEMENTED_KINDS
        rule_ids: list[str] = []
        counts = {"PASS": 0, "FAIL": 0, "BLOCKED": 0, "EVALUATOR_ERROR": 0}
        for row in task_rows:
            for r in row.get("report", {}).get("rules", []):
                if r.get("kind") != kind:
                    continue
                if r["id"] not in rule_ids:
                    rule_ids.append(r["id"])
                counts[r["status"]] += 1
        classes.append({
            "kind": kind,
            "code": code,
            "label": label,
            "implementation": "IMPLEMENTED" if implemented else "PENDING",
            "implemented": implemented,
            "trial_run": implemented,
            "status_label": "TRIAL_RUN" if implemented else "PENDING",
            "method": IMPLEMENTED_KINDS.get(kind),
            "rules_total": int(required_counts.get(kind, 0)),
            "rule_ids": rule_ids,
            "evaluated": counts["PASS"] + counts["FAIL"],
            "status_counts": counts,
        })
    return classes


def read_evidence(run_dir: Path) -> dict[str, tuple[dict, Path]]:
    root = run_dir.resolve()
    ledger = json.loads((root / "freerouting_rerun.json").read_text(encoding="utf-8"))
    if (ledger.get("schema") != "nutpcb.v04.freerouting_rerun/1"
            or ledger.get("judge_version") not in (FROZEN_JUDGE_V041, FROZEN_JUDGE_V042, JUDGE_V04_VERSION)
            or ledger.get("router") != FREEROUTING_VERSION
            or ledger.get("n_tasks") != len(ledger.get("tasks", []))):
        raise ValueError("Incompatible routed evidence ledger")
    evidence = {}
    seen_paths = set()
    for row in ledger["tasks"]:
        task = row["id"]
        if (not isinstance(task, str) or task in evidence or row.get("status") != "OK"
                or row.get("judge_version") != ledger["judge_version"] or type(row.get("raw_drc")) is not bool):
            raise ValueError(f"Missing or duplicate routing evidence for {task}")
        board = (root / row["artifact"]).resolve()
        if (not board.is_relative_to(root) or board in seen_paths or board.suffix != ".kicad_pcb"
                or not board.is_file() or _sha256_file(board) != row.get("routed_sha256")):
            raise ValueError(f"Missing, duplicate or mismatched routed board for {task}")
        evidence[task] = (row, board)
        seen_paths.add(board)
    return evidence


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-dir", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True, help="New directory for regenerated feeds")
    args = parser.parse_args()
    catalog = json.loads(CATALOG.read_text(encoding="utf-8"))
    evidence = read_evidence(args.run_dir)
    if set(evidence) != {entry["id"] for entry in catalog["tasks"]}:
        raise ValueError("Routed evidence must cover the complete catalog")

    evidence_judge = next(iter(evidence.values()))[0]["judge_version"]
    task_rows: list[dict] = []
    total_thresholds = 0
    total_inferred = 0
    grade_totals = {"MANUAL": 0, "PROCESS": 0, "INFERRED": 0}
    status_totals = {"PASS": 0, "FAIL": 0, "BLOCKED": 0, "EVALUATOR_ERROR": 0}
    rules_total = 0
    inferred_task_count = 0
    implemented_rule_total = 0
    pending_rule_total = 0
    selector_blocked_total = 0
    kind_required_counts: dict[str, int] = {}
    continuous_tasks: dict[str, dict] = {}

    for entry in catalog["tasks"]:
        task = entry["id"]
        base = SPEC_ROOT / task
        bundle = load_bundle(
            base / "physical-contract.json", base / "sources.json", base / "s2-rules.json"
        )
        compiled = compile_contract(bundle)
        spec_sha = canonical_json_sha256(bundle)
        rr, board = evidence[task]
        geom = inspect_board_pcbnew(board)
        if geom.get("load_ok") is not True:
            raise RuntimeError(f"Unable to inspect routed board for {task}: {geom.get('error')}")
        rules = evaluate_s2(geom, bundle, compiled)
        if any(rule["status"] == "EVALUATOR_ERROR" for rule in rules):
            raise RuntimeError(f"S2 evaluator error for {task}")
        routing_metrics = _compute_routing_metrics(geom)
        if (routing_metrics["via_count"] != rr["vias"]
                or routing_metrics["total_trace_length_mm"] != rr["length_mm"]):
            raise ValueError(f"Routed geometry metrics disagree with the run ledger for {task}")
        geometry_note = f"scored board {rr['artifact']}"
        for rule_doc in bundle["rules"]["rules"].values():
            kind_required_counts[rule_doc["kind"]] = kind_required_counts.get(rule_doc["kind"], 0) + 1

        required_ids = compiled["required_rules"] if compiled is not None else [r["id"] for r in rules]
        if compiled is not None:
            summary = summarize_rules(rules, required_ids=required_ids)
            implemented_rule_total += summary["implemented_rules"]
            pending_rule_total += summary["pending_rules"]
            selector_blocked_total += summary["blocked_by_spec_or_geometry"]

        physical = (bundle or {}).get("physical") or {}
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
        continuous_metrics: dict[str, object] = {
            "integrity_note": "INTEGRITY_NOT_RERUN_IN_SHADOW_GEOMETRY_PASS",
            "s2_verifier_note": (
                "All six S2 classes (A1/P1/C1/R1/D1/X1) are implemented and trial-run on extracted "
                "routed-board geometry; rules with missing evidence fail closed as BLOCKED with a "
                "machine-readable reason. All thresholds INFERRED and gate_eligible=false."
            ),
            "geometry_source": geometry_note,
            "s1_reference": s1_ref,
        }
        if routing_metrics is not None:
            continuous_metrics["routing"] = routing_metrics
        report = build_report(
            task=task,
            scenario=physical.get("scenario") or "unknown",
            spec_sha256=spec_sha or ("0" * 64),
            integrity="BLOCKED",  # Integrity not re-run in this SHADOW geometry observation pass
            hard_gates=("PASS" if rr.get("hard") else "FAIL"),
            original_l3="INDETERMINATE",
            rules=rules,
            required_ids=required_ids,
            qualification="APPROXIMATE",
            use="SHADOW",
            mode="SHADOW_OBSERVATION",
            continuous_metrics=continuous_metrics,
        )
        row = {
            "task_id": task,
            "link": {
                "cohort": COHORT,
                "task_id": task,
                "revision": compiled["revision"] if compiled else None,
                "scenario": compiled["scenario"] if compiled else None,
                "input_sha256": entry["stripped_sha256"],
                "judge_revision": evidence_judge,
                "s2_verifier_revision": S2_VERIFIER_VERSION,
                "spec_sha256": spec_sha,
            },
            "contract": {
                "qualification": compiled["qualification"] if compiled else "APPROXIMATE",
                "authority": compiled["authority"] if compiled else "BENCHMARK_SCENARIO",
                "use": compiled["use"] if compiled else "SHADOW",
                "fab_tier": physical.get("fab_tier"),
                "required_rules": required_ids,
                "threshold_count": compiled["threshold_count"] if compiled else 0,
                "threshold_grade_counts": (
                    compiled["threshold_grade_counts"] if compiled
                    else {"MANUAL": 0, "PROCESS": 0, "INFERRED": 0}
                ),
                "inferred_threshold_share": compiled["inferred_threshold_share"] if compiled else 0.0,
                "inferred_rules": compiled["inferred_rules"] if compiled else [],
                "gate_eligible_inferred_rule": False,
            },
            "report": report,
            "s1_reference": s1_ref,
            "continuous_metrics": routing_metrics,
            "verifier_summary": (
                summarize_rules(rules, required_ids=required_ids) if compiled is not None else None
            ),
        }
        task_rows.append(row)

        if compiled is not None:
            total_thresholds += compiled["threshold_count"]
            total_inferred += compiled["threshold_grade_counts"]["INFERRED"]
            for g in grade_totals:
                grade_totals[g] += compiled["threshold_grade_counts"][g]
            rules_total += len(compiled["required_rules"])
            if compiled["inferred_threshold_share"] > 0:
                inferred_task_count += 1
        for s in status_totals:
            status_totals[s] += report["counts"][s]

        if routing_metrics is not None:
            continuous_tasks[task] = {
                "task_id": task,
                "routed_sha256": rr.get("routed_sha256"),
                "via_count": routing_metrics["via_count"],
                "total_trace_length_mm": routing_metrics["total_trace_length_mm"],
                "track_count": routing_metrics["track_count"],
                "by_net": routing_metrics["by_net"],
                "hard_gate": False,
            }

    hard_pass = sum(1 for r in task_rows if r["s1_reference"]["hard"] is True)
    evaluated = status_totals["PASS"] + status_totals["FAIL"]
    rule_classes = build_rule_classes(task_rows, kind_required_counts)
    payload = {
        "schema": "nutpcb.s2-shadow-leaderboard/1",
        "cohort": COHORT,
        "judge_revision": evidence_judge,
        "s2_verifier_revision": S2_VERIFIER_VERSION,
        "generated_from": {
            "spec_catalog": "specs/s2-shadow-v1/catalog.json",
            "rerun_reference": "freerouting_rerun.json from --run-dir",
            "geometry_source": "routed scored boards matched by routed_sha256 under --run-dir",
        },
        "qualification": "APPROXIMATE",
        "authority": "BENCHMARK_SCENARIO",
        "use": "SHADOW",
        "mode": "SHADOW_OBSERVATION",
        "merged_with_s1": False,
        "note": (
            "Independent S2 SHADOW observation board. Not merged with S1 rankings, not a hard gate, "
            "not a datasheet/fab requirement. All v1 thresholds are INFERRED and gate-ineligible. "
            "All six S2 verifiers (A1/P1/C1/R1/D1/X1) are implemented and trial-run in SHADOW mode "
            "on extracted routed-board geometry. Where evidence is missing (no filled reference "
            "copper on routed 2-layer boards, ambiguous duplicate pad numbers, missing tracks on a "
            "declared net, no verified Zdiff solver/lookup table) the rule fails closed as BLOCKED "
            "with a machine-readable reason instead of guessing or fabricating a reading. Continuous "
            "metrics (via count, total trace length, per-net breakdown) are reported separately and "
            "never gate."
        ),
        "continuous_metrics_policy": {
            "hard_gate": False,
            "exposed_fields": ["via_count", "total_trace_length_mm", "track_count", "by_net"],
            "data_file": "docs/data/continuous-metrics.json",
        },
        "summary": {
            "n_tasks": len(task_rows),
            "tasks_with_compiled_contract": sum(1 for r in task_rows if r["link"]["spec_sha256"]),
            "rules_total": rules_total,
            "threshold_total": total_thresholds,
            "threshold_grade_counts": grade_totals,
            "inferred_threshold_total": total_inferred,
            "inferred_threshold_share_weighted": round(total_inferred / total_thresholds, 6) if total_thresholds else 0.0,
            "tasks_with_any_inferred": inferred_task_count,
            "rule_status_counts": status_totals,
            "s2_evaluated": evaluated,
            "s2_coverage": {"num": evaluated, "den": rules_total},
            "verifier_implemented_rules": implemented_rule_total,
            "verifier_pending_rules": pending_rule_total,
            "verifier_selector_blocked_rules": selector_blocked_total,
            "verifier_implementation_coverage": {
                "num": implemented_rule_total, "den": rules_total,
            },
            "rule_classes": rule_classes,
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
            "s2_evaluated": evaluated,
            "ranking_eligible": False,
            "note": (
                "Reference baseline only: all six S2 classes are trial-run under SHADOW observation; "
                "blocked rules stay visibly blocked, so no SHADOW ranking is produced."
            ),
        }],
        "tasks": task_rows,
    }
    text = json.dumps(payload, ensure_ascii=False, indent=2, allow_nan=False) + "\n"


    # Public continuous-metrics feed (separate file so frozen S1 routing-tasks data is untouched).
    cm_payload = {
        "schema": "nutpcb.continuous-metrics/1",
        "cohort": "v04-freerouting",
        "judge_revision": evidence_judge,
        "source": "freerouting_rerun.json from --run-dir + routed scored boards (same geometry as judge)",
        "hard_gate": False,
        "note": (
            "Continuous construction metrics exposed for visibility only (via count, total trace "
            "length, per-net breakdown). Never part of S1/S2 hard gates; high via count or long "
            "detours remain visible even when DRC passes."
        ),
        "fields": [
            {"key": "via_count", "unit": "count", "hard_gate": False},
            {"key": "total_trace_length_mm", "unit": "mm", "hard_gate": False},
            {"key": "track_count", "unit": "count", "hard_gate": False},
            {"key": "by_net", "unit": "per-net length_mm/via_count/track_count", "hard_gate": False},
        ],
        "tasks": continuous_tasks,
    }
    cm_text = json.dumps(cm_payload, ensure_ascii=False, indent=2, allow_nan=False) + "\n"
    args.output_dir.mkdir(parents=True, exist_ok=False)
    (args.output_dir / "s2-shadow.json").write_text(text, encoding="utf-8")
    (args.output_dir / "continuous-metrics.json").write_text(cm_text, encoding="utf-8")
    print(json.dumps({
        "rule_status_counts": status_totals,
        "s2_coverage": payload["summary"]["s2_coverage"],
        "verifier_implementation_coverage": payload["summary"]["verifier_implementation_coverage"],
        "verifier_selector_blocked_rules": selector_blocked_total,
        "rule_classes": [
            {k: c[k] for k in ("code", "implementation", "rules_total", "evaluated")}
            for c in rule_classes
        ],
    }, ensure_ascii=False, indent=2))
    print(f"wrote feeds to {args.output_dir}")


if __name__ == "__main__":
    main()
