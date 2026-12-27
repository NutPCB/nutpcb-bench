import hashlib
import json
import os
from pathlib import Path
import shutil
import tempfile
import unittest

from openpcb.dsn_export import KEYS, MINIMA, POLICY, _nm, align_default, verify_export
from openpcb.kicad_runner import export_dsn

ROOT = Path(__file__).resolve().parents[1]
DSN = """(pcb "space (board)"
 (parser (string_quote "))
 (unit um)
 (structure (layer F.Cu) (layer B.Cu)
   (via "Via[0-1]_800:400_um" "Via[0-1]_500:200_um")
   (rule (width 250.5)))
 (library
   (padstack "Via[0-1]_800:400_um"
      (shape (circle F.Cu 800)) (shape (circle B.Cu 800)))
   (padstack "Via[0-1]_500:200_um"
      (shape (circle F.Cu 500)) (shape (circle B.Cu 500))))
 (network
   (class other (circuit (use_via "Via[0-1]_500:200_um")) (rule (width 100)))
   (class kicad_default "net (with spaces)" (circuit (use_via "Via[0-1]_800:400_um"))
     (rule (width 250.5)))))
"""


class DsnFloorTests(unittest.TestCase):
    def test_independent_minima_and_annulus(self):
        original = (250000, 800000, 400000)
        self.assertEqual(align_default(original, (200000, 600000, 300000, 100000)), original)
        self.assertEqual(align_default(original, (300000, 0, 0, 0)), (300000, 800000, 400000))
        self.assertEqual(align_default(original, (0, 950000, 0, 0)), (250000, 950000, 400000))
        self.assertEqual(align_default(original, (0, 0, 700000, 150000)), (250000, 1000000, 700000))
        self.assertEqual(align_default(original, (0, 1410123, 0, 0))[1], 1410130)
        self.assertEqual(_nm(0.1524), 152400)
        for v in (True, -1, float("nan"), float("inf"), "0.5", None):
            with self.subTest(v=v), self.assertRaises(ValueError):
                _nm(v)

    def test_readback_checks_both_widths_binding_drill_and_all_copper_layers(self):
        expected = (250500, 800000, 400000)
        verify_export(DSN, expected)
        for change in (DSN.replace("width 250.5", "width 225", 1),
                       DSN.replace("(rule (width 250.5)))))", "(rule (width 200)))))"),
                       DSN.replace("800:400", "800:300"),
                       DSN.replace('use_via "Via[0-1]_800', 'use_via "Via[0-1]_600'),
                       DSN.replace("B.Cu 800", "B.Cu 600"),
                       DSN.replace("(shape (circle F.Cu 800))", ""),
                       DSN.replace("(unit um)", "(unit mil)"), DSN[:-3]):
            with self.subTest(dsn=change), self.assertRaises(ValueError):
                verify_export(change, expected)

    def test_published_baseline_is_complete_and_independently_aligned(self):
        feed = json.loads((ROOT / "docs/data/freerouting-project-minima.json").read_text())
        tasks = json.loads((ROOT / "docs/data/routing-tasks.json").read_text())["tasks"]
        old = json.loads((ROOT / "results/v0.4/freerouting_rerun.json").read_text())["tasks"]
        self.assertEqual([t["id"] for t in feed["tasks"]], [t["id"] for t in tasks])
        self.assertEqual(feed["n_tasks"], len(tasks))
        self.assertEqual(feed["dsn_policy"], POLICY)
        self.assertEqual(feed["budget"], {"timeout_s": 45, "max_passes": 15, "threads": 1})
        self.assertEqual(sum(t["drc_errors"] for t in old), 302)
        self.assertEqual(sum(t["drc_errors"] for t in feed["tasks"]), 3)
        for entry, row in zip(tasks, feed["tasks"]):
            info = row["dsn"]
            self.assertEqual((row["input_sha256"], row["status"]), (entry["stripped_sha256"], "OK"))
            self.assertEqual(row["hard"], row["l1"] == row["l2"] == "PASS")
            self.assertEqual(row["raw_drc"], row["drc_errors"] == row["opens"] == 0)
            for digest in (info["sha256"], row["routed_sha256"], row["binary_sha256"]):
                self.assertRegex(digest, r"^[a-f0-9]{64}$")
            before = tuple(info["before_nm"][k] for k in KEYS)
            floors = tuple(info["floors_nm"][k] for k in MINIMA)
            after = tuple(info["exported_nm"][k] for k in KEYS)
            self.assertEqual(after, align_default(before, floors))
            self.assertTrue(all(z >= max(x, y) for x, y, z in zip(before, floors, after)))
            self.assertGreaterEqual(after[1] - after[2], 2 * floors[3])

    @unittest.skipUnless(os.getenv("NUTPCB_DSN_LIVE"), "requires pinned KiCad Docker image")
    def test_real_export_uses_project_copy_and_rejects_stale_file(self):
        src = next((ROOT / "data/signature_counterfactual/CF0_Baseline_Nominal").glob("*_unrouted.kicad_pcb"))
        with tempfile.TemporaryDirectory(dir=ROOT) as tmp:
            board = Path(tmp) / "arbitrary board.kicad_pcb"
            shutil.copyfile(src, board)
            pro = board.with_suffix(".kicad_pro")
            data = json.loads(src.with_suffix(".kicad_pro").read_text())
            rules = data["board"]["design_settings"]["rules"]
            rules.update(min_track_width=0.3175, min_via_diameter=0.74,
                         min_through_hole_diameter=0.51, min_via_annular_width=0.15)
            pro.write_text(json.dumps(data))
            before = (board.read_bytes(), pro.read_bytes())
            target = board.with_suffix(".dsn")
            result = export_dsn(board, target)
            self.assertTrue(result["ok"], result["stderr"])
            verify_export(target.read_text(), (317500, 810000, 510000))
            self.assertEqual(result["dsn"]["sha256"], hashlib.sha256(target.read_bytes()).hexdigest())
            self.assertEqual(before, (board.read_bytes(), pro.read_bytes()))
            rules["min_track_width"] = -1
            pro.write_text(json.dumps(data))
            self.assertFalse(export_dsn(board, target)["ok"])
            self.assertFalse(target.exists())
