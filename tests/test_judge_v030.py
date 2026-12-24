"""Adversarial & topology-exemption tests for NutPCB electrical-judge-v0.3.0.

Covers:
  1. L1_DUPLICATE_REFDES: catches duplicate component reference designators (e.g. two U1s).
  2. L1_PIN_INTEGRITY: catches single-pin resistor/capacitor (C1/R1 with <2 pins) and <3-pin ICs.
  3. L2_FAB_TRACK_ANGLE: catches 90-degree right angles and <90-degree acute bends.
  4. Topology exemptions (no false positives):
     - 135-degree (45-deg miter) bends PASS
     - Curved copper arcs (is_arc=True / PCB_ARC) PASS
     - 90-degree T-junctions (degree >= 3) PASS
     - 90-degree pad exits (vertex inside pad polygon) PASS
  5. Live KiCad 9.0.9 end-to-end verification on synthetic adversarial .kicad_pcb files
     (duplicate U1, single-pin C1, 90-degree bend, and clean 135-deg + T-junction + arc board).
"""
from __future__ import annotations

import shutil
import tempfile
import unittest
from pathlib import Path

from openpcb.board_builder import FootprintDef, PadDef, TrackDef, build_kicad9_pcb
from openpcb.judge import (
    _check_l1_refdes_and_pin_integrity,
    _check_l2_fab_track_angle,
    evaluate_board,
)
from openpcb.kicad_runner import canonicalize_drc, inspect_board_pcbnew
from openpcb.versions import JUDGE_VERSION, assert_historical_ledger_immutable

ROOT = Path(__file__).resolve().parent.parent


class JudgeV030OfflineTests(unittest.TestCase):
    def test_duplicate_refdes_caught(self) -> None:
        geom = {
            "footprints": [
                {"ref": "U1", "x_mm": 10.0, "y_mm": 10.0},
                {"ref": "U1", "x_mm": 30.0, "y_mm": 10.0},
                {"ref": "C1", "x_mm": 20.0, "y_mm": 10.0},
            ],
            "pads": [
                {"ref": "C1", "pad": "1", "is_npth": False},
                {"ref": "C1", "pad": "2", "is_npth": False},
            ],
        }
        rules = {f.rule_id for f in _check_l1_refdes_and_pin_integrity(geom)}
        self.assertIn("L1_DUPLICATE_REFDES", rules)

    def test_single_pin_resistor_and_capacitor_caught(self) -> None:
        geom = {
            "footprints": [
                {"ref": "C1", "x_mm": 10.0, "y_mm": 10.0},
                {"ref": "R1", "x_mm": 20.0, "y_mm": 10.0},
                {"ref": "U1", "x_mm": 30.0, "y_mm": 10.0},
                {"ref": "TP1", "x_mm": 40.0, "y_mm": 10.0},
            ],
            "pads": [
                {"ref": "C1", "pad": "1", "is_npth": False},
                {"ref": "R1", "pad": "1", "is_npth": False},
                {"ref": "U1", "pad": "1", "is_npth": False},
                {"ref": "U1", "pad": "2", "is_npth": False},
                {"ref": "U1", "pad": "3", "is_npth": False},
                {"ref": "TP1", "pad": "1", "is_npth": False},  # 1-pin test point allowed
            ],
        }
        findings = _check_l1_refdes_and_pin_integrity(geom)
        bad_nets = {f.net_name for f in findings if f.rule_id == "L1_PIN_INTEGRITY"}
        self.assertEqual(bad_nets, {"C1", "R1"})

    def test_right_angle_and_acute_caught(self) -> None:
        geom_90 = {
            "tracks": [
                {"net_code": 1, "net_name": "SIG", "layer": "F.Cu", "x1": 10.0, "y1": 10.0, "x2": 20.0, "y2": 10.0, "is_arc": False},
                {"net_code": 1, "net_name": "SIG", "layer": "F.Cu", "x1": 20.0, "y1": 10.0, "x2": 20.0, "y2": 20.0, "is_arc": False},
            ],
            "pads": [],
            "vias": [],
        }
        f90 = _check_l2_fab_track_angle(geom_90)
        self.assertEqual(len(f90), 1)
        self.assertEqual(f90[0].rule_id, "L2_FAB_TRACK_ANGLE")
        self.assertAlmostEqual(float(f90[0].measured), 90.0, delta=0.5)

        geom_45 = {
            "tracks": [
                {"net_code": 1, "net_name": "SIG", "layer": "F.Cu", "x1": 10.0, "y1": 10.0, "x2": 20.0, "y2": 10.0, "is_arc": False},
                {"net_code": 1, "net_name": "SIG", "layer": "F.Cu", "x1": 20.0, "y1": 10.0, "x2": 15.0, "y2": 15.0, "is_arc": False},
            ],
            "pads": [],
            "vias": [],
        }
        f45 = _check_l2_fab_track_angle(geom_45)
        self.assertEqual(len(f45), 1)
        self.assertAlmostEqual(float(f45[0].measured), 45.0, delta=0.5)

    def test_exemptions_135_arc_tjunction_pad_exit_pass(self) -> None:
        geom_ok = {
            "tracks": [
                # 135-deg miter bend at (20, 10)
                {"net_code": 1, "net_name": "N1", "layer": "F.Cu", "x1": 10.0, "y1": 10.0, "x2": 20.0, "y2": 10.0, "is_arc": False},
                {"net_code": 1, "net_name": "N1", "layer": "F.Cu", "x1": 20.0, "y1": 10.0, "x2": 25.0, "y2": 15.0, "is_arc": False},
                # 90-deg T-junction at (30, 20): degree == 3 -> exempt
                {"net_code": 2, "net_name": "PWR", "layer": "F.Cu", "x1": 20.0, "y1": 20.0, "x2": 30.0, "y2": 20.0, "is_arc": False},
                {"net_code": 2, "net_name": "PWR", "layer": "F.Cu", "x1": 30.0, "y1": 20.0, "x2": 40.0, "y2": 20.0, "is_arc": False},
                {"net_code": 2, "net_name": "PWR", "layer": "F.Cu", "x1": 30.0, "y1": 20.0, "x2": 30.0, "y2": 30.0, "is_arc": False},
                # 90-deg pad exit at (10, 30) inside pad -> exempt
                {"net_code": 3, "net_name": "PADN", "layer": "F.Cu", "x1": 10.0, "y1": 25.0, "x2": 10.0, "y2": 30.0, "is_arc": False},
                {"net_code": 3, "net_name": "PADN", "layer": "F.Cu", "x1": 10.0, "y1": 30.0, "x2": 15.0, "y2": 30.0, "is_arc": False},
                # Curved arc corner -> exempt
                {"net_code": 4, "net_name": "ARCN", "layer": "F.Cu", "x1": 40.0, "y1": 10.0, "x2": 45.0, "y2": 10.0, "is_arc": False},
                {"net_code": 4, "net_name": "ARCN", "layer": "F.Cu", "x1": 45.0, "y1": 10.0, "x2": 48.0, "y2": 13.0, "is_arc": True},
                {"net_code": 4, "net_name": "ARCN", "layer": "F.Cu", "x1": 48.0, "y1": 13.0, "x2": 48.0, "y2": 20.0, "is_arc": False},
            ],
            "pads": [
                {"ref": "U1", "pad": "1", "net_code": 3, "x_mm": 10.0, "y_mm": 30.0, "w_mm": 1.6, "h_mm": 1.2, "shape": "rect", "orientation_deg": 0.0, "is_npth": False, "layer_set": ["F.Cu"]},
            ],
            "vias": [],
        }
        self.assertEqual(_check_l2_fab_track_angle(geom_ok), [])

    def test_v031_duplicate_ref1_caught_and_2pin_u3_allowed(self) -> None:
        geom = {
            "footprints": [
                {"ref": "REF1", "x_mm": 5.0, "y_mm": 5.0},
                {"ref": "REF1", "x_mm": 12.0, "y_mm": 5.0},
                {"ref": "REF**", "x_mm": 1.0, "y_mm": 1.0},
                {"ref": "REF**", "x_mm": 2.0, "y_mm": 1.0},
                {"ref": "U3", "x_mm": 20.0, "y_mm": 5.0},
                {"ref": "U4", "x_mm": 30.0, "y_mm": 5.0},
            ],
            "pads": [
                {"ref": "U3", "pad": "1", "is_npth": False},
                {"ref": "U3", "pad": "2", "is_npth": False},  # legitimate 2-pin U module
                {"ref": "U4", "pad": "1", "is_npth": False},  # invalid 1-pin U4
            ],
        }
        findings = _check_l1_refdes_and_pin_integrity(geom)
        got = {(f.rule_id, f.net_name) for f in findings}
        self.assertEqual(got, {("L1_DUPLICATE_REFDES", "REF1"), ("L1_PIN_INTEGRITY", "U4")})

    def test_v031_collinear_split_and_duplicate_segment_cannot_bypass_90deg(self) -> None:
        # Adversarial P0-1: split a 90-deg bend 0.005 mm before the corner AND duplicate segments
        geom_attack = {
            "tracks": [
                {"net_code": 1, "net_name": "SIG", "layer": "F.Cu", "x1": 10.0, "y1": 10.0, "x2": 19.995, "y2": 10.0, "is_arc": False},
                {"net_code": 1, "net_name": "SIG", "layer": "F.Cu", "x1": 19.995, "y1": 10.0, "x2": 20.0, "y2": 10.0, "is_arc": False},
                {"net_code": 1, "net_name": "SIG", "layer": "F.Cu", "x1": 15.0, "y1": 10.0, "x2": 20.0, "y2": 10.0, "is_arc": False},  # overlapping duplicate
                {"net_code": 1, "net_name": "SIG", "layer": "F.Cu", "x1": 20.0, "y1": 10.0, "x2": 20.0, "y2": 10.005, "is_arc": False},
                {"net_code": 1, "net_name": "SIG", "layer": "F.Cu", "x1": 20.0, "y1": 10.005, "x2": 20.0, "y2": 20.0, "is_arc": False},
            ],
            "pads": [],
            "vias": [],
        }
        f = _check_l2_fab_track_angle(geom_attack)
        self.assertEqual(len(f), 1)
        self.assertEqual(f[0].rule_id, "L2_FAB_TRACK_ANGLE")
        self.assertAlmostEqual(float(f[0].measured), 90.0, delta=0.5)

    def test_v031_historical_ledger_guard_blocks_overwrite(self) -> None:
        import json
        with tempfile.TemporaryDirectory() as td:
            hist = Path(td) / "04_signature_counterfactual.json"
            hist.write_text(json.dumps({"judge_version": "electrical-judge-v0.2.2", "aggregate": {}}), encoding="utf-8")
            with self.assertRaises(SystemExit):
                assert_historical_ledger_immutable(hist, JUDGE_VERSION)
            # File content remains intact
            self.assertEqual(json.loads(hist.read_text(encoding="utf-8"))["judge_version"], "electrical-judge-v0.2.2")

    def test_v031_unexecuted_schematic_parity_reports_null_not_zero(self) -> None:
        canon_unchecked = canonicalize_drc({"violations": [], "unconnected_items": [], "schematic_parity": []}, schematic_parity_checked=False)
        self.assertFalse(canon_unchecked["schematic_parity_checked"])
        self.assertIsNone(canon_unchecked["schematic_parity_error_count"])
        self.assertIsNone(canon_unchecked["schematic_parity_warning_count"])
        self.assertIsNone(canon_unchecked["schematic_parity_count"])
        canon_checked = canonicalize_drc({"violations": [], "unconnected_items": [], "schematic_parity": []}, schematic_parity_checked=True)
        self.assertTrue(canon_checked["schematic_parity_checked"])
        self.assertEqual(canon_checked["schematic_parity_error_count"], 0)
        self.assertEqual(canon_checked["schematic_parity_warning_count"], 0)

    def test_v031_audit_remediation_invariants(self) -> None:
        import hashlib
        import json

        # P0-2: Frozen historical ledgers must be rejected if targeted by current JUDGE_VERSION
        for hist_name in ("02_router_ceiling.json", "04_signature_counterfactual.json", "05_showcase_maze.json"):
            with self.assertRaises(SystemExit, msg=f"{hist_name} should refuse silent overwrite under {JUDGE_VERSION}"):
                assert_historical_ledger_immutable(ROOT / "results" / hist_name, JUDGE_VERSION)

        # P1-2: Zero leftover solver-generated *_kct.kicad_dru files in tracked counterfactual dirs
        leftover_dru = list((ROOT / "data").glob("signature_counterfactual*/*/kct/*_kct.kicad_dru"))
        self.assertEqual(leftover_dru, [], f"Leftover kct .kicad_dru files found: {leftover_dru}")

        # P1-4: D4b 3 routed boards committed & SHA-256 verified
        d4b = json.loads((ROOT / "results" / "04b_llm_agent_deepseek.json").read_text(encoding="utf-8"))
        routed_found = 0
        for sc in d4b["scenarios"]:
            rel = sc.get("routed_pcb_relpath")
            if rel:
                p = ROOT / rel
                self.assertTrue(p.is_file(), f"Missing committed D4b board: {rel}")
                self.assertEqual(hashlib.sha256(p.read_bytes()).hexdigest(), sc["routed_pcb_sha256"])
                routed_found += 1
        self.assertEqual(routed_found, 3)

        # P2-1: Zero null estimated_cost_usd in results/04_signature_counterfactual_v030.json
        cf30 = json.loads((ROOT / "results" / "04_signature_counterfactual_v030.json").read_text(encoding="utf-8"))
        for sc in cf30["scenarios"]:
            for solver_key in ("naive", "freerouting", "kct", "oracle"):
                cost = sc[solver_key]["estimated_cost_usd"]
                self.assertIsNotNone(cost, f"Null estimated_cost_usd for {sc['id']}/{solver_key}")
                self.assertGreater(float(cost), 0.0)

        # P2-2: Unexecuted schematic parity checks in screening.json must NEVER record 0
        scr = json.loads((ROOT / "data" / "human_oracles" / "screening.json").read_text(encoding="utf-8"))
        for r in scr["records"]:
            if not r.get("has_kicad_sch"):
                self.assertIsNone(r.get("schematic_parity_errors"), f"Unexecuted schematic parity recorded as non-null for {r['repo']}")
                self.assertFalse(r.get("schematic_parity_checked"))

    def test_v032_cache_pollution_missing_fields_and_historical_isolation(self) -> None:
        import json
        import subprocess
        from importlib import import_module
        from unittest.mock import patch

        from openpcb import router_inputs

        d8 = import_module("scripts.08_human_oracle_funnel")
        d4 = import_module("scripts.04_signature_counterfactual")
        d5 = import_module("scripts.05_showcase_maze")

        # 1) Missing-field fail-closed: missing schematic_parity array when checked=True raises ValueError
        with self.assertRaises(ValueError):
            canonicalize_drc({"violations": [], "unconnected_items": []}, schematic_parity_checked=True)
        with self.assertRaises(ValueError):
            canonicalize_drc({"violations": []}, schematic_parity_checked=False)

        # 2) Missing-field & corrupt-ledger fail-closed: missing judge_version, corrupt JSON, empty, or non-dict JSON all refuse overwrite
        with tempfile.TemporaryDirectory() as td:
            for fname, body in (
                ("missing_ver.json", json.dumps({"aggregate": {"n": 5}})),
                ("corrupt.json", "{corrupt_truncated_json"),
                ("empty.json", ""),
                ("list.json", json.dumps([1, 2, 3])),
                ("scalar.json", json.dumps("previous run")),
                ("null.json", "null"),
            ):
                p = Path(td) / fname
                p.write_text(body, encoding="utf-8")
                with self.assertRaises(SystemExit, msg=f"Ledger guard failed to reject {fname}"):
                    assert_historical_ledger_immutable(p, JUDGE_VERSION)
                self.assertEqual(p.read_text(encoding="utf-8"), body)

        # 3) Input cache rule pollution: unpinned .kicad_dru in D2 cache fails closed
        with tempfile.TemporaryDirectory() as td:
            tdp = Path(td)
            import hashlib
            pin_path = tdp / "board.kicad_pcb"
            pin_path.write_bytes(b"clean_board")
            (tdp / "board.kicad_dru").write_text('(version 1)\n(rule "inject" (constraint clearance (min 0.01mm)))\n', encoding="utf-8")
            fake_pin = [{"task_id": "t1", "path": "board.kicad_pcb", "sha256": hashlib.sha256(b"clean_board").hexdigest()}]
            with patch.object(router_inputs, "PINS", fake_pin):
                with self.assertRaisesRegex(ValueError, "rule pollution"):
                    router_inputs.prepare_inputs(tdp, fetch=False)

        # 4) Input cache rule pollution: unpinned .kicad_dru in D8 cached git repo fails closed
        with tempfile.TemporaryDirectory() as td:
            tdp = Path(td)
            import hashlib
            rdir = tdp / "demo_oracle"
            rdir.mkdir()
            subprocess.run(["git", "init"], cwd=rdir, check=True, capture_output=True)
            subprocess.run(["git", "config", "user.email", "test@example.com"], cwd=rdir, check=True, capture_output=True)
            subprocess.run(["git", "config", "user.name", "Test"], cwd=rdir, check=True, capture_output=True)
            (rdir / "b.kicad_pcb").write_text("(kicad_pcb)", encoding="utf-8")
            (rdir / "b.kicad_sch").write_text("(kicad_sch)", encoding="utf-8")
            subprocess.run(["git", "add", "."], cwd=rdir, check=True, capture_output=True)
            subprocess.run(["git", "commit", "-m", "init"], cwd=rdir, check=True, capture_output=True)
            commit = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=rdir, text=True).strip()
            entry = {
                "id": "demo_oracle",
                "repo_url": "https://example.invalid/demo.git",
                "commit": commit,
                "pcb_relpath": "b.kicad_pcb",
                "sch_relpath": "b.kicad_sch",
                "files_sha256": {
                    "b.kicad_pcb": hashlib.sha256((rdir / "b.kicad_pcb").read_bytes()).hexdigest(),
                    "b.kicad_sch": hashlib.sha256((rdir / "b.kicad_sch").read_bytes()).hexdigest(),
                },
            }
            # Clean cache passes
            self.assertEqual(d8.fetch_and_verify_oracle(entry, tdp), rdir / "b.kicad_pcb")
            # Injecting an unpinned .kicad_dru fails closed
            (rdir / "b.kicad_dru").write_text("(version 1)\n", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "rule pollution"):
                d8.fetch_and_verify_oracle(entry, tdp)

        # 5) Historical directory isolation: redirected D4/D5 refuse --work-dir inside frozen historical dirs
        with tempfile.TemporaryDirectory() as td:
            out_j = Path(td) / "redirected.json"
            with self.assertRaisesRegex(SystemExit, "historical showcase directory"):
                d5.main(output_json=out_j, work_dir=ROOT / "data" / "showcase_maze")
            with patch.object(d4, "require_routers"):
                with self.assertRaisesRegex(SystemExit, "historical board directory"):
                    d4.main(output_json=out_j, work_dir=ROOT / "data" / "signature_counterfactual")


class JudgeV030LiveKiCadTests(unittest.TestCase):
    def _base_fps(self) -> list[FootprintDef]:
        return [
            FootprintDef("U1", "MCU", "OpenPCB:IC4", 14.0, 20.0, [
                PadDef("1", -2.5, -2.0, 1.4, 1.0, 1, "PWR"),
                PadDef("2", -2.5, +2.0, 1.4, 1.0, 2, "GND"),
                PadDef("3", +2.5, +2.0, 1.4, 1.0, 3, "SIG"),
                PadDef("4", +2.5, -2.0, 1.4, 1.0, 1, "PWR"),
            ]),
            FootprintDef("U2", "ADC", "OpenPCB:IC4", 38.0, 20.0, [
                PadDef("1", -2.5, -2.0, 1.4, 1.0, 1, "PWR"),
                PadDef("2", -2.5, +2.0, 1.4, 1.0, 3, "SIG"),
                PadDef("3", +2.5, +2.0, 1.4, 1.0, 2, "GND"),
                PadDef("4", +2.5, -2.0, 1.4, 1.0, 2, "GND"),
            ]),
            FootprintDef("C1", "100nF", "OpenPCB:C0805", 26.0, 12.0, [
                PadDef("1", -1.5, 0.0, 1.2, 1.2, 1, "PWR"),
                PadDef("2", +1.5, 0.0, 1.2, 1.2, 2, "GND"),
            ]),
        ]

    def test_live_adversarial_duplicate_refdes_single_pin_and_right_angle(self) -> None:
        nets = {0: "", 1: "PWR", 2: "GND", 3: "SIG"}
        with tempfile.TemporaryDirectory(dir=ROOT, prefix=".tmp_v030_live_") as td:
            tdp = Path(td)

            # 1) Clean 135-deg + T-junction board -> PASS all hard gates
            clean_tracks = [
                # PWR: U1.1 (11.5,18) -> (11.5,14) -> (13.5,12) -> C1.1 (24.5,12) [135 deg] + T-branch at (16.5,12) to U1.4 (16.5,18)
                TrackDef(11.5, 18.0, 11.5, 14.0, 0.3, "F.Cu", 1),
                TrackDef(11.5, 14.0, 13.5, 12.0, 0.3, "F.Cu", 1),
                TrackDef(13.5, 12.0, 16.5, 12.0, 0.3, "F.Cu", 1),
                TrackDef(16.5, 12.0, 16.5, 18.0, 0.3, "F.Cu", 1),  # 90-deg T-junction (deg=3) -> exempt!
                TrackDef(16.5, 12.0, 24.5, 12.0, 0.3, "F.Cu", 1),
                # C1.1 -> U2.1 (35.5,18) with 135-deg bends
                TrackDef(24.5, 12.0, 24.5, 9.0, 0.3, "F.Cu", 1),
                TrackDef(24.5, 9.0, 33.5, 9.0, 0.3, "F.Cu", 1),  # wait: avoid 90 deg at (24.5,9) -> use 135 deg!
            ]
            # Replace clean_tracks with pure 135-deg + T-junction topology:
            clean_tracks = [
                # PWR: U1.1 (11.5,18) -> (11.5,14) -> (13.5,12) -> (16.5,12) -> C1.1 (24.5,12); T-branch (16.5,12)->U1.4 (16.5,18)
                TrackDef(11.5, 18.0, 11.5, 14.0, 0.3, "F.Cu", 1),
                TrackDef(11.5, 14.0, 13.5, 12.0, 0.3, "F.Cu", 1),
                TrackDef(13.5, 12.0, 16.5, 12.0, 0.3, "F.Cu", 1),
                TrackDef(16.5, 12.0, 16.5, 18.0, 0.3, "F.Cu", 1),  # 90-deg T-junction (exempt)
                TrackDef(16.5, 12.0, 24.5, 12.0, 0.3, "F.Cu", 1),
                # PWR to U2.1 (35.5,18): branch down from (16.5,12) or from C1.1 (24.5,12) -> (24.5,15) -> (27.5,18) -> (35.5,18)
                TrackDef(24.5, 12.0, 24.5, 15.0, 0.3, "F.Cu", 1),
                TrackDef(24.5, 15.0, 27.5, 18.0, 0.3, "F.Cu", 1),
                TrackDef(27.5, 18.0, 35.5, 18.0, 0.3, "F.Cu", 1),
                # SIG: U1.3 (16.5,22) -> U2.2 (35.5,22) straight
                TrackDef(16.5, 22.0, 35.5, 22.0, 0.25, "F.Cu", 3),
                # GND: U1.2 (11.5,22) -> (11.5,26) -> (13.5,28) -> (38.5,28) -> (40.5,26) -> U2.3 (40.5,22) -> U2.4 (40.5,18)
                TrackDef(11.5, 22.0, 11.5, 26.0, 0.3, "F.Cu", 2),
                TrackDef(11.5, 26.0, 13.5, 28.0, 0.3, "F.Cu", 2),
                TrackDef(13.5, 28.0, 38.5, 28.0, 0.3, "F.Cu", 2),
                TrackDef(38.5, 28.0, 40.5, 26.0, 0.3, "F.Cu", 2),
                TrackDef(40.5, 26.0, 40.5, 22.0, 0.3, "F.Cu", 2),
                TrackDef(40.5, 22.0, 40.5, 18.0, 0.3, "F.Cu", 2),
                # C1.2 (27.5,12) -> (38.5,12) -> (40.5,14) -> U2.4 (40.5,18)
                TrackDef(27.5, 12.0, 38.5, 12.0, 0.3, "F.Cu", 2),
                TrackDef(38.5, 12.0, 40.5, 14.0, 0.3, "F.Cu", 2),
                TrackDef(40.5, 14.0, 40.5, 18.0, 0.3, "F.Cu", 2),
            ]
            clean_pcb = tdp / "clean_135_tjunc.kicad_pcb"
            build_kicad9_pcb(clean_pcb, 52.0, 34.0, 2, nets, self._base_fps(), clean_tracks, [], [])
            v_clean = evaluate_board(clean_pcb, "test::v030_clean")
            self.assertTrue(v_clean["gates"]["l1_integrity_passed"], v_clean["findings"])
            self.assertTrue(v_clean["gates"]["kicad_raw_drc_passed"], v_clean["findings"])
            self.assertTrue(v_clean["gates"]["l2_fab_rules_passed"], v_clean["findings"])

            # 2) Adversarial Case A: 90-degree right-angle trace bend -> caught by L2_FAB_TRACK_ANGLE
            bad_angle_tracks = list(clean_tracks)
            # Replace SIG straight (16.5,22)->(35.5,22) with 90-deg jog
            bad_angle_tracks[8] = TrackDef(16.5, 22.0, 24.0, 22.0, 0.25, "F.Cu", 3)
            bad_angle_tracks.append(TrackDef(24.0, 22.0, 24.0, 25.0, 0.25, "F.Cu", 3))
            bad_angle_tracks.append(TrackDef(24.0, 25.0, 31.0, 25.0, 0.25, "F.Cu", 3))
            bad_angle_tracks.append(TrackDef(31.0, 25.0, 31.0, 22.0, 0.25, "F.Cu", 3))
            bad_angle_tracks.append(TrackDef(31.0, 22.0, 35.5, 22.0, 0.25, "F.Cu", 3))
            p_90 = tdp / "adv_right_angle.kicad_pcb"
            build_kicad9_pcb(p_90, 52.0, 34.0, 2, nets, self._base_fps(), bad_angle_tracks, [], [])
            v_90 = evaluate_board(p_90, "test::v030_right_angle")
            # v0.4: <135° bends are Craft-only and must no longer fail the S1/L2 hard gate.
            self.assertTrue(v_90["gates"]["l2_fab_rules_passed"])
            self.assertFalse(v_90["track_angle_craft"]["hard_gate"])
            self.assertEqual(v_90["track_angle_craft"]["by_severity"]["soft"], 4)
            self.assertGreater(v_90["track_angle_craft"]["deduction_points"], 0)
            self.assertNotIn("L2_FAB_TRACK_ANGLE", {f["rule_id"] for f in v_90["findings"] if f["status"] == "FAIL"})
            self.assertIn("CRAFT_TRACK_ANGLE_SOFT", {f["rule_id"] for f in v_90["findings"]})

            # 3) Adversarial Case B: Duplicate refdes (two U1 footprints) -> caught by L1_DUPLICATE_REFDES & strict DRC
            dup_fps = self._base_fps()
            dup_fps[1] = FootprintDef("U1", "ADC", "OpenPCB:IC4", 38.0, 20.0, dup_fps[1].pads)
            p_dup = tdp / "adv_dup_refdes.kicad_pcb"
            build_kicad9_pcb(p_dup, 52.0, 34.0, 2, nets, dup_fps, clean_tracks, [], [])
            v_dup = evaluate_board(p_dup, "test::v030_dup_refdes")
            dup_rules = {f["rule_id"] for f in v_dup["findings"] if f["status"] == "FAIL"}
            self.assertFalse(v_dup["gates"]["l1_integrity_passed"])
            # Note: KiCad's duplicate_footprints only runs with --schematic-parity; independent L1_DUPLICATE_REFDES catches it even without a schematic.
            self.assertIn("L1_DUPLICATE_REFDES", dup_rules)

            # 4) Adversarial Case C: Single-pin capacitor (C1 with only 1 pad) -> caught by L1_PIN_INTEGRITY
            onepin_fps = self._base_fps()
            onepin_fps[2] = FootprintDef("C1", "100nF", "OpenPCB:C1PIN", 26.0, 12.0, [
                PadDef("1", -1.5, 0.0, 1.2, 1.2, 1, "PWR"),
            ])
            p_1pin = tdp / "adv_single_pin_cap.kicad_pcb"
            build_kicad9_pcb(p_1pin, 52.0, 34.0, 2, nets, onepin_fps, clean_tracks[:-3], [], [])
            v_1pin = evaluate_board(p_1pin, "test::v030_single_pin_cap")
            self.assertFalse(v_1pin["gates"]["l1_integrity_passed"])
            self.assertIn("L1_PIN_INTEGRITY", {f["rule_id"] for f in v_1pin["findings"] if f["status"] == "FAIL"})

    def test_live_collinear_split_attack_all_5_historical_cf_stay_0_of_5(self) -> None:
        """P0-1 live regression: splitting segments near every bend on all 5 historical CF Oracle boards still yields 0/5."""
        import re

        seg_re = re.compile(
            r'\(segment\s+\(start\s+([-\d.]+)\s+([-\d.]+)\)\s+\(end\s+([-\d.]+)\s+([-\d.]+)\)(.*?)\n',
            re.DOTALL,
        )

        def _split_segments(raw_txt: str) -> str:
            def _repl(m: re.Match[str]) -> str:
                x1, y1, x2, y2, rest = float(m.group(1)), float(m.group(2)), float(m.group(3)), float(m.group(4)), m.group(5)
                dx, dy = x2 - x1, y2 - y1
                length = (dx * dx + dy * dy) ** 0.5
                if length <= 0.05:
                    return m.group(0)
                # Split 0.005 mm before both endpoints -> previously defeated 0.02 mm snap grid by faking deg>=3
                eps = 0.005 / length
                ax, ay = x1 + dx * eps, y1 + dy * eps
                bx, by = x2 - dx * eps, y2 - dy * eps
                # Give each split piece a fresh UUID if present
                rest_no_uuid = re.sub(r'\(uuid\s+"[^"]+"\)', '', rest)
                return (
                    f'(segment (start {x1:.4f} {y1:.4f}) (end {ax:.4f} {ay:.4f}){rest_no_uuid}\n'
                    f'\t(segment (start {ax:.4f} {ay:.4f}) (end {bx:.4f} {by:.4f}){rest_no_uuid}\n'
                    f'\t(segment (start {bx:.4f} {by:.4f}) (end {x2:.4f} {y2:.4f}){rest_no_uuid}\n'
                )

            return seg_re.sub(_repl, raw_txt)

        base = ROOT / "data" / "signature_counterfactual"
        passed = 0
        checked = 0
        with tempfile.TemporaryDirectory(dir=ROOT, prefix=".tmp_collinear_cf_") as td:
            tdp = Path(td)
            for cf_dir in sorted(base.iterdir()):
                if not cf_dir.is_dir():
                    continue
                orig_pcb = next(cf_dir.glob("*_repaired.kicad_pcb"))
                attacked_pcb = tdp / f"{cf_dir.name}_split.kicad_pcb"
                attacked_pcb.write_text(_split_segments(orig_pcb.read_text(encoding="utf-8")), encoding="utf-8")
                geom = inspect_board_pcbnew(attacked_pcb)
                angle_fails = _check_l2_fab_track_angle(geom)
                checked += 1
                if not angle_fails:
                    passed += 1
        self.assertEqual(checked, 5)
        self.assertEqual(passed, 0, f"Collinear-split attack bypassed angle gate on {passed}/5 boards!")


if __name__ == "__main__":
    unittest.main()
