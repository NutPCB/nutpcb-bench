"""Offline tests for D2 sample integrity, router setup and DRC report publication."""
from __future__ import annotations

import hashlib
import io
import json
import subprocess
import tempfile
import unittest
from contextlib import redirect_stdout
from importlib import import_module
from pathlib import Path
from unittest.mock import patch

from openpcb import router_inputs, routers
from openpcb.kicad_runner import run_kicad_drc

d2 = import_module("scripts.02_router_ceiling")
d4 = import_module("scripts.04_signature_counterfactual")
site = import_module("scripts.06_build_leaderboard")


class RouterInputs(unittest.TestCase):
    def setUp(self):
        self.enterContext(redirect_stdout(io.StringIO()))
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.digest = hashlib.sha256(b"board").hexdigest()
        self.pins = [dict(pin, sha256=self.digest) for pin in router_inputs.PINS]
        self.enterContext(patch.object(router_inputs, "PINS", self.pins))
        self.enterContext(patch.object(d2, "ROOT", self.root))
        self.enterContext(patch.object(d2, "WORK_DIR", self.root / "runs"))
        self.enterContext(patch.object(d2, "RESULTS_DIR", self.root))
        self.enterContext(patch.object(d2, "REPORTS_DIR", self.root))
        audit = "01_data_funnel_audit.json"
        (self.root / audit).write_bytes((site.RESULTS_DIR / audit).read_bytes())
        self.saved = [self.root / f"02_router_ceiling.{ext}" for ext in ("json", "md")]
        for path in self.saved:
            path.write_text("previous run")
        self.enterContext(patch.object(d2, "init_rsi_store"))
        self.enterContext(patch.object(d2, "register_task"))
        self.enterContext(patch.object(d2, "require_routers"))
        self.route = self.enterContext(patch.object(d2, "run_freerouting"))

    def store(self, count):
        for pin in self.pins[:count]:
            path = self.root / pin["path"]
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(b"board")

    def assert_stopped(self, reason):
        with self.assertRaisesRegex(SystemExit, reason):
            d2.main()
        self.route.assert_not_called()
        for path in self.saved:
            self.assertEqual(path.read_text(), "previous run")

    def test_no_samples(self):
        self.assert_stopped("9/9 inputs")

    def test_single_easy_board_cannot_shrink_denominator(self):
        self.store(1)
        self.assert_stopped("8/9 inputs")

    def test_invalid_download_not_saved_and_local_file_not_replaced(self):
        pin = self.pins[0]
        path = self.root / pin["path"]
        with patch.object(router_inputs, "_download", return_value=b"changed"):
            with self.assertRaisesRegex(ValueError, "upstream content"):
                router_inputs.prepare_inputs(self.root, fetch=True)
        self.assertFalse(path.exists())
        self.store(1)
        path.write_bytes(b"keep")
        with patch.object(router_inputs, "_download", return_value=b"board") as load:
            with self.assertRaisesRegex(ValueError, "SHA-256 mismatch"):
                router_inputs.prepare_inputs(self.root, fetch=True)
            self.assertEqual(load.call_count, 8)
        self.assertEqual(path.read_bytes(), b"keep")

    def test_failed_strip_preserves_previous_summary(self):
        self.store(9)
        with patch.object(d2, "strip_tracks_for_routing", return_value={"ok": False, "stderr": "invalid"}):
            self.assert_stopped("strip_tracks failed")

    def test_router_timeouts_keep_all_nine_in_denominator(self):
        self.store(9)
        timeout = {"status": "TIMEOUT", "routed_pcb": None, "route_elapsed_s": 60}
        self.route.return_value = timeout
        with (
            patch.object(d2, "strip_tracks_for_routing", return_value={"ok": True}),
            patch.object(d2, "extract_reference_manifest", return_value={}),
            patch.object(d2, "run_kct_router", return_value=timeout),
            patch.object(d2, "ingest_failure_case"),
        ):
            d2.main()
        results = json.loads(self.saved[0].read_text())
        self.assertEqual(len(results["per_board"]), 9)
        for name in ("freerouting", "kct_negotiated"):
            self.assertEqual(results["routers"][name]["n_boards"], 9)
            self.assertEqual(results["routers"][name]["meta_metrics"]["joint_fail_definite"], 9)
        self.assertIn("0/9", self.saved[1].read_text())

    def test_site_rejects_incomplete_or_substituted_cohort(self):
        original = site.load_json
        for kind in ("missing", "repeated", "aggregate"):
            data = original(site.RESULTS_DIR / "02_router_ceiling.json")
            if kind == "missing":
                data["per_board"].pop()
            elif kind == "repeated":
                data["per_board"][0] = data["per_board"][1]
            else:
                data["routers"]["freerouting"]["n_boards"] = 1
            with self.subTest(kind=kind), patch.object(site, "load_json", return_value=data):
                with self.assertRaises(ValueError):
                    site.build_data_payload()

    def test_missing_freerouting_stops_d4_before_changes(self):
        with patch.object(routers, "FREEROUTING_BIN", self.root / "freerouting-cli"), \
             patch.object(d4, "init_rsi_store") as init:
            with self.assertRaisesRegex(SystemExit, "freerouting-cli"):
                d4.main()
            init.assert_not_called()

    def test_nonzero_exit_is_not_timeout_or_success(self):
        self.assertEqual(d2.failure_stage("TIMEOUT"), "router_timeout")
        self.assertEqual(d2.failure_stage("PARTIAL_NONZERO_EXIT"), "router_error")
        self.assertEqual(d2.failure_stage("ROUTE_FAIL"), "router_error")
        for row in site.load_json(site.RESULTS_DIR / "02_router_ceiling.json")["per_board"]:
            result = row["kct_negotiated"]
            if result["returncode"] != 0:
                self.assertNotEqual(result["status"], "OK")
                self.assertFalse(result["router_succeeded"])
                if result["routed_pcb"]:
                    self.assertEqual(result["status"], "PARTIAL_NONZERO_EXIT")
                    self.assertFalse(result["router_and_drc_clean"])


class DrcPublication(unittest.TestCase):
    def test_distinct_paths_and_no_partial_report(self):
        folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        final = folder / "board.drc.json"
        outputs = []
        valid = json.dumps({"violations": [], "unconnected_items": []})
        reports = iter([valid, valid, "{}", "{", None, valid])

        def run(cmd, **kwargs):
            output = folder / Path(cmd[cmd.index("--output") + 1]).relative_to("/work")
            outputs.append(output)
            self.assertFalse(final.exists())
            body = next(reports)
            if body is not None:
                output.write_text(body)
            return subprocess.CompletedProcess(cmd, 3 if len(outputs) == 6 else 0, "", "")

        with patch.object(subprocess, "run", side_effect=run):
            for ok in [True, True, False, False, False, False]:
                final.write_text(valid)
                self.assertEqual(run_kicad_drc(folder / "board.kicad_pcb")["ok"], ok)
                self.assertEqual(final.exists(), ok)
                self.assertFalse(outputs[-1].exists())
        self.assertEqual(len(set(outputs)), 6)
        self.assertNotIn(final, outputs)
