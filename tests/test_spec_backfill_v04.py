"""Backfill spec + S2 SHADOW observation leaderboard tests (v0.4)."""
from __future__ import annotations

import hashlib
import json
import unittest
from pathlib import Path

from openpcb.contract import compile_contract, load_bundle
PUBLISHED_JUDGE_REVISION = "electrical-judge-v0.4.0"

ROOT = Path(__file__).resolve().parent.parent
SPEC_ROOT = ROOT / "specs" / "s2-shadow-v1"
CATALOG = ROOT / "docs" / "data" / "routing-tasks.json"
SHADOW = ROOT / "docs" / "data" / "s2-shadow.json"
SHADOW_RESULTS = ROOT / "results" / "v0.4" / "s2-shadow-leaderboard.json"
CONTINUOUS = ROOT / "docs" / "data" / "continuous-metrics.json"
CONTINUOUS_RESULTS = ROOT / "results" / "v0.4" / "continuous-metrics.json"
RERUN = ROOT / "results" / "v0.4" / "freerouting_rerun.json"

# S1 historical artefacts are frozen: hash-pinned to prevent silent drift.
S1_HISTORY_SHA256 = {
    "docs/data/routing-tasks.json": "ceef4b2269e96f00ed51601f14b20c47852d98aaa4ef2f3f1084784dca928af2",
    "docs/data.json": "1909a735d5e800c8d2d9ded5e1390e93295c5b0703991faa02fd8c327ffadfbb",
    "docs/data/boards.json": "0ad6016c6142618ab70c2507a383745c3f94a85c4cfc2437a2a47d1b4c8c16ae",
    "docs/data/s1-tiers.json": "e91671397c46dfacb7e4a737bf84ac2f78b8958d4bb0fdaefe7f7a815362dd94",
}


class SpecBackfillTests(unittest.TestCase):
    def test_all_nine_tasks_have_valid_shadow_bundles(self) -> None:
        catalog = json.loads(CATALOG.read_text(encoding="utf-8"))
        self.assertEqual(catalog["judge"], "electrical-judge-v0.3.3")
        self.assertEqual(len(catalog["tasks"]), 9)
        for entry in catalog["tasks"]:
            task = entry["id"]
            base = SPEC_ROOT / task
            bundle = load_bundle(
                base / "physical-contract.json", base / "sources.json", base / "s2-rules.json"
            )
            compiled = compile_contract(bundle)
            self.assertEqual(compiled["qualification"], "APPROXIMATE")
            self.assertEqual(compiled["authority"], "BENCHMARK_SCENARIO")
            self.assertEqual(compiled["use"], "SHADOW")
            self.assertEqual(compiled["threshold_grade_counts"]["MANUAL"], 0)
            self.assertEqual(compiled["threshold_grade_counts"]["PROCESS"], 0)
            self.assertEqual(compiled["inferred_threshold_share"], 1.0)
            self.assertEqual(set(compiled["inferred_rules"]), set(compiled["required_rules"]))
            self.assertFalse(compiled["gate_eligible_inferred_rule"])
            for item in compiled["threshold_index"]:
                self.assertEqual(item["grade"], "INFERRED")
                self.assertTrue(item["source"])
            fab = bundle["sources"]["entries"]["FAB"]
            self.assertEqual(fab["grade"], "PROCESS")
            self.assertIn("172bc1c4d3f44321c0aba285cdbe02d60da74064", fab["uri"])
            self.assertEqual(fab["scope"], "benchmark_fab_floor_only")

    def test_fab_source_hash_matches_repo_snapshot(self) -> None:
        snapshot = ROOT / "data" / "frozen_bom_snapshot_v0.json"
        digest = hashlib.sha256(snapshot.read_bytes()).hexdigest()
        self.assertEqual(digest, "15db78df2984d9bf69ce6f2300937e384e22b97c77100cfe265c5b851c590194")

    def test_uni_s3_includes_differential_pair_others_do_not(self) -> None:
        catalog = json.loads(CATALOG.read_text(encoding="utf-8"))
        for entry in catalog["tasks"]:
            task = entry["id"]
            rules = json.loads((SPEC_ROOT / task / "s2-rules.json").read_text(encoding="utf-8"))
            kinds = {r["kind"] for r in rules["rules"].values()}
            self.assertIn("ampacity", kinds)
            self.assertIn("power_branch", kinds)
            self.assertIn("return_reference", kinds)
            if task == "uni-s3":
                self.assertIn("differential_pair", kinds)
            else:
                self.assertNotIn("differential_pair", kinds)


class ShadowLeaderboardTests(unittest.TestCase):
    def test_shadow_board_is_separate_and_all_inferred_not_gate_eligible(self) -> None:
        data = json.loads(SHADOW.read_text(encoding="utf-8"))
        self.assertEqual(data, json.loads(SHADOW_RESULTS.read_text(encoding="utf-8")))
        self.assertEqual(data["schema"], "nutpcb.s2-shadow-leaderboard/1")
        self.assertFalse(data["merged_with_s1"])
        self.assertEqual(data["use"], "SHADOW")
        self.assertEqual(data["qualification"], "APPROXIMATE")
        self.assertEqual(data["judge_revision"], PUBLISHED_JUDGE_REVISION)
        self.assertEqual(data["s2_verifier_revision"], "s2-verifier-v0.4.1")
        summary = data["summary"]
        self.assertEqual(summary["n_tasks"], 9)
        self.assertEqual(summary["threshold_total"], 77)
        self.assertEqual(summary["threshold_grade_counts"]["INFERRED"], 77)
        self.assertEqual(summary["inferred_threshold_share_weighted"], 1.0)
        # All six kinds are implemented and evaluated; 29 of 41 rules produce PASS/FAIL.
        self.assertEqual(summary["s2_evaluated"], 29)
        self.assertEqual(summary["rule_status_counts"], {
            "PASS": 14, "FAIL": 15, "BLOCKED": 12, "EVALUATOR_ERROR": 0,
        })
        self.assertFalse(summary["all_inferred_gate_eligible"])
        self.assertEqual(summary["s2_coverage"], {"num": 29, "den": 41})
        self.assertEqual(summary["verifier_implemented_rules"], 41)
        self.assertEqual(summary["verifier_pending_rules"], 0)
        self.assertEqual(summary["verifier_selector_blocked_rules"], 12)
        self.assertEqual(summary["verifier_implementation_coverage"], {"num": 41, "den": 41})
        classes = {c["code"]: c for c in summary["rule_classes"]}
        self.assertEqual(set(classes), {"A1", "C1", "R1", "D1", "X1", "P1"})
        expected_totals = {"A1": 9, "C1": 4, "R1": 9, "D1": 1, "X1": 9, "P1": 9}
        for code, total in expected_totals.items():
            self.assertEqual(classes[code]["implementation"], "IMPLEMENTED")
            self.assertTrue(classes[code]["implemented"])
            self.assertTrue(classes[code]["trial_run"])
            self.assertEqual(classes[code]["status_label"], "TRIAL_RUN")
            self.assertEqual(classes[code]["rules_total"], total)

        seen_fail = set()
        seen_blocked_prefixes = set()
        for row in data["tasks"]:
            link = row["link"]
            for key in ("cohort", "task_id", "revision", "input_sha256", "judge_revision", "spec_sha256"):
                self.assertIn(key, link)
            self.assertEqual(link["cohort"], "s2-shadow-v1")
            self.assertEqual(row["contract"]["use"], "SHADOW")
            report = row["report"]
            self.assertEqual(report["schema"], "nutpcb.report/1")
            self.assertEqual(report["qualification"], "APPROXIMATE")
            self.assertEqual(report["use"], "SHADOW")
            self.assertEqual(report["original_l3"], "INDETERMINATE")
            self.assertEqual(report["coverage_den"], len(report["rules"]))
            self.assertEqual(report["evaluated"], report["coverage_num"])
            self.assertEqual(report["coverage_num"], sum(1 for r in report["rules"] if r["status"] in {"PASS", "FAIL"}))
            for r in report["rules"]:
                self.assertFalse(r["gate_eligible"])
                self.assertEqual(r["implementation"], "IMPLEMENTED")
                self.assertEqual(r["source_grade"], "INFERRED")
                self.assertEqual(r["use"], "SHADOW")
                if r["status"] in {"PASS", "FAIL"}:
                    self.assertTrue(r["metrics"])
                    self.assertTrue(r["thresholds"])
                    self.assertTrue(r["location"])
                    self.assertEqual(r["thresholds"][0]["source_grade"], "INFERRED")
                    self.assertFalse(r["thresholds"][0]["gate_eligible"])
                    for th in r["thresholds"]:
                        self.assertIn("observed", th)
                        self.assertIn("value", th)
                        self.assertIn("source", th)
                        self.assertIn("source_entry", th)
                elif r["status"] == "BLOCKED":
                    prefix = r["reason"].split(":", 1)[0]
                    seen_blocked_prefixes.add(prefix)
                    self.assertIn(prefix, {
                        "PIN_AMBIGUOUS", "NO_REFERENCE_COPPER_FILL", "NO_TRACKS_ON_NET",
                    })
                    self.assertIsNone(r["metrics"])
                    if prefix == "PIN_AMBIGUOUS":
                        self.assertEqual(r["detail"].get("matches"), 2)
                if r["status"] == "FAIL":
                    seen_fail.add((row["task_id"], r["id"]))
        self.assertEqual(seen_fail, {
            ("solar-sensor", "C1"),
            ("vpp-maker", "P1"), ("vpp-maker", "X1"),
            ("sop-flash", "P1"),
            ("pico-rgb", "P1"),
            ("uni-s3", "P1"), ("uni-s3", "D1"), ("uni-s3", "C1"), ("uni-s3", "X1"),
            ("power-mon", "P1"),
            ("drum-io", "P1"), ("drum-io", "C1"), ("drum-io", "X1"),
            ("pressure-control", "C1"), ("pressure-control", "X1"),
        })
        self.assertEqual(seen_blocked_prefixes, {
            "PIN_AMBIGUOUS", "NO_REFERENCE_COPPER_FILL", "NO_TRACKS_ON_NET",
        })

    def test_pressure_control_is_fail_closed_not_fabricated(self) -> None:
        data = json.loads(SHADOW.read_text(encoding="utf-8"))
        row = next(t for t in data["tasks"] if t["task_id"] == "pressure-control")
        for r in row["report"]["rules"]:
            if r["id"] in {"A1", "P1"}:
                self.assertEqual(r["status"], "BLOCKED")
                self.assertEqual(r["reason"], "PIN_AMBIGUOUS:load:U5.2:2")
                self.assertIsNone(r["metrics"])
            if r["id"] == "R1":
                self.assertEqual(r["status"], "BLOCKED")
                self.assertTrue(r["reason"].startswith("NO_REFERENCE_COPPER_FILL:"))
                self.assertIsNone(r["metrics"])
        self.assertEqual(row["verifier_summary"]["blocked_by_spec_or_geometry"], 3)


class ContinuousMetricsTests(unittest.TestCase):
    def test_public_continuous_metrics_match_rerun_and_policy(self) -> None:
        data = json.loads(CONTINUOUS.read_text(encoding="utf-8"))
        self.assertEqual(data, json.loads(CONTINUOUS_RESULTS.read_text(encoding="utf-8")))
        self.assertEqual(data["schema"], "nutpcb.continuous-metrics/1")
        self.assertFalse(data["hard_gate"])
        self.assertEqual(data["judge_revision"], PUBLISHED_JUDGE_REVISION)
        self.assertFalse(any(f["hard_gate"] for f in data["fields"]))
        rerun = {t["id"]: t for t in json.loads(RERUN.read_text(encoding="utf-8"))["tasks"]}
        self.assertEqual(set(data["tasks"]), set(rerun))
        for tid, v in data["tasks"].items():
            row = rerun[tid]
            self.assertEqual(v["task_id"], tid)
            self.assertEqual(v["routed_sha256"], row["routed_sha256"])
            self.assertEqual(v["via_count"], row["vias"])
            self.assertAlmostEqual(v["total_trace_length_mm"], row["length_mm"], places=2)
            self.assertFalse(v["hard_gate"])
            self.assertIsInstance(v["track_count"], int)
            self.assertGreater(v["track_count"], 0)
            self.assertIsInstance(v["by_net"], dict)
            self.assertTrue(v["by_net"])
            # total/by_net are each rounded to 3 decimals; sum may differ by a few 1e-3 mm.
            self.assertAlmostEqual(
                sum(b["length_mm"] for b in v["by_net"].values()),
                v["total_trace_length_mm"], delta=0.02,
            )
            self.assertEqual(
                sum(b["via_count"] for b in v["by_net"].values()), v["via_count"],
            )
            self.assertEqual(
                sum(b["track_count"] for b in v["by_net"].values()), v["track_count"],
            )
            for b in v["by_net"].values():
                for key in ("length_mm", "via_count", "track_count"):
                    self.assertIn(key, b)

    def test_shadow_rows_carry_public_continuous_metrics(self) -> None:
        shadow = json.loads(SHADOW.read_text(encoding="utf-8"))
        cont = json.loads(CONTINUOUS.read_text(encoding="utf-8"))["tasks"]
        for row in shadow["tasks"]:
            tid = row["task_id"]
            cm = row["continuous_metrics"]
            routing = row["report"]["continuous_metrics"]["routing"]
            for key in ("via_count", "total_trace_length_mm", "track_count", "by_net", "hard_gate"):
                self.assertEqual(routing[key], cm[key], f"{tid}:{key}")
            self.assertEqual(cm["via_count"], cont[tid]["via_count"])
            self.assertEqual(cm["total_trace_length_mm"], cont[tid]["total_trace_length_mm"])
            self.assertFalse(cm["hard_gate"])
            self.assertEqual(cm["by_net"], cont[tid]["by_net"])


class S1HistoryTests(unittest.TestCase):
    def test_s1_historical_files_are_byte_identical(self) -> None:
        for rel, expected in S1_HISTORY_SHA256.items():
            digest = hashlib.sha256((ROOT / rel).read_bytes()).hexdigest()
            self.assertEqual(digest, expected, f"S1 historical file changed: {rel}")


class ShadowPageTests(unittest.TestCase):
    def test_standalone_shadow_page_exists_and_links_data(self) -> None:
        page = ROOT / "docs" / "s2-shadow.html"
        self.assertTrue(page.is_file())
        text = page.read_text(encoding="utf-8")
        self.assertIn("data/s2-shadow.json", text)
        self.assertIn("APPROXIMATE", text)
        self.assertIn("SHADOW", text)
        self.assertNotIn("leaderboard.html", text)
        for token in ("A1", "C1", "R1", "D1", "X1", "P1", "已实现", "待实现", "试运行", "硬门禁"):
            self.assertIn(token, text)


if __name__ == "__main__":
    unittest.main()
