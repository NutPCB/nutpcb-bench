#!/usr/bin/env python3
"""Human-Authored Real-Board Oracle Funnel & Stripper (OpenPCB Bench v0.3.3).

Reproducibly fetches pinned human-authored KiCad projects from `awesome-kicad-projects`,
verifies SHA-256 digests and rejects unpinned `.kicad_dru`/`.kicad_pro`/`.kicad_sch` rule-cache
pollution, runs `electrical-judge-v0.3.3` L1/L2 hard gates + `--schematic-parity` (43-rule strict
KiCad DRC + collinear-merged <135 deg track angle + unique refdes + pin integrity) on the original
human-routed PCB as the Oracle, and strips tracks/vias into a clean unrouted task input
with an immutable `ref-manifest-v0.2.2` reference manifest.

Third-party source boards are NOT redistributed in git; only pinned URLs, commits,
SHA-256 checksums, licenses, and reproducible screening/oracle manifests are committed.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from openpcb.judge import evaluate_board, extract_reference_manifest
from openpcb.kicad_runner import strip_tracks_for_routing
from openpcb.versions import BENCH_VERSION, JUDGE_VERSION, KICAD_IMAGE, KICAD_VERSION_PIN

ORACLE_DIR = ROOT / "data" / "human_oracles"
SOURCES_PATH = ORACLE_DIR / "sources.json"


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def fetch_and_verify_oracle(entry: dict[str, Any], dest_root: Path) -> Path:
    """Shallow-fetch pinned upstream commit, verify SHA-256s, and reject unpinned rule/project cache pollution."""
    commit = str(entry.get("commit") or "").strip()
    pcb_rel = str(entry.get("pcb_relpath") or "").strip()
    sch_rel = str(entry.get("sch_relpath") or "").strip()
    files_sha = entry.get("files_sha256")
    if len(commit) != 40 or not pcb_rel or not sch_rel or not isinstance(files_sha, dict):
        raise ValueError(f"Malformed oracle entry '{entry.get('id')}': missing commit, pcb_relpath, sch_relpath, or files_sha256")
    if pcb_rel not in files_sha or sch_rel not in files_sha:
        raise ValueError(f"Oracle entry '{entry.get('id')}' must pin SHA-256 for both pcb_relpath and sch_relpath")

    repo_dir = dest_root / entry["id"]
    if not repo_dir.exists():
        repo_dir.mkdir(parents=True, exist_ok=True)
        subprocess.run(["git", "init"], cwd=repo_dir, check=True, capture_output=True)
        subprocess.run(["git", "remote", "add", "origin", entry["repo_url"]], cwd=repo_dir, check=True, capture_output=True)
        subprocess.run(
            ["git", "fetch", "--depth", "1", "origin", commit],
            cwd=repo_dir, check=True, capture_output=True, text=True,
        )
        subprocess.run(["git", "checkout", "FETCH_HEAD"], cwd=repo_dir, check=True, capture_output=True)
    else:
        head_proc = subprocess.run(["git", "rev-parse", "HEAD"], cwd=repo_dir, check=True, capture_output=True, text=True)
        if head_proc.stdout.strip() != commit:
            raise ValueError(
                f"Cached repo '{entry['id']}' is at commit {head_proc.stdout.strip()}, expected pinned {commit}"
            )

    pinned_rel_norm: set[str] = set()
    for rel, expected_sha in files_sha.items():
        if not isinstance(expected_sha, str) or len(expected_sha) != 64:
            raise ValueError(f"Invalid SHA-256 digest for {entry['id']}/{rel}")
        fpath = repo_dir / rel
        if not fpath.is_file():
            raise FileNotFoundError(f"Missing pinned file {rel} in {entry['id']}")
        actual_sha = _sha256(fpath)
        if actual_sha != expected_sha:
            raise ValueError(f"SHA-256 mismatch for {entry['id']}/{rel}: expected {expected_sha}, got {actual_sha}")
        pinned_rel_norm.add(fpath.resolve().relative_to(repo_dir.resolve()).as_posix())

    pcb_path = repo_dir / pcb_rel
    # Reject ANY unpinned .kicad_dru / .kicad_pro / .kicad_sch in the board directory (anti-cache-pollution)
    for ext in (".kicad_dru", ".kicad_pro", ".kicad_sch"):
        for cand in sorted(pcb_path.parent.glob(f"*{ext}")):
            if not cand.is_file():
                continue
            cand_rel = cand.resolve().relative_to(repo_dir.resolve()).as_posix()
            if cand_rel not in pinned_rel_norm:
                raise ValueError(
                    f"Unpinned rule/project/schematic file '{cand_rel}' found in cached input dir for '{entry['id']}' "
                    f"(input cache rule pollution rejected fail-closed)."
                )

    return pcb_path


def prepare_oracle_task(entry: dict[str, Any], work_root: Path) -> dict[str, Any]:
    """Verify original human PCB L1/L2 hard gates + --schematic-parity under Judge v0.3.3 and strip tracks/vias."""
    orig_pcb = fetch_and_verify_oracle(entry, work_root / "inputs")
    tier = entry["fab_tier"]
    manifest = extract_reference_manifest(orig_pcb)
    verdict = evaluate_board(
        orig_pcb,
        task_id=f"human_oracle::{entry['id']}",
        task_version="task-v0.3.3",
        electrical_spec=None,
        reference_manifest=manifest,
        fab_tier=tier,
        schematic_parity=True,
    )
    sp_checked = bool(verdict["drc_summary"].get("schematic_parity_checked"))
    sp_errors = verdict["drc_summary"].get("schematic_parity_error_count")
    sp_warnings = verdict["drc_summary"].get("schematic_parity_warning_count")
    if not verdict["drc_passed"] or not sp_checked or sp_errors != 0:
        fails = [f["rule_id"] for f in verdict["findings"] if f["status"] == "FAIL"]
        raise RuntimeError(
            f"Human oracle {entry['id']} failed {JUDGE_VERSION} ({tier}, "
            f"schematic_parity_checked={sp_checked}, schematic_parity_errors={sp_errors}): {fails}"
        )

    task_dir = work_root / "tasks" / entry["id"]
    task_dir.mkdir(parents=True, exist_ok=True)
    unrouted_pcb = task_dir / f"{entry['id']}_unrouted.kicad_pcb"
    # Clean stale sibling project/schematic/rule files before copying verified files only
    for pattern in ("*.kicad_pro", "*.kicad_sch", "*.kicad_dru"):
        for stale in task_dir.glob(pattern):
            stale.unlink(missing_ok=True)
    st = strip_tracks_for_routing(orig_pcb, unrouted_pcb)
    if not st["ok"]:
        raise RuntimeError(f"strip_tracks_for_routing failed for {entry['id']}: {st['stderr']}")
    for ext in (".kicad_pro", ".kicad_sch", ".kicad_dru"):
        sib = orig_pcb.with_suffix(ext)
        if sib.is_file():
            (task_dir / f"{entry['id']}_unrouted{ext}").write_bytes(sib.read_bytes())

    unrouted_manifest = extract_reference_manifest(unrouted_pcb)
    if unrouted_manifest["footprint_pad_nets"] != manifest["footprint_pad_nets"]:
        raise RuntimeError(f"Netlist parity drift after stripping tracks on {entry['id']}!")

    (task_dir / f"{entry['id']}_ref_manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    return {
        "id": entry["id"],
        "fab_tier": tier,
        "judge_version": JUDGE_VERSION,
        "oracle_hard_gates_passed": verdict["drc_passed"],
        "oracle_drc_errors": verdict["drc_summary"]["error_count"],
        "oracle_unconnected": verdict["drc_summary"]["unconnected_count"],
        "schematic_parity_checked": sp_checked,
        "schematic_parity_errors": sp_errors,
        "schematic_parity_warnings": sp_warnings,
        "board_stats": verdict["board_stats"],
        "stripped_tracks_output": (st["stdout"] or "").splitlines()[0] if st.get("stdout") else "",
        "unrouted_pcb": str(unrouted_pcb.relative_to(work_root)),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Fetch, verify (Judge v0.3.3 L1/L2 + schematic parity), and strip human-authored KiCad oracle tasks.")
    parser.add_argument("--work-dir", default=str(ROOT / "data" / "samples" / "human_oracles_run"))
    parser.add_argument("--only", nargs="*", help="Optional subset of oracle IDs to prepare")
    args = parser.parse_args()

    sources = json.loads(SOURCES_PATH.read_text(encoding="utf-8"))
    work_root = Path(args.work_dir).resolve()
    work_root.mkdir(parents=True, exist_ok=True)

    admitted = sources["admitted_human_oracles"]
    if args.only:
        admitted = [e for e in admitted if e["id"] in set(args.only)]

    prepared = []
    for entry in admitted:
        print(f"Verifying & stripping human oracle: {entry['id']} ({entry['license']}, {entry['fab_tier']})...")
        res = prepare_oracle_task(entry, work_root)
        prepared.append(res)
        print(f"  PASS {JUDGE_VERSION}: {res['board_stats']['copper_layers']}L, {res['board_stats']['footprint_count']} FP, {res['stripped_tracks_output']}")

    out_path = work_root / "prepared_human_oracles.json"
    out_path.write_text(json.dumps({
        "bench_version": BENCH_VERSION,
        "judge_version": JUDGE_VERSION,
        "kicad_version": KICAD_VERSION_PIN,
        "kicad_image": KICAD_IMAGE,
        "prepared": prepared,
    }, indent=2) + "\n", encoding="utf-8")
    print(f"Prepared {len(prepared)} human-engineered oracle task(s) -> {out_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
