#!/usr/bin/env python3
"""Validate, materialize, and score the unscored version-diff review pilot."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from openpcb.version_diff import (  # noqa: E402
    SCHEMA_VERSION,
    dump_json,
    load_json,
    materialize_task,
    score_submission,
    validate_bank,
)

BANK = ROOT / "data" / "version_diff_review" / "tasks.json"
ORACLE = ROOT / "data" / "version_diff_review" / "oracle.json"


def _load_bank(bank_path: Path, oracle_path: Path):
    bank = load_json(bank_path)
    oracle = load_json(oracle_path)
    validate_bank(bank, oracle)
    return bank, oracle


def _task(bank, task_id: str):
    for task in bank["tasks"]:
        if task["task_id"] == task_id:
            return task
    raise ValueError(f"Unknown task_id: {task_id}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    subparsers = parser.add_subparsers(dest="command", required=True)

    validate = subparsers.add_parser("validate", help="validate public metadata and oracle")
    validate.add_argument("--bank", type=Path, default=BANK)
    validate.add_argument("--oracle", type=Path, default=ORACLE)

    materialize = subparsers.add_parser("materialize", help="verify hashes and materialize pinned local evidence")
    materialize.add_argument("--task-id", required=True)
    materialize.add_argument("--repo", type=Path, required=True, help="local upstream Git working tree")
    materialize.add_argument("--output", type=Path, required=True)
    materialize.add_argument("--bank", type=Path, default=BANK)
    materialize.add_argument("--oracle", type=Path, default=ORACLE)

    score = subparsers.add_parser("score", help="score one structured review JSON")
    score.add_argument("--task-id", required=True)
    score.add_argument("--submission", type=Path, required=True)
    score.add_argument("--bank", type=Path, default=BANK)
    score.add_argument("--oracle", type=Path, default=ORACLE)
    score.add_argument("--output", type=Path)

    args = parser.parse_args()
    bank, oracle = _load_bank(args.bank, args.oracle)
    if args.command == "validate":
        print(json.dumps({
            "schema_version": SCHEMA_VERSION,
            "tasks": len(bank["tasks"]),
            "ranked": False,
            "in_main_leaderboard": False,
            "status": "VALID",
        }, indent=2))
        return
    task = _task(bank, args.task_id)
    if args.command == "materialize":
        manifest = materialize_task(task, args.repo, args.output, repo_root=ROOT)
        print(json.dumps(manifest, ensure_ascii=False, indent=2))
        return
    if args.command == "score":
        result = score_submission(task, oracle["tasks"][task["task_id"]], load_json(args.submission))
        if args.output:
            dump_json(args.output, result)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return
    raise AssertionError(args.command)


if __name__ == "__main__":
    main()
