"""Solver-visible task cards and byte-exact routing prompts from 9114591."""
from copy import deepcopy
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from openpcb import task_contract as contract

DATA = Path(__file__).resolve().parents[1] / "docs/data"
ENTRIES = [entry for name in ("routing-tasks", "routing-extension")
           for entry in json.loads((DATA / f"{name}.json").read_text())["tasks"]]
CARDS = json.loads((DATA / "task-cards.json").read_text())["cards"]
# Captured from scripts 09 and 16 exports at 9114591 with the reference environment.
# Freeze the input inventories and project settings, without redistributing PCBs.
BASELINE = json.loads((Path(__file__).parent / "fixtures/task_prompts_9114591.json")
                      .read_text(encoding="utf-8"))


class TaskCardTests(unittest.TestCase):
    def test_all_cards_and_solver_prompts_against_9114591(self):
        ids = {e["id"] for e in ENTRIES}
        self.assertEqual(len(ENTRIES), 21)
        self.assertEqual(len(ids), 21)
        self.assertEqual(set(CARDS), ids)
        self.assertEqual(set(BASELINE), ids)
        for entry in ENTRIES:
            task_id = entry["id"]
            with self.subTest(task=task_id), TemporaryDirectory() as folder:
                card, frozen = CARDS[task_id], BASELINE[task_id]
                self.assertEqual(len(card["constraints"]["minima_mm"]), 6)
                for key in ("selection_reason", "difficulty_basis", "check_focus"):
                    for lang in ("zh", "en"):
                        self.assertTrue(card[key][lang].strip())

                board = Path(folder) / Path(entry["pcb"]).name
                inputs = frozen["inputs"]
                self.assertEqual(inputs[0]["path"], board.name)
                self.assertEqual(inputs[0]["sha256"], entry["stripped_sha256"])
                board.with_suffix(".kicad_pro").write_text(json.dumps({
                    "board": {"design_settings": {"rules": frozen["project_rules"]}},
                    "net_settings": {"classes": frozen["net_class_presets"]},
                }), encoding="utf-8")
                # Only substitute the file inventory. Run the production build_prompt,
                # rule resolution and the contract's net-class appendix.
                with patch.object(contract, "input_file_entries", return_value=inputs):
                    task = contract.build_task_contract(
                        task_id=task_id, board_path=board, fab_tier=entry["fab_tier"],
                        reference_pad_count=entry["pads"], reference_sha256=frozen["reference_sha256"],
                        input_sha256=entry["stripped_sha256"],
                    )
                before = deepcopy(task)
                contract.attach_task_card(task, entry)
                for key in ("prompt", "instruction"):
                    self.assertEqual(task[key].encode("utf-8"), frozen["prompt"].encode("utf-8"))
                self.assertEqual(task.pop("task_card"), {
                    "constraints": card["constraints"], "check_focus": card["check_focus"],
                })
                self.assertEqual(task, before)
                task["rules"]["combined_through_via_min_mm"] = 0
                with self.assertRaisesRegex(ValueError, "constraints"):
                    contract.attach_task_card(task, entry)
                self.assertNotIn("task_card", task)

    def test_stricter_project_and_combined_via_floor(self):
        floors = {k: c["constraints"]["minima_mm"] for k, c in CARDS.items()}
        self.assertEqual(floors["pressure-control"]["min_track_mm"], 0.4)
        self.assertEqual(floors["pressure-control"]["min_via_diameter_mm"], 1.4)
        self.assertEqual(floors["solar-sensor"]["min_drill_mm"], 0.254)
        self.assertEqual(floors["pico-rgb"]["min_via_diameter_mm"], 0.554)
