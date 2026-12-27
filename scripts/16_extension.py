#!/usr/bin/env python3
"""Build a local routing exercise from the separate, unranked extension."""
import argparse
from importlib import import_module
import json
from pathlib import Path
import shutil
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
runner = import_module("scripts.15_run_benchmark")
routing = runner.routing
CATALOG = ROOT / "docs/data/routing-extension.json"


def catalog():
    data = json.loads(CATALOG.read_text())
    routing.require(data["schema"] == "routing-extension/1" and
                    data["judge"] == runner.JUDGE_V04_VERSION and
                    data["image"] == runner.KICAD_IMAGE, "Extension version mismatch")
    return {item["id"]: item for item in data["tasks"]}


def build(entry, work, repeat=False, calibrate=False):
    work.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=work) as tmp:
        root = Path(tmp)
        board, task, manifest = runner.stage_task(entry, work / "git", root)
        routing.require(task["reference_sha256"] == entry["reference_sha256"], "Reference drift")
        source = root / "upstream" / board.name
        oracle = routing.judge(source, entry, routing.extract_reference_manifest_v04(source))
        routing.require(oracle == entry["oracle"], "Oracle drift")
        # Run KiCad and detect residual copper on a separate copy so timestamped
        # DRC output and upstream artifacts never enter the solver directory.
        checked = shutil.copytree(board.parent, root / "check") / board.name
        opens = routing.verify_strip(checked, routing.extract_reference_manifest(source), entry)
        routing.require(opens == entry["opens"], "Initial opens changed")
        if repeat:
            second = routing.strip(source, root / "second")
            routing.require(second.read_bytes() == board.read_bytes(), "Nondeterministic strip")
        result = {"id": entry["id"], "opens": opens, "oracle": oracle}
        if calibrate:
            result["calibration"] = routing.calibrate(checked, entry, manifest, opens, root)
        target = work / entry["id"] / entry["stripped_sha256"]
        target.parent.mkdir(exist_ok=True)
        if target.exists():
            def snapshot(folder):
                return {p.name: routing.digest(p.read_bytes()) for p in folder.iterdir()}
            routing.require(snapshot(target) == snapshot(board.parent), "Use a fresh work directory")
        else:
            board.parent.rename(target)
        return dict(result, directory=str(target))


if __name__ == "__main__":
    entries = catalog()
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("ids", nargs="+", choices=entries)
    p.add_argument("--work", type=Path, default=ROOT / "data/samples/extension")
    p.add_argument("--repeat", action="store_true")
    p.add_argument("--calibrate", action="store_true")
    args = p.parse_args()
    for key in args.ids:
        print(json.dumps(build(entries[key], args.work.resolve(), args.repeat, args.calibrate)), flush=True)
