"""Regrade retained Astra outputs without invoking a solver or changing the original run."""
import argparse
import hashlib
from importlib import import_module
import json
from pathlib import Path
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from openpcb.versions import FROZEN_JUDGE_V042

runner = import_module("scripts.15_run_benchmark")
ARCHIVE = ROOT / "reports/gpt63-astra-rerun"


def load_inputs():
    run = json.loads((ARCHIVE / "benchmark-run.json").read_text())
    catalog = {t["id"]: t for t in json.loads(runner.routing.CATALOG.read_text())["tasks"]}
    if (len(run["tasks"]) != len(catalog) or {r["task_id"] for r in run["tasks"]} != catalog.keys()
            or run["environment"]["judge_version"] != runner.FROZEN_JUDGE_V041):
        raise ValueError("Unexpected source run")
    return run, catalog


def verify_original_task(task, manifest, source_version, usage):
    """Check archived task bytes only. Never use this legacy projection for scoring."""
    if source_version not in (runner.FROZEN_JUDGE_V041, FROZEN_JUDGE_V042):
        raise ValueError("Unrecognised archive geometry format")
    legacy = json.loads(json.dumps(manifest))
    for fp in legacy["footprint_geometry"].values():
        for pad in fp["pads"]:
            if source_version == runner.FROZEN_JUDGE_V041:
                pad.pop("copper_centers_mm", None)
            pad.pop("copper_sha256", None)
            if pad["shape"] == "custom":
                pad["shape"] = "rect"
    old_digest = runner.manifest_canonical_sha256(legacy)
    original = (json.dumps(task, ensure_ascii=False, indent=2) + "\n").replace(task["reference_sha256"], old_digest)
    prompt = json.loads(original)["prompt"]
    record, = [t for t in usage["tasks"] if t["task_id"] == task["id"]]
    if (hashlib.sha256(original.encode()).hexdigest() != record["task_sha256"]
            or hashlib.sha256(prompt.encode()).hexdigest() != record["prompt_sha256"]):
        raise ValueError(f"Original task or prompt does not match: {task['id']}")


def prepare(root, entry, row, run, jobs, cache, *, usage=None):
    candidate = runner.read_board(jobs / entry["id"] / "candidate.kicad_pcb")
    if (row["task_id"] != entry["id"] or row["input_sha256"] != entry["stripped_sha256"]
            or hashlib.sha256(candidate).hexdigest() != row["candidate_sha256"]):
        raise ValueError(f"Archive hash or task mismatch: {entry['id']}")
    board, task, manifest = runner.stage_task(entry, cache, root, run["solver"]["task_environment"])
    if usage is None:
        usage = json.loads((ARCHIVE / "usage.json").read_text())
    if usage["run_id"] != run["run_id"]:
        raise ValueError("Usage belongs to a different run")
    verify_original_task(task, manifest, row["verdict"]["judge_version"], usage)
    trusted = root / "judge-input"
    (trusted / "project").mkdir(parents=True)
    runner.stage_project(task, board.parent, trusted / "project")
    runner.write_json(trusted / "task.json", task)
    runner.write_json(trusted / "reference.json", manifest)
    (trusted / "candidate.kicad_pcb").write_bytes(candidate)
    return trusted


def replay(run, catalog, jobs, cache, image):
    usage = json.loads((ARCHIVE / "usage.json").read_text())
    if usage["run_id"] != run["run_id"]:
        raise ValueError("Usage belongs to a different run")
    previous = run["environment"]["judge_version"]
    run["environment"].update(judge_version=runner.JUDGE_V04_VERSION, judge_image_id=image)
    results = []
    for row in run["tasks"]:
        task_id = row["task_id"]
        with tempfile.TemporaryDirectory(dir=ROOT, prefix=".astra-") as tmp:
            trusted = prepare(Path(tmp).resolve(), catalog[task_id], row, run, jobs, cache)
            verdict, wall = runner.score(image, trusted, 300)
            repeated, _ = runner.score(image, trusted, 300)
            if not verdict or runner.stable_verdict(verdict) != runner.stable_verdict(repeated):
                raise ValueError(f"Judge failure or recomputation mismatch: {task_id}")
            reference = json.loads((trusted / "task.json").read_text())["reference_sha256"]
        old = row["verdict"]
        if any(runner.stable_verdict(old)[k] != runner.stable_verdict(verdict)[k]
               for k in ("drc_summary", "routing_metrics", "craft")):
            raise ValueError(f"Raw metrics changed: {task_id}")
        row.update(verdict=verdict, judge_wall_s=wall, judge_status="COMPLETED", recompute_match=True)
        drc = verdict["drc_summary"]
        routing = verdict["routing_metrics"]
        results.append({
            "task_id": task_id, "input_sha256": row["input_sha256"], "reference_sha256": reference,
            "candidate_sha256": row["candidate_sha256"], "recompute_match": row["recompute_match"],
            "previous": old["hard_gates_status"], "status": verdict["hard_gates_status"],
            "gates": verdict["gates"], "drc_errors": drc["error_count"],
            "unconnected": drc["unconnected_count"], "length_mm": routing["total_trace_length_mm"],
            "vias": routing["via_count"], "craft": verdict["craft"]["track_angle"]["score_100"],
            "seconds": row["solver_wall_s"],
        })
        print(task_id, old["hard_gates_status"], "->", verdict["hard_gates_status"], flush=True)
    runner.validate_run_evidence(run, catalog)
    return {
        "source_run_id": run["run_id"], "previous_judge": previous, **run["environment"],
        "model": run["solver"]["model"], "harness": run["solver"]["harness"],
        "tool_usage": run["solver"]["tool_usage"], "timing": run["timing"],
        "tokens": usage["tokens"], "tasks": results,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ("jobs", "cache", "output"):
        parser.add_argument("--" + arg, type=Path, required=True)
    parser.add_argument("--judge-image", required=True)
    args = parser.parse_args()
    report = replay(*load_inputs(), args.jobs.resolve(), args.cache.resolve(), runner.image_id(args.judge_image))
    with args.output.open("x") as output:
        json.dump(report, output, allow_nan=False, indent=2)
        output.write("\n")
