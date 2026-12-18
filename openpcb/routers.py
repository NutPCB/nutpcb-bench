"""Traditional PCB router wrappers (Freerouting CLI v2.6.0, kicad-tools `kct`, and KiCad PnS status).

Enforces wall-clock latency budgets and produces deterministic, machine-readable telemetry.
"""
from __future__ import annotations

import subprocess
import time
from pathlib import Path
from typing import Any

from .kicad_runner import export_dsn, import_ses, run_kicad_drc
from .versions import FREEROUTING_VERSION, KCT_VERSION

ROOT = Path(__file__).resolve().parent.parent
FREEROUTING_BIN = ROOT / "tools" / "freerouting" / "freerouting-cli"
KCT_BIN = ROOT / ".venv" / "bin" / "kct"


def run_freerouting(
    unrouted_pcb: Path,
    work_dir: Path,
    max_passes: int = 15,
    timeout_s: int = 90,
    threads: int = 4,
) -> dict[str, Any]:
    """Export DSN -> run Freerouting CLI v2.6.0 -> import SES -> KiCad 9.0.9 DRC."""
    unrouted_pcb = unrouted_pcb.resolve()
    work_dir = work_dir.resolve()
    work_dir.mkdir(parents=True, exist_ok=True)
    dsn_path = work_dir / f"{unrouted_pcb.stem}.dsn"
    ses_path = work_dir / f"{unrouted_pcb.stem}.ses"
    routed_pcb = work_dir / f"{unrouted_pcb.stem}_freerouting.kicad_pcb"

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

    if timed_out or not ses_path.exists() or ses_path.stat().st_size == 0:
        return {
            "router": "freerouting",
            "router_version": FREEROUTING_VERSION,
            "status": "TIMEOUT" if timed_out else "ROUTE_FAIL",
            "route_elapsed_s": route_s,
            "elapsed_s": round(time.perf_counter() - t_total0, 3),
            "error": "Timeout exceeded" if timed_out else ((proc.stderr if proc else "")[-400:] or (proc.stdout if proc else "")[-400:]),
            "routed_pcb": None,
        }

    ses_res = import_ses(unrouted_pcb, ses_path, routed_pcb)
    if not ses_res["ok"]:
        return {
            "router": "freerouting",
            "router_version": FREEROUTING_VERSION,
            "status": "SES_IMPORT_FAIL",
            "route_elapsed_s": route_s,
            "elapsed_s": round(time.perf_counter() - t_total0, 3),
            "error": ses_res.get("stderr") or ses_res.get("stdout"),
            "routed_pcb": None,
        }

    drc = run_kicad_drc(routed_pcb, output_json=work_dir / f"{unrouted_pcb.stem}_fr.drc.json")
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
    """Run kicad-tools (`kct route`) and verify output via containerized KiCad 9.0.9 DRC."""
    unrouted_pcb = unrouted_pcb.resolve()
    work_dir = work_dir.resolve()
    work_dir.mkdir(parents=True, exist_ok=True)
    routed_pcb = work_dir / f"{unrouted_pcb.stem}_kct.kicad_pcb"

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

    if timed_out or not routed_pcb.exists():
        return {
            "router": f"kct_{strategy}",
            "router_version": KCT_VERSION,
            "status": "TIMEOUT" if timed_out else "ROUTE_FAIL",
            "route_elapsed_s": route_s,
            "elapsed_s": round(time.perf_counter() - t0, 3),
            "returncode": proc.returncode if proc else -1,
            "error": "Timeout exceeded" if timed_out else ((proc.stderr if proc else "")[-500:] or (proc.stdout if proc else "")[-500:]),
            "routed_pcb": None,
        }

    drc = run_kicad_drc(routed_pcb, output_json=work_dir / f"{unrouted_pcb.stem}_kct.drc.json")
    return {
        "router": f"kct_{strategy}",
        "router_version": KCT_VERSION,
        "status": "OK" if drc.get("ok") else "DRC_FAIL",
        "route_elapsed_s": route_s,
        "elapsed_s": round(time.perf_counter() - t0, 3),
        "returncode": proc.returncode if proc else 0,
        "routed_pcb": str(routed_pcb),
        "drc_errors": drc.get("error_count"),
        "drc_warnings": drc.get("warning_count"),
        "drc_unconnected": drc.get("unconnected_count"),
        "drc_clean": bool(drc.get("ok") and drc.get("error_count") == 0 and drc.get("unconnected_count") == 0),
        "drc_hash": drc.get("canonical_hash"),
        "stdout_tail": (proc.stdout if proc else "")[-300:],
    }
