#!/usr/bin/env python3
"""Run an offline, R1-only SHADOW diagnostic on an explicitly pinned board."""
import argparse
import hashlib
from importlib import import_module
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from openpcb.contract import canonical_json_sha256, compile_contract
from openpcb.kicad_runner import inspect_board_pcbnew
from openpcb.s2_verifier import evaluate_s2, S2_VERIFIER_VERSION

builder = import_module("scripts.13_v04_backfill_specs")


def diagnose(board: Path, scenario: dict) -> dict:
    digest = hashlib.sha256(board.read_bytes()).hexdigest()
    if digest != scenario["board_sha256"]:
        raise ValueError("Board SHA-256 mismatch")
    spec = dict(scenario["spec"], r1_only=True)
    bundle = builder.build_bundle(scenario["task"], spec)
    compiled = compile_contract(bundle)
    geom = inspect_board_pcbnew(board.resolve())
    if geom.get("load_ok") is not True:
        raise ValueError("Unable to load pinned board")
    result, = evaluate_s2(geom, bundle, compiled)
    return {"board_sha256": digest, "contract_sha256": canonical_json_sha256(bundle),
            "verifier": S2_VERIFIER_VERSION, "contract": bundle, "result": result}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("scenario", type=Path)
    parser.add_argument("board", type=Path)
    args = parser.parse_args()
    report = diagnose(args.board, json.loads(args.scenario.read_text()))
    print(json.dumps(report, indent=2, allow_nan=False))
    if report["result"]["status"] == "EVALUATOR_ERROR":
        raise SystemExit(1)
