"""Judge geometry and BLE controls. Retained solver outputs stay outside Git."""
from copy import deepcopy
import json
import os
from pathlib import Path
import tempfile
import unittest

from shapely.geometry import Point

from openpcb.judge import (
    _check_l2_fab_annular_ring, _check_python_connectivity, _copper_digest, _pad_polygon,
)
from openpcb.kicad_runner import inspect_board_pcbnew
from scripts.ble_rejudge import ROOT, SEGMENT, inputs, mutations, prepare, runner


class CopperControls(unittest.TestCase):
    def test_effective_polygon_uses_world_coordinates_preserves_holes_and_layers(self):
        outer = [[1, 1], [5, 1], [5, 5], [1, 5]]
        hole = [[2, 2], [4, 2], [4, 4], [2, 4]]
        face = {"exterior": outer, "holes": [hole]}
        pad = dict(shape="custom", x_mm=9, y_mm=9, orientation_deg=90,
                   copper_centers_mm={"F.Cu": [2, 3]}, copper_polygons_mm={"F.Cu": [face]})
        copper = _pad_polygon(pad, layer="F.Cu")
        self.assertTrue(copper.contains(Point(1.5, 1.5)))
        self.assertFalse(copper.contains(Point(3, 3)))
        with self.assertRaises(ValueError):
            _pad_polygon(pad, layer="B.Cu")
        expected = _copper_digest(pad)
        outer.reverse()
        hole.append(hole.pop(0))
        self.assertEqual(_copper_digest(pad), expected)
        face["holes"] = []
        self.assertNotEqual(_copper_digest(pad), expected)

    def test_offset_pth_ring_uses_fixed_drill_and_thinnest_layer(self):
        pad = dict(shape="rect", ref="J1", pad="1", x_mm=1, y_mm=1, is_th=True,
                   drill_mm=0.4, w_mm=1, h_mm=1, layer_set=["F.Cu", "B.Cu"])
        self.assertFalse(_check_l2_fab_annular_ring({"pads": [pad]}, 0.15))
        pad["copper_centers_mm"] = {"B.Cu": [1.2, 1]}
        finding, = _check_l2_fab_annular_ring({"pads": [pad]}, 0.15)
        self.assertAlmostEqual(finding.measured, 0.10)

    def test_short_bends_distinct_and_order_invariant(self):
        from openpcb.judge import evaluate_track_angle_craft

        # Four short runs (<25 um each) in a rounded bend. Every actual interior
        # angle is >145 degrees. The same tolerance must still catch a short 90.
        curve = [(0.1051, 0.1623), (0.011, 0.0682), (0, 0.0477), (0.0023, 0.0247),
                 (0.017, 0.0067), (0.0392, 0), (0.9455, 0)]
        for path, score in ((curve, 100), ([(0, 0), (1, 0), (1, 0.02)], 98)):
            for points in (path, path[::-1]):
                tracks = [dict(x1=x, y1=y, x2=u, y2=v, net_name="N", net_code=1, layer="F.Cu")
                          for (x, y), (u, v) in zip(points, points[1:])]
                for ordered in (tracks, tracks[::-1], tracks[1::2] + tracks[::2]):
                    self.assertEqual(evaluate_track_angle_craft({"tracks": ordered})["score_100"], score)

    def test_independent_mutations(self):
        board = b"\n".join(
            f'(segment (start 0 {y}) (end 10 {y}) (width 0.2) (layer "F.Cu") (net {y}) (uuid "{y}"))'.encode()
            for y in (1, 2))
        edits = dict(mutations(board))
        self.assertEqual(edits, dict(mutations(board)))
        self.assertEqual(len(set(edits.values()) | {board}), 6)
        self.assertEqual({k: len(SEGMENT.findall(v)) for k, v in edits.items()},
                         dict(reorder=2, split=3, short=3, open=1, width=2))
        self.assertIn(b"(end 5 1)", edits["split"])
        self.assertIn(b"(start 5 1)", edits["split"])
        self.assertIn(b"(start 0 1) (end 0 2)", edits["short"])
        self.assertEqual(edits["width"].replace(b"(width 0.01)", b"(width 0.2)"), board)


@unittest.skipUnless(os.getenv("NUTPCB_SOL_REPLAY"), "requires SHA-locked Sol jobs")
class SolReplay(unittest.TestCase):
    def test_power_mon_custom_contact_and_one_real_cut(self):
        jobs = Path(os.environ["NUTPCB_SOL_REPLAY"])
        cache = Path(os.environ["NUTPCB_PAD_REPLAY"]) / "export/git"
        image = runner.image_id(os.environ["NUTPCB_PAD_IMAGE"])
        _, _, records = inputs("gpt62-sol-s1", "routing-tasks.json", jobs, cache, image, 9)
        run, row, entry, _, _, usage, _ = next(job for job in records if job[1]["task_id"] == "power-mon")
        self.assertEqual([f["net_name"] for f in row["verdict"]["findings"]
                          if f["rule_id"] == "L1_NET_DISCONNECTED"], ["P21"])
        with tempfile.TemporaryDirectory(dir=ROOT, prefix=".tmp_sol_") as tmp:
            trusted = prepare(Path(tmp), entry, row, run, jobs, cache, usage=usage)
            path = trusted / "candidate.kicad_pcb"
            geom = inspect_board_pcbnew(path)
            self.assertEqual(_check_python_connectivity(geom), [])
            anchor = deepcopy(geom)
            pad, = [p for p in anchor["pads"] if (p["ref"], p["pad"]) == ("JP12", "2")]
            self.assertIn("B.Cu", pad.pop("copper_polygons_mm"))
            pad["shape"] = "rect"
            self.assertEqual([f.net_name for f in _check_python_connectivity(anchor)], ["P21"])
            original = path.read_bytes()
            segment, = [s for s in SEGMENT.findall(original) if b"3511b40c-d3bf-404b-ad42-c76363b49edb" in s]
            for cut, expected, count in ((False, "PASS", 0), (True, "FAIL", 2)):
                with self.subTest(cut=cut):
                    path.write_bytes(original.replace(segment, b"", 1) if cut else original)
                    v, _ = runner.score(image, trusted, 300)
                    self.assertEqual(v["hard_gates_status"], expected)
                    self.assertEqual(v["native_connectivity"]["unconnected_count"], count)
                    self.assertEqual(v["drc_summary"]["unconnected_count"], count)
                    self.assertEqual([f["net_name"] for f in v["findings"]
                                      if f["rule_id"] == "L1_NET_DISCONNECTED"], ["P21"] if cut else [])


class PublishedReplay(unittest.TestCase):
    def test_sol_inputs_and_ble_coverage(self):
        def load(name, file="benchmark-run.json"):
            return json.loads((ROOT / "reports" / name / file).read_text())

        sol = load("gpt62-sol-s1")
        ext = load("gpt62-astra-extension")
        replay = load("gpt62-sol-rejudge")
        checks = load("gpt62-sol-rejudge", "ble.json")
        self.assertEqual(checks["sol_rejudge_run_id"], replay["run_id"])
        self.assertNotEqual(sol["run_id"], replay["run_id"])
        self.assertEqual(checks["environment"], replay["environment"])
        self.assertEqual(sol["solver"], replay["solver"])
        self.assertEqual(sol["timing"], replay["timing"])
        self.assertEqual(len(replay["tasks"]), 9)
        for old, new in zip(sol["tasks"], replay["tasks"], strict=True):
            for key in old.keys() - {"verdict", "judge_wall_s"}:
                self.assertEqual(old[key], new[key])
            for key in ("drc_summary", "routing_metrics", "craft"):
                self.assertEqual(runner.stable_verdict(old["verdict"])[key],
                                 runner.stable_verdict(new["verdict"])[key])
        sources = {(r["run_id"], t["task_id"]): t for r in (sol, ext) for t in r["tasks"]}
        self.assertEqual(len(sources), 21)
        for row in checks["tasks"]:
            source = sources.pop((row["source_run_id"], row["task_id"]))
            self.assertEqual(row["candidate_sha256"], source["candidate_sha256"])
            self.assertEqual(row["previous"], source["verdict"]["hard_gates_status"])
            self.assertEqual(row["previous_craft"], source["verdict"]["craft"]["track_angle"]["score_100"])
            self.assertTrue(row["recompute_match"])
            self.assertEqual(row["original"]["status"], "PASS")
            cases = row["cases"]
            self.assertEqual(set(cases), {"reorder", "split", "short", "open", "width"})
            self.assertEqual(len({case["sha256"] for case in cases.values()} | {row["candidate_sha256"]}), 6)
            for edit in ("reorder", "split"):
                self.assertEqual(cases[edit]["metrics"], row["original"])
            for edit, rule in (("short", "L1_GEOM_CROSS_NET_SHORT"), ("open", "L1_NET_DISCONNECTED"),
                               ("width", "L2_FAB_MIN_TRACK")):
                self.assertEqual(cases[edit]["metrics"]["status"], "FAIL")
                self.assertIn(rule, cases[edit]["failures"])
            self.assertGreater(cases["open"]["metrics"]["native_opens"], 0)
            self.assertGreater(cases["open"]["metrics"]["unconnected"], 0)
        self.assertEqual(sources, {})
