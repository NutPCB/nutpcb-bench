"""Traditional PCB router wrappers (Freerouting CLI v2.6.0, kicad-tools `kct`, and KiCad PnS status).

P0-R1 hardened (v0.2.1):
  - Always unlinks any pre-existing `.dsn`, `.ses`, routed `.kicad_pcb`, and `.drc.json` BEFORE invoking
    the router or KiCad CLI.
  - Distinguishes a successful router exit from a fresh, inspectable kct artifact.
    Nonzero exits with valid output are reported as PARTIAL_NONZERO_EXIT.
"""
from __future__ import annotations

import os
import subprocess
import time
from pathlib import Path
from typing import Any

from .kicad_runner import export_dsn, import_ses, run_kicad_drc
from .versions import FREEROUTING_VERSION, KCT_VERSION

ROOT = Path(__file__).resolve().parent.parent
FREEROUTING_BIN = ROOT / "tools" / "freerouting" / "freerouting-cli"
KCT_BIN = ROOT / ".venv" / "bin" / "kct"


def require_routers() -> None:
    """Check both CLIs before touching any task files or prior run artifacts."""
    missing = [
        os.path.relpath(p, ROOT)
        for p in (FREEROUTING_BIN, KCT_BIN)
        if not p.is_file() or not os.access(p, os.X_OK)
    ]
    if missing:
        raise SystemExit(
            "D2 and D4 require executable router binaries. Missing or not executable: "
            + ", ".join(missing) + ". See README.md (Router experiments)."
        )


def run_freerouting(
    unrouted_pcb: Path,
    work_dir: Path,
    max_passes: int = 15,
    timeout_s: int = 90,
    threads: int = 4,
) -> dict[str, Any]:
    """Export DSN -> run Freerouting CLI v2.6.0 -> import SES -> KiCad 9.0.9 DRC (stale-file safe)."""
    unrouted_pcb = unrouted_pcb.resolve()
    work_dir = work_dir.resolve()
    work_dir.mkdir(parents=True, exist_ok=True)
    dsn_path = work_dir / f"{unrouted_pcb.stem}.dsn"
    ses_path = work_dir / f"{unrouted_pcb.stem}.ses"
    routed_pcb = work_dir / f"{unrouted_pcb.stem}_freerouting.kicad_pcb"
    drc_json = work_dir / f"{unrouted_pcb.stem}_fr.drc.json"

    # P0-R1 FIX: Unlink ALL pre-existing outputs before executing any stage!
    for stale in (dsn_path, ses_path, routed_pcb, drc_json):
        stale.unlink(missing_ok=True)

    t_total0 = time.perf_counter()
    dsn_res = export_dsn(unrouted_pcb, dsn_path)
    if not dsn_res["ok"]:
        return {
            "router": "freerouting",
            "router_version": FREEROUTING_VERSION,
            "status": "DSN_EXPORT_FAIL",
            "elapsed_s": round(time.perf_counter() - t_total0, 3),
            "error": dsn_res.get("stderr") or dsn_res.get("stdout"),
            "routed_pcb": None,
        }

    t_route0 = time.perf_counter()
    cmd = [
        str(FREEROUTING_BIN),
        "-de", str(dsn_path),
        "-do", str(ses_path),
        "-mp", str(max_passes),
        "-mt", str(threads),
    ]
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout_s)
        route_s = round(time.perf_counter() - t_route0, 3)
        timed_out = False
    except subprocess.TimeoutExpired:
        route_s = float(timeout_s)
        timed_out = True
        proc = None

    if timed_out or proc is None or proc.returncode != 0 or not ses_path.exists() or ses_path.stat().st_size == 0:
        ses_path.unlink(missing_ok=True)
        routed_pcb.unlink(missing_ok=True)
        return {
            "router": "freerouting",
            "router_version": FREEROUTING_VERSION,
            "status": "TIMEOUT" if timed_out else "ROUTE_FAIL",
            "returncode": proc.returncode if proc else -1,
            "route_elapsed_s": route_s,
            "elapsed_s": round(time.perf_counter() - t_total0, 3),
            "error": "Timeout exceeded" if timed_out else ((proc.stderr if proc else "")[-400:] or (proc.stdout if proc else "")[-400:]),
            "routed_pcb": None,
        }

    ses_res = import_ses(unrouted_pcb, ses_path, routed_pcb)
    if not ses_res["ok"]:
        routed_pcb.unlink(missing_ok=True)
        return {
            "router": "freerouting",
            "router_version": FREEROUTING_VERSION,
            "status": "SES_IMPORT_FAIL",
            "route_elapsed_s": route_s,
            "elapsed_s": round(time.perf_counter() - t_total0, 3),
            "error": ses_res.get("stderr") or ses_res.get("stdout"),
            "routed_pcb": None,
        }

    drc = run_kicad_drc(routed_pcb, output_json=drc_json)
    return {
        "router": "freerouting",
        "router_version": FREEROUTING_VERSION,
        "status": "OK" if drc.get("ok") else "DRC_FAIL",
        "route_elapsed_s": route_s,
        "elapsed_s": round(time.perf_counter() - t_total0, 3),
        "routed_pcb": str(routed_pcb),
        "drc_errors": drc.get("error_count"),
        "drc_warnings": drc.get("warning_count"),
        "drc_unconnected": drc.get("unconnected_count"),
        "drc_clean": bool(drc.get("ok") and drc.get("error_count") == 0 and drc.get("unconnected_count") == 0),
        "drc_hash": drc.get("canonical_hash"),
    }


def run_kct_router(
    unrouted_pcb: Path,
    work_dir: Path,
    strategy: str = "negotiated",
    timeout_s: int = 90,
) -> dict[str, Any]:
    """Run kicad-tools (`kct route`) and verify output via containerized KiCad 9.0.9 DRC (stale-file safe)."""
    unrouted_pcb = unrouted_pcb.resolve()
    work_dir = work_dir.resolve()
    work_dir.mkdir(parents=True, exist_ok=True)
    routed_pcb = work_dir / f"{unrouted_pcb.stem}_kct.kicad_pcb"
    drc_json = work_dir / f"{unrouted_pcb.stem}_kct.drc.json"

    # P0-R1 FIX: Always unlink any pre-existing routed board & DRC report BEFORE invoking kct!
    routed_pcb.unlink(missing_ok=True)
    drc_json.unlink(missing_ok=True)

    t0 = time.perf_counter()
    cmd = [
        str(KCT_BIN), "route",
        str(unrouted_pcb),
        "-o", str(routed_pcb),
        "--strategy", strategy,
        "--quiet",
    ]
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout_s)
        route_s = round(time.perf_counter() - t0, 3)
        timed_out = False
    except subprocess.TimeoutExpired:
        route_s = float(timeout_s)
        timed_out = True
        proc = None

    if timed_out or proc is None or not routed_pcb.exists() or routed_pcb.stat().st_size == 0:
        routed_pcb.unlink(missing_ok=True)
        return {
            "router": f"kct_{strategy}",
            "router_version": KCT_VERSION,
            "status": "TIMEOUT" if timed_out else "ROUTE_FAIL",
            "router_succeeded": False,
            "artifact_produced": False,
            "route_elapsed_s": route_s,
            "elapsed_s": round(time.perf_counter() - t0, 3),
            "returncode": proc.returncode if proc else -1,
            "error": "Timeout exceeded" if timed_out else ((proc.stderr if proc else "")[-500:] or (proc.stdout if proc else "")[-500:]),
            "routed_pcb": None,
        }

    # Run independent KiCad 9.0.9 DRC on the freshly generated artifact, while keeping
    # router exit status (`status`) strictly distinct from independent DRC outcome (`drc_clean`).
    drc = run_kicad_drc(routed_pcb, output_json=drc_json)
    if not drc.get("ok"):
        routed_pcb.unlink(missing_ok=True)
        return {
            "router": f"kct_{strategy}",
            "router_version": KCT_VERSION,
            "status": "DRC_FAIL",
            "router_succeeded": (proc.returncode == 0),
            "artifact_produced": False,
            "route_elapsed_s": route_s,
            "elapsed_s": round(time.perf_counter() - t0, 3),
            "returncode": proc.returncode,
            "error": drc.get("stderr") or "KiCad DRC failed on fresh kct output",
            "routed_pcb": None,
        }

    router_ok = (proc.returncode == 0)
    drc_clean = bool(drc.get("error_count") == 0 and drc.get("unconnected_count") == 0)
    return {
        "router": f"kct_{strategy}",
        "router_version": KCT_VERSION,
        "status": "OK" if router_ok else "PARTIAL_NONZERO_EXIT",
        "router_succeeded": router_ok,
        "artifact_produced": True,
        "route_elapsed_s": route_s,
        "elapsed_s": round(time.perf_counter() - t0, 3),
        "returncode": proc.returncode,
        "routed_pcb": str(routed_pcb),
        "drc_errors": drc.get("error_count"),
        "drc_warnings": drc.get("warning_count"),
        "drc_unconnected": drc.get("unconnected_count"),
        "drc_clean": drc_clean,
        "router_and_drc_clean": bool(router_ok and drc_clean),
        "drc_hash": drc.get("canonical_hash"),
        "stdout_tail": proc.stdout[-300:],
    }
