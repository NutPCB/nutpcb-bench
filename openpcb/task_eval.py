"""Single evaluator entry point shared by the trusted judge worker and candidate self-test."""
from __future__ import annotations

from pathlib import Path
from typing import Any

from .judge import evaluate_board
from .task_contract import TASK_VERSION


def evaluate_task_board(
    board_path: Path,
    task: dict[str, Any],
    reference_manifest: dict[str, Any],
    *,
    in_sandbox: bool,
) -> dict[str, Any]:
    """Evaluate one candidate board with the exact scoring arguments for a routing task."""
    return evaluate_board(
        board_path,
        task_id=task["id"],
        task_version=TASK_VERSION,
        reference_manifest=reference_manifest,
        expected_manifest_sha256=task["reference_sha256"],
        fab_tier=task["fab_tier"],
        schematic_parity=True,
        in_sandbox=in_sandbox,
        reference_pad_count=task["reference_pad_count"],
    )
