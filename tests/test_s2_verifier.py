"""S2 SHADOW verifier tests: A1 ampacity, P1 power-branch DC drop, fail-closed behaviour.

Acceptance coverage:
  * good routed board does not false-positive (A1/P1 PASS, INFERRED, not gate-eligible);
  * fault injection detects a thin current-carrying trace (A1 FAIL) and a long supply
    branch (P1 FAIL);
  * rigid-transform and segment-subdivision invariance;
  * determinism across repeated runs;
  * missing spec / ambiguous selector / malformed stackup fail closed as BLOCKED or a
    contract error (never PASS and never a contestant zero);
  * pending rule kinds (C1/R1/D1/X1) remain honestly BLOCKED;
  * public continuous metrics agree with the judge geometry pass.
"""
from __future__ import annotations

import copy
import hashlib
import json
import math
import unittest
from functools import lru_cache
from pathlib import Path

from openpcb.contract import ContractError, compile_contract
from openpcb.judge import _compute_routing_metrics
from openpcb.kicad_runner import inspect_board_pcbnew
from openpcb.s2_verifier import (
    IMPLEMENTED_KINDS,
    PENDING_KINDS,
    S2_VERIFIER_VERSION,
    SpecGap,
    evaluate_s2,
    load_spec_bundle,
    summarize_rules,
)

ROOT = Path(__file__).resolve().parent.parent
SPEC_ROOT = ROOT / "specs" / "s2-shadow-v1"
RERUN = ROOT / "results" / "v0.4" / "freerouting_rerun.json"
CONTINUOUS = ROOT / "docs" / "data" / "continuous-metrics.json"
GOOD_TASK = "temperature-display"


@lru_cache(maxsize=1)
def _rerun_rows() -> dict[str, dict]:
    data = json.loads(RERUN.read_text(encoding="utf-8"))
    return {t["id"]: t for t in data["tasks"]}


def _find_board(task_id: str) -> Path:
    sha = _rerun_rows()[task_id]["routed_sha256"]
    for path in sorted((ROOT / "data" / "samples" / "v04_rerun").rglob("*.kicad_pcb")):
        if "scored" not in path.parts:
            continue
        if hashlib.sha256(path.read_bytes()).hexdigest() == sha:
            return path
    raise AssertionError(f"routed board for {task_id} not found (sha {sha})")


@lru_cache(maxsize=4)
def _geometry(task_id: str) -> dict:
    return inspect_board_pcbnew(_find_board(task_id))


def _bundle(task_id: str) -> tuple[dict, dict]:
    return load_spec_bundle(SPEC_ROOT / task_id)


def _by_id(rules: list[dict]) -> dict[str, dict]:
    return {r["id"]: r for r in rules}


def _select_net(rule: dict) -> str:
    return rule["selector"]["net"]


def _thin_trace(geom: dict, net: str, width_mm: float = 0.05) -> dict:
    out = copy.deepcopy(geom)
    for tr in out["tracks"]:
        if tr.get("net_name") == net:
            tr["width_mm"] = width_mm
    return out


def _scale_geometry(geom: dict, factor: float = 20.0) -> dict:
    out = copy.deepcopy(geom)
    for pad in out["pads"]:
        pad["x_mm"] = float(pad["x_mm"]) * factor
        pad["y_mm"] = float(pad["y_mm"]) * factor
    for tr in out["tracks"]:
        for key in ("x1", "y1", "x2", "y2"):
            tr[key] = float(tr[key]) * factor
        if tr.get("length_mm") is not None:
            tr["length_mm"] = float(tr["length_mm"]) * factor
    for via in out.get("vias") or []:
        via["x_mm"] = float(via["x_mm"]) * factor
        via["y_mm"] = float(via["y_mm"]) * factor
        if via.get("span_mm") is not None:
            via["span_mm"] = float(via["span_mm"]) * factor
    return out


def _rigid_transform(geom: dict) -> dict:
    """Rotate 90 deg CCW (KiCad Y-down convention handled identically for x/y) then translate."""

    def tf(x: float, y: float) -> tuple[float, float]:
        return (-float(y) + 137.25, float(x) - 48.5)

    out = copy.deepcopy(geom)
    for pad in out["pads"]:
        pad["x_mm"], pad["y_mm"] = tf(pad["x_mm"], pad["y_mm"])
        pad["orientation_deg"] = float(pad.get("orientation_deg", 0.0) or 0.0) + 90.0
    for tr in out["tracks"]:
        tr["x1"], tr["y1"] = tf(tr["x1"], tr["y1"])
        tr["x2"], tr["y2"] = tf(tr["x2"], tr["y2"])
    for via in out.get("vias") or []:
        via["x_mm"], via["y_mm"] = tf(via["x_mm"], via["y_mm"])
    return out


def _split_first_track(geom: dict, net: str, target: dict | None = None) -> dict:
    out = copy.deepcopy(geom)
    for i, tr in enumerate(out["tracks"]):
        if tr.get("net_name") != net:
            continue
        if target is not None:
            if not (
                str(tr.get("layer")) == str(target.get("layer"))
                and abs(float(tr["x1"]) - float(target["x1"])) < 1e-6
                and abs(float(tr["y1"]) - float(target["y1"])) < 1e-6
                and abs(float(tr["x2"]) - float(target["x2"])) < 1e-6
                and abs(float(tr["y2"]) - float(target["y2"])) < 1e-6
            ):
                continue
        x1, y1, x2, y2 = (float(tr[k]) for k in ("x1", "y1", "x2", "y2"))
        mx, my = (x1 + x2) / 2.0, (y1 + y2) / 2.0
        first = dict(tr)
        second = dict(tr)
        first["x2"], first["y2"] = mx, my
        first["length_mm"] = math.hypot(mx - x1, my - y1)
        second["x1"], second["y1"] = mx, my
        second["length_mm"] = math.hypot(x2 - mx, y2 - my)
        out["tracks"][i:i + 1] = [first, second]
        return out
    raise AssertionError(f"no track on net {net}")


class S2VerifierGoodBoardTests(unittest.TestCase):
    def test_good_board_passes_without_false_positive_and_is_shadow_only(self) -> None:
        geom = _geometry(GOOD_TASK)
        bundle, compiled = _bundle(GOOD_TASK)
        rules = _by_id(evaluate_s2(geom, bundle, compiled))
        for rid in ("A1", "P1"):
            r = rules[rid]
            self.assertEqual(r["status"], "PASS", f"{rid}: {r['reason']}")
            self.assertEqual(r["reason"], "IN_RANGE")
            self.assertEqual(r["implementation"], "IMPLEMENTED")
            self.assertEqual(r["method"], IMPLEMENTED_KINDS[r["kind"]])
            self.assertEqual(r["verifier_version"], S2_VERIFIER_VERSION)
            self.assertEqual(r["source_grade"], "INFERRED")
            self.assertFalse(r["gate_eligible"])
            self.assertEqual(r["use"], "SHADOW")
            self.assertEqual(r["qualification"], "APPROXIMATE")
            self.assertTrue(r["metrics"])
            self.assertTrue(r["thresholds"])
            self.assertTrue(r["location"])
            self.assertEqual(r["location"]["net"], bundle["rules"]["rules"][rid]["selector"]["net"])
            for th in r["thresholds"]:
                self.assertTrue(th["passed"])
                self.assertLessEqual(th["observed"], th["value"])
                self.assertEqual(th["source_grade"], "INFERRED")
                self.assertFalse(th["gate_eligible"])
                self.assertTrue(th["source"])
                self.assertIn("locator", th["source_entry"])
        self.assertAlmostEqual(rules["A1"]["thresholds"][0]["value"], 10.0)
        self.assertEqual(rules["P1"]["thresholds"][0]["limit"], "max_drop_mv")
        self.assertEqual(rules["P1"]["thresholds"][1]["limit"], "max_path_mm")
        # No rule may ever be gate-eligible in this INFERRED SHADOW cohort.
        self.assertTrue(all(not r["gate_eligible"] for r in rules.values()))
        self.assertEqual(rules["R1"]["status"], "BLOCKED")
        self.assertEqual(rules["R1"]["implementation"], "PENDING")
        self.assertTrue(rules["R1"]["reason"].startswith("S2_VERIFIER_NOT_IMPLEMENTED:"))

    def test_summary_reports_real_coverage(self) -> None:
        geom = _geometry(GOOD_TASK)
        bundle, compiled = _bundle(GOOD_TASK)
        s = summarize_rules(evaluate_s2(geom, bundle, compiled), required_ids=compiled["required_rules"])
        self.assertEqual(s["required"], 3)
        self.assertEqual(s["evaluated"], 2)
        self.assertEqual(s["implemented_rules"], 2)
        self.assertEqual(s["pending_rules"], 1)
        self.assertEqual(s["coverage"], {"num": 2, "den": 3})
        self.assertEqual(set(s["by_kind"]), {"ampacity", "power_branch", "return_reference"})
        self.assertEqual(s["by_kind"]["return_reference"]["implementation"], "PENDING")


class S2VerifierFaultInjectionTests(unittest.TestCase):
    def test_thin_trace_fault_is_detected_by_ampacity(self) -> None:
        bundle, compiled = _bundle(GOOD_TASK)
        geom = _geometry(GOOD_TASK)
        a1 = bundle["rules"]["rules"]["A1"]
        net = _select_net(a1)
        base = _by_id(evaluate_s2(geom, bundle, compiled))
        self.assertEqual(base["A1"]["status"], "PASS")
        thin = _thin_trace(geom, net, width_mm=0.05)
        rules = _by_id(evaluate_s2(thin, bundle, compiled))
        r = rules["A1"]
        self.assertEqual(r["status"], "FAIL")
        self.assertEqual(r["reason"], "AMPACITY_RISE_EXCEEDED")
        self.assertFalse(r["gate_eligible"])
        th = r["thresholds"][0]
        self.assertEqual(th["limit"], "max_rise_c")
        self.assertGreater(th["observed"], th["value"])
        self.assertEqual(th["value"], 10.0)
        self.assertFalse(th["passed"])
        self.assertEqual(th["source_grade"], "INFERRED")
        self.assertGreater(r["metrics"]["rise_c"], base["A1"]["metrics"]["rise_c"] * 5)
        self.assertEqual(r["location"]["bottleneck"]["width_mm"], 0.05)
        self.assertEqual(r["metrics"]["segment_count"], len(r["location"]["segments"]))
        self.assertTrue(r["location"]["segments"])
        # P1 may also worsen because R rises, but A1 must fail on its own threshold.
        self.assertEqual(rules["A1"]["status"], "FAIL")

    def test_long_branch_fault_is_detected_by_power_branch(self) -> None:
        bundle, compiled = _bundle(GOOD_TASK)
        geom = _geometry(GOOD_TASK)
        long_geom = _scale_geometry(geom, 20.0)
        rules = _by_id(evaluate_s2(long_geom, bundle, compiled))
        r = rules["P1"]
        self.assertEqual(r["status"], "FAIL")
        self.assertEqual(r["reason"], "DROP_AND_PATH_EXCEEDED")
        self.assertFalse(r["gate_eligible"])
        ths = {t["limit"]: t for t in r["thresholds"]}
        self.assertEqual(set(ths), {"max_drop_mv", "max_path_mm"})
        self.assertGreater(ths["max_drop_mv"]["observed"], ths["max_drop_mv"]["value"])
        self.assertGreater(ths["max_path_mm"]["observed"], ths["max_path_mm"]["value"])
        self.assertFalse(ths["max_drop_mv"]["passed"])
        self.assertFalse(ths["max_path_mm"]["passed"])
        self.assertEqual(r["metrics"]["track_count"], len(r["location"]["segments"]))
        self.assertTrue(r["location"]["vias"] is not None)
        self.assertIsNotNone(r["location"]["worst_edge"])
        self.assertAlmostEqual(r["metrics"]["path_mm"], r["thresholds"][1]["observed"])
        # Ampacity does not depend on trace length: A1 stays PASS.
        self.assertEqual(rules["A1"]["status"], "PASS")

    def test_selector_ambiguity_fails_closed_blocked(self) -> None:
        bundle, compiled = _bundle("pressure-control")
        geom = _geometry("pressure-control")
        rules = _by_id(evaluate_s2(geom, bundle, compiled))
        for rid in ("A1", "P1"):
            r = rules[rid]
            self.assertEqual(r["status"], "BLOCKED")
            self.assertTrue(r["reason"].startswith("PIN_AMBIGUOUS:load:U5.2:"))
            self.assertIsNone(r["metrics"])
            self.assertEqual(r["thresholds"], [])
            self.assertIsNone(r["location"])
            self.assertFalse(r["gate_eligible"])
            self.assertEqual(r["detail"]["matches"], 2)
            self.assertEqual(len(r["detail"]["candidates"]), 2)


class S2VerifierInvarianceTests(unittest.TestCase):
    def test_rigid_transform_invariance(self) -> None:
        geom = _geometry(GOOD_TASK)
        bundle, compiled = _bundle(GOOD_TASK)
        base = _by_id(evaluate_s2(geom, bundle, compiled))
        moved = _by_id(evaluate_s2(_rigid_transform(geom), bundle, compiled))
        for rid in ("A1", "P1"):
            self.assertEqual(base[rid]["status"], moved[rid]["status"], rid)
            self.assertEqual(base[rid]["reason"], moved[rid]["reason"], rid)
            for key in base[rid]["metrics"]:
                b, m = base[rid]["metrics"][key], moved[rid]["metrics"][key]
                if isinstance(b, (int, float)) and isinstance(m, (int, float)):
                    self.assertAlmostEqual(float(b), float(m), places=6, msg=f"{rid}.{key}")
            self.assertEqual(len(base[rid]["location"]["segments"]), len(moved[rid]["location"]["segments"]))
        self.assertAlmostEqual(
            base["P1"]["metrics"]["drop_mv"], moved["P1"]["metrics"]["drop_mv"], places=6,
        )

    def test_segment_subdivision_invariance(self) -> None:
        geom = _geometry(GOOD_TASK)
        bundle, compiled = _bundle(GOOD_TASK)
        net = _select_net(bundle["rules"]["rules"]["A1"])
        base = _by_id(evaluate_s2(geom, bundle, compiled))
        target = next(seg for seg in base["P1"]["location"]["segments"] if seg.get("kind", "track") == "track")
        split = _by_id(evaluate_s2(_split_first_track(geom, net, target), bundle, compiled))
        self.assertEqual(base["A1"]["status"], split["A1"]["status"])
        self.assertEqual(base["P1"]["status"], split["P1"]["status"])
        self.assertAlmostEqual(base["A1"]["metrics"]["rise_c"], split["A1"]["metrics"]["rise_c"], places=9)
        self.assertAlmostEqual(base["P1"]["metrics"]["drop_mv"], split["P1"]["metrics"]["drop_mv"], places=9)
        self.assertAlmostEqual(base["P1"]["metrics"]["path_mm"], split["P1"]["metrics"]["path_mm"], places=9)
        self.assertEqual(split["P1"]["metrics"]["track_count"], base["P1"]["metrics"]["track_count"] + 1)

    def test_determinism_repeated_runs_are_byte_identical(self) -> None:
        geom = _geometry(GOOD_TASK)
        b1, c1 = _bundle(GOOD_TASK)
        b2, c2 = _bundle(GOOD_TASK)
        r1 = evaluate_s2(copy.deepcopy(geom), b1, c1)
        r2 = evaluate_s2(copy.deepcopy(geom), b2, c2)
        self.assertEqual(
            json.dumps(r1, sort_keys=True, separators=(",", ":")),
            json.dumps(r2, sort_keys=True, separators=(",", ":")),
        )


class S2VerifierFailClosedTests(unittest.TestCase):
    def test_missing_spec_directory_raises(self) -> None:
        with self.assertRaises(FileNotFoundError):
            load_spec_bundle(ROOT / "specs" / "does-not-exist")

    def test_missing_limit_or_source_is_rejected_by_contract_compiler(self) -> None:
        bundle, _ = _bundle(GOOD_TASK)
        b1 = copy.deepcopy(bundle)
        del b1["rules"]["rules"]["A1"]["limits"]["max_rise_c"]
        with self.assertRaises(ContractError):
            compile_contract(b1)
        b2 = copy.deepcopy(bundle)
        b2["sources"]["entries"].pop("LIM_A1")
        with self.assertRaises(ContractError):
            compile_contract(b2)
        b3 = copy.deepcopy(bundle)
        b3["physical"]["use"] = "FROZEN_EVAL"
        with self.assertRaises(ContractError):
            compile_contract(b3)

    def test_rule_level_missing_limit_fails_closed_blocked(self) -> None:
        geom = _geometry(GOOD_TASK)
        bundle, compiled = _bundle(GOOD_TASK)
        b = copy.deepcopy(bundle)
        del b["rules"]["rules"]["A1"]["limits"]["max_rise_c"]
        rules = _by_id(evaluate_s2(geom, b, compiled))
        self.assertEqual(rules["A1"]["status"], "BLOCKED")
        self.assertEqual(rules["A1"]["reason"], "SPEC_MISSING_LIMIT:max_rise_c")
        self.assertIsNone(rules["A1"]["metrics"])
        self.assertFalse(rules["A1"]["gate_eligible"])
        # P1 is unaffected and still evaluated.
        self.assertEqual(rules["P1"]["status"], "PASS")

    def test_missing_selector_or_bad_stackup_fails_closed_blocked(self) -> None:
        geom = _geometry(GOOD_TASK)
        bundle, compiled = _bundle(GOOD_TASK)
        b1 = copy.deepcopy(bundle)
        del b1["rules"]["rules"]["P1"]["selector"]
        rules = _by_id(evaluate_s2(geom, b1, compiled))
        self.assertEqual(rules["P1"]["status"], "BLOCKED")
        self.assertEqual(rules["P1"]["reason"], "SPEC_MISSING_SELECTOR")
        b2 = copy.deepcopy(bundle)
        b2["physical"]["stackup"]["via_plating_um"] = 0
        rules = _by_id(evaluate_s2(geom, b2, compiled))
        for rid in ("A1", "P1"):
            self.assertEqual(rules[rid]["status"], "BLOCKED")
            self.assertEqual(rules[rid]["reason"], "MISSING_VIA_PLATING")
            self.assertIsNone(rules[rid]["metrics"])

    def test_unavailable_geometry_fails_closed_blocked(self) -> None:
        bundle, compiled = _bundle(GOOD_TASK)
        geom = copy.deepcopy(_geometry(GOOD_TASK))
        geom["load_ok"] = False
        rules = _by_id(evaluate_s2(geom, bundle, compiled))
        self.assertEqual(rules["A1"]["status"], "BLOCKED")
        self.assertEqual(rules["A1"]["reason"], "BOARD_GEOMETRY_UNAVAILABLE")
        self.assertEqual(rules["P1"]["reason"], "BOARD_GEOMETRY_UNAVAILABLE")

    def test_all_four_pending_kinds_stay_blocked(self) -> None:
        self.assertEqual(set(PENDING_KINDS), {
            "decoupling_loop", "return_reference", "differential_pair", "sensitive_exposure",
        })
        # uni-s3 carries a real differential pair rule and it must remain PENDING/BLOCKED.
        bundle, compiled = _bundle("uni-s3")
        geom = _geometry("uni-s3")
        rules = _by_id(evaluate_s2(geom, bundle, compiled))
        self.assertEqual(rules["D1"]["status"], "BLOCKED")
        self.assertEqual(rules["D1"]["implementation"], "PENDING")
        self.assertEqual(rules["D1"]["reason"], "S2_VERIFIER_NOT_IMPLEMENTED:differential_pair")
        self.assertIsNone(rules["D1"]["metrics"])
        self.assertEqual(rules["R1"]["status"], "BLOCKED")
        self.assertEqual(rules["R1"]["implementation"], "PENDING")


class ContinuousMetricsConsistencyTests(unittest.TestCase):
    def test_public_feed_matches_judge_routing_metrics(self) -> None:
        geom = _geometry(GOOD_TASK)
        computed = _compute_routing_metrics(geom)
        feed = json.loads(CONTINUOUS.read_text(encoding="utf-8"))["tasks"][GOOD_TASK]
        self.assertEqual(computed["via_count"], feed["via_count"])
        self.assertAlmostEqual(computed["total_trace_length_mm"], feed["total_trace_length_mm"], places=2)
        self.assertEqual(computed["track_count"], feed["track_count"])
        self.assertFalse(computed["hard_gate"])
        self.assertFalse(feed["hard_gate"])
        self.assertEqual(set(computed["by_net"]), set(feed["by_net"]))
        for net, block in computed["by_net"].items():
            self.assertAlmostEqual(block["length_mm"], feed["by_net"][net]["length_mm"], places=2)
            self.assertEqual(block["via_count"], feed["by_net"][net]["via_count"])


if __name__ == "__main__":
    unittest.main()
