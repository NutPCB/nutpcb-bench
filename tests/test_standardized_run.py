"""Regression checks for independent DRC metrics and submission artifact intake."""
import json
import tempfile
import unittest
from importlib import import_module
from pathlib import Path

from openpcb.judge import drc_continuous_metrics

runner = import_module("scripts.15_run_benchmark")


class StandardizedRunTests(unittest.TestCase):
    def test_error_count_and_fixed_denominator(self):
        drc = {"ok": True, "error_count": 45, "warning_count": 100, "unconnected_count": 6}
        self.assertEqual(drc_continuous_metrics(drc, 30), {
            "error_count": 45, "reference_pad_count": 30, "errors_per_pad": 1.5,
        })
        self.assertIsNone(drc_continuous_metrics(drc, None)["errors_per_pad"])
        self.assertEqual(drc_continuous_metrics({"ok": True, "error_count": 0}, 32)["errors_per_pad"], 0)

    def test_absent_drc_is_not_zero(self):
        for drc in ({}, {"ok": False, "error_count": 0}, {"ok": True, "error_count": False}):
            with self.subTest(drc=drc):
                self.assertIsNone(drc_continuous_metrics(drc, 32)["error_count"])
                self.assertIsNone(drc_continuous_metrics(drc, 32)["errors_per_pad"])

    def test_solver_artifact_intake_disallows_symlinks_and_empty_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            board = root / "board"
            board.write_bytes(b"(kicad_pcb)")
            self.assertEqual(runner.read_board(board), board.read_bytes())
            link = root / "link"
            link.symlink_to(board)
            with self.assertRaises(OSError):
                runner.read_board(link)
            board.write_bytes(b"")
            with self.assertRaises(ValueError):
                runner.read_board(board)

    def test_matrix_unknown_and_zero_remain_distinct(self):
        run = {"run_id": "probe", "solver": {"name": "test"}, "environment": {"kicad_version": "9.0.9"},
               "tasks": [{"task_id": "timeout", "verdict": None},
                         {"task_id": "solved", "verdict": {
                             "continuous_metrics": {"drc": drc_continuous_metrics({"ok": True, "error_count": 0}, 32)},
                             "drc_summary": {"unconnected_count": 2},
                         }}]}
        result = json.loads(json.dumps(runner.matrix(run)))
        self.assertIsNone(result["rows"][0]["error_count"])
        self.assertEqual(result["rows"][1]["error_count"], 0)
        self.assertEqual(result["rows"][1]["unconnected_count"], 2)
