"""Offset pad regressions, including opt-in replay of the retained pico-rgb board."""
import os
from pathlib import Path
import re
import tempfile
import unittest

from openpcb.judge import _check_python_connectivity, _drill_hole_polygon, _pad_polygon
from scripts.rejudge_astra import load_inputs, prepare, runner


class CopperGeometry(unittest.TestCase):
    def setUp(self):
        self.pad = dict(x_mm=1, y_mm=1, w_mm=0.4, h_mm=0.5, drill_mm=0.2,
                        shape="rect", orientation_deg=90, net_code=1, net_name="test",
                        layer_set=["F.Cu", "B.Cu"], copper_centers_mm={"F.Cu": [1, 1.9]})

    def test_world_center_not_rotated_twice_and_drill_not_shifted(self):
        for layer, y in (("F.Cu", 1.9), ("B.Cu", 1)):
            poly = _pad_polygon(self.pad, layer=layer)
            self.assertAlmostEqual(poly.centroid.y, y)
            self.assertAlmostEqual(poly.centroid.x, 1)
        self.assertAlmostEqual(_drill_hole_polygon(self.pad).centroid.y, 1)

    def test_layer_specific_contact_and_no_phantom_contact_at_anchor(self):
        far = dict(self.pad, x_mm=4, y_mm=1.9, copper_centers_mm={})
        track = dict(net_code=1, layer="F.Cu", x1=1, y1=1.9, x2=4, y2=1.9, width_mm=0.1)
        geom = dict(pads=[self.pad, far], tracks=[track], vias=[], zones=[])
        self.assertEqual(_check_python_connectivity(geom), [])
        track["layer"] = "B.Cu"
        self.assertEqual([f.net_name for f in _check_python_connectivity(geom)], ["test"])
        track.update(layer="F.Cu", y1=1)
        self.assertEqual([f.rule_id for f in _check_python_connectivity(geom)], ["L1_NET_DISCONNECTED"])


# UUIDs in the SHA-256-locked original. Each control removes just one segment.
CUTS = {
    "/ADC_VREF": "72fdd06e-f320-485f-a45c-c9e55f969922",
    "/L1_PWM_R": "b030157a-f010-4077-8d6b-3be2e01baf00",
    "/L1_PWM_G": "19ce1b01-0e9f-4bb1-8226-229a3647c65b",
    "/L1_PWM_B": "c2b294ea-fc3b-4d93-870a-93e362ca8d65",
    "/L3_PWM_R": "ea95732d-4715-4858-8842-b1d4d72b736f",
    "/L3_PWM_G": "31833eb0-b00c-4ae1-a6c8-0bfdf768fe50",
    "/L3_PWM_B": "02b6392c-be15-4373-8cf8-64e7ccc8a482",
}


@unittest.skipUnless(os.getenv("NUTPCB_PAD_REPLAY"), "requires the retained Astra jobs and judge image")
class PicoReplay(unittest.TestCase):
    def test_original_cuts_and_tamper(self):
        archive = Path(os.environ["NUTPCB_PAD_REPLAY"]).resolve()
        image = runner.image_id(os.environ["NUTPCB_PAD_IMAGE"])
        run, catalog = load_inputs()
        row = next(r for r in run["tasks"] if r["task_id"] == "pico-rgb")
        self.assertEqual({f["net_name"] for f in row["verdict"]["findings"]
                          if f["rule_id"] == "L1_NET_DISCONNECTED"}, set(CUTS))
        with tempfile.TemporaryDirectory(dir=runner.ROOT, prefix=".pico-") as tmp:
            trusted = prepare(Path(tmp).resolve(), catalog["pico-rgb"], row, run,
                              archive / "jobs", archive / "export/git")
            path = trusted / "candidate.kicad_pcb"
            original = path.read_bytes()

            def check(data):
                path.write_bytes(data)
                verdict, _ = runner.score(image, trusted, 300)
                self.assertIsNotNone(verdict)
                self.assertEqual(verdict["judge_version"], runner.JUDGE_V04_VERSION)
                return verdict

            result = check(original)
            self.assertEqual(result["hard_gates_status"], "PASS")
            self.assertEqual(result["drc_summary"]["unconnected_count"], 0)
            self.assertEqual(result["drc_summary"]["error_count"], 0)
            segments = re.findall(rb'(?ms)^\t\(segment\n.*?^\t\)\n', original)
            for net, uid in CUTS.items():
                with self.subTest(net=net):
                    segment, = [s for s in segments if uid.encode() in s]
                    result = check(original.replace(segment, b"", 1))
                    self.assertEqual(result["hard_gates_status"], "FAIL")
                    self.assertEqual(result["drc_summary"]["unconnected_count"], 1)
                    self.assertEqual([f["net_name"] for f in result["findings"]
                                      if f["rule_id"] == "L1_NET_DISCONNECTED"], [net])
            changed = original.replace(b"(offset 0.9 0)", b"(offset 0.7 0)", 1)
            self.assertNotEqual(changed, original)
            self.assertEqual(check(changed)["integrity"], "BLOCKED")
