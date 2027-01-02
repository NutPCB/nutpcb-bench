"""Central version registry for OpenPCB Bench v0 (tasks, judge, schema, frozen BOM, RSI policy)."""

from __future__ import annotations

import json
from pathlib import Path

BENCH_VERSION = "openpcb-v0.3.3-preview"
# Frozen S1 / historical judge version. New evaluator output carries JUDGE_V04_VERSION so old
# catalogs, ledgers and pause/overwrite guards keep their original v0.3.3 meaning.
JUDGE_VERSION = "electrical-judge-v0.3.3"
SCHEMA_VERSION = "openpcb-schema-v0.3"
FROZEN_JUDGE_V041 = "electrical-judge-v0.4.1"
FROZEN_JUDGE_V042 = "electrical-judge-v0.4.2"
JUDGE_V04_VERSION = "electrical-judge-v0.4.3"
SCHEMA_VERSION_V04 = "openpcb-schema-v0.4"
LEGACY_JUDGE_VERSION = JUDGE_VERSION
BOM_SNAPSHOT_VERSION = "frozen-bom-2026-12-19-v0.2.2"
# Immutable SHA-256 digest pin for KiCad 9.0.9 (linux/amd64)
KICAD_IMAGE = "kicad/kicad@sha256:e638b79b0321f29395a5b783e94bb9f3c73303e8da15da27b8f5cb4b67a37729"
KICAD_VERSION_PIN = "9.0.9"
FREEROUTING_VERSION = "2.6.0"
FREEROUTING_RELEASE_BASE_URL = (
    f"https://github.com/freerouting/freerouting/releases/download/v{FREEROUTING_VERSION}"
)
# Official archive SHA-256 checksums from freerouting-cli-2.6.0-checksums.txt (GitHub Release v2.6.0)
# plus verified extracted CLI binary SHA-256 digests for all 5 platforms.
FREEROUTING_CLI_ASSETS = {
    "linux-arm64": {
        "filename": f"freerouting-cli-{FREEROUTING_VERSION}-linux-arm64.tar.gz",
        "sha256": "fdbe82a36a1ae1e937819670630cfb5d05e6844850afc0144792e5d6c4ca9ab5",
        "binary_name": "freerouting-cli",
        "binary_sha256": "7887d8a21ce63ce8ff4e9527b5d88b2e216b5109fdfdb8f6e0e78be20796e791",
    },
    "linux-x64": {
        "filename": f"freerouting-cli-{FREEROUTING_VERSION}-linux-x64.tar.gz",
        "sha256": "dafccebde17577c6752e755eaba40504a6b37df03842b57be8b1bc9d17132445",
        "binary_name": "freerouting-cli",
        "binary_sha256": "b2f9227b9fca5f63b0f48b678fc269b86fb8fd36ccc35e538e16ba069f6d3e65",
    },
    "macos-arm64": {
        "filename": f"freerouting-cli-{FREEROUTING_VERSION}-macos-arm64.tar.gz",
        "sha256": "3ddca95100520dcb8390e88c6b35ea0609a33e58c4c1892cc78f37f7a645ff5e",
        "binary_name": "freerouting-cli",
        "binary_sha256": "d613acc18d9d3a2e1a0807362f24fb25eb4a6c334150f990038bb21450c5f4f0",
    },
    "macos-x64": {
        "filename": f"freerouting-cli-{FREEROUTING_VERSION}-macos-x64.tar.gz",
        "sha256": "f10fc56f6a3683a1de179707713e6604da7422ab0b9d16ba53b10a4d7c763ee5",
        "binary_name": "freerouting-cli",
        "binary_sha256": "65ae39959999a1ce49c1160fa5d7dffc10c81d9c65ca2b9aabcac1baba6d17be",
    },
    "windows-x64": {
        "filename": f"freerouting-cli-{FREEROUTING_VERSION}-windows-x64.zip",
        "sha256": "2a93b1521468a2c8f27dadd2ac891b831448968e1ab8d5d3cf390d73b7fec263",
        "binary_name": "freerouting-cli.exe",
        "binary_sha256": "a5ab740d1bde66baf66221ca3ad2e4bcf816c57b9e0f1f7688eef22528ee2d5f",
    },
}
KCT_VERSION = "0.30.0"

# Hard policy constraints (Red Lines & RSI v0)
MAX_MAIN_LEADERBOARD_LAYERS = 8  # Boards with 70-80 layers NEVER enter main leaderboard
VERIFICATION_STATUS = "UNSEALED_PUBLIC_PREVIEW"  # Public board MUST declare unsealed status

RSI_POLICY = {
    "rsi_interface_version": "rsi-v0.2",
    "auto_closed_loop": False,
    "human_review_gate": "REQUIRED",
    "failure_intake_enabled": True,
    "task_versioning_enabled": True,
    "judge_versioning_enabled": True,
    "difficulty_escalation_policy": "manual_release_cycle_only_in_v0",
    "notes": (
        "v0 embeds structured failure-case ingestion (tagged by origin: real_board vs synthetic_fixture), "
        "task_version, and judge_version fields. Automatic promotion or judge mutation is disabled; "
        "every loop closure requires explicit human audit sign-off."
    ),
}


def assert_historical_ledger_immutable(
    result_path: Path,
    current_judge_version: str = JUDGE_VERSION,
    *,
    alternative_hint: str = "Pass --output-json <new_path> to write results under the new judge version.",
) -> None:
    """Fail closed if writing to `result_path` could overwrite a frozen, malformed, or unreadable ledger.

    Historical score ledgers (e.g. v0.2.x results with appended v0.3.x re-evaluation flip records)
    must never be silently overwritten by re-running legacy scripts under a newer JUDGE_VERSION,
    nor if an existing ledger file is corrupted, truncated, unreadable, or missing `judge_version`.
    """
    if not result_path.exists() and not result_path.is_symlink():
        return
    try:
        data = json.loads(result_path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise SystemExit(
            f"Refusing to overwrite existing unreadable/corrupt ledger '{result_path.name}' "
            f"(fail-closed under '{current_judge_version}': {exc}). {alternative_hint}"
        ) from exc
    if not isinstance(data, dict):
        raise SystemExit(
            f"Refusing to overwrite existing non-object JSON ledger '{result_path.name}' "
            f"(got {type(data).__name__}; fail-closed under '{current_judge_version}'). {alternative_hint}"
        )
    recorded_judge = data.get("judge_version") or (
        data.get("reevaluation").get("judge_version") if isinstance(data.get("reevaluation"), dict) else None
    )
    if not recorded_judge or not isinstance(recorded_judge, str) or not recorded_judge.strip():
        raise SystemExit(
            f"Refusing to overwrite existing JSON ledger '{result_path.name}' with missing/empty 'judge_version' "
            f"(fail-closed under '{current_judge_version}'). {alternative_hint}"
        )
    if str(recorded_judge) != str(current_judge_version):
        raise SystemExit(
            f"Refusing to overwrite immutable historical ledger '{result_path.name}' "
            f"(recorded under '{recorded_judge}', current judge is '{current_judge_version}'). "
            f"{alternative_hint}"
        )
