"""v0.4 regressions: Craft angle grading and L3 false-positive fixes.

Offline, deterministic geometry fixtures pin the exact behaviours required by the
physical-contract v0.4 landing:
  * 135° rule is Craft-only: ordinary net soft, high-speed/differential hard severity,
    never part of L1/L2 hard gates.
  * pour-only power net without tracks is INDETERMINATE for both ampacity and IR drop
    (never PASS, never silently skipped).
  * per-layer reference mapping; a single global ref plane is never copied over
    multi-layer signal routes.
  * missing stackup copper_oz / er / dielectric_h_mm never falls back to silent defaults.
"""
from __future__ import annotations

import unittest

from openpcb.judge import _evaluate_layer3_electrical, evaluate_track_angle_craft


def _pad(ref: str, pad: str, net: str, x: float, y: float, layers: list[str] | None = None) -> dict:
    return {
        "ref": ref, "pad": pad, "net_code": 1, "net_name": net, "x_mm": x, "y_mm": y,
        "w_mm": 0.6, "h_mm": 0.6, "shape": "rect", "orientation_deg": 0.0,
        "is_npth": False, "is_th": False, "layer_set": layers or ["F.Cu"],
    }


def _track(net: str, layer: str, x1: float, y1: float, x2: float, y2: float, w: float = 0.3, code: int = 1) -> dict:
    return {
        "net_code": code, "net_name": net, "layer": layer, "x1": x1, "y1": y1,
        "x2": x2, "y2": y2, "width_mm": w, "length_mm": abs(x2 - x1) + abs(y2 - y1), "is_arc": False,
    }


def _plane(net: str, layer: str, bounds: tuple[float, float, float, float]) -> dict:
    x1, y1, x2, y2 = bounds
    return {
        "is_keepout": False, "net_name": net, "layers": [layer],
        "filled_polygons_mm": [{"layer": layer, "exterior": [[x1, y1], [x2, y1], [x2, y2], [x1, y2]], "holes": []}],
    }


def _geom(*, tracks=None, pads=None, zones=None, layers: int = 2) -> dict:
    return {
        "copper_layers": layers, "tracks": tracks or [], "vias": [],
        "pads": pads or [], "zones": zones or [],
    }


class TrackAngleCraftTests(unittest.TestCase):
    def test_ordinary_90_bend_is_soft_and_publicly_penalized(self) -> None:
        g = _geom(tracks=[
            _track("SIG", "F.Cu", 10, 10, 20, 10),
            _track("SIG", "F.Cu", 20, 10, 20, 20),
        ])
        craft = evaluate_track_angle_craft(g)
        self.assertFalse(craft["hard_gate"])
        self.assertEqual(craft["total_violations"], 1)
        self.assertEqual(craft["by_severity"], {"soft": 1, "hard": 0})
        self.assertEqual(craft["deduction_points"], 2)
        self.assertEqual(craft["score_100"], 98)
        self.assertEqual(craft["violations"][0]["severity"], "soft")
        self.assertEqual(craft["violations"][0]["net"], "SIG")
        self.assertEqual(craft["violations"][0]["location_mm"], [20.0, 10.0])

    def test_high_speed_and_differential_are_hard_severity_only_in_craft(self) -> None:
        g = _geom(tracks=[
            _track("CLK", "F.Cu", 10, 10, 20, 10, code=2),
            _track("CLK", "F.Cu", 20, 10, 20, 20, code=2),
            _track("D_P", "F.Cu", 10, 25, 20, 25, code=3),
            _track("D_P", "F.Cu", 20, 25, 20, 35, code=3),
            _track("SIG", "F.Cu", 10, 50, 20, 50, code=4),
            _track("SIG", "F.Cu", 20, 50, 25, 55, code=4),  # 135° -> allowed
        ])
        craft = evaluate_track_angle_craft(g, high_speed_nets={"CLK"}, differential_nets={"D_P", "D_N"})
        self.assertFalse(craft["hard_gate"])
        self.assertEqual(craft["by_severity"], {"soft": 0, "hard": 2})
        self.assertEqual(craft["soft_deduction_points"], 0)
        self.assertEqual(craft["hard_deduction_points"], 20)
        self.assertEqual(craft["score_100"], 80)
        self.assertEqual(craft["by_net"], {"CLK": 1, "D_P": 1})
        self.assertTrue(all(v["severity"] == "hard" for v in craft["violations"]))
        self.assertEqual({v["reason"] for v in craft["violations"]}, {"HIGH_SPEED_OR_DIFF"})

    def test_135_and_upper_angle_have_no_violation(self) -> None:
        g = _geom(tracks=[
            _track("SIG", "F.Cu", 10, 10, 20, 10),
            _track("SIG", "F.Cu", 20, 10, 25, 15),
        ])
        craft = evaluate_track_angle_craft(g)
        self.assertEqual(craft["total_violations"], 0)
        self.assertEqual(craft["score_100"], 100)


class L3PourOnlyTests(unittest.TestCase):
    def test_pour_without_tracks_never_passes_ampacity_or_skips_ir_drop(self) -> None:
        # Deliberately tiny 1x1 mm same-net patch touching only one pad: old v0.3.3 returned PASS.
        g = _geom(
            pads=[_pad("J1", "1", "PWR", 0.0, 0.0)],
            zones=[_plane("PWR", "F.Cu", (0.0, 0.0, 1.0, 1.0))],
        )
        spec = {
            "stackup": {"copper_oz": 1.0, "er": 4.4, "dielectric_h_mm": 0.2},
            "power_nets": [{"net": "PWR", "current_a": 3.0, "max_delta_t_c": 10.0, "max_ir_drop_v": 0.15}],
        }
        status, findings, metrics = _evaluate_layer3_electrical(g, spec)
        self.assertEqual(status, "INDETERMINATE")
        by_rule = {(f.rule_id, f.status) for f in findings}
        self.assertIn(("E1_AMPACITY_IPC2221_PROXY", "INDETERMINATE"), by_rule)
        self.assertIn(("E1_IR_DROP", "INDETERMINATE"), by_rule)
        self.assertFalse(any(f.rule_id in {"E1_AMPACITY_IPC2221_PROXY", "E1_IR_DROP"} and f.status == "PASS" for f in findings))
        self.assertEqual(metrics["indeterminate_checks"], 2)
        self.assertEqual(metrics["details"]["ampacity"][0]["status"], "INDETERMINATE")
        self.assertEqual(metrics["details"]["ampacity"][0]["reason"], "POUR_WITHOUT_TRACKS_NO_VALIDATED_MODEL")
        self.assertEqual(metrics["details"]["ir_drop"][0]["status"], "INDETERMINATE")


class L3StackupMissingTests(unittest.TestCase):
    def _power_geom(self) -> dict:
        return _geom(
            pads=[_pad("J1", "1", "PWR", 0, 0), _pad("U1", "1", "PWR", 10, 0)],
            tracks=[_track("PWR", "F.Cu", 0, 0, 10, 0)],
        )

    def test_missing_copper_oz_indeterminates_ampacity_and_ir_drop(self) -> None:
        spec = {"stackup": {"er": 4.4, "dielectric_h_mm": 0.2}, "power_nets": [{"net": "PWR", "current_a": 1.0, "max_delta_t_c": 10.0, "max_ir_drop_v": 0.15}]}
        status, findings, metrics = _evaluate_layer3_electrical(self._power_geom(), spec)
        self.assertEqual(status, "INDETERMINATE")
        amp = [f for f in findings if f.rule_id == "E1_AMPACITY_IPC2221_PROXY"]
        ir = [f for f in findings if f.rule_id == "E1_IR_DROP"]
        self.assertEqual([f.status for f in amp], ["INDETERMINATE"])
        self.assertEqual([f.status for f in ir], ["INDETERMINATE"])
        self.assertIn("MISSING_STACKUP_COPPER_OZ", str(metrics["details"]["ampacity"]) + str(metrics["details"]["ir_drop"]))

    def test_missing_er_alone_indeterminates_impedance(self) -> None:
        g = self._power_geom()
        spec = {"stackup": {"copper_oz": 1.0, "dielectric_h_mm": 0.2},
                "high_speed_nets": [{"net": "PWR", "edge_rate_ns": 5.0, "target_z0_ohm": 50.0, "z0_tolerance_pct": 15.0, "require_solid_ref_plane": False}]}
        status, findings, metrics = _evaluate_layer3_electrical(g, spec)
        self.assertEqual(status, "INDETERMINATE")
        imp = [f for f in findings if f.rule_id == "E3_IMPEDANCE_MISMATCH"]
        self.assertEqual([f.status for f in imp], ["INDETERMINATE"])
        self.assertIn("MISSING_STACKUP:er", metrics["details"]["impedance"][0]["reason"])

    def test_missing_dielectric_h_alone_indeterminates_impedance(self) -> None:
        g = self._power_geom()
        spec = {"stackup": {"copper_oz": 1.0, "er": 4.4},
                "high_speed_nets": [{"net": "PWR", "edge_rate_ns": 5.0, "target_z0_ohm": 50.0, "z0_tolerance_pct": 15.0, "require_solid_ref_plane": False}]}
        status, findings, metrics = _evaluate_layer3_electrical(g, spec)
        self.assertEqual(status, "INDETERMINATE")
        imp = [f for f in findings if f.rule_id == "E3_IMPEDANCE_MISMATCH"]
        self.assertEqual([f.status for f in imp], ["INDETERMINATE"])
        self.assertIn("MISSING_STACKUP:dielectric_h_mm", metrics["details"]["impedance"][0]["reason"])


class L3PerLayerReferenceTests(unittest.TestCase):
    def _multi_layer_geom(self) -> dict:
        return _geom(
            layers=4,
            pads=[_pad("U1", "1", "CLK", 0, 0), _pad("U2", "1", "CLK", 10, 0)],
            tracks=[
                _track("CLK", "F.Cu", 0, 0, 10, 0),
                _track("CLK", "B.Cu", 0, 0, 10, 0),
            ],
            zones=[
                _plane("GND", "In1.Cu", (-5, -5, 15, 5)),
                _plane("GND", "In2.Cu", (-5, -5, 15, 5)),
            ],
        )

    def _spec(self, **stackup_extra) -> dict:
        stackup = {"copper_oz": 1.0, "er": 4.4, "dielectric_h_mm": 0.2, **stackup_extra}
        return {
            "stackup": stackup,
            "high_speed_nets": [{"net": "CLK", "edge_rate_ns": 1.0, "require_solid_ref_plane": True}],
        }

    def test_global_ref_never_used_for_second_signal_layer(self) -> None:
        g = self._multi_layer_geom()
        spec = self._spec(ref_plane_layer="In1.Cu", ref_plane_net="GND")
        status, findings, metrics = _evaluate_layer3_electrical(g, spec)
        self.assertEqual(status, "INDETERMINATE")
        e2 = [f for f in findings if f.rule_id == "E2_RETURN_PATH_SPLIT"]
        self.assertEqual([f.status for f in e2], ["INDETERMINATE"])
        rp = metrics["details"]["return_path"][0]
        self.assertEqual(rp["status"], "INDETERMINATE")
        self.assertEqual({e["signal_layer"] for e in rp["per_layer"]}, {"F.Cu", "B.Cu"})
        self.assertTrue(all(e["status"] == "INDETERMINATE" and e["reason"] == "MISSING_LAYER_REFERENCE_MAP" for e in rp["per_layer"]))

    def test_explicit_per_layer_mapping_passes_both_layers(self) -> None:
        g = self._multi_layer_geom()
        spec = self._spec(ref_plane_layer="In1.Cu", ref_plane_net="GND", references=[
            {"signal_layer": "F.Cu", "plane_layer": "In1.Cu", "plane_net": "GND", "model": "outer_microstrip_v1"},
            {"signal_layer": "B.Cu", "plane_layer": "In2.Cu", "plane_net": "GND", "model": "outer_microstrip_v1"},
        ])
        status, findings, metrics = _evaluate_layer3_electrical(g, spec)
        e2 = [f for f in findings if f.rule_id == "E2_RETURN_PATH_SPLIT"]
        self.assertEqual(status, "PASS")
        self.assertEqual([f.status for f in e2], ["PASS"])
        rp = metrics["details"]["return_path"][0]
        self.assertEqual(rp["status"], "PASS")
        self.assertEqual({e["signal_layer"]: e["ref_layer"] for e in rp["per_layer"]}, {"F.Cu": "In1.Cu", "B.Cu": "In2.Cu"})

    def test_partial_reference_map_indeterminates_unmapped_layer(self) -> None:
        g = self._multi_layer_geom()
        spec = self._spec(ref_plane_layer="In1.Cu", ref_plane_net="GND", references=[
            {"signal_layer": "F.Cu", "plane_layer": "In1.Cu", "plane_net": "GND", "model": "outer_microstrip_v1"},
        ])
        status, findings, metrics = _evaluate_layer3_electrical(g, spec)
        self.assertEqual(status, "INDETERMINATE")
        per = {e["signal_layer"]: e for e in metrics["details"]["return_path"][0]["per_layer"]}
        self.assertEqual(per["F.Cu"]["status"], "PASS")
        self.assertEqual(per["B.Cu"]["status"], "INDETERMINATE")
        self.assertEqual(per["B.Cu"]["reason"], "MISSING_LAYER_REFERENCE_MAP")

    def test_missing_fill_is_not_outline_or_other_layer_copper(self):
        spec = self._spec(layer_references={
            "F.Cu": {"plane_layer": "In1.Cu", "plane_net": "GND"},
            "B.Cu": {"plane_layer": "In2.Cu", "plane_net": "GND"},
        })
        for filled_elsewhere in (False, True):
            with self.subTest(filled_elsewhere=filled_elsewhere):
                g = self._multi_layer_geom()
                zone = g["zones"][0]
                zone["outline_mm"] = zone["filled_polygons_mm"][0]["exterior"]
                if filled_elsewhere:
                    zone["layers"].append("In2.Cu")
                    zone["filled_polygons_mm"][0]["layer"] = "In2.Cu"
                else:
                    zone["filled_polygons_mm"].clear()
                self.assertEqual(_evaluate_layer3_electrical(g, spec)[0], "INDETERMINATE")

    def test_only_copper_keepout_on_reference_layer_creates_split(self):
        spec = self._spec(layer_references={
            "F.Cu": {"plane_layer": "In1.Cu", "plane_net": "GND"},
            "B.Cu": {"plane_layer": "In2.Cu", "plane_net": "GND"},
        })
        for layer, copper, expected in (
            ("F.Cu", True, "PASS"), ("In1.Cu", False, "PASS"), ("In1.Cu", True, "FAIL"),
        ):
            with self.subTest(layer=layer, copper=copper):
                g = self._multi_layer_geom()
                g["zones"].append({"is_keepout": True, "keepout_copper": copper, "layers": [layer],
                                   "outline_mm": [[3,-2], [6,-2], [6,2], [3,2]]})
                _, _, one = _evaluate_layer3_electrical(g, spec)
                g["tracks"] = [_track("CLK", "F.Cu", i / 11.5, 0, (i + 1) / 11.5, 0)
                               for i in range(115)] + [g["tracks"][1]]
                status, _, many = _evaluate_layer3_electrical(g, spec)
                self.assertEqual(status, expected)
                self.assertEqual(one["details"]["return_path"], many["details"]["return_path"])

    def test_invalid_numeric_electrical_inputs_are_indeterminate(self):
        for value in (None, "abc", float("inf")):
            self.assertEqual(_evaluate_layer3_electrical(
                _geom(), {"power_nets": [{"net": "V", "current_a": value}]})[0], "INDETERMINATE")
        pads = [_pad("U1", "1", "A", 0, 0), _pad("U2", "1", "B", 0, 1)]
        g = _geom(pads=pads, tracks=[_track("A", "F.Cu", 0, 0, 10, 0), _track("B", "F.Cu", 0, 1, 10, 1)])
        pair = {"aggressor": "A", "victim": "B", "edge_rate_ns": 1.0, "min_spacing_mm": 0.6, "max_next_pct": 5}
        for field in ("edge_rate_ns", "min_spacing_mm", "max_next_pct"):
            spec = {"stackup": {"dielectric_h_mm": 0.2},
                    "crosstalk_pairs": [{k: v for k, v in pair.items() if k != field}]}
            self.assertEqual(_evaluate_layer3_electrical(g, spec)[0], "INDETERMINATE")


if __name__ == "__main__":
    unittest.main()
