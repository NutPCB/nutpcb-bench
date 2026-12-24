"""Contract/spec schema + four-state report tests for NutPCB v0.4.

Includes valid bundles for every source grade and adversarial rejections:
APPROXIMATE invariant, excluded_effects mandatory/non-empty, unsourced numbers,
source-pointer resolution, three-level threshold labelling, inferred never in a
hard gate / FROZEN_EVAL, duplicate JSON keys, NaN, dependency cycles, four-state
priority and verifier errors not scored as contestant zero.
"""
from __future__ import annotations

import copy
import json
import unittest

from openpcb.contract import (
    ContractError,
    aggregate_statuses,
    build_report,
    canonical_json_sha256,
    compare_with_interval,
    compile_contract,
    make_rule_result,
    margin_for,
    parse_json_strict,
    run_verifier,
)


def valid_bundle() -> dict:
    return {
        "physical": {
            "schema": "nutpcb.physical/1",
            "task": "demo4",
            "revision": 1,
            "scenario": "nominal",
            "qualification": "APPROXIMATE",
            "authority": "BENCHMARK_SCENARIO",
            "use": "SHADOW",
            "fab_tier": "economy",
            "fab_source": "FAB",
            "stackup": {
                "source": "ST",
                "layers": [
                    {"layer": "F.Cu", "copper_um": 35},
                    {"layer": "In1.Cu", "copper_um": 35},
                    {"layer": "In2.Cu", "copper_um": 35},
                    {"layer": "B.Cu", "copper_um": 35},
                ],
                "dielectrics": [
                    {"top": "F.Cu", "bottom": "In1.Cu", "h_mm": 0.2, "er": 4.1},
                    {"top": "In1.Cu", "bottom": "In2.Cu", "h_mm": 1.06, "er": 4.1},
                    {"top": "In2.Cu", "bottom": "B.Cu", "h_mm": 0.2, "er": 4.1},
                ],
                "references": [
                    {"signal_layer": "F.Cu", "plane_layer": "In1.Cu", "plane_net": "GND", "model": "outer_microstrip_v1"},
                    {"signal_layer": "B.Cu", "plane_layer": "In2.Cu", "plane_net": "GND", "model": "outer_microstrip_v1"},
                ],
                "via_plating_um": 20,
            },
            "operating_point": {
                "source": "OP", "load_a": 0.5, "edge_ns": 0.8, "copper_resistivity_ohm_m": 1.8e-08,
            },
            "included_effects": ["steady_ampacity_proxy", "dc_path"],
            "excluded_effects": ["thermal_field", "hardware_certification"],
            "required_rules": ["A1", "D1"],
            "rules_file": "s2-rules.json",
            "sources_file": "sources.json",
        },
        "sources": {
            "schema": "nutpcb.sources/1",
            "entries": {
                "FAB": {
                    "grade": "PROCESS", "revision": "172bc1c4d3f44321c0aba285cdbe02d60da74064",
                    "uri": "https://github.com/NutPCB/nutpcb-bench/blob/172bc1c4d3f44321c0aba285cdbe02d60da74064/data/frozen_bom_snapshot_v0.json",
                    "sha256": "15db78df2984d9bf69ce6f2300937e384e22b97c77100cfe265c5b851c590194",
                    "locator": "/fab_tiers/economy", "scope": "benchmark_fab_floor_only",
                },
                "ST": {"grade": "INFERRED", "revision": "demo-v1", "locator": "demo-v1/stack", "reason": "unconfirmed stackup"},
                "OP": {"grade": "INFERRED", "revision": "demo-v1", "locator": "demo-v1/load", "reason": "independent load"},
                "SRC_A1": {"grade": "INFERRED", "revision": "demo-v1", "locator": "demo-v1/A1", "reason": "uncalibrated"},
                "SRC_D1": {"grade": "MANUAL", "revision": "datasheet-rev-1",
                           "uri": "https://example.com/datasheet.pdf",
                           "sha256": "a" * 64, "locator": "table 4 p.9", "scope": "z_diff only"},
            },
        },
        "rules": {
            "schema": "nutpcb.rules/1", "task": "demo4", "scenario": "nominal",
            "rules": {
                "A1": {
                    "kind": "ampacity",
                    "selector": {"net": "VDD", "source_pin": "J1.1", "load_pin": "U1.1"},
                    "depends_on": [],
                    "limits": {"max_rise_c": {"value": 10, "source": "SRC_A1"}},
                },
                "D1": {
                    "kind": "differential_pair",
                    "selector": {"p": "D_P", "n": "D_N", "p_from": "U1.3", "p_to": "J2.1",
                                 "n_from": "U1.4", "n_to": "J2.2"},
                    "depends_on": ["A1"],
                    "limits": {
                        "max_skew_mm": {"value": 0.5, "source": "SRC_D1"},
                        "gap_min_mm": {"value": 0.15, "source": "SRC_D1"},
                        "gap_max_mm": {"value": 0.25, "source": "SRC_D1"},
                        "min_coupled_fraction": {"value": 0.8, "source": "SRC_D1"},
                        "z_diff_target_ohm": {"value": 100, "source": "SRC_D1"},
                        "z_diff_tol_pct": {"value": 10, "source": "SRC_D1"},
                    },
                },
            },
        },
    }


class ContractSchemaTests(unittest.TestCase):
    def test_valid_contract_compiles_with_public_inferred_share(self) -> None:
        compiled = compile_contract(valid_bundle())
        self.assertEqual(compiled["qualification"], "APPROXIMATE")
        self.assertEqual(compiled["use"], "SHADOW")
        self.assertEqual(compiled["threshold_grade_counts"], {"MANUAL": 6, "PROCESS": 0, "INFERRED": 1})
        self.assertEqual(compiled["inferred_threshold_share"], round(1 / 7, 6))
        self.assertEqual(compiled["inferred_rules"], ["A1"])
        self.assertEqual({x["grade"] for x in compiled["threshold_index"]}, {"MANUAL", "INFERRED"})

    def test_differential_pair_declarations_require_distinct_nets(self):
        bundle = valid_bundle()
        bundle["physical"]["differential_pairs"] = [{"p": "/USB_P", "n": "/USB_N"}]
        compile_contract(bundle)
        bundle["physical"]["differential_pairs"].append({"p": "/USB_N", "n": "/USB_P"})
        with self.assertRaisesRegex(ContractError, "one pair"):
            compile_contract(bundle)

    def test_power_branch_uses_max_drop_mv_limit(self) -> None:
        b = valid_bundle()
        b["physical"]["required_rules"] = ["P1"]
        b["physical"]["included_effects"] = ["dc_path"]
        b["physical"]["excluded_effects"] = ["thermal_field"]
        b["rules"]["rules"] = {
            "P1": {
                "kind": "power_branch",
                "selector": {"net": "VDD", "source_pin": "J1.1", "load_pin": "U1.1"},
                "depends_on": [],
                "limits": {
                    "max_drop_mv": {"value": 50, "source": "SRC_P1"},
                    "max_path_mm": {"value": 35, "source": "SRC_P1"},
                },
            }
        }
        b["sources"]["entries"]["SRC_P1"] = {
            "grade": "INFERRED", "revision": "demo-v1", "locator": "demo-v1/P1", "reason": "uncalibrated",
        }
        compiled = compile_contract(b)
        self.assertEqual(compiled["required_rules"], ["P1"])
        self.assertEqual([x["limit"] for x in compiled["threshold_index"]], ["max_drop_mv", "max_path_mm"])

    def test_schema_files_exist_and_parse(self) -> None:
        root = __import__("pathlib").Path(__file__).resolve().parent.parent / "schemas"
        for name in ("nutpcb-contract.schema.json", "physical-contract.schema.json",
                     "sources.schema.json", "s2-rules.schema.json", "report.schema.json"):
            data = json.loads((root / name).read_text(encoding="utf-8"))
            self.assertEqual(data["$schema"], "https://json-schema.org/draft/2020-12/schema")

    def test_qualification_must_be_approximate(self) -> None:
        b = valid_bundle(); b["physical"]["qualification"] = "EXACT"
        with self.assertRaisesRegex(ContractError, "APPROXIMATE"):
            compile_contract(b)

    def test_excluded_effects_required_nonempty_and_disjoint(self) -> None:
        b = valid_bundle(); b["physical"]["excluded_effects"] = []
        with self.assertRaisesRegex(ContractError, "excluded_effects"):
            compile_contract(b)
        b = valid_bundle(); b["physical"]["excluded_effects"] = ["dc_path"]
        with self.assertRaisesRegex(ContractError, "disjoint"):
            compile_contract(b)
        b = valid_bundle(); del b["physical"]["excluded_effects"]
        with self.assertRaises(ContractError):
            compile_contract(b)

    def test_missing_or_unknown_source_pointer_rejected(self) -> None:
        b = valid_bundle(); b["rules"]["rules"]["A1"]["limits"]["max_rise_c"]["source"] = "GUESSED"
        with self.assertRaisesRegex(ContractError, "unresolved source pointer"):
            compile_contract(b)
        b = valid_bundle(); del b["rules"]["rules"]["A1"]["limits"]["max_rise_c"]["source"]
        with self.assertRaises(ContractError):
            compile_contract(b)

    def test_unsourced_numeric_and_bad_grade_rejected(self) -> None:
        b = valid_bundle(); b["physical"]["stackup"]["source"] = "NOPE"
        with self.assertRaises(ContractError):
            compile_contract(b)
        b = valid_bundle(); b["sources"]["entries"]["ST"]["grade"] = "APPROXIMATE"
        with self.assertRaisesRegex(ContractError, "MANUAL, PROCESS or INFERRED"):
            compile_contract(b)
        b = valid_bundle(); b["physical"]["extra_numeric"] = 42
        with self.assertRaisesRegex(ContractError, "unexpected field"):
            compile_contract(b)
        b = valid_bundle(); b["sources"]["entries"]["SRC_D1"]["sha256"] = "XYZ"
        with self.assertRaises(ContractError):
            compile_contract(b)

    def test_inferred_cannot_claim_frozen_or_documented_gate(self) -> None:
        b = valid_bundle(); b["physical"]["use"] = "FROZEN_EVAL"
        with self.assertRaisesRegex(ContractError, "SHADOW"):
            compile_contract(b)
        b = valid_bundle(); b["physical"]["authority"] = "DOCUMENTED_REQUIREMENTS"
        with self.assertRaisesRegex(ContractError, "BENCHMARK_SCENARIO"):
            compile_contract(b)

    def test_rules_required_set_dependencies_and_cycles(self) -> None:
        b = valid_bundle(); b["physical"]["required_rules"] = ["A1"]
        with self.assertRaisesRegex(ContractError, "exactly equal"):
            compile_contract(b)
        b = valid_bundle(); b["rules"]["rules"]["A1"]["depends_on"] = ["MISSING"]
        with self.assertRaisesRegex(ContractError, "dangling"):
            compile_contract(b)
        b = valid_bundle(); b["rules"]["rules"]["A1"]["depends_on"] = ["D1"]
        with self.assertRaisesRegex(ContractError, "cycle"):
            compile_contract(b)
        b = valid_bundle(); b["rules"]["rules"]["D1"]["selector"]["n"] = "D_P"
        with self.assertRaisesRegex(ContractError, "same-net"):
            compile_contract(b)

    def test_duplicate_json_keys_and_nan_rejected_before_schema(self) -> None:
        with self.assertRaisesRegex(ContractError, "duplicate JSON key"):
            parse_json_strict('{"a":1,"a":2}')
        with self.assertRaisesRegex(ContractError, "non-finite"):
            parse_json_strict('{"a":NaN}')
        with self.assertRaisesRegex(ContractError, "non-finite"):
            parse_json_strict('{"a":Infinity}')

    def test_canonical_hash_stable(self) -> None:
        a, b = valid_bundle(), valid_bundle()
        b["physical"]["revision"] = 1
        self.assertEqual(canonical_json_sha256(a), canonical_json_sha256(b))


class FourStateReportTests(unittest.TestCase):
    def _rules(self):
        return [
            make_rule_result("A1", "PASS", metrics={"rise_c": 7}, reason="IN_RANGE", source_grade="PROCESS"),
            make_rule_result("C1", "FAIL", metrics={"loop_mm": 7}, reason="LOOP_TOO_LONG", source_grade="INFERRED", gate_eligible=False),
            make_rule_result("D1", "BLOCKED", reason="DEPENDENCY:R1", source_grade="INFERRED", gate_eligible=False),
        ]

    def test_priority_and_coverage(self) -> None:
        status, counts = aggregate_statuses(["PASS", "BLOCKED", "PASS"])
        self.assertEqual(status, "BLOCKED")
        self.assertEqual(counts, {"PASS": 2, "FAIL": 0, "BLOCKED": 1, "EVALUATOR_ERROR": 0})
        status, _ = aggregate_statuses(["FAIL", "EVALUATOR_ERROR", "BLOCKED"])
        self.assertEqual(status, "EVALUATOR_ERROR")
        status, _ = aggregate_statuses(["BLOCKED", "FAIL", "PASS"])
        self.assertEqual(status, "FAIL")
        self.assertEqual(aggregate_statuses(["PASS", "PASS"])[0], "PASS")

    def test_report_keeps_counts_and_coverage(self) -> None:
        rules = self._rules()
        rep = build_report(task="demo4", scenario="nominal", spec_sha256="a" * 64,
                           integrity="PASS", hard_gates="PASS", original_l3="INDETERMINATE",
                           rules=rules, required_ids=["A1", "C1", "D1"],
                           continuous_metrics={"worst_margin": -1})
        self.assertEqual(rep["qualification"], "APPROXIMATE")
        self.assertEqual(rep["s2_status"], "FAIL")
        self.assertEqual(rep["counts"], {"PASS": 1, "FAIL": 1, "BLOCKED": 1, "EVALUATOR_ERROR": 0})
        self.assertEqual((rep["required"], rep["evaluated"], rep["coverage_num"], rep["coverage_den"]), (3, 2, 2, 3))
        inferred = [r for r in rep["rules"] if r["source_grade"] == "INFERRED"]
        self.assertTrue(inferred and all(r["gate_eligible"] is False for r in inferred))

    def test_verifier_exception_is_evaluator_error_not_contestant_zero(self) -> None:
        def boom():
            raise RuntimeError("docker daemon unavailable")
        res = run_verifier("A1", boom, source_grade="PROCESS")
        self.assertEqual(res["status"], "EVALUATOR_ERROR")
        self.assertIn("VERIFIER_ERROR", res["reason"])
        self.assertNotEqual(res["status"], "FAIL")
        rep = build_report(task="t", scenario="s", spec_sha256="b" * 64, integrity="PASS",
                           hard_gates="PASS", original_l3="INDETERMINATE", rules=[res], required_ids=["A1"])
        self.assertEqual(rep["s2_status"], "EVALUATOR_ERROR")
        self.assertEqual(rep["counts"]["FAIL"], 0)
        self.assertEqual(rep["evaluated"], 0)  # ERROR is not counted as decided PASS/FAIL

    def test_integrity_blocked_reported_separately(self) -> None:
        rules = [make_rule_result("A1", "BLOCKED", reason="DEPENDENCY:INTEGRITY", source_grade="PROCESS")]
        rep = build_report(task="t", scenario="s", spec_sha256="c" * 64, integrity="BLOCKED",
                           hard_gates="BLOCKED", original_l3="INDETERMINATE", rules=rules, required_ids=["A1"])
        self.assertEqual(rep["integrity"], "BLOCKED")
        self.assertNotEqual(rep["counts"]["FAIL"], 1)

    def test_inferred_rule_can_never_be_gate_eligible(self) -> None:
        forced = make_rule_result("A1", "PASS", source_grade="INFERRED", gate_eligible=True)
        self.assertFalse(forced["gate_eligible"])
        def returns_eligible():
            return {"status": "PASS", "metrics": {"rise_c": 5}, "gate_eligible": True}
        guarded = run_verifier("A1", returns_eligible, source_grade="INFERRED")
        self.assertFalse(guarded["gate_eligible"])
        rep = build_report(task="t", scenario="s", spec_sha256="d" * 64, integrity="PASS",
                           hard_gates="FAIL", original_l3="INDETERMINATE",
                           rules=[make_rule_result("A1", "PASS", source_grade="INFERRED", gate_eligible=True)],
                           required_ids=["A1"])
        self.assertFalse(rep["rules"][0]["gate_eligible"])

    def test_margin_and_interval_classification(self) -> None:
        self.assertAlmostEqual(margin_for(5, 6, "<="), 1)
        self.assertAlmostEqual(margin_for(6, 5, ">="), 1)
        self.assertEqual(compare_with_interval(5.9, 6, "<=", uncertainty=0.2), "BLOCKED")
        self.assertEqual(compare_with_interval(5.5, 6, "<=", uncertainty=0.2), "PASS")
        self.assertEqual(compare_with_interval(6.5, 6, "<=", uncertainty=0.2), "FAIL")


if __name__ == "__main__":
    unittest.main()
