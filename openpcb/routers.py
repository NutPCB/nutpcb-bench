"""Traditional PCB router wrappers (Freerouting CLI v2.6.0, kicad-tools `kct`, and KiCad PnS status).

P0-R1 hardened (v0.2.1):
  - Always unlinks any pre-existing `.dsn`, `.ses`, routed `.kicad_pcb`, and `.drc.json` BEFORE invoking
    the router or KiCad CLI.
  - Distinguishes a successful router exit from a fresh, inspectable kct artifact.
    Nonzero exits with valid output are reported as PARTIAL_NONZERO_EXIT.
"""
from __future__ import annotations

import argparse
import hashlib
import os
import platform
import shutil
import stat
import subprocess
import tarfile
import tempfile
import time
import zipfile
from pathlib import Path
from typing import Any

import requests

from .kicad_runner import export_dsn, import_ses, run_kicad_drc
from .versions import (
    FREEROUTING_CLI_ASSETS,
    FREEROUTING_RELEASE_BASE_URL,
    FREEROUTING_VERSION,
    KCT_VERSION,
)

ROOT = Path(__file__).resolve().parent.parent
FREEROUTING_DIR = ROOT / "tools" / "freerouting"
FREEROUTING_BIN = FREEROUTING_DIR / ("freerouting-cli.exe" if os.name == "nt" else "freerouting-cli")
KCT_BIN = ROOT / ".venv" / ("Scripts" if os.name == "nt" else "bin") / ("kct.exe" if os.name == "nt" else "kct")


def default_freerouting_bin(platform_key: str | None = None, base_dir: Path | None = None) -> Path:
    """Return the platform-appropriate Freerouting CLI binary path (uses .exe on Windows)."""
    key = platform_key or detect_freerouting_platform()
    if key not in FREEROUTING_CLI_ASSETS:
        raise ValueError(f"Unsupported Freerouting platform '{key}'")
    root_dir = base_dir if base_dir is not None else FREEROUTING_DIR
    return root_dir / FREEROUTING_CLI_ASSETS[key]["binary_name"]


def detect_freerouting_platform() -> str:
    """Map current OS/CPU to a pinned Freerouting CLI v2.6.0 release asset key."""
    sys_name = platform.system().lower()
    mach = platform.machine().lower()
    if mach in ("arm64", "aarch64"):
        arch = "arm64"
    elif mach in ("x86_64", "amd64"):
        arch = "x64"
    else:
        raise ValueError(f"Unsupported CPU architecture for Freerouting CLI v{FREEROUTING_VERSION}: {mach}")
    if sys_name == "darwin":
        key = f"macos-{arch}"
    elif sys_name == "linux":
        key = f"linux-{arch}"
    elif sys_name == "windows":
        key = f"windows-{arch}"
    else:
        raise ValueError(f"Unsupported OS for Freerouting CLI v{FREEROUTING_VERSION}: {sys_name}")
    if key not in FREEROUTING_CLI_ASSETS:
        raise ValueError(f"No pinned Freerouting CLI v{FREEROUTING_VERSION} asset for platform '{key}'")
    return key


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def verify_freerouting_archive(archive_path: Path, platform_key: str | None = None) -> str:
    """Verify a downloaded Freerouting v2.6.0 release archive against its pinned SHA-256 checksum."""
    key = platform_key or detect_freerouting_platform()
    asset = FREEROUTING_CLI_ASSETS[key]
    expected = asset["sha256"]
    actual = sha256_file(archive_path)
    if actual != expected:
        raise ValueError(
            f"Freerouting archive SHA-256 mismatch for {asset['filename']}: "
            f"expected {expected}, got {actual}"
        )
    return actual


def verify_freerouting_binary(bin_path: Path | None = None, platform_key: str | None = None) -> str:
    """Fail-closed SHA-256 verification of the installed Freerouting binary (and sibling archive if present)."""
    key = platform_key or detect_freerouting_platform()
    if key not in FREEROUTING_CLI_ASSETS:
        raise ValueError(f"Unsupported Freerouting platform '{key}'; no pinned binary SHA-256 available.")
    asset = FREEROUTING_CLI_ASSETS[key]
    resolved_bin = bin_path if bin_path is not None else (
        default_freerouting_bin(platform_key=platform_key) if platform_key is not None else FREEROUTING_BIN
    )
    if not resolved_bin.is_file() or not os.access(resolved_bin, os.X_OK):
        raise ValueError(f"Freerouting binary missing or not executable: {resolved_bin}")
    pinned_bin_hash = asset.get("binary_sha256")
    if not pinned_bin_hash:
        raise ValueError(f"Missing pinned binary_sha256 for Freerouting platform '{key}' (fail-closed).")
    actual = sha256_file(resolved_bin)
    if actual != pinned_bin_hash:
        raise ValueError(
            f"Freerouting binary SHA-256 mismatch for {key}: "
            f"expected {pinned_bin_hash}, got {actual}"
        )
    for cand_name in (asset["filename"], "freerouting-cli.tar.gz", "freerouting-cli.zip"):
        cand = resolved_bin.parent / cand_name
        if cand.is_file():
            verify_freerouting_archive(cand, platform_key=key)
            break
    return actual


def _download_bytes(url: str, timeout_s: int = 120) -> bytes:
    resp = requests.get(url, timeout=timeout_s)
    resp.raise_for_status()
    return resp.content


def fetch_freerouting_cli(dest_dir: Path | None = None, platform_key: str | None = None) -> Path:
    """Download, SHA-256 verify, and extract Freerouting CLI v2.6.0 into tools/freerouting/."""
    target_dir = dest_dir if dest_dir is not None else FREEROUTING_DIR
    key = platform_key or detect_freerouting_platform()
    asset = FREEROUTING_CLI_ASSETS[key]
    url = f"{FREEROUTING_RELEASE_BASE_URL}/{asset['filename']}"
    raw = _download_bytes(url)
    actual_sha = hashlib.sha256(raw).hexdigest()
    if actual_sha != asset["sha256"]:
        raise ValueError(
            f"Downloaded Freerouting archive {asset['filename']} failed SHA-256 verification: "
            f"expected {asset['sha256']}, got {actual_sha} (refusing to extract)."
        )

    target_dir.mkdir(parents=True, exist_ok=True)
    archive_path = target_dir / asset["filename"]
    archive_path.write_bytes(raw)
    bin_name = asset["binary_name"]
    out_bin = target_dir / bin_name

    with tempfile.TemporaryDirectory(dir=target_dir, prefix=".tmp_fr_") as td:
        td_path = Path(td)
        if asset["filename"].endswith(".tar.gz"):
            with tarfile.open(archive_path, "r:gz") as tf:
                members = [m for m in tf.getmembers() if m.isfile() and Path(m.name).name == bin_name]
                if not members:
                    raise ValueError(f"Binary '{bin_name}' not found inside {asset['filename']}")
                src_f = tf.extractfile(members[0])
                assert src_f is not None
                tmp_bin = td_path / bin_name
                tmp_bin.write_bytes(src_f.read())
        elif asset["filename"].endswith(".zip"):
            with zipfile.ZipFile(archive_path, "r") as zf:
                names = [n for n in zf.namelist() if Path(n).name == bin_name]
                if not names:
                    raise ValueError(f"Binary '{bin_name}' not found inside {asset['filename']}")
                tmp_bin = td_path / bin_name
                tmp_bin.write_bytes(zf.read(names[0]))
        else:
            raise ValueError(f"Unsupported archive format: {asset['filename']}")

        if asset.get("binary_sha256"):
            got_bin_sha = sha256_file(tmp_bin)
            if got_bin_sha != asset["binary_sha256"]:
                raise ValueError(
                    f"Extracted Freerouting binary SHA-256 mismatch: expected {asset['binary_sha256']}, got {got_bin_sha}"
                )
        tmp_bin.chmod(tmp_bin.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
        shutil.move(str(tmp_bin), str(out_bin))
    return out_bin


def require_routers() -> None:
    """Check both CLIs exist, are executable, and pass Freerouting SHA-256 verification."""
    missing = [
        os.path.relpath(p, ROOT)
        for p in (FREEROUTING_BIN, KCT_BIN)
        if not p.is_file() or not os.access(p, os.X_OK)
    ]
    if missing:
        raise SystemExit(
            "D2 and D4 require executable router binaries. Missing or not executable: "
            + ", ".join(missing)
            + ". Run `.venv/bin/python -m openpcb.routers --fetch-freerouting` or see README.md."
        )
    try:
        verify_freerouting_binary(FREEROUTING_BIN)
    except ValueError as exc:
        raise SystemExit(f"Freerouting SHA-256 verification failed: {exc}") from exc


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
        "dsn": dsn_res["dsn"],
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

    # P0-R1 & P1-2 FIX: Always unlink any pre-existing routed board, DRC report, and solver-generated .kicad_dru/.kicad_pro!
    routed_dru = routed_pcb.with_suffix(".kicad_dru")
    routed_pro = routed_pcb.with_suffix(".kicad_pro")
    routed_pcb.unlink(missing_ok=True)
    drc_json.unlink(missing_ok=True)
    routed_dru.unlink(missing_ok=True)
    routed_pro.unlink(missing_ok=True)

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
        routed_dru.unlink(missing_ok=True)
        routed_pro.unlink(missing_ok=True)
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

    # P1-2 FIX: Remove kct's self-generated .kicad_dru so a solver can never inject custom fab rules
    # into independent KiCad DRC. Preserve the task's own immutable .kicad_dru only if the input had one.
    routed_dru.unlink(missing_ok=True)
    task_dru = unrouted_pcb.with_suffix(".kicad_dru")
    if task_dru.is_file():
        shutil.copy2(task_dru, routed_dru)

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


def _cli() -> int:
    parser = argparse.ArgumentParser(description="Verify or fetch SHA-256 pinned Freerouting CLI v2.6.0")
    parser.add_argument("--fetch-freerouting", action="store_true", help="Download, SHA-256 verify, and extract Freerouting CLI")
    parser.add_argument("--verify-freerouting", action="store_true", help="Verify installed Freerouting CLI SHA-256")
    parser.add_argument("--platform", default=None, choices=sorted(FREEROUTING_CLI_ASSETS.keys()), help="Override platform key")
    args = parser.parse_args()
    if args.fetch_freerouting:
        out = fetch_freerouting_cli(platform_key=args.platform)
        print(f"Verified & installed Freerouting CLI v{FREEROUTING_VERSION}: {out} (sha256={sha256_file(out)})")
        return 0
    if args.verify_freerouting:
        target_bin = default_freerouting_bin(platform_key=args.platform) if args.platform else FREEROUTING_BIN
        digest = verify_freerouting_binary(target_bin, platform_key=args.platform)
        print(f"OK: {target_bin} verified (sha256={digest})")
        return 0
    parser.print_help()
    return 0


if __name__ == "__main__":
    raise SystemExit(_cli())
