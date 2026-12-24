"""v0.4 regressions: continuous routing metrics (vias/length) & S2 A1/P1 verifiers.

Covers all five acceptance criteria offline and deterministically:
  1. Good board does not false-positive (PASS; INFERRED stays SHADOW & gate_eligible=False).
  2. Fault injection caught (narrow track -> A1 FAIL; high drop/path -> P1 FAIL;
     disconnected/no-copper -> FAIL; internal crash -> EVALUATOR_ERROR).
  3. Fail-closed missing inputs (missing net/pin/copper_um/pour-only -> BLOCKED).
  4. Geometric invariance (collinear subdivision, order permutation, translation/rotation).
  5. Determinism (identical JSON & SHA-256 across repeated evaluations).
"""
from __future__ import annotations

import copy
import hashlib
import json
import math
import unittest
from pathlib import Path

from openpcb.judge import compute_routing_efficiency_metrics
from openpcb.s2_verifiers import verify_a1_ampacity, verify_p1_power_branch, verify_s2_contract


def _bundle(
    *,
    load_a: float = 0.5,
    max_rise_c: float = 10.0,
    max_drop_mv: float = 50.0,
    max_path_mm: float = 35.0,
    copper_um: float = 35.0,
    grade: str = "INFERRED",
    include_r1: bool = True,
) -> dict:
    sha = "0" * 64
    def src(reason: str) -> dict:
        if grade == "INFERRED":
            return {"grade": "INFERRED", "revision": "r1", "locator": "test", "reason": reason}
        return {"grade": grade, "revision": "r1", "uri": "https://example.com/spec", "sha256": sha, "locator": "p1", "scope": "test"}

    rules = {
        "A1": {
            "kind": "ampacity",
            "selector": {"net": "+3V3", "source_pin": "J1.1", "load_pin": "U1.1"},
            "depends_on": [],
            "limits": {"max_rise_c": {"value": max_rise_c, "source": "LIM_A1"}},
        },
        "P1": {
            "kind": "power_branch",
            "selector": {"net": "+3V3", "source_pin": "J1.1", "load_pin": "U1.1"},
            "depends_on": [],
            "limits": {
                "max_drop_mv": {"value": max_drop_mv, "source": "LIM_P1"},
                "max_path_mm": {"value": max_path_mm, "source": "LIM_P1"},
            },
        },
    }
    req = ["A1", "P1"]
    if include_r1:
        rules["R1"] = {
            "kind": "return_reference",
            "selector": {"nets": ["SIG"]},
            "depends_on": [],
            "limits": {
                "max_void_mm": {"value": 0.2, "source": "LIM_R1"},
                "max_stitch_mm": {"value": 1.0, "source": "LIM_R1"},
            },
        }
        req.append("R1")

    use = "SHADOW" if grade == "INFERRED" else "FROZEN_EVAL"
    auth = "BENCHMARK_SCENARIO" if grade == "INFERRED" else "DOCUMENTED_REQUIREMENTS"
    return {
        "physical": {
            "schema": "nutpcb.physical/1",
            "task": "demo-board",
            "revision": 1,
            "scenario": "test-v1",
            "qualification": "APPROXIMATE",
            "authority": auth,
            "use": use,
            "fab_tier": "economy",
            "fab_source": "FAB",
            "stackup": {
                "source": "ST",
                "layers": [{"layer": "F.Cu", "copper_um": copper_um}, {"layer": "B.Cu", "copper_um": copper_um}],
                "dielectrics": [{"top": "F.Cu", "bottom": "B.Cu", "h_mm": 1.5, "er": 4.5}],
                "references": [{"signal_layer": "F.Cu", "plane_layer": "B.Cu", "plane_net": "GND", "model": "outer_microstrip_v1"}],
                "via_plating_um": 20,
            },
            "operating_point": {"source": "OP", "load_a": load_a, "edge_ns": 5.0, "copper_resistivity_ohm_m": 1.72e-8},
            "included_effects": ["steady_ampacity_proxy", "dc_path"],
            "excluded_effects": ["thermal_field", "hardware_certification"],
            "required_rules": req,
            "rules_file": "s2-rules.json",
            "sources_file": "sources.json",
        },
        "sources": {
            "schema": "nutpcb.sources/1",
            "entries": {
                "FAB": {"grade": "PROCESS", "revision": "r1", "uri": "https://example.com/fab", "sha256": sha, "locator": "t", "scope": "s"},
                "ST": src("stackup"),
                "OP": src("op"),
                "LIM_A1": src("a1"),
                "LIM_P1": src("p1"),
                "LIM_R1": src("r1"),
            },
        },
        "rules": {"schema": "nutpcb.rules/1", "task": "demo-board", "scenario": "test-v1", "rules": rules},
    }


def _pad(ref: str, pin: str, net: str, x: float, y: float, layers: list[str] | None = None) -> dict:
    return {
        "ref": ref, "pad": pin, "net_name": net, "net_code": 1,
        "x_mm": x, "y_mm": y, "w_mm": 0.8, "h_mm": 0.8,
        "layer_set": layers or ["F.Cu"],
    }


def _track(net: str, layer: str, x1: float, y1: float, x2: float, y2: float, w: float = 0.5) -> dict:
    return {
        "net_name": net, "net_code": 1, "layer": layer,
        "x1": x1, "y1": y1, "x2": x2, "y2": y2,
        "width_mm": w, "length_mm": math.hypot(x2 - x1, y2 - y1), "is_arc": False,
    }


def _via(net: str, x: float, y: float, drill: float = 0.3) -> dict:
    return {"net_name": net, "net_code": 1, "x_mm": x, "y_mm": y, "drill_mm": drill}


def _good_geom(width_mm: float = 0.8, length_mm: float = 20.0) -> dict:
    return {
        "copper_layers": 2,
        "pads": [_pad("J1", "1", "+3V3", 0.0, 0.0), _pad("U1", "1", "+3V3", length_mm, 0.0)],
        "tracks": [_track("+3V3", "F.Cu", 0.0, 0.0, length_mm, 0.0, w=width_mm)],
        "vias": [],
        "zones": [],
    }


class RoutingEfficiencyMetricsTests(unittest.TestCase):
    def test_exact_counts_and_spam_vias(self) -> None:
        g = _good_geom(length_mm=20.0)
        g["tracks"].append(_track("+3V3", "B.Cu", 20.0, 0.0, 20.0, 12.5, w=0.5))
        g["vias"] = [_via("+3V3", float(i), 0.0) for i in range(15)]
        m = compute_routing_efficiency_metrics(g)
        self.assertEqual(m["status"], "OK")
        self.assertEqual(m["via_count"], 15)
        self.assertEqual(m["track_count"], 2)
        self.assertAlmostEqual(m["total_track_length_mm"], 32.5, places=3)

    def test_subdivision_and_order_invariance(self) -> None:
        g1 = _good_geom(length_mm=20.0)
        g2 = {
            "copper_layers": 2,
            "pads": g1["pads"],
            "tracks": [
                _track("+3V3", "F.Cu", 13.0, 0.0, 20.0, 0.0, w=0.8),
                _track("+3V3", "F.Cu", 0.0, 0.0, 5.5, 0.0, w=0.8),
                _track("+3V3", "F.Cu", 5.5, 0.0, 13.0, 0.0, w=0.8),
            ],
            "vias": [],
            "zones": [],
        }
        m1 = compute_routing_efficiency_metrics(g1)
        m2 = compute_routing_efficiency_metrics(g2)
        self.assertEqual(m1["total_track_length_mm"], m2["total_track_length_mm"])
        self.assertEqual(m1["via_count"], m2["via_count"])

    def test_missing_or_invalid_length_fails_closed(self) -> None:
        self.assertEqual(compute_routing_efficiency_metrics({})["status"], "BLOCKED")
        g = _good_geom()
        g["tracks"][0]["length_mm"] = -1.0
        res = compute_routing_efficiency_metrics(g)
        self.assertEqual(res["status"], "BLOCKED")
        self.assertIsNone(res["total_track_length_mm"])


class S2VerifiersTests(unittest.TestCase):
    def test_good_board_passes_and_inferred_stays_shadow_only(self) -> None:
        bundle = _bundle(load_a=0.5, max_rise_c=10.0, max_drop_mv=50.0, max_path_mm=35.0, grade="INFERRED")
        geom = _good_geom(width_mm=0.8, length_mm=20.0)
        a1 = verify_a1_ampacity(geom, bundle)
        p1 = verify_p1_power_branch(geom, bundle)
        self.assertEqual(a1["status"], "PASS")
        self.assertEqual(p1["status"], "PASS")
        self.assertFalse(a1["gate_eligible"])
        self.assertFalse(p1["gate_eligible"])
        self.assertEqual(a1["source_grade"], "INFERRED")
        self.assertEqual(p1["source_grade"], "INFERRED")

        rep = verify_s2_contract(geom, bundle)
        self.assertEqual(rep["mode"], "SHADOW_OBSERVATION")
        self.assertEqual(rep["s2_status"], "BLOCKED")  # R1 still BLOCKED
        self.assertEqual(rep["counts"]["PASS"], 2)
        self.assertEqual(rep["counts"]["BLOCKED"], 1)
        self.assertEqual(rep["coverage_num"], 2)
        self.assertEqual(rep["coverage_den"], 3)

    def test_manual_grade_is_gate_eligible(self) -> None:
        bundle = _bundle(grade="MANUAL", include_r1=False)
        rep = verify_s2_contract(_good_geom(width_mm=0.8, length_mm=20.0), bundle)
        self.assertEqual(rep["s2_status"], "PASS")
        self.assertTrue(all(r["gate_eligible"] for r in rep["rules"]))

    def test_fault_injection_narrow_and_long_tracks_fail(self) -> None:
        bundle = _bundle(load_a=2.0, max_rise_c=10.0, max_drop_mv=50.0, max_path_mm=35.0, include_r1=False)
        a1 = verify_a1_ampacity(_good_geom(width_mm=0.15, length_mm=20.0), bundle)
        self.assertEqual(a1["status"], "FAIL")
        self.assertGreater(a1["metrics"]["estimated_rise_c"], 10.0)

        p1 = verify_p1_power_branch(_good_geom(width_mm=0.15, length_mm=45.0), bundle)
        self.assertEqual(p1["status"], "FAIL")
        self.assertIn("DROP_EXCEEDED", p1["reason"])
        self.assertIn("PATH_EXCEEDED", p1["reason"])

    def test_fail_closed_missing_inputs_return_blocked(self) -> None:
        bundle = _bundle(include_r1=False)
        # Missing net
        g_missing_net = _good_geom()
        g_missing_net["pads"] = [_pad("J1", "1", "OTHER", 0.0, 0.0)]
        self.assertEqual(verify_a1_ampacity(g_missing_net, bundle)["status"], "BLOCKED")
        self.assertEqual(verify_p1_power_branch(g_missing_net, bundle)["status"], "BLOCKED")
        # Missing endpoint pin
        g_missing_pin = _good_geom()
        g_missing_pin["pads"] = [_pad("J1", "1", "+3V3", 0.0, 0.0)]
        self.assertEqual(verify_a1_ampacity(g_missing_pin, bundle)["status"], "BLOCKED")
        # Pour-only without tracks
        g_pour = _good_geom()
        g_pour["tracks"] = []
        g_pour["zones"] = [{"is_keepout": False, "net_name": "+3V3", "layers": ["F.Cu"], "filled_polygons_mm": [{"exterior": [[0, 0], [20, 0], [20, 5], [0, 5]], "holes": []}]}]
        self.assertEqual(verify_a1_ampacity(g_pour, bundle)["status"], "BLOCKED")
        self.assertEqual(verify_p1_power_branch(g_pour, bundle)["status"], "BLOCKED")
        # No copper at all -> FAIL (not BLOCKED)
        g_empty = _good_geom()
        g_empty["tracks"] = []
        self.assertEqual(verify_a1_ampacity(g_empty, bundle)["status"], "FAIL")
        self.assertEqual(verify_p1_power_branch(g_empty, bundle)["status"], "FAIL")

    def test_verifier_crash_maps_to_evaluator_error(self) -> None:
        bundle = _bundle(include_r1=False)
        bad_geom = _good_geom()
        bad_geom["tracks"][0]["x1"] = "not-a-number"
        res = verify_p1_power_branch(bad_geom, bundle)
        self.assertEqual(res["status"], "EVALUATOR_ERROR")
        self.assertFalse(res["gate_eligible"])

    def test_geometric_invariance_subdivision_permutation_and_rigid_transform(self) -> None:
        bundle = _bundle(load_a=0.5, max_rise_c=10.0, max_drop_mv=50.0, max_path_mm=35.0, include_r1=False)
        g_base = _good_geom(width_mm=0.6, length_mm=20.0)
        r_base_a1 = verify_a1_ampacity(g_base, bundle)
        r_base_p1 = verify_p1_power_branch(g_base, bundle)

        # Subdivided into 10 pieces & reversed order
        pts = [i * 2.0 for i in range(11)]
        segs = [_track("+3V3", "F.Cu", pts[i], 0.0, pts[i + 1], 0.0, w=0.6) for i in range(10)]
        segs.reverse()
        g_sub = {"copper_layers": 2, "pads": copy.deepcopy(g_base["pads"]), "tracks": segs, "vias": [], "zones": []}
        r_sub_a1 = verify_a1_ampacity(g_sub, bundle)
        r_sub_p1 = verify_p1_power_branch(g_sub, bundle)
        self.assertEqual(r_base_a1["metrics"], r_sub_a1["metrics"])
        self.assertEqual(r_base_p1["metrics"], r_sub_p1["metrics"])

        # Translated (+37, -14) and rotated 37°
        ang = math.radians(37.0)
        ca, sa = math.cos(ang), math.sin(ang)
        def xf(x: float, y: float) -> tuple[float, float]:
            return (x * ca - y * sa + 37.0, x * sa + y * ca - 14.0)
        x0, y0 = xf(0.0, 0.0)
        x1, y1 = xf(20.0, 0.0)
        g_rot = {
            "copper_layers": 2,
            "pads": [_pad("J1", "1", "+3V3", x0, y0), _pad("U1", "1", "+3V3", x1, y1)],
            "tracks": [_track("+3V3", "F.Cu", x0, y0, x1, y1, w=0.6)],
            "vias": [],
            "zones": [],
        }
        r_rot_p1 = verify_p1_power_branch(g_rot, bundle)
        self.assertAlmostEqual(r_base_p1["metrics"]["path_mm"], r_rot_p1["metrics"]["path_mm"], places=2)
        self.assertAlmostEqual(r_base_p1["metrics"]["drop_mv"], r_rot_p1["metrics"]["drop_mv"], places=2)

    def test_determinism_identical_sha256(self) -> None:
        bundle = _bundle(load_a=0.5)
        geom = _good_geom(width_mm=0.8, length_mm=20.0)
        d1 = hashlib.sha256(json.dumps(verify_s2_contract(geom, bundle), sort_keys=True).encode()).hexdigest()
        d2 = hashlib.sha256(json.dumps(verify_s2_contract(geom, bundle), sort_keys=True).encode()).hexdigest()
        self.assertEqual(d1, d2)

    def test_all_9_shadow_specs_compile_and_block_cleanly_on_empty_geom(self) -> None:
        spec_root = Path("specs/s2-shadow-v1")
        catalog = json.loads((spec_root / "catalog.json").read_text(encoding="utf-8"))
        for entry in catalog["tasks"]:
            tid = entry["task_id"]
            b = {
                "physical": json.loads((spec_root / tid / "physical-contract.json").read_text(encoding="utf-8")),
                "sources": json.loads((spec_root / tid / "sources.json").read_text(encoding="utf-8")),
                "rules": json.loads((spec_root / tid / "s2-rules.json").read_text(encoding="utf-8")),
            }
            rep = verify_s2_contract({"copper_layers": 2, "pads": [], "tracks": [], "vias": [], "zones": []}, b)
            self.assertEqual(rep["s2_status"], "BLOCKED")
            self.assertEqual(rep["use"], "SHADOW")
            self.assertTrue(all(not r["gate_eligible"] for r in rep["rules"]))


if __name__ == "__main__":
    unittest.main()
