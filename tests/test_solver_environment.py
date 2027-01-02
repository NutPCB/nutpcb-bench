"""Task prompt and runtime capability checks, independent of the scoring environment."""
from copy import deepcopy
from importlib import import_module
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from openpcb.solver_environment import PROMPT_VERSION, REFERENCE_DIGEST, inspect_tools, reference_environment
from openpcb.task_contract import build_task_contract
from openpcb.versions import FREEROUTING_CLI_ASSETS, FREEROUTING_VERSION, KICAD_IMAGE

runner = import_module("scripts.15_run_benchmark")
PROBE = json.loads((runner.ROOT / "runtime/probe-config.json").read_text())
DIGEST = "sha256:" + "a" * 64


def contract(profile=None):
    with tempfile.TemporaryDirectory() as tmp:
        board = Path(tmp) / "example.kicad_pcb"
        board.write_text("(kicad_pcb)")
        return build_task_contract(task_id="example", board_path=board, fab_tier="economy",
                                   reference_pad_count=5, reference_sha256="b"*64, environment=profile)


class EnvironmentTests(unittest.TestCase):
    def assert_prompt(self, task):
        env = task["environment"]
        self.assertEqual(task["instruction"], task["prompt"])
        self.assertEqual(env["prompt_version"], "nutpcb.routing-prompt/2")
        self.assertEqual(env["network"], "none")
        self.assertFalse(env["downloads_allowed"])
        section = task["prompt"].split("## Environment\n")[1].split("\n## ")[0]
        for needle in (env["image"], env["image_digest"], PROMPT_VERSION, "Network disabled",
                       "Do not download", "call preinstalled tools", "write your own scripts",
                       "switch methods after a failure", "feedback rounds during the solve: 0",
                       "Automatic retries: 0", str(env["budget"]["timeout_s"]) + " seconds"):
            self.assertIn(needle, section)
        for t in env["tools"]:
            self.assertIn(t["name"] + " " + t["version"], section)
        self.assertEqual(task["self_test"]["task_version"], "routing-v1")
        return section

    def test_portable_reference_does_not_invent_host_tools(self):
        task = contract()
        self.assertEqual(task["environment"]["scope"], "reference")
        section = self.assert_prompt(task)
        self.assertIn(PROBE["image"], section)
        self.assertEqual(env_digest := task["environment"]["image_digest"], REFERENCE_DIGEST)
        self.assertIn(env_digest, section)
        self.assertEqual(PROBE["tools"], task["environment"]["tools"])
        self.assertEqual(task["environment"]["budget"]["max_task_retries"], 0)
        self.assertNotIn("max_retries", task["environment"]["budget"])
        self.assertNotEqual(task["environment"]["image_digest"], KICAD_IMAGE.split("@")[1])
        self.assertIn("no configured token cap", section)
        self.assertIn("Freerouting 2.6.0", section)
        self.assertIn({"name": "Freerouting", "version": FREEROUTING_VERSION}, task["environment"]["tools"])

    def test_runtime_digest_and_actual_inventory_override_reference(self):
        config = dict(PROBE, image="custom:solver", model={"full_name": "test"},
                      tools=[{"name": "Phantom", "version": "9"}], max_tokens=987, timeout_s=87)
        def command(image, args, mounts, timeout, **kwargs):
            self.assertEqual((image, mounts, kwargs), (DIGEST, [], {"solver": True, "inventory": True}))
            if args[0] == "freerouting-cli":
                self.assertEqual(args[1], "--help")
            outputs = {"freerouting-cli": b"2026-12-27 INFO   Freerouting CLI v2.6.0 (build-date: 2026)", "python3": b'[["Python","3.12.1"]]'}
            return (0, outputs[args[0]], 0) if args[0] in outputs else (127, None, 0)
        with patch.object(runner, "container", side_effect=command):
            env = runner.solver_environment(config, DIGEST)
        section = self.assert_prompt(contract(env))
        self.assertIn("987 tokens", section)
        self.assertIn("Freerouting 2.6.0", section)
        self.assertNotIn("Phantom", section)
        self.assertNotIn("KiCad CLI", section)
        self.assertNotIn("numpy", section)
        self.assertEqual(inspect_tools(lambda _: None), [])

    def test_reject_invalid_or_contradictory_limits(self):
        for field, value in [("timeout_s", float("nan")), ("max_tokens", -2), ("max_tokens", True),
                             ("max_tokens", 500), ("max_feedback_rounds", 2), ("max_task_retries", 1), ("max_retries", 0)]:
            with self.subTest(field=field), patch.object(runner, "inspect_tools", return_value=[]):
                with self.assertRaises(ValueError):
                    runner.solver_environment({**PROBE, field: value}, DIGEST)
        with patch.object(runner, "container", return_value=(None, None, 30)):
            with self.assertRaises(RuntimeError):
                runner.solver_environment(PROBE, DIGEST)

    def test_budget_schema_preserves_archives_without_ambiguous_limits(self):
        from jsonschema import Draft202012Validator
        from openpcb.solver_environment import prompt_section

        schema = json.loads((runner.ROOT / "schemas/benchmark-run.schema.json").read_text())
        validator = Draft202012Validator({"$defs": schema["$defs"], "$ref": "#/$defs/task_environment"})
        current = dict(reference_environment(), scope="solver")
        legacy = deepcopy(current)
        legacy["budget"]["max_retries"] = legacy["budget"].pop("max_task_retries")
        validator.validate(current)
        validator.validate(legacy)
        self.assertEqual(prompt_section(current), prompt_section(legacy))
        for limit in ({}, {"max_retries": 0, "max_task_retries": 0}, {"max_task_retries": 1},
                      {"max_task_retries": False}):
            bad = deepcopy(current)
            del bad["budget"]["max_task_retries"]
            bad["budget"].update(limit)
            self.assertFalse(validator.is_valid(bad))
            with self.assertRaises(ValueError):
                prompt_section(bad)

    def test_result_matches_task_profile(self):
        with patch.object(runner, "inspect_tools", return_value=[]):
            profile = runner.solver_environment(PROBE, DIGEST)
        result = {"solver": {"task_environment": profile, "image_id": DIGEST, "model": None},
                  "timing": {"timeout_s": PROBE["timeout_s"]}, "tasks": [], "task_count": 0,
                  "environment": {"judge_version": runner.JUDGE_V04_VERSION,
                                  "kicad_version": runner.KICAD_VERSION_PIN, "kicad_base_image": KICAD_IMAGE,
                                  "freerouting_reference_version": runner.FREEROUTING_VERSION}}
        runner.validate_run_evidence(result, {})
        for field in ("timeout_s", "max_tokens"):
            bad = deepcopy(result)
            bad["solver"]["task_environment"]["budget"][field] += 1
            with self.assertRaisesRegex(ValueError, "Solver task environment mismatch"):
                runner.validate_run_evidence(bad, {})
        result["solver"]["image_id"] = "sha256:" + "f" * 64
        with self.assertRaisesRegex(ValueError, "Solver task environment mismatch"):
            runner.validate_run_evidence(result, {})

    @unittest.skipUnless(os.getenv("NUTPCB_SOLVER_IMAGE"), "requires built probe and pinned KiCad images")
    def test_live_inventory_matches_both_images(self):
        expected = reference_environment()
        for image in (KICAD_IMAGE, os.environ["NUTPCB_SOLVER_IMAGE"]):
            digest = runner.image_id(image)
            env = runner.solver_environment(dict(PROBE, image=image), digest)
            tools = expected["tools"]
            if image == KICAD_IMAGE:
                tools = [tool for tool in tools if tool["name"] != "Freerouting"]
            else:
                self.assertEqual(digest, REFERENCE_DIGEST)
                rc, data, _ = runner.container(
                    digest, ["sha256sum", "/usr/local/bin/freerouting-cli"], [], 30,
                    solver=True, inventory=True)
                self.assertEqual(rc, 0)
                self.assertEqual(data.decode().split()[0], FREEROUTING_CLI_ASSETS["linux-x64"]["binary_sha256"])
            self.assertEqual(env["tools"], tools)
            self.assertEqual(env["image_digest"], digest)
            self.assertEqual(env["scope"], "solver")
            section = self.assert_prompt(contract(env))
            self.assertIn("0 tokens", section)
            self.assertEqual("Freerouting 2.6.0" in section, image != KICAD_IMAGE)
