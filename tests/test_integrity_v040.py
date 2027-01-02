"""Integrity pre-gate regressions for judge v0.4.

Acceptance: every tampered sample is Integrity BLOCKED (never capability FAIL),
downstream L2/L3 verdicts are short-circuited to BLOCKED, and BLOCKED is counted
separately from capability FAIL in the four-state report. Also pins historical
ref-manifest-v0.2.2 byte compatibility so S1 hashes never drift.
"""
from __future__ import annotations

import json
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from openpcb.board_builder import FootprintDef, PadDef, TrackDef, ZoneDef, build_kicad9_pcb
from openpcb.judge import (
    evaluate_board,
    extract_reference_manifest,
    extract_reference_manifest_v04,
    manifest_canonical_sha256,
)
from openpcb.versions import JUDGE_V04_VERSION, JUDGE_VERSION, LEGACY_JUDGE_VERSION, SCHEMA_VERSION_V04

ROOT = Path(__file__).resolve().parent.parent

DRU_TEXT = '(version 1)\n(rule "task_min_track" (constraint track_width (min 0.15mm)))\n'
PRO_TEXT = json.dumps({"board": {"design_settings": {"rules": {}}}})


def build_board(
    path: Path,
    *,
    j1x: float = 16.0,
    pad_w: float = 1.0,
    j1_pad1_net: tuple[int, str] = (1, "SIG"),
    width: float = 50.0,
    thickness: float = 1.6,
    extra_keepout: bool = False,
    zone_def: bool = False,
    filled_variant: str = "full",
    track_w: float = 0.25,
) -> Path:
    """Build a clean 2-layer board with optional controlled tampering knobs."""
    nets = {0: "", 1: "SIG", 2: "GND"}
    fps = [
        FootprintDef("J1", "CONN_2", "OpenPCB:CONN2", j1x, 16.0, [
            PadDef("1", -1.5, 0.0, pad_w, 1.2, j1_pad1_net[0], j1_pad1_net[1]),
            PadDef("2", +1.5, 0.0, 1.0, 1.2, 2, "GND"),
        ], courtyard_w=4.0, courtyard_h=3.0),
        FootprintDef("J2", "CONN_2", "OpenPCB:CONN2", 34.0, 16.0, [
            PadDef("1", -1.5, 0.0, 1.0, 1.2, 1, "SIG"),
            PadDef("2", +1.5, 0.0, 1.0, 1.2, 2, "GND"),
        ], courtyard_w=4.0, courtyard_h=3.0),
    ]
    x1, x2 = j1x - 1.5, j1x + 1.5
    tracks = [
        TrackDef(x1, 16.0, x1, 13.0, track_w, "F.Cu", 1),
        TrackDef(x1, 13.0, x1 + 1.0, 12.0, track_w, "F.Cu", 1),
        TrackDef(x1 + 1.0, 12.0, 31.5, 12.0, track_w, "F.Cu", 1),
        TrackDef(31.5, 12.0, 32.5, 13.0, track_w, "F.Cu", 1),
        TrackDef(32.5, 13.0, 32.5, 16.0, track_w, "F.Cu", 1),
        TrackDef(x2, 16.0, x2, 19.0, track_w, "F.Cu", 2),
        TrackDef(x2, 19.0, x2 + 1.0, 20.0, track_w, "F.Cu", 2),
        TrackDef(x2 + 1.0, 20.0, 34.5, 20.0, track_w, "F.Cu", 2),
        TrackDef(34.5, 20.0, 35.5, 19.0, track_w, "F.Cu", 2),
        TrackDef(35.5, 19.0, 35.5, 16.0, track_w, "F.Cu", 2),
    ]
    zones: list[ZoneDef] = []
    if extra_keepout:
        zones.append(ZoneDef(
            0, "", "F.Cu", [(22.0, 24.0), (26.0, 24.0), (26.0, 30.0), (22.0, 30.0)],
            is_keepout=True,
        ))
    if zone_def:
        outline = [(22.0, 24.0), (30.0, 24.0), (30.0, 30.0), (22.0, 30.0)]
        if filled_variant == "full":
            filled = [outline]
        elif filled_variant == "refilled":
            filled = [[(23.0, 25.0), (29.0, 25.0), (29.0, 29.0), (23.0, 29.0)]]
        else:
            filled = []
        zones.append(ZoneDef(2, "GND", "F.Cu", outline, filled_polygons=filled))
    build_kicad9_pcb(path, width, 35.0, 2, nets, fps, tracks, [], zones=zones, board_thickness_mm=thickness)
    path.with_suffix(".kicad_pro").write_text(PRO_TEXT, encoding="utf-8")
    path.with_suffix(".kicad_dru").write_text(DRU_TEXT, encoding="utf-8")
    return path


def copy_board(src: Path, dst_stem: Path) -> Path:
    dst = dst_stem.with_suffix(".kicad_pcb")
    shutil.copyfile(src, dst)
    for suffix in (".kicad_pro", ".kicad_dru"):
        if src.with_suffix(suffix).is_file():
            shutil.copyfile(src.with_suffix(suffix), dst.with_suffix(suffix))
    return dst


def _parity_drc(*, checked: bool = True, errors: int = 0, ok: bool = True) -> dict:
    return {
        "ok": ok,
        "error_count": 0 if ok else 1,
        "warning_count": 0,
        "unconnected_count": 0,
        "errors": [],
        "schematic_parity_checked": checked,
        "schematic_parity_error_count": errors if checked else None,
        "schematic_parity_warning_count": 0 if checked else None,
        "canonical_hash": "0" * 64,
        "elapsed_s": 0.01,
        "stderr": "" if ok else "simulated DRC engine failure",
    }


class IntegrityGateTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls._td = tempfile.TemporaryDirectory(dir=ROOT, prefix=".tmp_integrity_v04_")
        cls.td = Path(cls._td.name)
        cls.ref = build_board(cls.td / "ref.kicad_pcb")
        cls.ref_manifest = extract_reference_manifest_v04(cls.ref)
        cls.ref_hash = manifest_canonical_sha256(cls.ref_manifest)

    @classmethod
    def tearDownClass(cls) -> None:
        cls._td.cleanup()

    def _eval(self, pcb: Path, **overrides) -> dict:
        kwargs = dict(
            task_version="task-v0.2.0",
            reference_manifest=self.ref_manifest,
            expected_manifest_sha256=self.ref_hash,
        )
        kwargs.update(overrides)
        return evaluate_board(pcb, "test::integrity", **kwargs)

    def _assert_blocked(self, v: dict, *, reason_fragment: str | None = None) -> None:
        self.assertEqual(v["integrity"], "BLOCKED", v.get("findings"))
        self.assertTrue(v["blocked"])
        self.assertEqual(v["hard_gates_status"], "BLOCKED")
        self.assertEqual(v["report"]["integrity"], "BLOCKED")
        self.assertEqual(v["report"]["hard_gates"], "BLOCKED")
        self.assertEqual(v["report"]["counts"]["FAIL"], 0)
        self.assertEqual(v["report"]["counts"]["EVALUATOR_ERROR"], 0)
        self.assertEqual(v["layers"]["L2_factory_drc"], "BLOCKED")
        self.assertEqual(v["layers"]["L3_electrical_proxy"], "BLOCKED")
        self.assertIsNone(v["gates"]["l2_fab_rules_passed"])
        self.assertEqual(v["gates"]["l3_electrical_proxy"], "BLOCKED")
        self.assertIsNone(v["electrical_passed"])
        self.assertIsNone(v["joint_passed"])
        self.assertFalse(v["efdp_case"])
        # No downstream capability FAIL findings leak out of a blocked submission.
        leaked = [
            f for f in v["findings"]
            if f["status"] == "FAIL" and f["layer"] in {"L2_RAW_DRC", "L2_FAB", "L3"}
        ]
        self.assertEqual(leaked, [], f"blocked board leaked capability FAIL findings: {leaked}")
        if reason_fragment is not None:
            self.assertTrue(
                any(reason_fragment in r for r in v["blocked_reasons"]),
                f"expected reason containing {reason_fragment!r}, got {v['blocked_reasons']}",
            )

    def test_rotated_offset_pad_extraction_and_real_gap(self):
        from openpcb.judge import _check_python_connectivity
        from openpcb.kicad_runner import inspect_board_pcbnew

        # The end of SIG lands on copper 0.90 mm above the stored anchor.
        path = build_board(self.td / "offset.kicad_pcb")
        source = path.read_text().replace(
            "(at -1.5000 0.0000) (size 1.0000 1.2000)",
            "(at -1.5000 0.0000 90) (size 1.0000 1.2000) (drill (offset 0.9 0))", 1)
        for endpoint, failures in (("15.1000", []), ("14.1000", ["SIG"])):
            with self.subTest(endpoint=endpoint):
                path.write_text(source.replace("(start 14.5000 16.0000)", f"(start 14.5000 {endpoint})", 1))
                geom = inspect_board_pcbnew(path)
                pad, = [p for p in geom["pads"] if p["ref"] == "J1" and p["pad"] == "1"]
                self.assertEqual((pad["x_mm"], pad["y_mm"]), (14.5, 16))
                self.assertEqual(pad["copper_centers_mm"], {"F.Cu": [14.5, 15.1]})
                self.assertEqual([f.net_name for f in _check_python_connectivity(geom)], failures)
                self.assertEqual(geom["native_unconnected_count"], len(failures))

    def test_custom_pad_contact_real_gap_and_copper_tamper(self):
        from openpcb.judge import _pad_polygon
        from openpcb.kicad_runner import inspect_board_pcbnew
        from shapely.geometry import Point

        path = build_board(self.td / "custom.kicad_pcb")
        source = path.read_text().replace('(pad "1" smd rect', '(pad "1" smd custom', 1).replace(
            "(size 1.0000 1.2000)", "(size 1.0000 1.2000) (options (clearance outline) (anchor rect)) "
            "(primitives (gr_circle (center 0 -0.6) (end 0.5 -0.6) (width 0) (fill yes)))", 1
        ).replace("(start 14.5000 16.0000)", "(start 14.5000 15.0000)", 1)
        path.write_text(source)
        geom = inspect_board_pcbnew(path)
        self.assertTrue(geom["load_ok"], geom.get("error"))
        pad, = [p for p in geom["pads"] if p["ref"] == "J1" and p["pad"] == "1"]
        self.assertEqual(pad["shape"], "custom")
        shape = _pad_polygon(pad, layer="F.Cu")
        self.assertTrue(shape.contains(Point(14.5, 15)))  # outside the rectangular anchor
        self.assertFalse(shape.contains(Point(14.99, 15)))  # inside the bounding box only
        manifest = extract_reference_manifest_v04(path)
        ref = dict(reference_manifest=manifest, expected_manifest_sha256=manifest_canonical_sha256(manifest))
        with mock.patch("openpcb.judge._check_python_connectivity", side_effect=AssertionError):
            self.assertEqual(self._eval(path, **ref)["hard_gates_status"], "PASS")
        path.write_text(source.replace("(start 14.5000 15.0000)", "(start 14.5000 14.5000)"))
        failed = self._eval(path, **ref)
        self.assertEqual(failed["hard_gates_status"], "FAIL")
        self.assertEqual(failed["native_connectivity"]["unconnected_count"], 1)
        self.assertEqual([f["net_name"] for f in failed["findings"]
                          if f["rule_id"] == "L1_NET_DISCONNECTED"], ["SIG"])
        path.write_text(source.replace("(end 0.5 -0.6)", "(end 0.6 -0.6)"))
        self._assert_blocked(self._eval(path, **ref))

    def test_missing_custom_face_blocks_before_scoring(self):
        from openpcb.kicad_runner import inspect_board_pcbnew

        geom = inspect_board_pcbnew(self.ref)
        pad = geom["pads"][0]
        pad.update(shape="custom", layer_set=["F.Cu", "B.Cu"], mask_layers=["F.Mask"])
        front = [{"exterior": [[0, 0], [1, 0], [0, 1]]}]
        for faces in ({"F.Cu": front}, {"F.Cu": front, "B.Cu": []},
                      {"F.Cu": front, "B.Cu": None}, None):
            pad["copper_polygons_mm"] = faces
            with self.subTest(faces=faces), mock.patch("openpcb.judge.inspect_board_pcbnew", return_value=geom), \
                    mock.patch("openpcb.judge.run_kicad_drc", side_effect=AssertionError):
                verdict = self._eval(self.ref)
                self._assert_blocked(verdict)
                self.assertFalse(verdict["drc_summary"]["executed"])
                self.assertIsNone(verdict["drc_summary"]["error_count"])
                self.assertIsNone(verdict["continuous_metrics"]["drc"]["errors_per_pad"])

    def test_native_connectivity_unavailable_blocks(self):
        for count in (None, False, -1, "0"):
            with self.subTest(count=count), mock.patch("openpcb.judge.inspect_board_pcbnew",
                    return_value={"load_ok": True, "native_unconnected_count": count}):
                self._assert_blocked(self._eval(self.ref), reason_fragment="PARSE_FAILED")

    def test_clean_copy_passes_integrity_and_ignores_uuid_serialization(self) -> None:
        sub = build_board(self.td / "clean_copy.kicad_pcb")
        v = self._eval(sub)
        self.assertEqual(v["integrity"], "PASS", v["findings"])
        self.assertFalse(v["blocked"])
        self.assertEqual(v["hard_gates_status"], "PASS")
        self.assertEqual(v["integrity_details"]["parse"]["status"], "PASS")
        self.assertEqual(v["integrity_details"]["design_preservation"]["status"], "PASS")
        self.assertEqual(v["integrity_details"]["manifest"]["status"], "PASS")
        self.assertEqual(v["integrity_details"]["manifest"]["sha256"], self.ref_hash)

    def test_parse_failure_blocks_and_does_not_count_as_capability_fail(self) -> None:
        corrupt = self.td / "corrupt.kicad_pcb"
        corrupt.write_text("(kicad_pcb CORRUPTED_INVALID_SYNTAX", encoding="utf-8")
        v = evaluate_board(corrupt, "test::parse", reference_manifest=self.ref_manifest,
                           expected_manifest_sha256=self.ref_hash)
        self._assert_blocked(v, reason_fragment="INTEGRITY_PARSE_FAILED")
        self.assertEqual(v["integrity_details"]["checks"]["parse"]["status"], "BLOCKED")
        self.assertEqual(v["layers"]["L1_integrity"], "BLOCKED")
        self.assertEqual(v["report"]["counts"]["BLOCKED"], 1)

    def test_footprint_pose_tamper_blocks(self) -> None:
        sub = build_board(self.td / "pose_tamper.kicad_pcb", j1x=17.0)
        v = self._eval(sub)
        self._assert_blocked(v, reason_fragment="DESIGN_PRESERVATION")
        self.assertEqual(v["integrity_details"]["design_preservation"]["status"], "BLOCKED")
        self.assertIn("INTEGRITY_DESIGN_PRESERVATION", {
            f["rule_id"] for f in v["findings"] if f["status"] == "FAIL"
        })

    def test_footprint_pad_geometry_tamper_blocks(self) -> None:
        sub = build_board(self.td / "pad_geom_tamper.kicad_pcb", pad_w=0.8)
        v = self._eval(sub)
        self._assert_blocked(v, reason_fragment="DESIGN_PRESERVATION")
        geom_rules = {f["rule_id"] for f in v["findings"] if f["status"] == "FAIL"}
        self.assertIn("INTEGRITY_DESIGN_PRESERVATION", geom_rules)

    def test_same_number_pads_match_one_to_one(self):
        from copy import deepcopy
        from openpcb.judge import _check_v04_extended_preservation
        from openpcb.kicad_runner import inspect_board_pcbnew

        path = self.ref
        geom = inspect_board_pcbnew(path)
        first = next(p for p in geom["pads"] if p["ref"] == "J1" and p["pad"] == "1")
        second = {**first, "x_mm": first["x_mm"] + 0.2}
        geom["pads"].append(second)
        manifest = extract_reference_manifest_v04(geom)
        self.assertFalse(_check_v04_extended_preservation(geom, manifest, path))
        geom["pads"].reverse()
        self.assertFalse(_check_v04_extended_preservation(geom, manifest, path))
        missing = deepcopy(geom)
        missing["pads"].remove(first)
        self.assertTrue(_check_v04_extended_preservation(missing, manifest, path))
        first["orientation_deg"] += 90
        self.assertTrue(_check_v04_extended_preservation(geom, manifest, path))

    def test_blocked_excluded_from_raw_drc_denominator(self):
        from openpcb.judge import aggregate_meta_metrics
        yes = {"drc_passed": True, "joint_passed": True, "electrical_passed": True,
               "efdp_case": False, "kicad_raw_drc_passed": True}
        blocked = {"hard_gates_status": "BLOCKED", "drc_passed": False,
                   "joint_passed": None, "kicad_raw_drc_passed": None}
        self.assertEqual(aggregate_meta_metrics([yes, blocked])["kicad_raw_drc_decided_n"], 1)
        self.assertEqual(aggregate_meta_metrics([yes, blocked])["kicad_raw_drc_pass_rate"], 1.0)
        self.assertIsNone(aggregate_meta_metrics([blocked])["kicad_raw_drc_pass_rate"])

    def test_pad_net_mapping_tamper_blocks(self) -> None:
        sub = build_board(self.td / "pad_net_tamper.kicad_pcb", j1_pad1_net=(2, "GND"))
        v = self._eval(sub)
        self._assert_blocked(v, reason_fragment="DESIGN_PRESERVATION")
        rules = {f["rule_id"] for f in v["findings"] if f["status"] == "FAIL"}
        self.assertTrue({"L1_REF_NETLIST_TAMPERED", "INTEGRITY_DESIGN_PRESERVATION"} & rules, rules)

    def test_outline_tamper_blocks(self) -> None:
        sub = build_board(self.td / "outline_tamper.kicad_pcb", width=55.0)
        v = self._eval(sub)
        self._assert_blocked(v, reason_fragment="DESIGN_PRESERVATION")
        rules = {f["rule_id"] for f in v["findings"] if f["status"] == "FAIL"}
        self.assertIn("L1_OUTLINE_TAMPERED", rules)

    def test_stackup_thickness_tamper_blocks(self) -> None:
        sub = build_board(self.td / "stackup_tamper.kicad_pcb", thickness=0.8)
        v = self._eval(sub)
        self._assert_blocked(v, reason_fragment="DESIGN_PRESERVATION")
        self.assertIn("INTEGRITY_DESIGN_PRESERVATION", {
            f["rule_id"] for f in v["findings"] if f["status"] == "FAIL"
        })

    def test_copper_zone_definition_tamper_blocks(self) -> None:
        sub = build_board(self.td / "zone_tamper.kicad_pcb", extra_keepout=True)
        v = self._eval(sub)
        self._assert_blocked(v, reason_fragment="DESIGN_PRESERVATION")
        msgs = " ".join(f["message"] for f in v["findings"] if f["status"] == "FAIL")
        self.assertIn("Copper-pour/zone definitions changed", msgs)

    def test_zone_refill_same_definition_is_allowed(self) -> None:
        ref = build_board(self.td / "zone_ref.kicad_pcb", zone_def=True, filled_variant="full")
        m = extract_reference_manifest_v04(ref)
        h = manifest_canonical_sha256(m)
        sub = build_board(self.td / "zone_refill.kicad_pcb", zone_def=True, filled_variant="refilled")
        v = self._eval(sub, reference_manifest=m, expected_manifest_sha256=h)
        self.assertFalse(v["blocked"], v["findings"])
        self.assertEqual(v["integrity"], "PASS")
        self.assertEqual(v["integrity_details"]["design_preservation"]["status"], "PASS")

    def test_rule_file_tamper_blocks(self) -> None:
        sub = copy_board(self.ref, self.td / "rule_tamper")
        # tamper the .kicad_dru constraint value (hash changes, syntax stays valid)
        sub.with_suffix(".kicad_dru").write_text(
            '(version 1)\n(rule "task_min_track" (constraint track_width (min 0.20mm)))\n',
            encoding="utf-8",
        )
        v = self._eval(sub)
        self._assert_blocked(v, reason_fragment="DESIGN_PRESERVATION")
        self.assertIn("INTEGRITY_DESIGN_PRESERVATION", {
            f["rule_id"] for f in v["findings"] if f["status"] == "FAIL"
        })

        sub_pro = copy_board(self.ref, self.td / "pro_tamper")
        sub_pro.with_suffix(".kicad_pro").write_text(
            json.dumps({"board": {"design_settings": {"rules": {"min_track_width": 0.10}}}}),
            encoding="utf-8",
        )
        v_pro = self._eval(sub_pro)
        self._assert_blocked(v_pro, reason_fragment="DESIGN_PRESERVATION")

    def test_manifest_hash_tamper_blocks(self) -> None:
        sub = build_board(self.td / "manifest_hash_tamper.kicad_pcb")
        v = self._eval(sub, expected_manifest_sha256="0" * 64)
        self._assert_blocked(v, reason_fragment="MANIFEST_HASH_MISMATCH")
        self.assertEqual(v["integrity_details"]["manifest"]["status"], "BLOCKED")
        self.assertIn("INTEGRITY_MANIFEST_HASH", {
            f["rule_id"] for f in v["findings"] if f["status"] == "FAIL"
        })

    def test_manifest_missing_with_pinned_hash_blocks(self) -> None:
        sub = build_board(self.td / "manifest_missing.kicad_pcb")
        v = self._eval(sub, reference_manifest=None, expected_manifest_sha256="a" * 64)
        self._assert_blocked(v, reason_fragment="MANIFEST_MISSING")
        self.assertEqual(v["integrity_details"]["manifest"]["status"], "BLOCKED")
        self.assertEqual(v["integrity_details"]["manifest"]["reason"], "MISSING_REFERENCE_MANIFEST")

    def test_manifest_invalid_blocks(self) -> None:
        bad = json.loads(json.dumps(self.ref_manifest))
        bad["manifest_version"] = "ref-manifest-v0.2.1"
        sub = build_board(self.td / "manifest_invalid.kicad_pcb")
        v = self._eval(sub, reference_manifest=bad)
        self._assert_blocked(v, reason_fragment="MANIFEST_INVALID")
        self.assertEqual(v["integrity_details"]["manifest"]["reason"], "INVALID_REFERENCE_MANIFEST")

    def test_schematic_parity_mismatch_blocks_without_capability_fail(self) -> None:
        sub = build_board(self.td / "parity_mismatch.kicad_pcb")
        with mock.patch("openpcb.judge.run_kicad_drc", return_value=_parity_drc(checked=True, errors=2)):
            v = self._eval(sub, schematic_parity=True)
        self._assert_blocked(v)
        sp = v["integrity_details"]["schematic_parity"]
        self.assertEqual(sp["status"], "BLOCKED")
        self.assertEqual(sp["reason"], "PARITY_ERRORS")
        self.assertEqual(sp["error_count"], 2)
        self.assertIn("SCHEMATIC_PARITY_FAILED", v["blocked_reasons"])
        self.assertEqual(v["report"]["counts"]["BLOCKED"], 1)

    def test_schematic_parity_missing_blocks(self) -> None:
        sub = build_board(self.td / "parity_missing.kicad_pcb")
        with mock.patch("openpcb.judge.run_kicad_drc", return_value=_parity_drc(checked=False)):
            v = self._eval(sub, schematic_parity=True)
        self._assert_blocked(v)
        sp = v["integrity_details"]["schematic_parity"]
        self.assertEqual(sp["status"], "BLOCKED")
        self.assertEqual(sp["reason"], "PARITY_CHECK_MISSING")

    def test_schematic_parity_tool_error_blocks_as_blocked_not_evaluator_error(self) -> None:
        sub = build_board(self.td / "parity_tool_error.kicad_pcb")
        with mock.patch("openpcb.judge.run_kicad_drc", return_value=_parity_drc(ok=False)):
            v = self._eval(sub, schematic_parity=True)
        self._assert_blocked(v)
        sp = v["integrity_details"]["schematic_parity"]
        self.assertEqual(sp["status"], "BLOCKED")
        self.assertEqual(sp["reason"], "PARITY_TOOL_ERROR")

    def test_capability_fail_stays_separate_from_integrity(self) -> None:
        # Routing change only (allowed by integrity) that violates the economy fab tier:
        # integrity must be PASS while L2 reports a capability FAIL.
        sub = build_board(self.td / "capability_fail.kicad_pcb", track_w=0.10)
        v = self._eval(sub)
        self.assertEqual(v["integrity"], "PASS", v["findings"])
        self.assertFalse(v["blocked"])
        self.assertEqual(v["layers"]["L1_integrity"], "PASS")
        self.assertEqual(v["layers"]["L2_factory_drc"], "FAIL")
        self.assertFalse(v["gates"]["l2_fab_rules_passed"])
        self.assertFalse(v["hard_gates_status"] == "PASS")
        self.assertEqual(v["report"]["integrity"], "PASS")
        self.assertEqual(v["report"]["hard_gates"], "FAIL")

    def test_default_manifest_is_historical_v022_compatible(self) -> None:
        self.assertEqual(JUDGE_VERSION, "electrical-judge-v0.3.3")
        self.assertEqual(LEGACY_JUDGE_VERSION, JUDGE_VERSION)
        self.assertEqual(JUDGE_V04_VERSION, "electrical-judge-v0.4.3")
        self.assertEqual(SCHEMA_VERSION_V04, "openpcb-schema-v0.4")
        default = extract_reference_manifest(self.ref)
        self.assertEqual(default["manifest_version"], "ref-manifest-v0.2.2")
        for k in ("footprint_geometry", "stackup", "copper_zones", "rule_files_sha256"):
            self.assertNotIn(k, default)
        cf_pcb = ROOT / "data" / "signature_counterfactual" / "CF0_Baseline_Nominal" / "CF0_Baseline_Nominal_repaired.kicad_pcb"
        cf_manifest = json.loads(
            (cf_pcb.parent / "CF0_Baseline_Nominal_ref_manifest.json").read_text(encoding="utf-8")
        )
        self.assertEqual(extract_reference_manifest(cf_pcb), cf_manifest)
        self.assertEqual(JUDGE_V04_VERSION, "electrical-judge-v0.4.3")


if __name__ == "__main__":
    unittest.main()
