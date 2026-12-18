"""Central version registry for OpenPCB v0 (tasks, judge, schema, frozen BOM, RSI policy)."""

BENCH_VERSION = "openpcb-v0.1.0"
JUDGE_VERSION = "electrical-judge-v0.1.0"
SCHEMA_VERSION = "openpcb-schema-v0.1"
BOM_SNAPSHOT_VERSION = "frozen-bom-2026-12-18-v0"
KICAD_IMAGE = "kicad/kicad:9.0"
KICAD_VERSION_PIN = "9.0.9"
FREEROUTING_VERSION = "2.6.0"
KCT_VERSION = "0.30.0"

# Hard policy constraints (Red Lines & RSI v0)
MAX_MAIN_LEADERBOARD_LAYERS = 8  # Boards with 70-80 layers NEVER enter main leaderboard
VERIFICATION_STATUS = "UNSEALED_PUBLIC_PREVIEW"  # Public board MUST declare unsealed status

RSI_POLICY = {
    "rsi_interface_version": "rsi-v0.1",
    "auto_closed_loop": False,
    "human_review_gate": "REQUIRED",
    "failure_intake_enabled": True,
    "task_versioning_enabled": True,
    "judge_versioning_enabled": True,
    "difficulty_escalation_policy": "manual_release_cycle_only_in_v0",
    "notes": (
        "v0 embeds structured failure-case ingestion, task_version, and judge_version fields. "
        "Automatic promotion of failure candidates or automatic judge mutation is strictly disabled; "
        "every loop closure requires explicit human audit sign-off."
    ),
}
