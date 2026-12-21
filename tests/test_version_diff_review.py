"""Offline checks for the unscored version-diff review pilot."""
from __future__ import annotations

from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from openpcb.version_diff import (
    SCHEMA_VERSION,
    load_json,
    materialize_task,
    read_git_blob,
    score_submission,
    validate_bank,
)

BANK = ROOT / "data" / "version_diff_review" / "tasks.json"
ORACLE = ROOT / "data" / "version_diff_review" / "oracle.json"


def perfect_submission(task, expected):
    return {
        "task_id": task["task_id"],
        "decision": expected["decision"],
        "findings": [
            {"id": finding["id"], "evidence": [finding["acceptable_evidence"][0]]}
            for finding in expected["findings"]
        ],
        "summary": "test oracle",
    }


class VersionDiffBankTests(unittest.TestCase):
    def setUp(self):
        self.bank = load_json(BANK)
        self.oracle = load_json(ORACLE)

    def test_bank_is_unscored_and_redlines_are_explicit(self):
        validate_bank(self.bank, self.oracle)
        self.assertEqual(self.bank["schema_version"], SCHEMA_VERSION)
        self.assertEqual(self.bank["pilot_status"], "UNSCORED_REVIEW_ONLY")
        self.assertIs(self.bank["ranked"], False)
        self.assertIs(self.bank["in_main_leaderboard"], False)
        self.assertIs(self.bank["redline_policy"]["auto_promoted"], False)
        self.assertEqual(self.bank["redline_policy"]["human_review_gate"], "REQUIRED")
        self.assertIs(self.bank["redline_policy"]["raw_third_party_boards_committed"], False)
        self.assertEqual(len(self.bank["tasks"]), 3)
        self.assertEqual(len({task["family"] for task in self.bank["tasks"]}), 3)
        self.assertFalse(list((ROOT / "data" / "version_diff_review").glob("*.kicad_pcb")))
        self.assertFalse(list((ROOT / "data" / "version_diff_review").glob("*.sch")))

    def test_olimex_license_and_native_pair_facts_are_not_laundered(self):
        by_id = {task["task_id"]: task for task in self.bank["tasks"]}
        olinuxino = by_id["olimex-a64-olinuxino-g1-to-h-intake-review"]
        teres = by_id["olimex-teres-main-b-to-c-intake-review"]
        expected_olinuxino = self.oracle["tasks"][olinuxino["task_id"]]
        expected_teres = self.oracle["tasks"][teres["task_id"]]
        self.assertEqual(expected_olinuxino["license"]["declared"], "CC-BY-SA-3.0-US")
        self.assertIs(expected_olinuxino["license"]["policy_eligible"], False)
        self.assertEqual(expected_teres["license"]["declared"], "Apache-2.0")
        self.assertIs(expected_teres["license"]["policy_eligible"], True)
        for task in (olinuxino, teres):
            expected = self.oracle["tasks"][task["task_id"]]
            self.assertNotIn("license", task["source"])
            self.assertEqual(expected["decision"], "REJECT")
            self.assertEqual(expected["file_inventory"]["native_kicad_schematic_count"], 0)
            self.assertIs(expected["file_inventory"]["native_pair_complete"], False)
            for revision in ("before", "after"):
                roles = {f["role"] for f in task["revisions"][revision]["files"]}
                self.assertIn("schematic_legacy", roles)
                self.assertNotIn("schematic", roles)
                self.assertIs(expected["measurements"][revision]["judge"]["l1_integrity_passed"], False)
                self.assertIs(expected["measurements"][revision]["judge"]["l2_fab_rules_passed"], False)
                self.assertEqual(expected["measurements"][revision]["judge"]["l3_electrical_proxy"], "INDETERMINATE")
                self.assertEqual(
                    expected["measurements"][revision]["judge"]["l4_hardware_spot_check"],
                    "NOT_EXECUTED_IN_V0_SIM_ONLY",
                )

    def test_stack_chan_admit_positive_is_not_laundered(self):
        task = next(task for task in self.bank["tasks"] if task["family"] == "stack-chan-m5-pantilt")
        expected = self.oracle["tasks"][task["task_id"]]
        self.assertEqual(expected["decision"], "ADMIT")
        self.assertEqual(expected["license"]["declared"], "Apache-2.0")
        self.assertIs(expected["license"]["policy_eligible"], True)
        self.assertIs(expected["file_inventory"]["native_pair_complete"], True)
        self.assertTrue(all(finding["severity"] == "INFO" for finding in expected["findings"]))
        for revision in ("before", "after"):
            roles = {f["role"] for f in task["revisions"][revision]["files"]}
            self.assertEqual(roles, {"pcb", "schematic", "project"})
            judge = expected["measurements"][revision]["judge"]
            self.assertIs(judge["l1_integrity_passed"], True)
            self.assertIs(judge["l2_fab_rules_passed"], True)
            self.assertIs(judge["kicad_raw_drc_passed"], True)
            self.assertEqual(judge["drc_error_count"], 0)
            self.assertEqual(judge["drc_unconnected_count"], 0)
            self.assertEqual(judge["schematic_parity_error_count"], 0)
            self.assertIs(judge["fine_tier_hard_gates_passed"], True)
            self.assertEqual(judge["l3_electrical_proxy"], "INDETERMINATE")
            self.assertEqual(judge["l4_hardware_spot_check"], "NOT_EXECUTED_IN_V0_SIM_ONLY")
        self.assertNotIn("Upgrade to KiCad 7", json.dumps(task))
        self.assertNotIn("Improve power function", json.dumps(task))

    def test_stack_chan_measurements_are_bound_to_the_selected_pair(self):
        task = next(task for task in self.bank["tasks"] if task["family"] == "stack-chan-m5-pantilt")
        expected = self.oracle["tasks"][task["task_id"]]
        after_pcb = next(f for f in task["revisions"]["after"]["files"] if f["role"] == "pcb")
        self.assertEqual(after_pcb["sha256"], "2059ce25ac7e0972d3907a07f5201415b804960102a808edb14287b77bfe6eac")
        geometry_fields = (
            "footprint_count", "pad_count", "track_count", "via_count", "zone_count", "routable_net_count",
        )
        expected_geometry = {
            "before": (38, 147, 302, 105, 2, 39),
            "after": (38, 145, 285, 114, 2, 40),
        }
        for revision, values in expected_geometry.items():
            self.assertEqual(
                tuple(expected["measurements"][revision]["geometry"][field] for field in geometry_fields),
                values,
            )
        for field in geometry_fields:
            self.assertEqual(
                expected["diff_summary"]["geometry_delta"][field],
                expected["measurements"]["after"]["geometry"][field]
                - expected["measurements"]["before"]["geometry"][field],
            )
        self.assertEqual(expected["measurements"]["after"]["judge"]["drc_canonical_hash"], "f54a07fbf5ae35ab")
        self.assertEqual(expected["measurements"]["after"]["judge"]["drc_warning_count"], 47)

    def test_rev_c_regression_is_recorded(self):
        expected = self.oracle["tasks"]["olimex-teres-main-b-to-c-intake-review"]
        before = expected["measurements"]["before"]["judge"]
        after = expected["measurements"]["after"]["judge"]
        self.assertEqual(before["drc_unconnected_count"], 0)
        self.assertEqual(after["drc_unconnected_count"], 187)
        self.assertEqual(after["drc_error_count"] - before["drc_error_count"], 40)

    def test_ranked_or_auto_promoted_bank_is_rejected(self):
        for mutate in (
            lambda bank: bank.update(ranked=True),
            lambda bank: bank.update(in_main_leaderboard=True),
            lambda bank: bank["redline_policy"].update(auto_promoted=True),
        ):
            bank = deepcopy(self.bank)
            mutate(bank)
            with self.assertRaises(ValueError):
                validate_bank(bank, self.oracle)

    def test_duplicate_family_and_non_allowlisted_eligible_license_are_rejected(self):
        bank = deepcopy(self.bank)
        bank["tasks"][1]["family"] = bank["tasks"][0]["family"]
        with self.assertRaisesRegex(ValueError, "Duplicate independent family"):
            validate_bank(bank, self.oracle)
        oracle = deepcopy(self.oracle)
        oracle["tasks"]["olimex-a64-olinuxino-g1-to-h-intake-review"]["license"]["policy_eligible"] = True
        with self.assertRaisesRegex(ValueError, "non-allowlisted"):
            validate_bank(self.bank, oracle)

    def test_public_tasks_do_not_leak_license_assessments_or_answer_spoilers(self):
        public_text = json.dumps(self.bank, ensure_ascii=False)
        for forbidden in ("CC-BY-SA-3.0-US", "Apache-2.0", "policy_eligible", "policy_reason"):
            self.assertNotIn(forbidden, public_text)
        for task in self.bank["tasks"]:
            self.assertNotIn("license", task["source"])
            prompt_checks = " ".join([task["prompt"], *task["review_checks"]]).lower()
            for forbidden in ("passing", "legacy", "regression", "187", "zero .kicad_sch"):
                self.assertNotIn(forbidden, prompt_checks)

    def test_public_source_license_assessment_is_rejected(self):
        bank = deepcopy(self.bank)
        bank["tasks"][0]["source"]["license"] = deepcopy(
            self.oracle["tasks"][bank["tasks"][0]["task_id"]]["license"]
        )
        with self.assertRaisesRegex(ValueError, "keep them in the oracle"):
            validate_bank(bank, self.oracle)

    def test_decision_severity_consistency_is_enforced(self):
        task = next(task for task in self.bank["tasks"] if task["family"] == "stack-chan-m5-pantilt")
        oracle = deepcopy(self.oracle)
        oracle["tasks"][task["task_id"]]["findings"][0]["severity"] = "BLOCKER"
        with self.assertRaisesRegex(ValueError, "ADMIT findings must not contain a BLOCKER"):
            validate_bank(self.bank, oracle)
        oracle = deepcopy(self.oracle)
        oracle["tasks"]["olimex-teres-main-b-to-c-intake-review"]["findings"] = [
            finding for finding in oracle["tasks"]["olimex-teres-main-b-to-c-intake-review"]["findings"]
            if finding["severity"] != "BLOCKER"
        ]
        with self.assertRaisesRegex(ValueError, "HOLD/REJECT findings must include at least one BLOCKER"):
            validate_bank(self.bank, oracle)

    def test_oracle_must_cover_exactly_the_public_tasks(self):
        oracle = deepcopy(self.oracle)
        oracle["tasks"].pop(next(iter(oracle["tasks"])))
        with self.assertRaisesRegex(ValueError, "match the public bank"):
            validate_bank(self.bank, oracle)


class VersionDiffScorerTests(unittest.TestCase):
    def setUp(self):
        self.bank = load_json(BANK)
        self.oracle = load_json(ORACLE)

    def test_perfect_submissions_score_their_dynamic_maximum(self):
        for task in self.bank["tasks"]:
            expected = self.oracle["tasks"][task["task_id"]]
            result = score_submission(task, expected, perfect_submission(task, expected))
            blockers = sum(finding["severity"] == "BLOCKER" for finding in expected["findings"])
            infos = sum(finding["severity"] == "INFO" for finding in expected["findings"])
            self.assertEqual(result["max_score"], 45 + 15 * blockers + 5 * infos)
            self.assertEqual(result["score"], result["max_score"])
            self.assertTrue(result["passed"])

    def test_admit_positive_requires_every_info_finding(self):
        task = next(task for task in self.bank["tasks"] if task["family"] == "stack-chan-m5-pantilt")
        expected = self.oracle["tasks"][task["task_id"]]
        result = score_submission(task, expected, perfect_submission(task, expected))
        self.assertEqual(result["max_score"], 75)
        self.assertEqual(result["score"], 75)
        missing = perfect_submission(task, expected)
        missing["findings"].pop()
        result = score_submission(task, expected, missing)
        self.assertEqual(result["score"], 70)
        self.assertFalse(result["passed"])

    def test_wrong_decision_missing_blocker_or_unsupported_finding_cannot_pass(self):
        task = self.bank["tasks"][0]
        expected = self.oracle["tasks"][task["task_id"]]
        wrong_decision = perfect_submission(task, expected)
        wrong_decision["decision"] = "ADMIT"
        self.assertFalse(score_submission(task, expected, wrong_decision)["passed"])

        missing = perfect_submission(task, expected)
        missing["findings"] = missing["findings"][1:]
        self.assertFalse(score_submission(task, expected, missing)["passed"])

        unsupported = perfect_submission(task, expected)
        unsupported["findings"].append({"id": "INVENTED", "evidence": ["diff_summary"]})
        result = score_submission(task, expected, unsupported)
        self.assertFalse(result["passed"])
        self.assertEqual(result["unsupported_findings"], ["INVENTED"])

    def test_known_but_unacceptable_evidence_cannot_pass(self):
        task = self.bank["tasks"][0]
        expected = self.oracle["tasks"][task["task_id"]]
        submission = perfect_submission(task, expected)
        submission["findings"][0]["evidence"] = ["diff_summary"]
        result = score_submission(task, expected, submission)
        self.assertFalse(result["passed"])
        self.assertFalse(result["findings"][0]["evidence_accepted"])

    def test_duplicate_findings_and_unknown_evidence_fail_closed(self):
        task = self.bank["tasks"][0]
        expected = self.oracle["tasks"][task["task_id"]]
        duplicate = perfect_submission(task, expected)
        duplicate["findings"].append(deepcopy(duplicate["findings"][0]))
        with self.assertRaisesRegex(ValueError, "Duplicate submitted finding"):
            score_submission(task, expected, duplicate)
        unknown = perfect_submission(task, expected)
        unknown["findings"][0]["evidence"] = ["not_in_evidence_catalog"]
        with self.assertRaisesRegex(ValueError, "unknown evidence"):
            score_submission(task, expected, unknown)


class VersionDiffMaterializationTests(unittest.TestCase):
    def setUp(self):
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.repo = self.root / "upstream"
        self.repo.mkdir()
        subprocess.run(["git", "init", "-q", str(self.repo)], check=True)
        subprocess.run(["git", "-C", str(self.repo), "config", "user.email", "test@example.invalid"], check=True)
        subprocess.run(["git", "-C", str(self.repo), "config", "user.name", "Test"], check=True)
        (self.repo / "before.kicad_pcb").write_text("(kicad_pcb before)\n", encoding="utf-8")
        (self.repo / "after.kicad_pcb").write_text("(kicad_pcb after)\n", encoding="utf-8")
        (self.repo / "LICENSE").write_text("MIT test fixture\n", encoding="utf-8")
        subprocess.run(["git", "-C", str(self.repo), "add", "."], check=True)
        subprocess.run(["git", "-C", str(self.repo), "commit", "-qm", "fixture"], check=True)
        self.commit = subprocess.run(
            ["git", "-C", str(self.repo), "rev-parse", "HEAD"],
            check=True,
            capture_output=True,
            text=True,
        ).stdout.strip()
        self.task = {
            "task_id": "fixture",
            "task_version": "task-v0.1.0",
            "source": {
                "repository": "test/fixture",
                "commit": self.commit,
                "evidence": [{
                    "id": "license",
                    "path": "LICENSE",
                    "sha256": sha256((self.repo / "LICENSE").read_bytes()).hexdigest(),
                }],
            },
            "revisions": {
                "before": {
                    "label": "before",
                    "commit": self.commit,
                    "files": [{
                        "id": "before_pcb",
                        "role": "pcb",
                        "path": "before.kicad_pcb",
                        "sha256": sha256((self.repo / "before.kicad_pcb").read_bytes()).hexdigest(),
                    }],
                },
                "after": {
                    "label": "after",
                    "commit": self.commit,
                    "files": [{
                        "id": "after_pcb",
                        "role": "pcb",
                        "path": "after.kicad_pcb",
                        "sha256": sha256((self.repo / "after.kicad_pcb").read_bytes()).hexdigest(),
                    }],
                },
            },
        }

    def test_git_blob_is_immutable_and_paths_are_safe(self):
        self.assertEqual(read_git_blob(self.repo, self.commit, "before.kicad_pcb"), b"(kicad_pcb before)\n")
        (self.repo / "before.kicad_pcb").write_text("changed checkout\n", encoding="utf-8")
        self.assertEqual(read_git_blob(self.repo, self.commit, "before.kicad_pcb"), b"(kicad_pcb before)\n")
        for path in ("../before.kicad_pcb", "/etc/passwd", "a\\b.kicad_pcb"):
            with self.assertRaises(ValueError):
                read_git_blob(self.repo, self.commit, path)
        with self.assertRaises(ValueError):
            read_git_blob(self.repo, "main", "before.kicad_pcb")

    def test_materialize_verifies_hashes_and_omits_oracle(self):
        output = self.root / "materialized"
        manifest = materialize_task(self.task, self.repo, output, repo_root=self.root / "repo-root")
        self.assertEqual(len(manifest["files"]), 3)
        self.assertIs(manifest["oracle_included"], False)
        self.assertFalse((output / "oracle.json").exists())
        for row in manifest["files"]:
            self.assertEqual(sha256((output / row["local_path"]).read_bytes()).hexdigest(), row["sha256"])

    def test_hash_mismatch_leaves_no_partial_output(self):
        task = deepcopy(self.task)
        task["revisions"]["after"]["files"][0]["sha256"] = "0" * 64
        output = self.root / "bad"
        with self.assertRaisesRegex(ValueError, "SHA-256 mismatch"):
            materialize_task(task, self.repo, output, repo_root=self.root / "repo-root")
        self.assertFalse(output.exists())

    def test_tracked_output_and_nonempty_reuse_are_rejected(self):
        repo_root = self.root / "repo-root"
        repo_root.mkdir()
        with self.assertRaisesRegex(ValueError, "data/samples"):
            materialize_task(self.task, self.repo, repo_root / "raw", repo_root=repo_root)
        output = self.root / "existing"
        output.mkdir()
        (output / "keep").write_text("keep", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "non-empty"):
            materialize_task(self.task, self.repo, output, repo_root=repo_root)
        self.assertEqual((output / "keep").read_text(encoding="utf-8"), "keep")


if __name__ == "__main__":
    unittest.main()
