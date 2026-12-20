"""Offline tests for D2 sample integrity, router setup and DRC report publication."""
from __future__ import annotations

import hashlib
import io
import json
import subprocess
import tarfile
import tempfile
import unittest
from contextlib import redirect_stdout
from importlib import import_module
from pathlib import Path
from unittest.mock import patch

from openpcb import bom_snapshot, judge, kicad_runner, router_inputs, routers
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
        self.prev_json = json.dumps({"judge_version": d2.JUDGE_VERSION})
        self.saved[0].write_text(self.prev_json)
        self.saved[1].write_text("previous run")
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
        self.assertEqual(self.saved[0].read_text(), self.prev_json)
        self.assertEqual(self.saved[1].read_text(), "previous run")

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


class FreeroutingPinning(unittest.TestCase):
    def test_checksum_mismatch_refuses_extraction(self):
        td = Path(self.enterContext(tempfile.TemporaryDirectory()))
        with patch.object(routers, "_download_bytes", return_value=b"tampered archive"):
            with self.assertRaisesRegex(ValueError, "SHA-256"):
                routers.fetch_freerouting_cli(dest_dir=td, platform_key="linux-x64")
        self.assertEqual(list(td.iterdir()), [])

    def test_valid_archive_extracts_and_detects_binary_tampering(self):
        td = Path(self.enterContext(tempfile.TemporaryDirectory()))
        payload = b"#!/bin/sh\necho ok\n"
        buf = io.BytesIO()
        with tarfile.open(fileobj=buf, mode="w:gz") as tf:
            info = tarfile.TarInfo("freerouting-cli")
            info.size = len(payload)
            tf.addfile(info, io.BytesIO(payload))
        archive_bytes = buf.getvalue()
        fake_assets = {
            "linux-x64": {
                "filename": "freerouting-cli-2.6.0-linux-x64.tar.gz",
                "sha256": hashlib.sha256(archive_bytes).hexdigest(),
                "binary_name": "freerouting-cli",
                "binary_sha256": hashlib.sha256(payload).hexdigest(),
            }
        }
        with (
            patch.object(routers, "FREEROUTING_CLI_ASSETS", fake_assets),
            patch.object(routers, "_download_bytes", return_value=archive_bytes),
        ):
            out = routers.fetch_freerouting_cli(dest_dir=td, platform_key="linux-x64")
            self.assertTrue(out.is_file())
            self.assertEqual(
                routers.verify_freerouting_binary(out, platform_key="linux-x64"),
                fake_assets["linux-x64"]["binary_sha256"],
            )
            out.write_bytes(b"#!/bin/sh\necho tampered\n")
            with self.assertRaisesRegex(ValueError, "SHA-256 mismatch"):
                routers.verify_freerouting_binary(out, platform_key="linux-x64")

    def test_all_five_platforms_reject_dummy_binary_without_archive(self):
        td = Path(self.enterContext(tempfile.TemporaryDirectory()))
        dummy = td / "freerouting-cli"
        dummy.write_bytes(b"#!/bin/sh\necho placeholder\n")
        dummy.chmod(0o755)
        self.assertEqual(len(routers.FREEROUTING_CLI_ASSETS), 5)
        for plat in routers.FREEROUTING_CLI_ASSETS:
            with self.subTest(platform=plat):
                with self.assertRaisesRegex(ValueError, "SHA-256 mismatch"):
                    routers.verify_freerouting_binary(dummy, platform_key=plat)

    def test_windows_freerouting_path_uses_exe_extension(self):
        td = Path(self.enterContext(tempfile.TemporaryDirectory()))
        win_path = routers.default_freerouting_bin(platform_key="windows-x64", base_dir=td)
        lin_path = routers.default_freerouting_bin(platform_key="linux-x64", base_dir=td)
        self.assertEqual(win_path.name, "freerouting-cli.exe")
        self.assertEqual(lin_path.name, "freerouting-cli")

        # Isolated against FREEROUTING_DIR=td so real tools/freerouting/ state never interferes:
        # 1) Clean directory -> missing freerouting-cli.exe raises ValueError naming the .exe path.
        with patch.object(routers, "FREEROUTING_DIR", td):
            self.assertEqual(routers.default_freerouting_bin(platform_key="windows-x64"), td / "freerouting-cli.exe")
            with self.assertRaisesRegex(ValueError, r"freerouting-cli\.exe"):
                routers.verify_freerouting_binary(platform_key="windows-x64")

            # 2) Valid installed freerouting-cli.exe -> passes SHA-256 verification and returns digest.
            exe_bytes = b"MZ-fake-freerouting-cli-exe"
            exe_sha = hashlib.sha256(exe_bytes).hexdigest()
            win_bin = td / "freerouting-cli.exe"
            win_bin.write_bytes(exe_bytes)
            win_bin.chmod(0o755)
            fake_assets = {
                "windows-x64": {
                    "filename": "freerouting-cli-2.6.0-windows-x64.zip",
                    "sha256": "0" * 64,
                    "binary_name": "freerouting-cli.exe",
                    "binary_sha256": exe_sha,
                }
            }
            with patch.object(routers, "FREEROUTING_CLI_ASSETS", fake_assets):
                self.assertEqual(routers.verify_freerouting_binary(platform_key="windows-x64"), exe_sha)
                # 3) Tampered freerouting-cli.exe -> rejected with SHA-256 mismatch.
                win_bin.write_bytes(b"MZ-tampered")
                with self.assertRaisesRegex(ValueError, "SHA-256 mismatch"):
                    routers.verify_freerouting_binary(platform_key="windows-x64")


class L1L2ParityAndFabChecks(unittest.TestCase):
    def _base_geom(self):
        return {
            "load_ok": True,
            "copper_layers": 2,
            "area_cm2": 20.0,
            "outline_bbox_mm": [0.0, 0.0, 50.0, 40.0],
            "board_outline_polygons": [{"exterior": [[0, 0], [50, 0], [50, 40], [0, 40]], "holes": []}],
            "solder_mask_expansion_mm": 0.05,
            "footprints": [
                {
                    "ref": "U1", "value": "IC", "footprint": "SOIC-8",
                    "x_mm": 10.0, "y_mm": 10.0, "orientation_deg": 0.0, "layer": "F.Cu", "pad_count": 2,
                    "courtyards": {"F.CrtYd": [[[8.0, 8.0], [12.0, 8.0], [12.0, 12.0], [8.0, 12.0]]]},
                },
                {
                    "ref": "MH1", "value": "MH", "footprint": "MountingHole:MountingHole_3.2mm",
                    "x_mm": 4.0, "y_mm": 4.0, "orientation_deg": 0.0, "layer": "F.Cu", "pad_count": 1,
                    "courtyards": {},
                },
            ],
            "pads": [
                {
                    "ref": "U1", "pad": "1", "net_code": 1, "net_name": "SIG",
                    "x_mm": 9.0, "y_mm": 10.0, "w_mm": 0.6, "h_mm": 1.2, "shape": "rect",
                    "drill_mm": 0.0, "attr": 1, "is_th": False, "is_npth": False,
                    "layer_set": ["F.Cu"], "mask_layers": ["F.Mask"], "mask_margin_mm": 0.05,
                },
                {
                    "ref": "U1", "pad": "2", "net_code": 2, "net_name": "GND",
                    "x_mm": 11.0, "y_mm": 10.0, "w_mm": 0.6, "h_mm": 1.2, "shape": "rect",
                    "drill_mm": 0.0, "attr": 1, "is_th": False, "is_npth": False,
                    "layer_set": ["F.Cu"], "mask_layers": ["F.Mask"], "mask_margin_mm": 0.05,
                },
                {
                    "ref": "MH1", "pad": "1", "net_code": 0, "net_name": "",
                    "x_mm": 4.0, "y_mm": 4.0, "w_mm": 3.2, "h_mm": 3.2, "shape": "circle",
                    "drill_mm": 3.2, "attr": 3, "is_th": True, "is_npth": True,
                    "layer_set": [], "mask_layers": [], "mask_margin_mm": 0.0,
                },
            ],
            "nets": [
                {"code": 1, "name": "SIG", "pad_count": 1},
                {"code": 2, "name": "GND", "pad_count": 1},
            ],
            "tracks": [
                {"net_code": 1, "net_name": "SIG", "layer": "F.Cu", "width_mm": 0.2, "length_mm": 10.0, "x1": 9.0, "y1": 10.0, "x2": 19.0, "y2": 10.0},
            ],
            "vias": [
                {"net_code": 2, "net_name": "GND", "x_mm": 25.0, "y_mm": 25.0, "diameter_mm": 0.6, "drill_mm": 0.3, "top_layer": "F.Cu", "bot_layer": "B.Cu"},
            ],
            "zones": [
                {
                    "net_code": 0, "net_name": "", "is_keepout": True,
                    "keepout_copper": True, "keepout_tracks": True, "keepout_vias": False,
                    "keepout_pads": False, "keepout_footprints": False,
                    "layers": ["F.Cu"], "is_filled": False,
                    "outline_mm": [[30.0, 20.0], [40.0, 20.0], [40.0, 30.0], [30.0, 30.0]],
                    "filled_polygons_mm": [],
                },
            ],
        }

    def test_l1_outline_keepout_mounting_hole_courtyard_tampering(self):
        base = self._base_geom()
        manifest = judge.extract_reference_manifest(base)
        self.assertEqual(judge._check_reference_outline_parity(base, manifest), [])
        self.assertEqual(judge._check_reference_keepout_parity(base, manifest), [])
        self.assertEqual(judge._check_reference_mounting_hole_parity(base, manifest), [])
        self.assertEqual(judge._check_reference_courtyard_parity(base, manifest), [])

        # Expand Edge.Cuts outline to dodge congestion
        g_out = json.loads(json.dumps(base))
        g_out["board_outline_polygons"][0]["exterior"] = [[0, 0], [70, 0], [70, 60], [0, 60]]
        self.assertEqual([f.rule_id for f in judge._check_reference_outline_parity(g_out, manifest)], ["L1_OUTLINE_TAMPERED"])

        # Relax keepout restriction
        g_ko = json.loads(json.dumps(base))
        g_ko["zones"][0]["keepout_tracks"] = False
        self.assertEqual([f.rule_id for f in judge._check_reference_keepout_parity(g_ko, manifest)], ["L1_KEEPOUT_TAMPERED"])

        # Move mounting hole
        g_mh = json.loads(json.dumps(base))
        g_mh["pads"][2]["x_mm"] = 6.0
        self.assertEqual([f.rule_id for f in judge._check_reference_mounting_hole_parity(g_mh, manifest)], ["L1_MOUNTING_HOLE_TAMPERED"])

        # Shrink courtyard
        g_cy = json.loads(json.dumps(base))
        g_cy["footprints"][0]["courtyards"]["F.CrtYd"] = [[[9.0, 9.0], [11.0, 9.0], [11.0, 11.0], [9.0, 11.0]]]
        self.assertEqual([f.rule_id for f in judge._check_reference_courtyard_parity(g_cy, manifest)], ["L1_COURTYARD_TAMPERED"])

    def test_l2_annular_ring_drill_to_copper_and_mask_sliver(self):
        base = self._base_geom()
        self.assertEqual(judge._check_l2_fab_annular_ring(base, 0.125), [])
        self.assertEqual(judge._check_l2_fab_drill_to_copper(base, 0.20), [])
        self.assertEqual(judge._check_l2_fab_solder_mask_sliver(base, 0.075), [])

        # Thin via annular ring: (0.45 - 0.30) / 2 = 0.075 < 0.125 mm
        g_ar = json.loads(json.dumps(base))
        g_ar["vias"][0]["diameter_mm"] = 0.45
        self.assertEqual([f.rule_id for f in judge._check_l2_fab_annular_ring(g_ar, 0.125)], ["L2_FAB_MIN_ANNULAR_RING"])

        # Track too close to different-net via drill wall: drill radius 0.15, track half-width 0.10, dy=0.35 -> clearance 0.10 < 0.20 mm
        g_dc = json.loads(json.dumps(base))
        g_dc["tracks"].append({"net_code": 1, "net_name": "SIG", "layer": "F.Cu", "width_mm": 0.2, "length_mm": 10.0, "x1": 20.0, "y1": 25.35, "x2": 30.0, "y2": 25.35})
        self.assertEqual([f.rule_id for f in judge._check_l2_fab_drill_to_copper(g_dc, 0.20)], ["L2_FAB_DRILL_TO_COPPER"])

        # Thin solder mask sliver: pad widths 0.6 + 2*0.05 mask = 0.70 opening width; center spacing 0.74 -> 0.04 mm web < 0.075 mm
        g_sm = json.loads(json.dumps(base))
        g_sm["pads"][1]["x_mm"] = 9.74
        self.assertEqual([f.rule_id for f in judge._check_l2_fab_solder_mask_sliver(g_sm, 0.075)], ["L2_FAB_SOLDER_MASK_SLIVER"])

    def test_audit_p0_p1_geometry_and_manifest_regressions(self):
        base = self._base_geom()
        manifest = judge.extract_reference_manifest(base)
        self.assertEqual(manifest["manifest_version"], judge.MANIFEST_VERSION)

        # P0-2: Legacy 3-key manifest must fail closed with L1_REF_MANIFEST_INCOMPLETE
        legacy = {k: manifest[k] for k in ("copper_layers", "footprint_pad_nets", "routable_nets")}
        self.assertEqual([f.rule_id for f in judge._validate_reference_manifest(legacy)], ["L1_REF_MANIFEST_INCOMPLETE"])

        # P1-1: Two 90-degree rotated 1.5x0.4 mm pads spaced 1.0 mm apart -> 0.50 mm mask web (valid!)
        g_rot = json.loads(json.dumps(base))
        g_rot["pads"] = [
            {
                "ref": "U1", "pad": "1", "net_code": 1, "net_name": "SIG",
                "x_mm": 10.0, "y_mm": 10.0, "w_mm": 1.5, "h_mm": 0.4, "orientation_deg": 90.0, "shape": "rect",
                "drill_mm": 0.0, "attr": 1, "is_th": False, "is_npth": False,
                "layer_set": ["F.Cu"], "mask_layers": ["F.Mask"], "mask_margin_mm": 0.05,
            },
            {
                "ref": "U1", "pad": "2", "net_code": 2, "net_name": "GND",
                "x_mm": 11.0, "y_mm": 10.0, "w_mm": 1.5, "h_mm": 0.4, "orientation_deg": 90.0, "shape": "rect",
                "drill_mm": 0.0, "attr": 1, "is_th": False, "is_npth": False,
                "layer_set": ["F.Cu"], "mask_layers": ["F.Mask"], "mask_margin_mm": 0.05,
            },
        ]
        self.assertEqual(judge._check_l2_fab_solder_mask_sliver(g_rot, 0.075), [])

        # P1-2: Un-netted PTH pad (net_code=0, diam 2.0mm, drill 1.0mm) must NOT collide with its own copper
        g_pth = json.loads(json.dumps(base))
        g_pth["pads"].append({
            "ref": "X7", "pad": "1", "net_code": 0, "net_name": "",
            "x_mm": 40.0, "y_mm": 10.0, "w_mm": 2.0, "h_mm": 2.0, "orientation_deg": 0.0, "shape": "circle",
            "drill_mm": 1.0, "drill_x_mm": 1.0, "drill_y_mm": 1.0, "drill_shape": "circle",
            "attr": 0, "is_th": True, "is_npth": False,
            "layer_set": ["F.Cu", "B.Cu"], "mask_layers": ["F.Mask", "B.Mask"], "mask_margin_mm": 0.05,
        })
        self.assertEqual(judge._check_l2_fab_drill_to_copper(g_pth, 0.20), [])

        # P1-3a: Splitting one 30..40 x 20..30 keepout into two seamless halves (30..35 and 35..40) must PASS
        g_split_ko = json.loads(json.dumps(base))
        z0 = g_split_ko["zones"][0]
        g_split_ko["zones"] = [
            {**z0, "outline_mm": [[30.0, 20.0], [35.0, 20.0], [35.0, 30.0], [30.0, 30.0]]},
            {**z0, "outline_mm": [[35.0, 20.0], [40.0, 20.0], [40.0, 30.0], [35.0, 30.0]]},
        ]
        self.assertEqual(judge._check_reference_keepout_parity(g_split_ko, manifest), [])

        # P1-3b: Shortening a 1.0x3.0 mm NPTH oval slot to 1.0x1.5 mm must FAIL L1_MOUNTING_HOLE_TAMPERED
        g_slot_ref = json.loads(json.dumps(base))
        g_slot_ref["pads"][2].update({"w_mm": 1.0, "h_mm": 3.0, "drill_mm": 1.0, "drill_x_mm": 1.0, "drill_y_mm": 3.0, "drill_shape": "oval"})
        m_slot = judge.extract_reference_manifest(g_slot_ref)
        g_slot_short = json.loads(json.dumps(g_slot_ref))
        g_slot_short["pads"][2].update({"h_mm": 1.5, "drill_y_mm": 1.5})
        self.assertEqual([f.rule_id for f in judge._check_reference_mounting_hole_parity(g_slot_short, m_slot)], ["L1_MOUNTING_HOLE_TAMPERED"])

    def test_parameterized_fab_tiers_economy_vs_fine(self):
        econ = bom_snapshot.resolve_fab_tier("economy")
        fine = bom_snapshot.resolve_fab_tier("fine")
        self.assertEqual(econ["min_drill_mm"], 0.30)
        self.assertEqual(fine["min_drill_mm"], 0.25)
        self.assertEqual(econ["tier_surcharge_usd"], 0.0)
        self.assertGreater(fine["tier_surcharge_usd"], 0.0)
        with self.assertRaises(ValueError):
            bom_snapshot.resolve_fab_tier("nonexistent_tier")

        c_econ = bom_snapshot.estimate_board_cost_frozen(4, 20.0, [], fab_tier="economy")
        c_fine = bom_snapshot.estimate_board_cost_frozen(4, 20.0, [], fab_tier="fine")
        self.assertEqual(c_econ["fab_tier"], "economy")
        self.assertEqual(c_fine["fab_tier"], "fine")
        self.assertAlmostEqual(c_fine["pcb_fab_usd"] - c_econ["pcb_fab_usd"], fine["tier_surcharge_usd"], places=4)

    def test_fab_limit_validation_rejects_nan_inf_and_invalid_ranges(self):
        for bad in (float("nan"), float("inf"), float("-inf"), 0.0, -0.1, 150.0, True, False, "bad"):
            with self.subTest(val=bad):
                with self.assertRaises(ValueError):
                    judge._validate_fab_limit("fab_min_drill_mm", bad, 0.30, "economy")
        # Tightening within valid range is allowed; loosening below tier is rejected
        self.assertEqual(judge._validate_fab_limit("fab_min_drill_mm", 0.35, 0.30, "economy"), 0.35)
        with self.assertRaises(ValueError):
            judge._validate_fab_limit("fab_min_drill_mm", 0.25, 0.30, "economy")

    def test_manifest_strict_version_area_and_malformed_fail_closed(self):
        base = self._base_geom()
        manifest = judge.extract_reference_manifest(base)
        self.assertEqual(judge._validate_reference_manifest(manifest), [])

        # Exact version match required
        bad_ver = json.loads(json.dumps(manifest))
        bad_ver["manifest_version"] = "ref-manifest-v0.2.1"
        self.assertEqual([f.rule_id for f in judge._validate_reference_manifest(bad_ver)], ["L1_REF_MANIFEST_INVALID"])

        # Zero-area / collinear board outline polygon must fail closed
        zero_area = json.loads(json.dumps(manifest))
        zero_area["board_outline"]["polygons"] = [{"exterior": [[0, 0], [5, 0], [10, 0]], "holes": []}]
        self.assertEqual([f.rule_id for f in judge._validate_reference_manifest(zero_area)], ["L1_REF_MANIFEST_INVALID"])

        # NaN coordinates in outline must fail closed without unhandled exception
        nan_outline = json.loads(json.dumps(manifest))
        nan_outline["board_outline"]["polygons"] = [{"exterior": [[float("nan"), 0], [10, 0], [10, 10]], "holes": []}]
        self.assertEqual([f.rule_id for f in judge._validate_reference_manifest(nan_outline)], ["L1_REF_MANIFEST_INVALID"])

        # Malformed types (non-dict, bad keepout, bad mounting hole) fail closed cleanly
        self.assertEqual([f.rule_id for f in judge._validate_reference_manifest("not_a_dict")], ["L1_REF_MANIFEST_INVALID"])
        bad_mh = json.loads(json.dumps(manifest))
        bad_mh["mounting_holes"][0]["drill_mm"] = float("nan")
        self.assertEqual([f.rule_id for f in judge._validate_reference_manifest(bad_mh)], ["L1_REF_MANIFEST_INVALID"])

    def test_fine_tier_kicad_pro_preserves_explicit_task_rules(self):
        td = Path(self.enterContext(tempfile.TemporaryDirectory()))
        base_pro = td / "base.kicad_pro"
        out_pro = td / "staged.kicad_pro"
        fine_cfg = bom_snapshot.resolve_fab_tier("fine")
        base_pro.write_text(json.dumps({
            "board": {
                "design_settings": {
                    "rules": {
                        "min_through_hole_diameter": 0.45,  # explicit task constraint (NOT KiCad 0.30 default)
                        "min_via_diameter": 0.50,           # KiCad default -> allowed to adjust to 0.45
                        "min_via_annular_width": 0.18,      # explicit task constraint (NOT KiCad 0.10 default)
                        "min_hole_clearance": 0.25,         # KiCad default -> allowed to adjust to 0.175
                        "min_track_width": 0.30,            # explicit task constraint -> MUST NOT be relaxed!
                    },
                    "rule_severities": {"track_width": "error"},
                }
            },
            "net_settings": {"classes": [{"name": "HV", "clearance": 1.5}]},
        }), encoding="utf-8")
        kicad_runner._write_tier_kicad_pro(out_pro, fine_cfg, base_pro=base_pro)
        staged = json.loads(out_pro.read_text(encoding="utf-8"))
        rules = staged["board"]["design_settings"]["rules"]
        self.assertEqual(rules["min_through_hole_diameter"], 0.45)
        self.assertEqual(rules["min_via_annular_width"], 0.18)
        self.assertEqual(rules["min_track_width"], 0.30)
        self.assertEqual(rules["min_via_diameter"], 0.45)
        self.assertEqual(rules["min_hole_clearance"], 0.175)
        self.assertEqual(staged["net_settings"]["classes"][0]["clearance"], 1.5)

        # Corrupt .kicad_pro must fail closed instead of silently discarding rules
        corrupt_pro = td / "corrupt.kicad_pro"
        corrupt_pro.write_text("{corrupt", encoding="utf-8")
        with self.assertRaises(ValueError):
            kicad_runner._write_tier_kicad_pro(out_pro, fine_cfg, base_pro=corrupt_pro)

    def test_result_provenance_and_d5_script_fab_tier_fields(self):
        for fname in ("02_router_ceiling.json", "04_signature_counterfactual.json", "05_showcase_maze.json"):
            data = site.load_json(site.RESULTS_DIR / fname)
            self.assertEqual(data.get("fab_tier"), "economy", fname)
            reeval = data.get("reevaluation") or {}
            self.assertEqual(reeval.get("judge_version"), "electrical-judge-v0.2.2", fname)
            self.assertEqual(reeval.get("fab_tier"), "economy", fname)
        d5_src = (site.ROOT / "scripts" / "05_showcase_maze.py").read_text(encoding="utf-8")
        self.assertIn('"fab_tier": valid_fab_tier', d5_src)

    def test_d2_score_flips_computed_dynamically(self):
        td = Path(self.enterContext(tempfile.TemporaryDirectory()))
        prev_path = td / "02_router_ceiling.json"
        sample_rows = [
            {
                "board": {"task_id": "b1"},
                "freerouting_judge": {"drc_passed": True, "joint_passed": None},
                "kct_judge": {"drc_passed": False, "joint_passed": False},
            },
            {
                "board": {"task_id": "b2"},
                "freerouting_judge": {"drc_passed": False, "joint_passed": False},
                "kct_judge": {"drc_passed": False, "joint_passed": False},
            },
        ]
        # Missing prior JSON -> None (not hardcoded 0)
        self.assertIsNone(d2.compute_main_leaderboard_score_flips(prev_path, sample_rows))
        # Identical prior JSON -> 0 flips
        prev_path.write_text(json.dumps({"per_board": sample_rows}), encoding="utf-8")
        self.assertEqual(d2.compute_main_leaderboard_score_flips(prev_path, sample_rows), 0)
        # Flipped verdict on 1 board/solver -> 1 flip
        changed = json.loads(json.dumps(sample_rows))
        changed[0]["freerouting_judge"] = {"drc_passed": False, "joint_passed": False}
        self.assertEqual(d2.compute_main_leaderboard_score_flips(prev_path, changed), 1)
