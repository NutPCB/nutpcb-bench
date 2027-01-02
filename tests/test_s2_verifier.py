"""S2 SHADOW verifier tests: A1, P1, C1, R1, D1 and X1; fail-closed behaviour.

Acceptance coverage:
  * good boards do not false-positive (A1/P1/C1/R1/X1 PASS on a clean synthetic board;
    D1 never FAILs and never fabricates a Zdiff reading; INFERRED, not gate-eligible);
  * fault injection detects each of the six failure modes:
      - thin current-carrying trace (A1 FAIL);
      - long supply branch (P1 FAIL);
      - far decoupling capacitor (C1 FAIL LOOP_TOO_LONG);
      - signal crossing a split in the reference fill (R1 FAIL RETURN_VOID) and a layer
        transition without / with a distant return via (R1 FAIL RETURN_VIA_MISSING /
        STITCH_TOO_FAR);
      - differential pair length mismatch beyond the skew limit (D1 FAIL SKEW_EXCEEDED);
      - sensitive trace running next to an aggressor net (X1 FAIL EXPOSURE_EXCEEDED);
  * four-state priority: a proven geometric violation stays FAIL even when a dependency
    is BLOCKED; blocked rules carry a machine-readable reason and no fabricated value;
  * rigid-transform and segment-subdivision invariance across all six rule kinds;
  * determinism across repeated runs (all six kinds);
  * missing spec / ambiguous selector / malformed stackup / unfilled reference / missing
    reference mapping / missing Zdiff model fail closed (never PASS, never a contestant zero);
  * public continuous metrics agree with the judge geometry pass.
"""
from __future__ import annotations

import copy
import os
from importlib import import_module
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
S2_RUN = os.environ.get("NUTPCB_S2_RUN")
CONTINUOUS = ROOT / "docs" / "data" / "continuous-metrics.json"
GOOD_TASK = "temperature-display"


@lru_cache(maxsize=1)
def _evidence() -> dict:
    if not S2_RUN:
        raise unittest.SkipTest("Set NUTPCB_S2_RUN to a generated routed-evidence directory")
    return import_module("scripts.14_v04_s2_shadow_leaderboard").read_evidence(Path(S2_RUN))


@lru_cache(maxsize=4)
def _geometry(task_id: str) -> dict:
    geom = inspect_board_pcbnew(_evidence()[task_id][1])
    if geom.get("load_ok") is not True:
        raise AssertionError(f"Routed evidence cannot be loaded for {task_id}: {geom.get('error')}")
    return geom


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
    for zone in out.get("zones") or []:
        if isinstance(zone.get("outline_mm"), list):
            zone["outline_mm"] = [list(tf(x, y)) for x, y in zone["outline_mm"] if len([x, y]) == 2]
        for fp in zone.get("filled_polygons_mm") or []:
            if isinstance(fp.get("exterior"), list):
                fp["exterior"] = [list(tf(x, y)) for x, y in fp["exterior"]]
            if isinstance(fp.get("holes"), list):
                fp["holes"] = [[list(tf(x, y)) for x, y in hole] for hole in fp["holes"]]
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


def _s2_pad(ref: str, num: str, net: str, x: float, y: float, w: float = 0.6, h: float = 0.6) -> dict:
    return {
        "ref": ref, "pad": num, "net_name": net, "x_mm": x, "y_mm": y,
        "w_mm": w, "h_mm": h, "shape": "rect", "layer_set": ["F.Cu"],
        "orientation_deg": 0.0, "is_th": False,
    }


def _s2_track(net: str, x1: float, y1: float, x2: float, y2: float, width: float,
              layer: str = "F.Cu") -> dict:
    return {
        "layer": layer, "x1": x1, "y1": y1, "x2": x2, "y2": y2,
        "width_mm": width, "net_name": net,
        "length_mm": math.hypot(x2 - x1, y2 - y1),
    }


def _s2_via(net: str, x: float, y: float, top: str = "F.Cu", bot: str = "B.Cu") -> dict:
    return {
        "x_mm": x, "y_mm": y, "diameter_mm": 0.6, "drill_mm": 0.3,
        "top_layer": top, "bot_layer": bot, "net_name": net,
    }


def _s2_zone(net: str, layer: str, rects: list[tuple[float, float, float, float]]) -> dict:
    return {
        "net_name": net, "is_keepout": False, "is_filled": True, "layers": [layer],
        "outline_mm": [],  # deliberately present: a raw outline is never copper
        "filled_polygons_mm": [
            {
                "layer": layer,
                "exterior": [[x1, y1], [x2, y1], [x2, y2], [x1, y2]],
                "holes": [],
            }
            for x1, y1, x2, y2 in rects
        ],
    }


def _s2_board() -> dict:
    """Clean synthetic 2-layer board exercising the uni-s3 bundle selectors.

    A1/P1  : /+3.3V J2.2(0,0) -> U1.2(10,0), 0.5 mm track, 10 mm path.
    C1     : /+3.3V U2.2(20,0) -> C2.1(21,0) and GND C2.2(21,2) -> U2.1(20,2): 1+1 mm loop.
    R1/X1  : /SCL y=20 and /SDA y=22, 0.2 mm wide, 5 mm long, over filled GND on B.Cu.
    D1     : /USB_P y=0 and /USB_N y=0.4, 0.2 mm wide, 5 mm long, 0.2 mm edge gap.
    """
    pads = [
        _s2_pad("J2", "2", "/+3.3V", 0.0, 0.0),
        _s2_pad("U1", "2", "/+3.3V", 10.0, 0.0),
        _s2_pad("U2", "2", "/+3.3V", 20.0, 0.0),
        _s2_pad("C2", "1", "/+3.3V", 21.0, 0.0),
        _s2_pad("U2", "1", "GND", 20.0, 2.0),
        _s2_pad("C2", "2", "GND", 21.0, 2.0),
        _s2_pad("U1", "14", "/USB_P", 30.0, 0.0, w=0.3, h=0.3),
        _s2_pad("J1", "A6", "/USB_P", 35.0, 0.0, w=0.3, h=0.3),
        _s2_pad("U1", "13", "/USB_N", 30.0, 0.4, w=0.3, h=0.3),
        _s2_pad("J1", "A7", "/USB_N", 35.0, 0.4, w=0.3, h=0.3),
    ]
    tracks = [
        _s2_track("/+3.3V", 0.0, 0.0, 10.0, 0.0, 0.5),
        _s2_track("/+3.3V", 20.0, 0.0, 21.0, 0.0, 0.5),
        _s2_track("GND", 21.0, 2.0, 20.0, 2.0, 0.5),
        _s2_track("/USB_P", 30.0, 0.0, 35.0, 0.0, 0.2),
        _s2_track("/USB_N", 30.0, 0.4, 35.0, 0.4, 0.2),
        _s2_track("/SCL", 0.0, 20.0, 5.0, 20.0, 0.2),
        _s2_track("/SDA", 0.0, 22.0, 5.0, 22.0, 0.2),
    ]
    zones = [
        _s2_zone("GND", "B.Cu", [(-2.0, 10.0, 12.0, 32.0)]),
        _s2_zone("GND", "F.Cu", [(-2.0, 10.0, 12.0, 32.0)]),
    ]
    nets = [
        {"name": n} for n in (
            "/+3.3V", "GND", "/SCL", "/SDA", "/USB_P", "/USB_N",
        )
    ]
    return {
        "pads": pads, "tracks": tracks, "vias": [], "zones": zones, "nets": nets,
        "copper_layers": 2, "load_ok": True,
        "board_outline_polygons": [[[0.0, 0.0], [40.0, 0.0], [40.0, 40.0], [0.0, 40.0]]],
    }


def _find_track_index(geom: dict, net: str, layer: str) -> int:
    for i, tr in enumerate(geom["tracks"]):
        if tr.get("net_name") == net and tr.get("layer") == layer:
            return i
    raise AssertionError(f"no track on {net}/{layer}")


def _split_track_at_index(geom: dict, index: int, t: float = 0.5) -> dict:
    out = copy.deepcopy(geom)
    tr = out["tracks"][index]
    x1, y1, x2, y2 = (float(tr[k]) for k in ("x1", "y1", "x2", "y2"))
    mx, my = x1 + (x2 - x1) * t, y1 + (y2 - y1) * t
    first = dict(tr)
    second = dict(tr)
    first["x2"], first["y2"] = mx, my
    first["length_mm"] = math.hypot(mx - x1, my - y1)
    second["x1"], second["y1"] = mx, my
    second["length_mm"] = math.hypot(x2 - mx, y2 - my)
    out["tracks"][index:index + 1] = [first, second]
    return out


def _numeric_metrics_match(case: unittest.TestCase, a: dict, b: dict, msg: str) -> None:
    for key, va in a.items():
        if isinstance(va, bool) or not isinstance(va, (int, float)):
            continue
        vb = b[key]
        case.assertAlmostEqual(float(va), float(vb), places=6, msg=f"{msg}.{key}")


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
        # R1 is implemented but the routed 2-layer board has no filled reference copper:
        # fail closed as BLOCKED (no copper pour is inferred from zone outlines/tracks).
        r1 = rules["R1"]
        self.assertEqual(r1["status"], "BLOCKED")
        self.assertEqual(r1["implementation"], "IMPLEMENTED")
        self.assertEqual(r1["method"], IMPLEMENTED_KINDS["return_reference"])
        self.assertEqual(r1["reason"], "NO_REFERENCE_COPPER_FILL:/GND:B.Cu")
        self.assertIsNone(r1["metrics"])
        self.assertEqual(r1["thresholds"], [])
        self.assertIsNone(r1["location"])
        self.assertEqual(r1["detail"]["plane_layer"], "B.Cu")
        self.assertEqual(r1["detail"]["plane_net"], "/GND")
        self.assertFalse(r1["gate_eligible"])
        # X1 runs on real tracks of /TX vs /RX and does not false-positive.
        x1 = rules["X1"]
        self.assertEqual(x1["status"], "PASS", x1["reason"])
        self.assertEqual(x1["method"], IMPLEMENTED_KINDS["sensitive_exposure"])
        self.assertEqual(x1["metrics"]["victim"], "/TX")
        self.assertEqual(x1["metrics"]["exposed_mm"], 0.0)
        self.assertGreater(x1["metrics"]["min_clearance_mm"], 0.4)
        self.assertEqual(x1["location"]["victim"], "/TX")
        self.assertIn("/RX", x1["location"]["aggressors"])
        for th in x1["thresholds"]:
            self.assertEqual(th["source_grade"], "INFERRED")
            self.assertFalse(th["gate_eligible"])
            self.assertTrue(th["source"])
        self.assertEqual(rules["X1"]["thresholds"][0]["limit"], "max_exposed_mm")
        self.assertEqual(rules["X1"]["thresholds"][1]["limit"], "near_mm")

    def test_incomplete_custom_pad_blocks_affected_path(self):
        geom = _s2_board()
        geom["pads"][0].update(shape="custom", copper_polygons_mm={})
        bundle, compiled = _bundle("uni-s3")
        rules = _by_id(evaluate_s2(geom, bundle, compiled))
        self.assertEqual(rules["P1"]["status"], "BLOCKED")
        self.assertEqual(rules["P1"]["reason"], "PAD_COPPER_MISSING")
        self.assertEqual(rules["R1"]["status"], "PASS")

    def test_clean_synthetic_board_all_six_kinds(self) -> None:
        geom = _s2_board()
        bundle, compiled = _bundle("uni-s3")
        rules = _by_id(evaluate_s2(geom, bundle, compiled))
        self.assertEqual(set(rules), {"A1", "P1", "R1", "D1", "C1", "X1"})
        for rid in ("A1", "P1", "R1", "C1", "X1"):
            r = rules[rid]
            self.assertEqual(r["status"], "PASS", f"{rid}: {r['reason']}")
            self.assertEqual(r["reason"], "IN_RANGE")
            self.assertEqual(r["implementation"], "IMPLEMENTED")
            self.assertEqual(r["method"], IMPLEMENTED_KINDS[r["kind"]])
            self.assertEqual(r["source_grade"], "INFERRED")
            self.assertFalse(r["gate_eligible"])
            self.assertTrue(r["metrics"])
            self.assertTrue(r["thresholds"])
            self.assertTrue(r["location"])
            for th in r["thresholds"]:
                self.assertEqual(th["source_grade"], "INFERRED")
                self.assertFalse(th["gate_eligible"])
                self.assertTrue(th["source"])
                self.assertIn("locator", th["source_entry"])
        self.assertAlmostEqual(rules["C1"]["metrics"]["loop_mm"], 2.0, places=6)
        self.assertEqual(rules["C1"]["metrics"]["via_count"], 0)
        self.assertEqual(rules["C1"]["location"]["pins"], {
            "ic_v": "U2.2", "ic_g": "U2.1", "cap_v": "C2.1", "cap_g": "C2.2",
        })
        self.assertAlmostEqual(rules["R1"]["metrics"]["void_mm"], 0.0, places=6)
        self.assertAlmostEqual(rules["R1"]["metrics"]["total_uncovered_mm"], 0.0, places=6)
        self.assertFalse(rules["R1"]["metrics"]["stitch_applicable"])
        self.assertEqual(rules["R1"]["location"]["nets"][0]["stitch"]["reason"], "NO_LAYER_TRANSITION")
        self.assertAlmostEqual(rules["D1"]["metrics"]["skew_mm"], 0.0, places=6)
        self.assertAlmostEqual(rules["D1"]["metrics"]["min_gap_mm"], 0.2, places=6)
        self.assertAlmostEqual(rules["D1"]["metrics"]["matched_length_mm"], 5.0, places=6)
        self.assertAlmostEqual(rules["D1"]["metrics"]["coupled_fraction"], 1.0, places=6)
        self.assertEqual(rules["D1"]["metrics"]["violations"], [])
        self.assertAlmostEqual(rules["X1"]["metrics"]["exposed_mm"], 0.0, places=6)
        self.assertAlmostEqual(rules["X1"]["metrics"]["min_clearance_mm"], 1.8, places=6)

        # Clean differential pair: no false FAIL, but no Zdiff reading is fabricated.
        d1 = rules["D1"]
        self.assertEqual(d1["status"], "BLOCKED")
        self.assertEqual(d1["reason"], "Z_DIFF_MODEL_UNAVAILABLE")
        self.assertEqual(d1["implementation"], "IMPLEMENTED")
        self.assertFalse(d1["gate_eligible"])
        self.assertIsNotNone(d1["metrics"])
        self.assertEqual(d1["detail"]["violations"], [])
        self.assertEqual(d1["detail"]["z_diff_model"], "UNAVAILABLE_NO_VERIFIED_SOLVER_OR_LOOKUP_TABLE")
        ths = {t["limit"]: t for t in d1["thresholds"]}
        self.assertIn("z_diff_target_ohm", ths)
        self.assertIn("z_diff_tol_pct", ths)
        for key in ("z_diff_target_ohm", "z_diff_tol_pct"):
            self.assertIsNone(ths[key]["observed"])
            self.assertFalse(ths[key]["applicable"])
            self.assertIsNone(ths[key]["passed"])
            self.assertFalse(ths[key]["gate_eligible"])
        # Dependency R1 PASS, skew/gap/coupling thresholds all observed and passing.
        self.assertEqual(d1["location"]["dependency_statuses"], {"R1": "PASS"})
        for key in ("max_skew_mm", "gap_min_mm", "gap_max_mm", "min_coupled_fraction"):
            self.assertTrue(ths[key]["passed"], key)

    def test_summary_reports_real_coverage(self) -> None:
        geom = _geometry(GOOD_TASK)
        bundle, compiled = _bundle(GOOD_TASK)
        s = summarize_rules(evaluate_s2(geom, bundle, compiled), required_ids=compiled["required_rules"])
        self.assertEqual(s["required"], 4)
        self.assertEqual(s["evaluated"], 3)
        self.assertEqual(s["implemented_rules"], 4)
        self.assertEqual(s["pending_rules"], 0)
        self.assertEqual(s["blocked_by_spec_or_geometry"], 1)
        self.assertEqual(s["coverage"], {"num": 3, "den": 4})
        self.assertEqual(set(s["by_kind"]), {
            "ampacity", "power_branch", "return_reference", "sensitive_exposure",
        })
        for kind in s["by_kind"]:
            self.assertEqual(s["by_kind"][kind]["implementation"], "IMPLEMENTED")
        self.assertEqual(s["by_kind"]["return_reference"]["BLOCKED"], 1)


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

    def test_far_decoupling_capacitor_fault_is_detected_by_decoupling_loop(self) -> None:
        bundle, compiled = _bundle("uni-s3")
        geom = _s2_board()
        base = _by_id(evaluate_s2(geom, bundle, compiled))
        self.assertEqual(base["C1"]["status"], "PASS")
        # Move C2 far from U2: both legs grow from 1 mm to 6 mm (loop 12 mm > 6 mm).
        for pad in geom["pads"]:
            if pad["ref"] == "C2":
                pad["x_mm"] = 26.0
        vdd_idx = [i for i, t in enumerate(geom["tracks"])
                   if t["net_name"] == "/+3.3V" and abs(float(t["x1"]) - 20.0) < 1e-9][0]
        vdd = geom["tracks"][vdd_idx]
        vdd["x2"] = 26.0
        vdd["length_mm"] = math.hypot(26.0 - 20.0, 0.0)
        gnd = geom["tracks"][_find_track_index(geom, "GND", "F.Cu")]
        gnd["x1"] = 26.0
        gnd["length_mm"] = math.hypot(20.0 - 26.0, 0.0)
        rules = _by_id(evaluate_s2(geom, bundle, compiled))
        r = rules["C1"]
        self.assertEqual(r["status"], "FAIL")
        self.assertEqual(r["reason"], "LOOP_TOO_LONG")
        self.assertEqual(r["metrics"]["vdd_leg_mm"], 6.0)
        self.assertEqual(r["metrics"]["gnd_leg_mm"], 6.0)
        self.assertEqual(r["metrics"]["loop_mm"], 12.0)
        self.assertEqual(r["metrics"]["via_count"], 0)
        ths = {t["limit"]: t for t in r["thresholds"]}
        self.assertEqual(ths["max_loop_mm"]["observed"], 12.0)
        self.assertEqual(ths["max_loop_mm"]["value"], 6.0)
        self.assertFalse(ths["max_loop_mm"]["passed"])
        self.assertTrue(ths["max_vias"]["passed"])
        self.assertEqual(ths["max_loop_mm"]["source_grade"], "INFERRED")
        self.assertFalse(r["gate_eligible"])
        self.assertEqual(r["location"]["pins"],
                         {"ic_v": "U2.2", "ic_g": "U2.1", "cap_v": "C2.1", "cap_g": "C2.2"})
        self.assertEqual(len(r["location"]["legs"]["vdd"]["segments"]), 1)
        # Other kinds unaffected on the same mutated board.
        for rid in ("A1", "P1", "R1", "X1"):
            self.assertEqual(rules[rid]["status"], "PASS", f"{rid}: {rules[rid]['reason']}")

    def test_cross_split_reference_fault_is_detected_by_return_reference(self) -> None:
        bundle, compiled = _bundle("uni-s3")
        geom = _s2_board()
        base = _by_id(evaluate_s2(geom, bundle, compiled))
        self.assertEqual(base["R1"]["status"], "PASS")
        # B.Cu reference fill is split by a 0.5 mm gap at x = 3.0 .. 3.5; every signal
        # track crosses the split. Raw zone outline is still present and must be ignored.
        geom["zones"] = [
            _s2_zone("GND", "B.Cu", [(-2.0, 10.0, 3.0, 32.0), (3.5, 10.0, 12.0, 32.0)]),
            _s2_zone("GND", "F.Cu", [(-2.0, 10.0, 12.0, 32.0)]),
        ]
        rules = _by_id(evaluate_s2(geom, bundle, compiled))
        r = rules["R1"]
        self.assertEqual(r["status"], "FAIL")
        self.assertEqual(r["reason"], "RETURN_VOID")
        self.assertAlmostEqual(r["metrics"]["void_mm"], 0.5, places=6)
        self.assertAlmostEqual(r["metrics"]["total_uncovered_mm"], 1.0, places=6)
        self.assertEqual(r["metrics"]["worst_net"], "/SCL")
        self.assertEqual(r["metrics"]["net_count"], 2)
        th = r["thresholds"][0]
        self.assertEqual(th["limit"], "max_void_mm")
        self.assertEqual(th["value"], 0.2)
        self.assertAlmostEqual(th["observed"], 0.5, places=6)
        self.assertFalse(th["passed"])
        self.assertEqual(th["source_grade"], "INFERRED")
        self.assertFalse(r["gate_eligible"])
        gap = r["location"]["worst_void_gap"]
        self.assertEqual(gap["net"], "/SCL")
        self.assertEqual(gap["layer"], "F.Cu")
        self.assertEqual(gap["plane_layer"], "B.Cu")
        self.assertEqual(gap["plane_net"], "GND")
        self.assertAlmostEqual(gap["x1"], 3.0, places=6)
        self.assertAlmostEqual(gap["x2"], 3.5, places=6)
        self.assertAlmostEqual(gap["length_mm"], 0.5, places=6)
        # Four-state priority: D1 geometry is clean but its dependency R1 FAILED, so it
        # must not PASS and must report the dependency as BLOCKED.
        self.assertEqual(rules["D1"]["status"], "BLOCKED")
        self.assertEqual(rules["D1"]["reason"], "DEPENDENCY:R1:FAIL")
        self.assertFalse(rules["D1"]["gate_eligible"])

    def test_return_via_missing_and_distant_stitch_faults_in_return_reference(self) -> None:
        bundle, compiled = _bundle("uni-s3")
        base = _s2_board()
        # /SCL changes layer at (2, 20): F.Cu -> B.Cu, with a GND reference plane on both
        # sides (B.Cu under F.Cu, F.Cu under B.Cu), so a return via is required.
        base["tracks"] = [t for t in base["tracks"] if not (t["net_name"] == "/SCL" and t["layer"] == "F.Cu")]
        base["tracks"].append(_s2_track("/SCL", 0.0, 20.0, 2.0, 20.0, 0.2, "F.Cu"))
        base["tracks"].append(_s2_track("/SCL", 2.0, 20.0, 5.0, 20.0, 0.2, "B.Cu"))
        base["vias"].append(_s2_via("/SCL", 2.0, 20.0))
        rules = _by_id(evaluate_s2(base, bundle, compiled))
        r = rules["R1"]
        self.assertEqual(r["status"], "FAIL")
        self.assertEqual(r["reason"], "RETURN_VIA_MISSING")
        self.assertTrue(r["metrics"]["stitch_applicable"])
        self.assertIsNone(r["metrics"]["stitch_mm"])
        self.assertTrue(r["metrics"]["stitch_missing_return_via"])
        ths = {t["limit"]: t for t in r["thresholds"]}
        self.assertIsNone(ths["max_stitch_mm"]["observed"])
        self.assertFalse(ths["max_stitch_mm"]["passed"])
        self.assertFalse(ths["max_stitch_mm"]["gate_eligible"])
        trans = [t for t in r["location"]["transitions"] if t.get("net") == "/SCL"]
        self.assertEqual(len(trans), 1)
        self.assertEqual(trans[0]["status"], "RETURN_VIA_MISSING")
        self.assertEqual(trans[0]["old_plane_layer"], "B.Cu")
        self.assertEqual(trans[0]["new_plane_layer"], "F.Cu")
        self.assertIsNone(trans[0]["nearest_return_via"])

        # A GND return via 0.3 mm away satisfies the stitch budget.
        near = copy.deepcopy(base)
        near["vias"].append(_s2_via("GND", 2.3, 20.0))
        near_r1 = _by_id(evaluate_s2(near, bundle, compiled))["R1"]
        self.assertEqual(near_r1["status"], "PASS", near_r1["reason"])
        self.assertAlmostEqual(near_r1["metrics"]["stitch_mm"], 0.3, places=6)
        near_trans = [t for t in near_r1["location"]["transitions"] if t.get("net") == "/SCL"][0]
        self.assertEqual(near_trans["status"], "RETURN_VIA_FOUND")
        self.assertAlmostEqual(near_trans["distance_mm"], 0.3, places=6)
        self.assertAlmostEqual(near_r1["thresholds"][1]["observed"], 0.3, places=6)
        self.assertTrue(near_r1["thresholds"][1]["passed"])

        # A GND via 8 mm away is found but exceeds max_stitch_mm = 1.0.
        far = copy.deepcopy(base)
        far["vias"].append(_s2_via("GND", 10.0, 20.0))
        far_r1 = _by_id(evaluate_s2(far, bundle, compiled))["R1"]
        self.assertEqual(far_r1["status"], "FAIL")
        self.assertEqual(far_r1["reason"], "STITCH_TOO_FAR")
        self.assertAlmostEqual(far_r1["metrics"]["stitch_mm"], 8.0, places=6)
        far_th = {t["limit"]: t for t in far_r1["thresholds"]}["max_stitch_mm"]
        self.assertAlmostEqual(far_th["observed"], 8.0, places=6)
        self.assertEqual(far_th["value"], 1.0)
        self.assertFalse(far_th["passed"])
        self.assertFalse(far_r1["gate_eligible"])

    def test_differential_skew_fault_is_detected_by_differential_pair(self) -> None:
        bundle, compiled = _bundle("uni-s3")
        geom = _s2_board()
        base = _by_id(evaluate_s2(geom, bundle, compiled))
        self.assertEqual(base["D1"]["status"], "BLOCKED")
        self.assertEqual(base["D1"]["reason"], "Z_DIFF_MODEL_UNAVAILABLE")
        # /USB_N is stretched by 1.0 mm (5 mm -> 6 mm): skew 1.0 mm > max 0.5 mm.
        n_idx = _find_track_index(geom, "/USB_N", "F.Cu")
        geom["tracks"][n_idx]["x2"] = 36.0
        geom["tracks"][n_idx]["length_mm"] = 6.0
        for pad in geom["pads"]:
            if pad["ref"] == "J1" and pad["pad"] == "A7":
                pad["x_mm"] = 36.0
        rules = _by_id(evaluate_s2(geom, bundle, compiled))
        r = rules["D1"]
        self.assertEqual(r["status"], "FAIL")
        self.assertEqual(r["reason"], "SKEW_EXCEEDED")
        self.assertEqual(r["metrics"]["p_length_mm"], 5.0)
        self.assertEqual(r["metrics"]["n_length_mm"], 6.0)
        self.assertAlmostEqual(r["metrics"]["skew_mm"], 1.0, places=6)
        self.assertEqual(r["metrics"]["violations"], ["SKEW_EXCEEDED"])
        self.assertAlmostEqual(r["metrics"]["coupled_fraction"], 5.0 / 6.0, places=6)
        ths = {t["limit"]: t for t in r["thresholds"]}
        self.assertEqual(ths["max_skew_mm"]["observed"], 1.0)
        self.assertEqual(ths["max_skew_mm"]["value"], 0.5)
        self.assertFalse(ths["max_skew_mm"]["passed"])
        self.assertTrue(ths["min_coupled_fraction"]["passed"])
        self.assertTrue(ths["gap_min_mm"]["passed"])
        self.assertTrue(ths["gap_max_mm"]["passed"])
        self.assertIsNone(ths["z_diff_target_ohm"]["observed"])
        self.assertEqual(ths["max_skew_mm"]["source_grade"], "INFERRED")
        self.assertFalse(r["gate_eligible"])
        self.assertEqual(r["location"]["pins"],
                         {"p_from": "U1.14", "p_to": "J1.A6", "n_from": "U1.13", "n_to": "J1.A7"})
        self.assertTrue(r["location"]["coupled_pairs"])
        self.assertEqual(rules["R1"]["status"], "PASS")

    def test_sensitive_trace_near_noise_fault_is_detected_by_sensitive_exposure(self) -> None:
        bundle, compiled = _bundle("uni-s3")
        geom = _s2_board()
        base = _by_id(evaluate_s2(geom, bundle, compiled))
        self.assertEqual(base["X1"]["status"], "PASS")
        # Move the /SDA aggressor track to y = 20.3: edge clearance drops from 1.8 to 0.1 mm
        # (< near_mm 0.4) along the whole 5 mm victim run (> max_exposed_mm 2.0).
        sda_idx = _find_track_index(geom, "/SDA", "F.Cu")
        geom["tracks"][sda_idx]["y1"] = 20.3
        geom["tracks"][sda_idx]["y2"] = 20.3
        rules = _by_id(evaluate_s2(geom, bundle, compiled))
        r = rules["X1"]
        self.assertEqual(r["status"], "FAIL")
        self.assertEqual(r["reason"], "EXPOSURE_EXCEEDED")
        self.assertAlmostEqual(r["metrics"]["exposed_mm"], 5.0, places=6)
        self.assertAlmostEqual(r["metrics"]["min_clearance_mm"], 0.1, places=6)
        self.assertEqual(r["metrics"]["exposed_interval_count"], 1)
        self.assertEqual(r["metrics"]["nearest_aggressor"], "/SDA")
        self.assertEqual(r["metrics"]["victim"], "/SCL")
        self.assertEqual(r["metrics"]["victim_length_mm"], 5.0)
        ths = {t["limit"]: t for t in r["thresholds"]}
        self.assertEqual(ths["max_exposed_mm"]["observed"], 5.0)
        self.assertEqual(ths["max_exposed_mm"]["value"], 2.0)
        self.assertFalse(ths["max_exposed_mm"]["passed"])
        self.assertFalse(ths["near_mm"]["passed"])
        self.assertEqual(ths["near_mm"]["role"], "exposure_radius")
        self.assertEqual(ths["near_mm"]["verdict_limit"], "max_exposed_mm")
        self.assertEqual(ths["max_exposed_mm"]["source_grade"], "INFERRED")
        self.assertFalse(r["gate_eligible"])
        loc = r["location"]
        self.assertEqual(loc["victim"], "/SCL")
        self.assertEqual(loc["aggressors"], ["/SDA"])
        self.assertEqual(loc["nearest_aggressor"], "/SDA")
        self.assertEqual(loc["nearest_layer"], "F.Cu")
        self.assertEqual(len(loc["intervals"]), 1)
        iv = loc["intervals"][0]
        self.assertEqual(iv["layer"], "F.Cu")
        self.assertAlmostEqual(iv["length_mm"], 5.0, places=6)
        self.assertEqual(iv["aggressors"], ["/SDA"])
        for rid in ("A1", "P1", "C1", "R1"):
            self.assertEqual(rules[rid]["status"], "PASS", f"{rid}: {rules[rid]['reason']}")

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



class MultilayerReturnTests(unittest.TestCase):
    def scenario(self, count=4):
        bundle, _ = _bundle("uni-s3")
        stack = bundle["physical"]["stackup"]
        layers = ["F.Cu"] + [f"In{i}.Cu" for i in range(1, count - 1)] + ["B.Cu"]
        stack["layers"] = [dict(layer=l, copper_um=35) for l in layers]
        stack["dielectrics"] = [dict(top=a, bottom=b, h_mm=0.2, er=4.5)
                                for a, b in zip(layers, layers[1:])]
        stack["references"] = [
            dict(signal_layer="F.Cu", plane_layer="In1.Cu", plane_net="GND", model="outer_microstrip_v1"),
            dict(signal_layer="B.Cu", plane_layer=layers[-2], plane_net="GND", model="outer_microstrip_v1"),
        ]
        g = _s2_board()
        g["copper_layers"] = count
        g["tracks"] = [_s2_track("/SCL", 0, 20, 2, 20, 0.2),
                       _s2_track("/SCL", 2, 20.02, 5, 20.02, 0.2, "B.Cu"),
                       _s2_track("/SDA", 0, 22, 5, 22, 0.2)]
        g["vias"] = [_s2_via("/SCL", 2, 20), _s2_via("GND", 2, 20.8)]
        g["zones"] = [_s2_zone("GND", layer, [(-2, 10, 12, 32)]) for layer in ("In1.Cu", layers[-2])]
        return g, bundle

    def check(self, g, bundle, expected):
        r = _by_id(evaluate_s2(g, bundle))["R1"]
        self.assertEqual(r["status"], expected, r.get("reason"))
        self.assertFalse(r["gate_eligible"])
        self.assertFalse(any(t["gate_eligible"] for t in r["thresholds"]))
        return r

    def test_ring_and_offset_taps(self):
        g, b = self.scenario()
        self.assertAlmostEqual(self.check(g, b, "PASS")["metrics"]["stitch_mm"], 0.8)
        # Tiny stub entirely inside the drill contributes no contact.
        g["tracks"][1] = _s2_track("/SCL", 2, 20, 2.01, 20, 0.05, "B.Cu")
        self.check(g, b, "BLOCKED")

    def test_nearest_bridge_precedes_far_bridge_in_canonical_order(self):
        g, b = self.scenario()
        # Both span and contact both planes. Canonical x order puts (2, 20.8)
        # before (4, 20.8), so the last candidate exceeds the 1 mm limit.
        g["vias"].append(_s2_via("GND", 4, 20.8))
        r = self.check(g, b, "PASS")
        self.assertAlmostEqual(r["metrics"]["stitch_mm"], 0.8)
        scl = next(n for n in r["location"]["nets"] if n["net"] == "/SCL")
        self.assertAlmostEqual(scl["stitch"]["stitch_mm"], 0.8)
        bridge, = r["location"]["transitions"]
        self.assertEqual(bridge["rejected_no_dual_contact"], 0)
        self.assertAlmostEqual(bridge["distance_mm"], 0.8)
        self.assertEqual(bridge["nearest_return_via"], {"x_mm": 2, "y_mm": 20.8})

    def test_antipad_and_far_valid_bridge(self):
        g, b = self.scenario()
        g["zones"][1]["filled_polygons_mm"][0]["holes"] = [
            [[1.5, 20.4], [2.5, 20.4], [2.5, 21.2], [1.5, 21.2]]]
        r = self.check(g, b, "FAIL")
        self.assertEqual(r["reason"], "RETURN_VIA_MISSING")
        self.assertEqual(r["location"]["transitions"][0]["rejected_no_dual_contact"], 1)
        g["vias"].append(_s2_via("GND", 4, 20.8))
        far = self.check(g, b, "FAIL")
        self.assertEqual(far["reason"], "STITCH_TOO_FAR")
        self.assertGreater(far["metrics"]["stitch_mm"], 2)

    def test_island_and_wrong_layer(self):
        g, b = self.scenario()
        g["zones"][1] = _s2_zone("GND", "In2.Cu", [(-2, 10, 12, 20.3), (1, 20.4, 3, 21.5)])
        self.check(g, b, "FAIL")
        g["zones"][1] = _s2_zone("GND", "B.Cu", [(-2, 10, 12, 32)])
        self.check(g, b, "BLOCKED")

    def test_inner_tap_and_buried_bridge(self):
        g, b = self.scenario(6)
        b["physical"]["stackup"]["references"][1].update(signal_layer="In2.Cu",
                                                        model="symmetric_stripline_v1")
        g["tracks"][1]["layer"] = "In2.Cu"
        g["vias"][1].update(top_layer="In1.Cu", bot_layer="In4.Cu")
        t = self.check(g, b, "PASS")["location"]["transitions"][0]
        self.assertEqual((t["bot_layer"], t["barrel_layers"]), ("In2.Cu", ["F.Cu", "B.Cu"]))
        g["vias"][1]["bot_layer"] = "In3.Cu"
        self.check(g, b, "FAIL")
        g["vias"][0]["bot_layer"] = "In1.Cu"
        self.check(g, b, "BLOCKED")

    def test_three_signal_contacts(self):
        g, b = self.scenario(6)
        refs = b["physical"]["stackup"]["references"]
        refs.append(dict(signal_layer="In2.Cu", plane_layer="In3.Cu", plane_net="GND",
                         model="symmetric_stripline_v1"))
        g["tracks"].append(_s2_track("/SCL", 0, 20, 5, 20, 0.2, "In2.Cu"))
        g["zones"].append(_s2_zone("GND", "In3.Cu", [(-2, 10, 12, 32)]))
        r = self.check(g, b, "PASS")
        self.assertEqual(len(r["location"]["transitions"]), 2)
        g["vias"][1]["bot_layer"] = "In3.Cu"
        self.check(g, b, "FAIL")

    def test_common_reference_and_net_change(self):
        g, b = self.scenario()
        ref = b["physical"]["stackup"]["references"][1]
        ref["plane_layer"] = "In1.Cu"
        g["vias"].pop()
        self.assertFalse(self.check(g, b, "PASS")["metrics"]["stitch_applicable"])
        ref["plane_net"] = "VCC"
        g["zones"].append(_s2_zone("VCC", "In1.Cu", [(-2, 10, 12, 32)]))
        self.assertEqual(self.check(g, b, "BLOCKED")["reason"], "REFERENCE_NET_CHANGE_AT_VIA")

    def test_unknown_geometry(self):
        for field in ("diameter_mm", "drill_mm", "top_layer"):
            g, b = self.scenario()
            del g["vias"][1][field]
            self.check(g, b, "BLOCKED")
        g, b = self.scenario()
        g["copper_layers"] = 2
        self.check(g, b, "BLOCKED")
        g["copper_layers"] = 4
        g["vias"].clear()
        self.check(g, b, "BLOCKED")

    def test_explicit_stackup_and_inferred_source(self):
        builder = import_module("scripts.13_v04_backfill_specs")
        scenario = json.loads((SPEC_ROOT.parents[1] / "research/return-reference/6l.json").read_text())
        spec = dict(scenario["spec"], r1_only=True)
        bundle = builder.build_bundle("probe", spec)
        compiled = compile_contract(bundle)
        self.assertEqual(compiled["required_rules"], ["R1"])
        self.assertIn("ST", compiled["referenced_inferred_sources"])
        self.assertEqual(compiled["use"], "SHADOW")
        for key in ("stackup", "stackup_reason", "layers"):
            bad = spec.copy()
            del bad[key]
            with self.assertRaises(ValueError):
                builder.build_bundle("probe", bad)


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

    def test_rigid_transform_invariance_all_six_kinds_real_board(self) -> None:
        geom = _geometry("uni-s3")
        bundle, compiled = _bundle("uni-s3")
        base = _by_id(evaluate_s2(geom, bundle, compiled))
        moved = _by_id(evaluate_s2(_rigid_transform(geom), bundle, compiled))
        self.assertEqual(set(base), {"A1", "P1", "R1", "D1", "C1", "X1"})
        for rid in base:
            self.assertEqual(base[rid]["status"], moved[rid]["status"], rid)
            self.assertEqual(base[rid]["reason"], moved[rid]["reason"], rid)
            if base[rid]["metrics"] is not None:
                self.assertIsNotNone(moved[rid]["metrics"], rid)
                _numeric_metrics_match(self, base[rid]["metrics"], moved[rid]["metrics"], rid)
            self.assertEqual(base[rid]["gate_eligible"], moved[rid]["gate_eligible"], rid)
        self.assertAlmostEqual(base["C1"]["metrics"]["loop_mm"], moved["C1"]["metrics"]["loop_mm"], places=6)
        self.assertAlmostEqual(base["D1"]["metrics"]["skew_mm"], moved["D1"]["metrics"]["skew_mm"], places=6)
        self.assertAlmostEqual(base["D1"]["metrics"]["min_gap_mm"], moved["D1"]["metrics"]["min_gap_mm"], places=6)
        self.assertAlmostEqual(base["X1"]["metrics"]["exposed_mm"], moved["X1"]["metrics"]["exposed_mm"], places=6)

    def test_rigid_transform_invariance_synthetic_with_reference_fill(self) -> None:
        bundle, compiled = _bundle("uni-s3")
        variants = [_s2_board()]
        split = _s2_board()
        split["zones"] = [
            _s2_zone("GND", "B.Cu", [(-2.0, 10.0, 3.0, 32.0), (3.5, 10.0, 12.0, 32.0)]),
            _s2_zone("GND", "F.Cu", [(-2.0, 10.0, 12.0, 32.0)]),
        ]
        variants.append(split)
        for idx, geom in enumerate(variants):
            base = _by_id(evaluate_s2(geom, bundle, compiled))
            moved = _by_id(evaluate_s2(_rigid_transform(geom), bundle, compiled))
            for rid in base:
                self.assertEqual(base[rid]["status"], moved[rid]["status"], f"variant{idx}:{rid}")
                self.assertEqual(base[rid]["reason"], moved[rid]["reason"], f"variant{idx}:{rid}")
                if base[rid]["metrics"] is not None:
                    self.assertIsNotNone(moved[rid]["metrics"], f"variant{idx}:{rid}")
                    _numeric_metrics_match(self, base[rid]["metrics"], moved[rid]["metrics"],
                                           f"variant{idx}:{rid}")
        # Non-zero void survives the rigid transform unchanged.
        r1 = _by_id(evaluate_s2(split, bundle, compiled))["R1"]
        r1_moved = _by_id(evaluate_s2(_rigid_transform(split), bundle, compiled))["R1"]
        self.assertEqual(r1["status"], "FAIL")
        self.assertAlmostEqual(r1["metrics"]["void_mm"], r1_moved["metrics"]["void_mm"], places=6)
        self.assertAlmostEqual(r1_moved["metrics"]["void_mm"], 0.5, places=6)

    def test_segment_subdivision_invariance_remaining_kinds(self) -> None:
        bundle, compiled = _bundle("uni-s3")
        # ---- C1: split the VDD leg ----
        geom = _s2_board()
        base = _by_id(evaluate_s2(geom, bundle, compiled))
        idx = [i for i, t in enumerate(geom["tracks"])
               if t["net_name"] == "/+3.3V" and abs(float(t["x1"]) - 20.0) < 1e-9][0]
        split_c1 = _by_id(evaluate_s2(_split_track_at_index(geom, idx), bundle, compiled))
        self.assertEqual(split_c1["C1"]["status"], base["C1"]["status"])
        self.assertAlmostEqual(base["C1"]["metrics"]["loop_mm"], split_c1["C1"]["metrics"]["loop_mm"], places=9)
        self.assertAlmostEqual(base["C1"]["metrics"]["vdd_leg_mm"], split_c1["C1"]["metrics"]["vdd_leg_mm"], places=9)
        self.assertEqual(split_c1["C1"]["location"]["legs"]["vdd"]["segment_count"],
                         base["C1"]["location"]["legs"]["vdd"]["segment_count"] + 1)
        # ---- D1: split the P leg ----
        idx = _find_track_index(geom, "/USB_P", "F.Cu")
        split_d1 = _by_id(evaluate_s2(_split_track_at_index(geom, idx), bundle, compiled))
        self.assertEqual(split_d1["D1"]["status"], base["D1"]["status"])
        self.assertEqual(split_d1["D1"]["reason"], base["D1"]["reason"])
        for key in ("skew_mm", "p_length_mm", "n_length_mm", "min_gap_mm",
                    "matched_length_mm", "coupled_fraction"):
            self.assertAlmostEqual(base["D1"]["metrics"][key], split_d1["D1"]["metrics"][key],
                                   places=9, msg=f"D1.{key}")
        # ---- X1: split the victim on the near-noise fault board ----
        near = _s2_board()
        sda_idx = _find_track_index(near, "/SDA", "F.Cu")
        near["tracks"][sda_idx]["y1"] = 20.3
        near["tracks"][sda_idx]["y2"] = 20.3
        idx = near["tracks"].index(next(t for t in near["tracks"]
                                        if t["net_name"] == "/SCL" and t["layer"] == "F.Cu"))
        near_base = _by_id(evaluate_s2(near, bundle, compiled))
        near_split = _by_id(evaluate_s2(_split_track_at_index(near, idx), bundle, compiled))
        self.assertEqual(near_base["X1"]["status"], "FAIL")
        self.assertEqual(near_split["X1"]["status"], "FAIL")
        self.assertAlmostEqual(near_base["X1"]["metrics"]["exposed_mm"], near_split["X1"]["metrics"]["exposed_mm"], places=9)
        self.assertAlmostEqual(near_base["X1"]["metrics"]["min_clearance_mm"], near_split["X1"]["metrics"]["min_clearance_mm"], places=9)
        # ---- R1: split the victim on the cross-split fault board ----
        cross = _s2_board()
        cross["zones"] = [
            _s2_zone("GND", "B.Cu", [(-2.0, 10.0, 3.0, 32.0), (3.5, 10.0, 12.0, 32.0)]),
            _s2_zone("GND", "F.Cu", [(-2.0, 10.0, 12.0, 32.0)]),
        ]
        idx = _find_track_index(cross, "/SCL", "F.Cu")
        cross_base = _by_id(evaluate_s2(cross, bundle, compiled))
        cross_split = _by_id(evaluate_s2(_split_track_at_index(cross, idx), bundle, compiled))
        self.assertEqual(cross_base["R1"]["status"], "FAIL")
        self.assertEqual(cross_split["R1"]["status"], "FAIL")
        self.assertAlmostEqual(cross_base["R1"]["metrics"]["void_mm"], cross_split["R1"]["metrics"]["void_mm"], places=9)
        self.assertAlmostEqual(cross_base["R1"]["metrics"]["total_uncovered_mm"], cross_split["R1"]["metrics"]["total_uncovered_mm"], places=9)
        self.assertAlmostEqual(cross_split["R1"]["metrics"]["void_mm"], 0.5, places=9)

    def test_determinism_all_six_kinds_byte_identical(self) -> None:
        geom = _geometry("uni-s3")
        b1, c1 = _bundle("uni-s3")
        b2, c2 = _bundle("uni-s3")
        r1 = evaluate_s2(copy.deepcopy(geom), b1, c1)
        r2 = evaluate_s2(copy.deepcopy(geom), b2, c2)
        self.assertEqual({r["id"] for r in r1}, {"A1", "P1", "R1", "D1", "C1", "X1"})
        self.assertEqual(
            json.dumps(r1, sort_keys=True, separators=(",", ":")),
            json.dumps(r2, sort_keys=True, separators=(",", ":")),
        )
        synth1 = evaluate_s2(copy.deepcopy(_s2_board()), b1, c1)
        synth2 = evaluate_s2(copy.deepcopy(_s2_board()), b2, c2)
        self.assertEqual(
            json.dumps(synth1, sort_keys=True, separators=(",", ":")),
            json.dumps(synth2, sort_keys=True, separators=(",", ":")),
        )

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

    def test_all_six_kinds_implemented_and_real_uni_s3_fail_closed(self) -> None:
        self.assertEqual(PENDING_KINDS, ())
        self.assertEqual(set(IMPLEMENTED_KINDS), {
            "ampacity", "power_branch", "decoupling_loop", "return_reference",
            "differential_pair", "sensitive_exposure",
        })
        bundle, compiled = _bundle("uni-s3")
        geom = _geometry("uni-s3")
        rules = _by_id(evaluate_s2(geom, bundle, compiled))
        self.assertEqual(set(rules), {"A1", "P1", "R1", "D1", "C1", "X1"})
        for rid, r in rules.items():
            self.assertEqual(r["implementation"], "IMPLEMENTED", rid)
            self.assertEqual(r["method"], IMPLEMENTED_KINDS[r["kind"]], rid)
            self.assertEqual(r["verifier_version"], S2_VERIFIER_VERSION, rid)
            self.assertFalse(r["gate_eligible"], rid)
            self.assertEqual(r["source_grade"], "INFERRED", rid)
        # R1 cannot see filled reference copper on the routed 2-layer board -> BLOCKED,
        # never zero-ohm / never a guessed plane.
        self.assertEqual(rules["R1"]["status"], "BLOCKED")
        self.assertEqual(rules["R1"]["reason"], "NO_REFERENCE_COPPER_FILL:GND:B.Cu")
        self.assertIsNone(rules["R1"]["metrics"])
        self.assertEqual(rules["R1"]["thresholds"], [])
        self.assertIsNone(rules["R1"]["location"])
        self.assertEqual(rules["R1"]["detail"]["plane_layer"], "B.Cu")
        # D1 has a proven geometric violation on the routed board -> FAIL (priority over
        # the blocked R1 dependency), with Zdiff still unobserved / not fabricated.
        d1 = rules["D1"]
        self.assertEqual(d1["status"], "FAIL")
        self.assertIn("SKEW_EXCEEDED", d1["reason"])
        self.assertGreater(d1["metrics"]["skew_mm"], 0.5)
        self.assertTrue(d1["metrics"]["violations"])
        self.assertEqual(d1["location"]["dependency_statuses"], {"R1": "BLOCKED"})
        zt = {t["limit"]: t for t in d1["thresholds"]}
        for key in ("z_diff_target_ohm", "z_diff_tol_pct"):
            self.assertIsNone(zt[key]["observed"])
            self.assertFalse(zt[key]["applicable"])
            self.assertIsNone(zt[key]["passed"])
            self.assertFalse(zt[key]["gate_eligible"])
        self.assertTrue(d1["location"]["pins"])
        self.assertTrue(d1["location"]["legs"]["p"]["segments"])
        self.assertTrue(d1["location"]["legs"]["n"]["segments"])
        # C1 and X1 are evaluated on real copper.
        self.assertEqual(rules["C1"]["status"], "FAIL")
        self.assertGreater(rules["C1"]["metrics"]["loop_mm"], 6.0)
        self.assertTrue(rules["C1"]["location"]["legs"]["vdd"]["segments"])
        self.assertTrue(rules["C1"]["location"]["legs"]["gnd"]["segments"])
        self.assertEqual(rules["X1"]["status"], "FAIL")
        self.assertGreater(rules["X1"]["metrics"]["exposed_mm"], 2.0)
        self.assertTrue(rules["X1"]["location"]["intervals"])

    def test_r1_fails_closed_without_real_filled_reference_copper(self) -> None:
        bundle, compiled = _bundle("uni-s3")
        geom = _s2_board()
        base = _by_id(evaluate_s2(geom, bundle, compiled))
        self.assertEqual(base["R1"]["status"], "PASS")
        # 1) no zones at all
        g1 = copy.deepcopy(geom)
        g1["zones"] = []
        r1 = _by_id(evaluate_s2(g1, bundle, compiled))["R1"]
        self.assertEqual(r1["status"], "BLOCKED")
        self.assertEqual(r1["reason"], "NO_REFERENCE_COPPER_FILL:GND:B.Cu")
        self.assertIsNone(r1["metrics"])
        self.assertEqual(r1["thresholds"], [])
        self.assertIsNone(r1["location"])
        self.assertFalse(r1["gate_eligible"])
        self.assertEqual(set(r1["detail"]), {"plane_net", "plane_layer", "note"})
        # 2) a raw zone outline that is not filled is NOT copper
        g2 = copy.deepcopy(geom)
        for z in g2["zones"]:
            z["is_filled"] = False
            z["outline_mm"] = [[-2.0, 10.0], [12.0, 10.0], [12.0, 32.0], [-2.0, 32.0]]
        r2 = _by_id(evaluate_s2(g2, bundle, compiled))["R1"]
        self.assertEqual(r2["status"], "BLOCKED")
        self.assertEqual(r2["reason"], "NO_REFERENCE_COPPER_FILL:GND:B.Cu")
        # 3) keepout zone of the reference net is not copper either
        g3 = copy.deepcopy(geom)
        g3["zones"][0]["is_keepout"] = True
        r3 = _by_id(evaluate_s2(g3, bundle, compiled))["R1"]
        self.assertEqual(r3["status"], "BLOCKED")
        self.assertEqual(r3["reason"], "NO_REFERENCE_COPPER_FILL:GND:B.Cu")
        # 4) missing reference mapping fails closed
        b4 = copy.deepcopy(bundle)
        b4["physical"]["stackup"]["references"] = []
        r4 = _by_id(evaluate_s2(geom, b4, compiled))["R1"]
        self.assertEqual(r4["status"], "BLOCKED")
        self.assertEqual(r4["reason"], "MISSING_REFERENCE_MAPPING")
        self.assertIsNone(r4["metrics"])

    def test_d1_blocks_without_verified_zdiff_model_and_fail_wins_over_blocked(self) -> None:
        bundle, compiled = _bundle("uni-s3")
        # Clean pair + R1 PASS -> D1 has no geometric violation, so it must NOT PASS: no
        # verified Zdiff solver/lookup table is available -> BLOCKED, no fabricated reading.
        geom = _s2_board()
        clean = _by_id(evaluate_s2(geom, bundle, compiled))["D1"]
        self.assertEqual(clean["status"], "BLOCKED")
        self.assertEqual(clean["reason"], "Z_DIFF_MODEL_UNAVAILABLE")
        self.assertFalse(clean["gate_eligible"])
        # R1 blocked (no fill), pair still geometrically clean -> blocked dependency.
        nofill = copy.deepcopy(geom)
        nofill["zones"] = []
        dep = _by_id(evaluate_s2(nofill, bundle, compiled))["D1"]
        self.assertEqual(dep["status"], "BLOCKED")
        self.assertEqual(dep["reason"], "DEPENDENCY:R1:BLOCKED")
        self.assertEqual(dep["location"]["dependency_statuses"], {"R1": "BLOCKED"})
        self.assertFalse(dep["gate_eligible"])
        self.assertIsNotNone(dep["metrics"])
        # Same board + proven skew violation: FAIL has priority over BLOCKED dependency.
        bad = copy.deepcopy(nofill)
        n_idx = _find_track_index(bad, "/USB_N", "F.Cu")
        bad["tracks"][n_idx]["x2"] = 36.0
        bad["tracks"][n_idx]["length_mm"] = 6.0
        for pad in bad["pads"]:
            if pad["ref"] == "J1" and pad["pad"] == "A7":
                pad["x_mm"] = 36.0
        fail = _by_id(evaluate_s2(bad, bundle, compiled))["D1"]
        self.assertEqual(fail["status"], "FAIL")
        self.assertEqual(fail["reason"], "SKEW_EXCEEDED")
        self.assertEqual(fail["detail"]["violations"], ["SKEW_EXCEEDED"])
        self.assertFalse(fail["gate_eligible"])

    def test_new_kind_selector_and_limit_gaps_fail_closed_blocked(self) -> None:
        geom = _s2_board()
        bundle, compiled = _bundle("uni-s3")
        # C1 missing selector field
        b = copy.deepcopy(bundle)
        del b["rules"]["rules"]["C1"]["selector"]["cap_g"]
        r = _by_id(evaluate_s2(geom, b, compiled))
        self.assertEqual(r["C1"]["status"], "BLOCKED")
        self.assertEqual(r["C1"]["reason"], "SPEC_MISSING_SELECTOR_FIELD:cap_g")
        self.assertIsNone(r["C1"]["metrics"])
        self.assertFalse(r["C1"]["gate_eligible"])
        # C1 invalid selector: vdd == gnd
        b = copy.deepcopy(bundle)
        b["rules"]["rules"]["C1"]["selector"]["gnd"] = b["rules"]["rules"]["C1"]["selector"]["vdd"]
        r = _by_id(evaluate_s2(geom, b, compiled))
        self.assertEqual(r["C1"]["status"], "BLOCKED")
        self.assertEqual(r["C1"]["reason"], "VDD_GND_SAME_NET")
        # C1 missing limit
        b = copy.deepcopy(bundle)
        del b["rules"]["rules"]["C1"]["limits"]["max_vias"]
        r = _by_id(evaluate_s2(geom, b, compiled))
        self.assertEqual(r["C1"]["status"], "BLOCKED")
        self.assertEqual(r["C1"]["reason"], "SPEC_MISSING_LIMIT:max_vias")
        # X1 missing aggressors list / victim listed as aggressor / missing limit
        b = copy.deepcopy(bundle)
        del b["rules"]["rules"]["X1"]["selector"]["aggressors"]
        r = _by_id(evaluate_s2(geom, b, compiled))
        self.assertEqual(r["X1"]["status"], "BLOCKED")
        self.assertEqual(r["X1"]["reason"], "SPEC_MISSING_SELECTOR_FIELD:aggressors")
        b = copy.deepcopy(bundle)
        b["rules"]["rules"]["X1"]["selector"]["aggressors"] = ["/SCL"]
        r = _by_id(evaluate_s2(geom, b, compiled))
        self.assertEqual(r["X1"]["status"], "BLOCKED")
        self.assertEqual(r["X1"]["reason"], "INVALID_SELECTOR:VICTIM_IN_AGGRESSORS")
        b = copy.deepcopy(bundle)
        del b["rules"]["rules"]["X1"]["limits"]["near_mm"]
        r = _by_id(evaluate_s2(geom, b, compiled))
        self.assertEqual(r["X1"]["status"], "BLOCKED")
        self.assertEqual(r["X1"]["reason"], "SPEC_MISSING_LIMIT:near_mm")
        # R1 single-ended selector is not supported by this proxy
        b = copy.deepcopy(bundle)
        b["rules"]["rules"]["R1"]["selector"]["single_ended"] = True
        r = _by_id(evaluate_s2(geom, b, compiled))
        self.assertEqual(r["R1"]["status"], "BLOCKED")
        self.assertEqual(r["R1"]["reason"], "SINGLE_ENDED_IMPEDANCE_MODEL_UNAVAILABLE")
        # D1 missing skew limit
        b = copy.deepcopy(bundle)
        del b["rules"]["rules"]["D1"]["limits"]["max_skew_mm"]
        r = _by_id(evaluate_s2(geom, b, compiled))
        self.assertEqual(r["D1"]["status"], "BLOCKED")
        self.assertEqual(r["D1"]["reason"], "SPEC_MISSING_LIMIT:max_skew_mm")

    def test_new_kind_verifier_crash_is_evaluator_error_not_fail(self) -> None:
        bundle, compiled = _bundle("uni-s3")
        geom = _s2_board()
        geom["tracks"].append(None)  # malformed geometry triggers an evaluator exception
        rules = _by_id(evaluate_s2(geom, bundle, compiled))
        for rid in ("A1", "P1", "R1", "D1", "C1", "X1"):
            r = rules[rid]
            self.assertEqual(r["status"], "EVALUATOR_ERROR", rid)
            self.assertTrue(r["reason"].startswith("VERIFIER_ERROR:"), rid)
            self.assertIsNone(r["metrics"], rid)
            self.assertFalse(r["gate_eligible"], rid)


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


class ContractRuleIdentityTests(unittest.TestCase):
    def test_distinct_ids_and_dependencies_in_reverse_order(self):
        from openpcb.contract import build_report
        bundle, _ = _bundle("uni-s3")
        rules = bundle["rules"]["rules"]
        rules["A2"] = copy.deepcopy(rules["A1"])
        bundle["physical"]["required_rules"].append("A2")
        bundle["physical"]["required_rules"].remove("P1")
        bundle["physical"]["required_rules"].insert(0, "P1")
        rules["P1"]["depends_on"] = ["A1"]
        rules["A1"]["limits"]["max_rise_c"]["value"] = 0.001
        results = evaluate_s2(_s2_board(), bundle)
        indexed = _by_id(results)
        self.assertEqual(indexed["A1"]["status"], "FAIL")
        self.assertEqual(indexed["A2"]["status"], "PASS")
        self.assertEqual(indexed["P1"]["reason"], "DEPENDENCY:A1:FAIL")
        kwargs = dict(task="uni-s3", scenario="test", spec_sha256="a"*64, integrity="PASS",
                      hard_gates="PASS", original_l3="INDETERMINATE")
        self.assertEqual(build_report(rules=results, **kwargs)["s2_status"], "FAIL")
        with self.assertRaisesRegex(ValueError, "duplicate"):
            build_report(rules=results + [{**indexed["A2"], "id": "A1"}], **kwargs)

    def test_inferred_inputs_and_authoritative_grade(self):
        from openpcb.contract import run_verifier
        bundle, _ = _bundle("uni-s3")
        bundle["rules"]["rules"]["A1"]["limits"]["max_rise_c"]["source"] = "FAB"
        r = _by_id(evaluate_s2(_s2_board(), bundle))["A1"]
        self.assertEqual(r["source_grade"], "INFERRED")
        self.assertFalse(r["gate_eligible"])
        self.assertTrue(all(not t["gate_eligible"] for t in r["thresholds"]))
        res = run_verifier("A1", lambda: {"id": "wrong", "status": "PASS",
                                         "source_grade": "PROCESS", "gate_eligible": True},
                           source_grade="INFERRED")
        self.assertEqual((res["id"], res["source_grade"], res["gate_eligible"]), ("A1", "INFERRED", False))


if __name__ == "__main__":
    unittest.main()
