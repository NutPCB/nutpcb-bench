"""Task cards are descriptive and cannot change a solver instruction or a score."""
from copy import deepcopy
import json
from pathlib import Path
import unittest

from openpcb.task_contract import attach_task_card

DATA = Path(__file__).resolve().parents[1] / "docs/data"
ENTRIES = [entry for name in ("routing-tasks", "routing-extension")
           for entry in json.loads((DATA / f"{name}.json").read_text())["tasks"]]
CARDS = json.loads((DATA / "task-cards.json").read_text())["cards"]


class TaskCardTests(unittest.TestCase):
    def test_all_cards_match_frozen_catalogs(self):
        self.assertEqual(len(CARDS), 21)
        self.assertEqual(set(CARDS), {e["id"] for e in ENTRIES})
        for entry in ENTRIES:
            with self.subTest(task=entry["id"]):
                card = CARDS[entry["id"]]
                c = card["constraints"]
                self.assertEqual(c["fab_tier"], entry["fab_tier"])
                self.assertEqual(len(c["minima_mm"]), 6)
                for key in ("selection_reason", "difficulty_basis", "check_focus"):
                    for lang in ("zh", "en"):
                        self.assertTrue(card[key][lang].strip())
                files = [Path(p).name for p in entry["files"]]
                task = {
                    "id": entry["id"], "input_sha256": entry["stripped_sha256"],
                    "fab_tier": entry["fab_tier"], "inputs": [{"path": p} for p in files],
                    "prompt": "fixed prompt", "instruction": "fixed prompt",
                    "rule_resolution": [{"rule": k, "effective_minimum": v}
                                        for k, v in c["minima_mm"].items()],
                    "rules": {"combined_through_via_min_mm": c["minima_mm"]["min_via_diameter_mm"]},
                }
                before = deepcopy(task)
                attach_task_card(task, entry)
                self.assertEqual(task.pop("task_card"), card)
                self.assertEqual(task, before)
                task["rules"]["combined_through_via_min_mm"] = 0
                with self.assertRaisesRegex(ValueError, "constraints"):
                    attach_task_card(task, entry)
                self.assertNotIn("task_card", task)

    def test_stricter_project_and_combined_via_floor(self):
        floors = {k: c["constraints"]["minima_mm"] for k, c in CARDS.items()}
        self.assertEqual(floors["pressure-control"]["min_track_mm"], 0.4)
        self.assertEqual(floors["pressure-control"]["min_via_diameter_mm"], 1.4)
        self.assertEqual(floors["solar-sensor"]["min_drill_mm"], 0.254)
        self.assertEqual(floors["pico-rgb"]["min_via_diameter_mm"], 0.554)
