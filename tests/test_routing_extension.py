"""Run with NUTPCB_EXTENSION_WORK set for the full pinned KiCad rebuild."""
from importlib import import_module
import json
import os
from pathlib import Path
import unittest

ext = import_module("scripts.16_extension")
TASKS = ext.catalog()


class ExtensionTests(unittest.TestCase):
    def test_distinct_unscored_projects(self):
        s1 = json.loads((ext.CATALOG.parent / "routing-tasks.json").read_text())["tasks"]
        all_tasks = s1 + list(TASKS.values())
        self.assertEqual(len(TASKS), 12)
        self.assertEqual(len(all_tasks), 21)
        for keys in ([e["id"] for e in all_tasks], [e["files"][e["pcb"]] for e in all_tasks],
                     [e["stripped_sha256"] for e in all_tasks]):
            self.assertEqual(len(set(keys)), len(all_tasks))
        for e in TASKS.values():
            self.assertIsNone(e["score"])
            self.assertEqual(e["level"], "entry" if e["pads"] <= 80 else
                             "intermediate" if e["pads"] <= 200 else "challenge")
            self.assertGreater(e["opens"], 0)
            self.assertRegex(e["commit"], "^[a-f0-9]{40}$")
            self.assertIn(e["license_path"], e["files"])
            for suffix in (".kicad_sch", ".kicad_pro"):
                self.assertIn(str(Path(e["pcb"]).with_suffix(suffix)), e["files"])
            for digest in [*e["files"].values(), e["reference_sha256"],
                           e["stripped_sha256"], e["manifest_sha256"]]:
                self.assertRegex(digest, "^[a-f0-9]{64}$")

    def test_admission(self):
        screen = json.loads((ext.ROOT / "reports/routing-extension-screen.json").read_text())
        self.assertEqual(len({r["board_sha256"] for r in screen}), len(screen))
        rows = {r["board_sha256"]: r for r in screen if r["decision"] == "admitted"}
        self.assertEqual(set(rows), {e["files"][e["pcb"]] for e in TASKS.values()})
        for e in TASKS.values():
            r = rows[e["files"][e["pcb"]]]
            self.assertEqual((r["path"], r["commit"], r["strip_errors"], r["parity_errors"]),
                             (e["pcb"], e["commit"], 0, 0))
            o, c = e["oracle"], e["calibration"]
            self.assertEqual((o["opens"], o["errors"], o["parity_errors"]), (0, 0, 0))
            self.assertEqual(o["l3"], "INDETERMINATE")
            self.assertTrue(o["l4"].startswith("NOT_EXECUTED"))
            self.assertEqual(c["initial_opens"], e["opens"])
            self.assertTrue(o["hard"] is True or c["hard"] is True)
            for key, value in ext.routing.BUDGET.items():
                self.assertEqual(c[key], value)
            if c["status"] != "OK":
                for key in ("hard", "opens", "length_mm", "vias", "raw_drc"):
                    self.assertIsNone(c[key])
            for item in (o, c):
                if item["hard"]:
                    self.assertEqual((item["l1"], item["l2"], item["errors"],
                                      item["opens"], item["parity_errors"]), ("PASS", "PASS", 0, 0, 0))

    @unittest.skipUnless(os.getenv("NUTPCB_EXTENSION_WORK"), "requires pinned KiCad and upstream Git objects")
    def test_live_rebuild(self):
        for e in TASKS.values():
            with self.subTest(task=e["id"]):
                ext.build(e, Path(os.environ["NUTPCB_EXTENSION_WORK"]).resolve(), repeat=True)
