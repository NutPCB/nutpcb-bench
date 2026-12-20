"""Phase-two catalog integrity and optional live replay of every pinned source."""
import importlib.util
import json
import os
import tempfile
import unittest
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("routing_tasks", ROOT/"scripts/09_routing_tasks.py")
routing = importlib.util.module_from_spec(spec)
spec.loader.exec_module(routing)
catalog = json.loads(routing.CATALOG.read_bytes())
tasks = catalog["tasks"]


class RoutingTasks(unittest.TestCase):
    def test_isolated_catalog(self):
        self.assertEqual(catalog["judge"], routing.JUDGE_VERSION)
        self.assertEqual(catalog["image"], routing.KICAD_IMAGE)
        self.assertEqual(len({x["id"] for x in tasks}), len(tasks))
        self.assertEqual(len({x["manifest_sha256"] for x in tasks}), len(tasks))
        existing = json.loads((ROOT/"data/human_oracles/sources.json").read_text())
        old = {x["files_sha256"][x["pcb_relpath"]] for x in existing["admitted_human_oracles"]}
        pilot = json.loads((ROOT/"data/source_pilot/tasks.json").read_text())
        self.assertEqual(len({x["files"][x["pcb"]] for x in tasks}), len(tasks))
        for x in tasks:
            self.assertNotIn((x["url"].split("github.com/")[1], Path(x["pcb"]).name),
                             {(p["repository"], Path(p["pcb"]).name) for p in pilot})
            self.assertNotIn(x["files"][x["pcb"]], old)
            self.assertIsNone(x["score"])
            self.assertEqual(x["level"], "entry" if x["pads"] <= 80 else
                             "intermediate" if x["pads"] <= 200 else "challenge")
            self.assertEqual(x["oracle"]["parity_errors"], 0)
            self.assertEqual(x["oracle"]["l3"], "INDETERMINATE")
            self.assertEqual(x["oracle"]["l4"], "NOT_EXECUTED_IN_V0_SIM_ONLY")
            self.assertIn(x["license_path"], x["files"])
            self.assertIn(str(Path(x["pcb"]).with_suffix(".kicad_sch")), x["files"])
            for value in [*x["files"].values(), x["manifest_sha256"], x["stripped_sha256"]]:
                self.assertRegex(value, '^[a-f0-9]{64}$')
        self.assertEqual(Counter(x["level"] for x in tasks),
                         dict(entry=3, intermediate=3, challenge=3))

    def test_calibration_consistency(self):
        runs = json.loads((ROOT/"data/phase2/calibration.json").read_text())
        self.assertEqual(set(runs), {x["id"] for x in tasks})
        for x in tasks:
            run = runs[x["id"]]
            self.assertEqual(run["router"], routing.FREEROUTING_VERSION)
            for k, v in routing.BUDGET.items():
                self.assertEqual(run[k], v)
            self.assertEqual(run["initial_opens"], x["opens"])
            if run["status"] == "OK":
                self.assertEqual(run["connected_fraction"], round(1 - run["opens"]/x["opens"], 6))
                self.assertEqual(run["hard"], run["l1"] == run["l2"] == "PASS")
                self.assertEqual(run["raw_drc"], run["errors"] == run["opens"] == 0)
                self.assertGreater(run["length_mm"], 0)
                self.assertGreaterEqual(run["vias"], 0)
            else:
                for k in ("raw_drc", "hard", "connected_fraction", "length_mm", "vias", "opens"):
                    self.assertIsNone(run[k])

    def test_generated_ids_only(self):
        src = '(uuid "12345678-1234-1234-1234-123456789abc")'
        a = '(uuid "aabbccdd-1111-1111-1111-111111111111")'
        b = a.replace("aabbccdd", "aabbccee")
        def saved(line):
            return routing.stabilize_ids(src.encode(), src+'\n'+line+'\n')
        self.assertEqual(saved(a), saved(b))
        self.assertTrue(saved(a).startswith(src))
        self.assertNotIn(a, saved(a))
        self.assertRaises(ValueError, saved, a+'\n'+a)

    def test_reject_bad_digest(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertRaises(ValueError, routing.prepare,
                              dict(tasks[0], manifest_sha256=""), Path(tmp))


def replay(entry):
    def live(self):
        work = Path(os.environ["OPENPCB_ROUTING_WORK"]).resolve()
        work.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=work) as tmp:
            tmp = Path(tmp)
            original = routing.materialize(entry, work/'git', tmp/'src')
            reference = routing.extract_reference_manifest(original)
            self.assertEqual(routing.digest(routing.manifest_bytes(reference)),
                             entry['manifest_sha256'])
            self.assertEqual(routing.judge(original, entry, reference), entry['oracle'])
            for attempt in ['a', 'b']:
                board = routing.strip(original, tmp/attempt)
                self.assertEqual(routing.digest(board.read_bytes()), entry['stripped_sha256'])
                self.assertEqual(routing.verify_strip(board, reference, entry), entry['opens'])
            self.assertEqual((tmp/'a'/board.name).read_bytes(), (tmp/'b'/board.name).read_bytes())
            invalid = dict(entry, files=dict(entry['files'], **{entry['pcb']: '0'*64}))
            self.assertRaises(ValueError, routing.materialize, invalid, work/'git', tmp/'invalid')
    return live


@unittest.skipUnless(os.getenv("OPENPCB_ROUTING_WORK"), "Set OPENPCB_ROUTING_WORK for pinned KiCad replay")
class LiveRoutingTasks(unittest.TestCase):
    pass


for task in tasks:
    setattr(LiveRoutingTasks, 'test_strip_'+task['id'].replace('-', '_'), replay(task))
