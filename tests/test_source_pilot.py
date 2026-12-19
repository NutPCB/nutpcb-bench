"""Offline checks for the unscored public source pilot."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from scripts.source_pilot import BANK, get_project, pin_groups
from openpcb.versions import KICAD_IMAGE


class SourcePilotTests(unittest.TestCase):
    def test_assigned_pins_cannot_be_swapped_or_dropped(self):
        base = [("J1", "1", "S"), ("U1", "2", "S"), ("J1", "2", "G")]
        self.assertNotEqual(pin_groups(base), pin_groups(base[:-1]))
        self.assertNotEqual(pin_groups(base), pin_groups(
            [("J1", "2", "S"), ("U1", "2", "S"), ("J1", "1", "G")]))
        self.assertEqual(pin_groups(base), pin_groups(base + [base[0]]))

    def test_nc_aliases_only_on_singletons(self):
        a = [("J1", "1", "unconnected-A")]
        b = [("J1", "1", "unconnected-B")]
        self.assertEqual(pin_groups(a), pin_groups(b))
        self.assertNotEqual(pin_groups(a), pin_groups([]))
        self.assertNotEqual(pin_groups(a + [("J2", "2", "unconnected-A")]),
                            pin_groups(a + [("J2", "2", "unconnected-B")]))

    def test_local_sources_must_match_lock(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "example").mkdir()
            (root / "example/a.kicad_pcb").write_text("changed")
            item = dict(repository="test/example", commit="a" * 40, files={"a.kicad_pcb": "0" * 64})
            with self.assertRaises(ValueError):
                get_project(item, root, root)
            self.assertFalse((root / "a.kicad_pcb").exists())

    def test_bank_matches_screen_and_provenance(self):
        lock = json.loads((BANK / "sources.json").read_text())
        report = json.loads((BANK / "screening.json").read_text())
        tasks = json.loads((BANK / "tasks.json").read_text())
        native = {item["id"]: item for item in lock["awesome"]}
        converted = {b["id"] for project in lock["nuedc"] for b in project["boards"]}
        rows = {b["id"]: b for b in report["boards"]}
        self.assertEqual(report["image"], KICAD_IMAGE)
        self.assertEqual(len(rows), len(report["boards"]))
        self.assertEqual(set(rows), set(native) | converted)
        self.assertEqual({t["id"] for t in tasks}, {k for k, r in rows.items() if r["admitted"]})
        self.assertEqual(len(tasks), 2)
        for t in tasks:
            r = rows[t["id"]]
            for field in ("load_ok", "scope_valid", "dsn_export_ok", "drc_ok", "sch_netlist_ok", "pin_parity"):
                self.assertIs(r[field], True)
            self.assertEqual((r["drc_errors"], r["drc_unconnected"]), (0, 0))
            for field in ("repository", "commit", "license", "category"):
                self.assertEqual(t[field], native[t["id"]][field])
            self.assertEqual(t["difficulty"], r["complexity_tier"])
            self.assertTrue(r["reference_gates"]["l1_integrity_passed"])
            self.assertTrue(r["reference_gates"]["l2_fab_rules_passed"])
            self.assertEqual(r["reference_gates"]["l3_electrical_proxy"], "INDETERMINATE")
            self.assertIsNone(t["electrical_spec"])
            self.assertFalse(t["ranked"])
        for sid in converted:
            self.assertIsNone(rows[sid]["pin_parity"])
            self.assertGreater(rows[sid]["drc_errors"], 0)
        pico = rows["pico_12vrgb_controller"]
        self.assertEqual(pico["edge_cuts_segments"], 1)
        self.assertTrue(pico["pin_parity"])
        self.assertFalse(pico["admitted"])
