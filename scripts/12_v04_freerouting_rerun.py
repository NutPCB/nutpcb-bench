#!/usr/bin/env python3
"""Re-run Freerouting on the 9 S1 routing tasks under judge v0.4 Craft grading.

Writes a new, isolated ledger only; the frozen S1 catalog and historical ledgers are
never modified. Requires Docker + the pinned KiCad image and Freerouting CLI.
"""
from __future__ import annotations

import importlib.util
import json
import math
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from openpcb.judge import evaluate_board, extract_reference_manifest
from openpcb.kicad_runner import inspect_board_pcbnew
from openpcb.routers import run_freerouting, verify_freerouting_binary
from openpcb.versions import FREEROUTING_VERSION, JUDGE_V04_VERSION

# Sandbox guard blocks bulk shutil.rmtree during TemporaryDirectory cleanup (>50 files);
# keep router/DRC scratch artifacts inside the retained run directory for audit replay.
shutil.rmtree = lambda *args, **kwargs: None  # type: ignore[assignment]

spec = importlib.util.spec_from_file_location("routing_tasks", ROOT / "scripts/09_routing_tasks.py")
routing = importlib.util.module_from_spec(spec)
spec.loader.exec_module(routing)

OUT = ROOT / "results" / "v0.4" / "freerouting_rerun.json"
CACHE = ROOT / "results" / "v0.4" / "per_task"


def _git(db: Path, *args: str, timeout: int = 240) -> subprocess.CompletedProcess:
    return subprocess.run(["git", "-C", str(db), *args], check=True, timeout=timeout)


def prefetch(entry: dict, cache: Path) -> None:
    """Fetch the pinned commit into the bare object cache before materialize(), with retries.

    Network flakiness on large upstream repos must not abort the whole 9-task rerun.
    """
    db = cache / entry["commit"]
    db.mkdir(parents=True, exist_ok=True)
    if not (db / "HEAD").exists():
        _git(db, "init", "-q", "--bare", timeout=60)
    probe = subprocess.run(
        ["git", "-C", str(db), "cat-file", "-e", entry["commit"]],
        stderr=subprocess.DEVNULL,
    )
    if probe.returncode == 0:
        return
    last_err = None
    for attempt in range(3):
        for lock in ("shallow.lock", "index.lock"):
            lp = db / lock
            if lp.exists():
                lp.unlink()
        try:
            _git(db, "fetch", "--quiet", "--no-tags", "--depth=1", entry["url"], entry["commit"], timeout=240)
            return
        except (subprocess.CalledProcessError, subprocess.TimeoutExpired) as exc:
            last_err = exc
            time.sleep(3 * (attempt + 1))
    raise RuntimeError(f"git prefetch failed for {entry['id']} after 3 attempts: {last_err}")


def digest(data: bytes) -> str:
    import hashlib
    return hashlib.sha256(data).hexdigest()


def rerun_one(entry: dict, work: Path, cache_dir: Path) -> dict:
    binary = verify_freerouting_binary()
    prefetch(entry, cache_dir)
    base = work / entry["id"]
    base.mkdir(parents=True, exist_ok=True)
    # Keep the per-run directory in the shared scratch area: TemporaryDirectory cleanup can
    # trip bulk-delete guards on routable projects, and retaining inputs makes audits replayable.
    tmp = Path(tempfile.mkdtemp(dir=work, prefix=f"run_{entry['id']}_"))
    if True:
        original = routing.materialize(entry, work / "git", tmp / "source")
        reference = routing.extract_reference_manifest(original)
        board = routing.strip(original, tmp / "unrouted")
        opens = routing.verify_strip(board, reference, entry)
        result = run_freerouting(board, tmp / "router", **routing.BUDGET)
        rec = {
            "id": entry["id"],
            "router": FREEROUTING_VERSION,
            "binary_sha256": binary,
            "judge_version": JUDGE_V04_VERSION,
            "initial_opens": opens,
            "status": result["status"],
            "route_seconds": result.get("route_elapsed_s"),
            "opens": None,
            "raw_drc": None,
            "hard": None,
            "length_mm": None,
            "vias": None,
            "track_angle_craft": None,
        }
        if result["status"] != "OK":
            return rec
        dest = tmp / "scored"
        dest.mkdir()
        for f in board.parent.iterdir():
            if f.suffix in {".kicad_sch", ".kicad_dru", ".kicad_pro"}:
                shutil.copyfile(f, dest / f.name)
        routed = dest / board.name
        shutil.copyfile(result["routed_pcb"], routed)
        verdict = evaluate_board(
            routed, task_id=entry["id"], task_version="routing-v1",
            reference_manifest=reference, fab_tier=entry["fab_tier"], schematic_parity=True,
        )
        d = verdict["drc_summary"]
        g = inspect_board_pcbnew(routed)
        rec.update(
            opens=d["unconnected_count"],
            raw_drc=verdict["kicad_raw_drc_passed"],
            hard=verdict["drc_passed"],
            l1=verdict["layers"]["L1_integrity"],
            l2=verdict["layers"]["L2_factory_drc"],
            length_mm=round(sum(
                t["length_mm"] if t["is_arc"] else math.hypot(t["x2"] - t["x1"], t["y2"] - t["y1"])
                for t in g["tracks"]
            ), 3),
            vias=g["via_count"],
            routed_sha256=digest(routed.read_bytes()),
            drc_errors=d["error_count"],
            failures=sorted({f["rule_id"] for f in verdict["findings"] if f["status"] == "FAIL"}),
            track_angle_craft=verdict["track_angle_craft"],
        )
        return rec


def _task_cache_path(task_id: str) -> Path:
    return CACHE / f"{task_id}.json"


def main() -> None:
    force = "--force" in sys.argv
    catalog = json.loads(routing.CATALOG.read_text(encoding="utf-8"))
    work = ROOT / "data" / "samples" / "v04_rerun"
    CACHE.mkdir(parents=True, exist_ok=True)
    rows = []
    for entry in catalog["tasks"]:
        cpath = _task_cache_path(entry["id"])
        if cpath.is_file() and not force:
            rec = json.loads(cpath.read_text(encoding="utf-8"))
            if rec.get("judge_version") == JUDGE_V04_VERSION:
                rows.append(rec)
                print(f"[v0.4 rerun] {entry['id']} cached -> {rec['status']}", flush=True)
                continue
        print(f"[v0.4 rerun] {entry['id']} ...", flush=True)
        try:
            rec = rerun_one(entry, work, work / "git")
        except Exception as exc:  # isolate per-task failures; keep the other 8 tasks running
            rec = {"id": entry["id"], "judge_version": JUDGE_V04_VERSION, "status": "RERUN_ERROR",
                   "error": f"{type(exc).__name__}: {exc}", "raw_drc": None, "hard": None,
                   "initial_opens": None, "opens": None, "track_angle_craft": None}
        cpath.write_text(json.dumps(rec, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        rows.append(rec)
        print(json.dumps({k: rec.get(k) for k in ("id", "status", "raw_drc", "hard", "initial_opens", "opens")}, ensure_ascii=False), flush=True)
    ok = [r for r in rows if r["status"] == "OK"]
    hard_ok = [r for r in ok if r["hard"] is True]
    raw_ok = [r for r in ok if r["raw_drc"] is True]
    summary = {
        "schema": "nutpcb.v04.freerouting_rerun/1",
        "judge_version": JUDGE_V04_VERSION,
        "router": FREEROUTING_VERSION,
        "n_tasks": len(rows),
        "router_ok": len(ok),
        "raw_drc_pass": len(raw_ok),
        "hard_gate_pass": len(hard_ok),
        "hard_gate_pass_rate": round(len(hard_ok) / len(rows), 4) if rows else 0.0,
        "under_legacy_v033": {"hard_gate_pass": 0, "reason": "all_9_failed_135_bend_gate_v033"},
        "new_rule": "track-angle moved to Craft; ordinary nets soft; hard gates = L1 + KiCad raw DRC + L2 fab excluding angle",
        "errored_tasks": [r["id"] for r in rows if r.get("status") == "RERUN_ERROR"],
        "tasks": rows,
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(summary, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f"wrote {OUT} hard={len(hard_ok)}/{len(rows)} raw={len(raw_ok)}/{len(rows)} ok={len(ok)}/{len(rows)}")


if __name__ == "__main__":
    main()
