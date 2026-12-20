"""Pinned inputs for the nine-board D2 pilot. Raw third-party boards stay local."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parent.parent
PINS = json.loads((ROOT / "data/router_inputs_v0.json").read_text(encoding="utf-8"))


def _download(pin: dict) -> bytes:
    if "url" in pin:
        response = requests.get(pin["url"], timeout=45)
        response.raise_for_status()
        return response.content
    response = requests.get(
        "https://datasets-server.huggingface.co/rows",
        params={
            "dataset": "bshada/open-schematics", "config": "default", "split": "train",
            "offset": pin["dataset_offset"], "length": 1,
        },
        timeout=45,
    )
    response.raise_for_status()
    board = response.json()["rows"][0]["row"]["pcb_files"][0]
    if not isinstance(board, str):
        raise ValueError("upstream response did not include PCB text")
    return board.encode("utf-8")


def check_cohort(boards: list[dict]) -> None:
    expected = [(pin["task_id"], pin["path"]) for pin in PINS]
    actual = [(b["task_id"], b["orig_pcb_path"]) for b in boards]
    if actual != expected:
        raise ValueError(
            f"D2 requires the pinned {len(expected)} boards in pilot order, got {len(actual)}. "
            "Check the D1 snapshot and data/router_inputs_v0.json before rerunning."
        )


def prepare_inputs(root: Path, *, fetch: bool = False) -> None:
    problems = []
    for pin in PINS:
        path = root / pin["path"]
        try:
            if not path.exists() and fetch:
                body = _download(pin)
                if hashlib.sha256(body).hexdigest() != pin["sha256"]:
                    raise ValueError("upstream content differs from the pinned board")
                path.parent.mkdir(parents=True, exist_ok=True)
                with path.open("xb") as f:
                    f.write(body)
            if not path.is_file():
                raise ValueError("missing input")
            if hashlib.sha256(path.read_bytes()).hexdigest() != pin["sha256"]:
                raise ValueError("SHA-256 mismatch (existing file left untouched)")
            # Prevent input-cache rule pollution: reject unpinned sibling .kicad_dru/.kicad_pro files
            for ext in (".kicad_dru", ".kicad_pro"):
                sib = path.with_suffix(ext)
                if sib.exists():
                    raise ValueError(f"unexpected unpinned rule/project file '{sib.name}' in input cache (rule pollution)")
        except (OSError, ValueError, IndexError, KeyError, TypeError, requests.RequestException) as exc:
            problems.append(f"{pin['path']}: {exc}")
    if problems:
        raise ValueError(
            f"D2 stopped: {len(problems)}/{len(PINS)} inputs unavailable or invalid. "
            "Use --fetch-inputs for missing files or restore the original samples.\n"
            + "\n".join(problems)
        )
