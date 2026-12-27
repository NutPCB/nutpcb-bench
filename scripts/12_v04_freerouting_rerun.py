#!/usr/bin/env python3
"""Re-run Freerouting on the 9 S1 routing tasks under judge v0.4 Craft grading.

Writes a new, isolated ledger and public summary; the frozen S1 catalog and historical ledgers are
never modified. Requires Docker + the pinned KiCad image and Freerouting CLI.
"""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import math
import shutil
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from openpcb.dsn_export import POLICY
from openpcb.judge import evaluate_board, extract_reference_manifest_v04, manifest_canonical_sha256
from openpcb.kicad_runner import inspect_board_pcbnew
from openpcb.routers import run_freerouting, verify_freerouting_binary
from openpcb.versions import FREEROUTING_VERSION, JUDGE_V04_VERSION, KICAD_IMAGE, KICAD_VERSION_PIN

spec = importlib.util.spec_from_file_location("routing_tasks", ROOT / "scripts/09_routing_tasks.py")
routing = importlib.util.module_from_spec(spec)
spec.loader.exec_module(routing)


def rerun_one(entry: dict, work: Path, cache_dir: Path) -> dict:
    binary = verify_freerouting_binary()
    tmp = Path(tempfile.mkdtemp(dir=work, prefix=f"run_{entry['id']}_"))
    original = routing.materialize(entry, cache_dir, tmp / "source")
    board = routing.strip(original, tmp / "unrouted")
    legacy_reference = routing.extract_reference_manifest(original)
    routing.require(routing.digest(routing.manifest_bytes(legacy_reference)) == entry["manifest_sha256"],
                    f"Manifest mismatch for {entry['id']}")
    routing.require(routing.digest(board.read_bytes()) == entry["stripped_sha256"],
                    f"Stripped board mismatch for {entry['id']}")
    opens = routing.verify_strip(board, legacy_reference, entry)
    reference = extract_reference_manifest_v04(board)
    result = run_freerouting(board, tmp / "router", **routing.BUDGET)
    rec = {
        "id": entry["id"],
        "router": FREEROUTING_VERSION,
        "binary_sha256": binary,
        "judge_version": JUDGE_V04_VERSION,
        "initial_opens": opens,
        "dsn": result.get("dsn"),
        "input_sha256": entry["stripped_sha256"],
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
        reference_manifest=reference, expected_manifest_sha256=manifest_canonical_sha256(reference),
        fab_tier=entry["fab_tier"], schematic_parity=True,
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
        routed_sha256=hashlib.sha256(routed.read_bytes()).hexdigest(),
        artifact=str(routed.relative_to(work)),
        drc_errors=d["error_count"],
        failures=sorted({f["rule_id"] for f in verdict["findings"] if f["status"] == "FAIL"}),
        track_angle_craft=verdict["track_angle_craft"],
    )
    return rec


def public_baseline(ledger: dict) -> dict:
    """Remove local artifact paths, retain all three SHA pins and DSN audit evidence."""
    items = []
    keys = ("id", "status", "binary_sha256", "input_sha256", "dsn", "routed_sha256",
            "initial_opens", "raw_drc", "hard", "l1", "l2", "drc_errors", "opens",
            "length_mm", "vias", "route_seconds", "failures")
    for row in ledger["tasks"]:
        item = {key: row[key] for key in keys}
        item["craft"] = row["track_angle_craft"]["score_100"]
        items.append(item)
    return {**ledger, "schema": "nutpcb.freerouting_project_minima/1", "tasks": items}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-dir", type=Path, required=True, help="New directory for routed evidence and its ledger")
    parser.add_argument("--cache", type=Path, help="Existing upstream Git object cache")
    parser.add_argument("--jobs", type=int, default=1)
    args = parser.parse_args()
    if args.jobs < 1:
        parser.error("--jobs must be positive")
    work = args.run_dir.resolve()
    work.mkdir(parents=True, exist_ok=False)
    cache = args.cache.resolve() if args.cache else work / "git"
    catalog = json.loads(routing.CATALOG.read_text(encoding="utf-8"))

    for entry in {e["commit"]: e for e in catalog["tasks"]}.values():
        routing.fetch_source_commit(entry, cache)

    def run(entry):
        row = rerun_one(entry, work, cache)
        print(f"{row['id']}: {row['status']}", flush=True)
        if row["status"] != "OK" or type(row["raw_drc"]) is not bool:
            raise RuntimeError(f"Routing or DRC evidence unavailable for {row['id']}")
        if (row.get("dsn") or {}).get("policy") != POLICY:
            raise RuntimeError(f"Missing verified DSN for {row['id']}")
        return row

    with ThreadPoolExecutor(max_workers=args.jobs) as pool:
        rows = list(pool.map(run, catalog["tasks"]))
    summary = {
        "schema": "nutpcb.v04.freerouting_rerun/1",
        "judge_version": JUDGE_V04_VERSION,
        "router": FREEROUTING_VERSION,
        "dsn_policy": POLICY,
        "kicad_image": KICAD_IMAGE,
        "kicad_version": KICAD_VERSION_PIN,
        "budget": routing.BUDGET,
        "n_tasks": len(rows),
        "tasks": rows,
    }
    (work / "freerouting_rerun.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf-8",
    )
    (work / "freerouting-project-minima.json").write_text(
        json.dumps(public_baseline(summary), ensure_ascii=False, indent=2, allow_nan=False) + "\n",
        encoding="utf-8",
    )


if __name__ == "__main__":
    main()
