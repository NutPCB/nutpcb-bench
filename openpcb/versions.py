"""Central version registry for OpenPCB Bench v0 (tasks, judge, schema, frozen BOM, RSI policy)."""

BENCH_VERSION = "openpcb-v0.2.1-preview"
JUDGE_VERSION = "electrical-judge-v0.2.1"
SCHEMA_VERSION = "openpcb-schema-v0.2"
BOM_SNAPSHOT_VERSION = "frozen-bom-2026-12-18-v0.2"
# Immutable SHA-256 digest pin for KiCad 9.0.9 (linux/amd64)
KICAD_IMAGE = "kicad/kicad@sha256:e638b79b0321f29395a5b783e94bb9f3c73303e8da15da27b8f5cb4b67a37729"
KICAD_VERSION_PIN = "9.0.9"
FREEROUTING_VERSION = "2.6.0"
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
