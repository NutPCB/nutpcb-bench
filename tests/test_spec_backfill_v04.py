"""Backfill spec + S2 SHADOW observation leaderboard tests (v0.4)."""
from __future__ import annotations

import hashlib
import json
import unittest
from pathlib import Path

from openpcb.contract import compile_contract, load_bundle
from openpcb.versions import JUDGE_V04_VERSION

ROOT = Path(__file__).resolve().parent.parent
SPEC_ROOT = ROOT / "specs" / "s2-shadow-v1"
CATALOG = ROOT / "docs" / "data" / "routing-tasks.json"
SHADOW = ROOT / "docs" / "data" / "s2-shadow.json"
SHADOW_RESULTS = ROOT / "results" / "v0.4" / "s2-shadow-leaderboard.json"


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
        self.assertEqual(data["judge_revision"], JUDGE_V04_VERSION)
        summary = data["summary"]
        self.assertEqual(summary["n_tasks"], 9)
        self.assertEqual(summary["threshold_total"], 51)
        self.assertEqual(summary["threshold_grade_counts"]["INFERRED"], 51)
        self.assertEqual(summary["inferred_threshold_share_weighted"], 1.0)
        self.assertEqual(summary["s2_evaluated"], 0)
        self.assertEqual(summary["rule_status_counts"]["BLOCKED"], 28)
        self.assertFalse(summary["all_inferred_gate_eligible"])
        self.assertEqual(summary["s2_coverage"], {"num": 0, "den": 28})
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
            self.assertEqual(report["evaluated"], 0)
            for r in report["rules"]:
                self.assertEqual(r["status"], "BLOCKED")
                self.assertFalse(r["gate_eligible"])
                self.assertIsNone(r["metrics"])


class ShadowPageTests(unittest.TestCase):
    def test_standalone_shadow_page_exists_and_links_data(self) -> None:
        page = ROOT / "docs" / "s2-shadow.html"
        self.assertTrue(page.is_file())
        text = page.read_text(encoding="utf-8")
        self.assertIn("data/s2-shadow.json", text)
        self.assertIn("APPROXIMATE", text)
        self.assertIn("SHADOW", text)
        self.assertNotIn("leaderboard.html", text)


if __name__ == "__main__":
    unittest.main()
