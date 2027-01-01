"""Rejudge retained Sol S1 candidates and check 21 routed boards with controlled edits."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
import hashlib
import json
from pathlib import Path
import re
import sys
import tempfile
import uuid

from jsonschema import Draft202012Validator

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from openpcb.versions import FROZEN_JUDGE_V042
from scripts.rejudge_astra import prepare, runner

# Only the simple straight-segment records in these SHA-locked KiCad 9 archives.
SEGMENT = re.compile(rb'\(segment\s+(?:[^()]|\([^()]*\))*\)')
UID = re.compile(rb'\(uuid "([0-9a-f-]+)"\)')
EQUIVALENT = ("reorder", "split")


def digest(data):
    return hashlib.sha256(data).hexdigest()


def field(seg, name):
    return re.search(rb"\(" + name + rb" ([^()]+)\)", seg)[1]


def replace(seg, name, value):
    return seg.replace(b"(" + name + b" " + field(seg, name) + b")", b"(" + name + b" " + value + b")", 1)


def new_id(seg):
    return UID.sub(b'(uuid "' + str(uuid.uuid5(uuid.NAMESPACE_URL, digest(seg))).encode() + b'")', seg)


def point(seg, name):
    return tuple(Decimal(v.decode()) for v in field(seg, name).split())


def length2(seg):
    return sum((x-y)**2 for x, y in zip(point(seg, b"start"), point(seg, b"end")))


def mutations(data):
    segments = SEGMENT.findall(data)
    if len(segments) < 2 or any(not UID.search(s) for s in segments):
        raise ValueError("Expected UUID-bearing track segments")
    order = iter(reversed(segments))
    yield "reorder", SEGMENT.sub(lambda _: new_id(next(order)), data)

    tracks = sorted(segments, key=length2, reverse=True)
    # Pick an axis-aligned track and an interior point exactly representable in nm.
    for seg in tracks:
        a, b = point(seg, b"start"), point(seg, b"end")
        if length2(seg) < 1 or all(x != y for x, y in zip(a, b)):
            continue
        mid = [(x + y) / 2 for x, y in zip(a, b)]
        if all(x == x.quantize(Decimal("0.0001")) for x in mid):
            break
    else:
        raise ValueError("No exact collinear split")
    m = " ".join(format(x, "f") for x in mid).encode()
    pair = replace(seg, b"end", m) + b"\n" + new_id(replace(seg, b"start", m))
    yield "split", data.replace(seg, pair, 1)

    # Bridge existing endpoints on two different assigned nets on one copper layer.
    for src in tracks:
        targets = [s for s in tracks if field(s, b"layer") == field(src, b"layer")
                   and field(s, b"net") not in (field(src, b"net"), b"0")]
        if targets and field(src, b"net") != b"0":
            break
    else:
        raise ValueError("No pair of different nets on one layer")
    dst = min(targets, key=lambda t: length2(replace(src, b"end", field(t, b"start"))))
    link = new_id(replace(src, b"end", field(dst, b"start")))
    yield "short", data.replace(src, src + b"\n" + link, 1)
    yield "open", data.replace(src, b"", 1)
    yield "width", data.replace(src, replace(src, b"width", b"0.01"), 1)


def metrics(v):
    routing = v["routing_metrics"]
    return dict(status=v["hard_gates_status"], gates=v["gates"],
                native_opens=v["native_connectivity"]["unconnected_count"],
                errors=v["drc_summary"]["error_count"], unconnected=v["drc_summary"]["unconnected_count"],
                length_mm=routing["total_trace_length_mm"], vias=routing["via_count"],
                craft=v["craft"]["track_angle"]["score_100"])


def check_case(name, original, v):
    if (v["integrity"] != "PASS" or v["judge_version"] != runner.JUDGE_V04_VERSION
            or v["kicad_version"] != runner.KICAD_VERSION_PIN):
        raise ValueError("Wrong judge or integrity blocked")
    m = metrics(v)
    failures = sorted({f["rule_id"] for f in v["findings"] if f["status"] == "FAIL"})
    if name in EQUIVALENT:
        if m != original:
            raise ValueError(f"{name}: changed metrics {m} vs {original}")
    else:
        detected = {
            "short": "L1_GEOM_CROSS_NET_SHORT" in failures and m["errors"] > 0,
            "open": "L1_NET_DISCONNECTED" in failures and m["native_opens"] > 0 and m["unconnected"] > 0,
            "width": "L2_FAB_MIN_TRACK" in failures and not m["gates"]["l2_fab_rules_passed"],
        }[name]
        if original["status"] != "PASS" or m["status"] != "FAIL" or not detected:
            raise ValueError(f"{name}: missing targeted rejection {m} {failures}")
    return dict(metrics=m, failures=failures)


def evaluate(job):
    try:
        return evaluate_board(job)
    except Exception as exc:
        print(job[1]["task_id"], str(exc)[:600], flush=True)
        raise


def evaluate_board(job):
    run, row, entry, jobs, cache, usage, image = job
    task_id = row["task_id"]
    with tempfile.TemporaryDirectory(dir=ROOT, prefix=".tmp_ble_") as tmp:
        trusted = prepare(Path(tmp).resolve(), entry, row, run, jobs, cache, usage=usage)
        candidate = trusted / "candidate.kicad_pcb"
        data = candidate.read_bytes()

        def score():
            verdict, wall = runner.score(image, trusted, 300)
            if not verdict or verdict["task_id"] != task_id:
                raise ValueError(f"{task_id}: judge did not return a valid verdict")
            return verdict, wall

        v, wall = score()
        repeated, _ = score()
        if runner.stable_verdict(v) != runner.stable_verdict(repeated):
            raise ValueError(f"{task_id}: recomputation mismatch")
        old = row["verdict"]
        for key in ("drc_summary", "routing_metrics"):
            if runner.stable_verdict(old)[key] != runner.stable_verdict(v)[key]:
                raise ValueError(f"{task_id}: changed raw {key}")
        if v["craft"] != old["craft"] and run["task_count"] == 9:
            raise ValueError(f"{task_id}: changed Sol Craft")
        baseline = metrics(v)
        if baseline["status"] != "PASS" or baseline["native_opens"] != 0:
            raise ValueError(f"{task_id}: unsuitable positive control {baseline}")
        cases = {}
        for name, edited in mutations(data):
            if edited == data:
                raise ValueError(f"{task_id}: empty edit")
            candidate.write_bytes(edited)
            result, _ = score()
            if name in EQUIVALENT and result["craft"] != v["craft"]:
                raise ValueError(f"{task_id}: changed Craft details on {name}")
            cases[name] = dict(sha256=digest(edited), **check_case(name, baseline, result))
        print(task_id, old["hard_gates_status"], "->", baseline["status"], *cases, flush=True)
        evidence = dict(task_id=task_id, source_run_id=run["run_id"], candidate_sha256=digest(data),
                        reference_sha256=json.loads((trusted / "task.json").read_text())["reference_sha256"],
                        previous=old["hard_gates_status"], previous_craft=old["craft"]["track_angle"]["score_100"],
                        original=baseline, recompute_match=True, cases=cases)
        return evidence, dict(row, verdict=v, judge_wall_s=wall, judge_status="COMPLETED", recompute_match=True)


def inputs(name, catalog, jobs, cache, image, count):
    folder = ROOT / "reports" / name
    run = json.loads((folder / "benchmark-run.json").read_text())
    usage = json.loads((folder / "usage.json").read_text())
    entries = {e["id"]: e for e in json.loads((ROOT / "docs/data" / catalog).read_text())["tasks"]}
    if (len(entries) != len(run["tasks"]) or len(entries) != count or usage["run_id"] != run["run_id"]
            or run["environment"]["judge_version"] != FROZEN_JUDGE_V042
            or {t["task_id"] for t in run["tasks"]} != entries.keys()):
        raise ValueError("Unexpected archived run")
    return run, entries, [(run, row, entries[row["task_id"]], jobs.resolve(), cache.resolve(), usage, image)
                          for row in run["tasks"]]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ("sol-jobs", "extension-jobs", "s1-cache", "extension-cache", "output"):
        parser.add_argument("--" + arg, type=Path, required=True)
    parser.add_argument("--judge-image", required=True)
    parser.add_argument("--workers", type=int, default=1)
    args = parser.parse_args()
    image = runner.image_id(args.judge_image)
    sol, catalog, main_jobs = inputs("gpt62-sol-s1", "routing-tasks.json", args.sol_jobs, args.s1_cache, image, 9)
    _, _, ext_jobs = inputs("gpt62-astra-extension", "routing-extension.json", args.extension_jobs,
                            args.extension_cache, image, 12)
    args.output.mkdir(parents=True, exist_ok=False)
    with ThreadPoolExecutor(args.workers) as pool:
        futures = [pool.submit(evaluate, job) for job in main_jobs + ext_jobs]
        results = [f.result() for f in futures]
    run = dict(sol, tasks=[r for _, r in results[:len(main_jobs)]],
               run_id=uuid.uuid5(uuid.NAMESPACE_URL, sol["run_id"] + image).hex,
               environment=dict(sol["environment"], judge_version=runner.JUDGE_V04_VERSION, judge_image_id=image))
    Draft202012Validator(json.loads((ROOT / "schemas/benchmark-run.schema.json").read_text())).validate(run)
    runner.validate_run_evidence(run, catalog)
    runner.write_json(args.output / "benchmark-run.json", run)
    runner.write_json(args.output / "ble.json", dict(schema="nutpcb.ble/1", environment=run["environment"],
                      sol_rejudge_run_id=run["run_id"], tasks=[e for e, _ in results]))


if __name__ == "__main__":
    main()
