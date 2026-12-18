"""OpenPCB Bench v0 RSI (Recursive Self-Improvement) Interface Layer.

Policy in v0:
- Embed structured failure-case ingestion (JSONL) for future new-task candidate generation.
- Embed task_version and judge_version fields on every record, task, and evaluation artifact.
- Embed judge audit log & difficulty escalation hooks.
- STRICTLY NO automatic closed-loop mutation or auto-promotion in v0:
  every candidate requires explicit human review gate (`human_review_gate="REQUIRED"`).
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .versions import BENCH_VERSION, JUDGE_VERSION, RSI_POLICY, SCHEMA_VERSION

RSI_DIR = Path(__file__).resolve().parent.parent / "rsi"
FAILURE_POOL_PATH = RSI_DIR / "failure_pool.jsonl"
TASK_REGISTRY_PATH = RSI_DIR / "task_registry.json"
JUDGE_AUDIT_LOG_PATH = RSI_DIR / "judge_audit_log.json"


@dataclass
class FailureCaseRecord:
    """Structured failure case ingested into the RSI candidate pool (requires human gate)."""
    case_id: str
    recorded_at_utc: str
    bench_version: str
    schema_version: str
    task_id: str
    task_version: str
    judge_version: str
    solver_id: str
    track: str  # canonical_baseline | signature_counterfactual | router_ceiling | judge_validation
    failure_stage: str  # L1_integrity | L2_drc | L3_electrical | router_timeout | router_error | parser_error
    drc_passed: bool
    electrical_passed: bool | None
    efdp_triggered: bool  # True when DRC passed but electrical check failed!
    root_cause_codes: list[str]
    diagnostic_summary: str
    board_path: str
    repro_command: str
    failure_origin: str = "synthetic_fixture"  # real_board_funnel | real_board_router | synthetic_mutation | counterfactual_fixture
    proposed_difficulty_tier: str = "T2_medium"
    # RSI governance fields (v0: human gate required, never auto-promoted)
    candidate_status: str = "PENDING_HUMAN_REVIEW"
    human_review_gate: str = "REQUIRED"
    auto_promoted: bool = False
    reviewer_signoff: str | None = None
    metadata: dict[str, Any] = field(default_factory=dict)


def make_case_id(task_id: str, solver_id: str, failure_stage: str, codes: list[str]) -> str:
    payload = f"{task_id}|{solver_id}|{failure_stage}|{','.join(sorted(codes))}"
    digest = hashlib.sha256(payload.encode("utf-8")).hexdigest()[:12]
    return f"rsi-fail-{digest}"


def init_rsi_store() -> None:
    RSI_DIR.mkdir(parents=True, exist_ok=True)
    if not FAILURE_POOL_PATH.exists():
        FAILURE_POOL_PATH.write_text("", encoding="utf-8")
    if not TASK_REGISTRY_PATH.exists():
        registry = {
            "bench_version": BENCH_VERSION,
            "schema_version": SCHEMA_VERSION,
            "judge_version": JUDGE_VERSION,
            "rsi_policy": RSI_POLICY,
            "updated_at_utc": datetime.now(timezone.utc).isoformat(),
            "tasks": [],
        }
        TASK_REGISTRY_PATH.write_text(json.dumps(registry, indent=2), encoding="utf-8")
    if not JUDGE_AUDIT_LOG_PATH.exists():
        audit = {
            "bench_version": BENCH_VERSION,
            "current_judge_version": JUDGE_VERSION,
            "auto_closed_loop": False,
            "human_review_gate": "REQUIRED",
            "audit_history": [
                {
                    "judge_version": JUDGE_VERSION,
                    "timestamp_utc": datetime.now(timezone.utc).isoformat(),
                    "action": "INITIAL_RELEASE",
                    "reviewer": "human_gate_required_for_updates",
                    "summary": "Initial 4-layer Electrical Judge v0 (L1 Integrity, L2 KiCad 9.0.9 DRC, L3 Electrical Physics Proxy, L4 Hardware Spot-Check Interface).",
                    "false_positive_rate_tested": None,
                    "mutation_detection_rate_tested": None,
                }
            ],
        }
        JUDGE_AUDIT_LOG_PATH.write_text(json.dumps(audit, indent=2), encoding="utf-8")


def ingest_failure_case(
    task_id: str,
    task_version: str,
    solver_id: str,
    track: str,
    failure_stage: str,
    drc_passed: bool,
    electrical_passed: bool | None,
    root_cause_codes: list[str],
    diagnostic_summary: str,
    board_path: str,
    repro_command: str,
    proposed_difficulty_tier: str = "T2_medium",
    failure_origin: str | None = None,
    metadata: dict[str, Any] | None = None,
) -> FailureCaseRecord:
    """Append a deduplicated structured failure case to rsi/failure_pool.jsonl."""
    init_rsi_store()
    root_prefix = str(RSI_DIR.parent.resolve()) + "/"
    rel_board_path = board_path.replace(root_prefix, "") if board_path else ""
    if failure_origin is None:
        if track == "data_funnel_audit":
            failure_origin = "real_board_funnel"
        elif track == "router_ceiling":
            failure_origin = "real_board_router"
        elif track == "judge_validation":
            failure_origin = "synthetic_mutation"
        else:
            failure_origin = "counterfactual_fixture"
    cid = make_case_id(task_id, solver_id, failure_stage, root_cause_codes)
    efdp = bool(drc_passed and (electrical_passed is False))
    rec = FailureCaseRecord(
        case_id=cid,
        recorded_at_utc=datetime.now(timezone.utc).isoformat(),
        bench_version=BENCH_VERSION,
        schema_version=SCHEMA_VERSION,
        task_id=task_id,
        task_version=task_version,
        judge_version=JUDGE_VERSION,
        solver_id=solver_id,
        track=track,
        failure_stage=failure_stage,
        drc_passed=drc_passed,
        electrical_passed=electrical_passed,
        efdp_triggered=efdp,
        root_cause_codes=sorted(set(root_cause_codes)),
        diagnostic_summary=diagnostic_summary,
        board_path=rel_board_path,
        repro_command=repro_command,
        failure_origin=failure_origin,
        proposed_difficulty_tier=proposed_difficulty_tier,
        candidate_status="PENDING_HUMAN_REVIEW",
        human_review_gate="REQUIRED",
        auto_promoted=False,
        reviewer_signoff=None,
        metadata=metadata or {},
    )
    existing_ids: set[str] = set()
    for line in FAILURE_POOL_PATH.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            existing_ids.add(json.loads(line)["case_id"])
        except Exception:
            pass
    if cid not in existing_ids:
        with open(FAILURE_POOL_PATH, "a", encoding="utf-8") as f:
            f.write(json.dumps(asdict(rec), ensure_ascii=False) + "\n")
    return rec


def register_task(task_entry: dict[str, Any]) -> None:
    """Register or update a versioned task in rsi/task_registry.json."""
    init_rsi_store()
    reg = json.loads(TASK_REGISTRY_PATH.read_text(encoding="utf-8"))
    task_entry.setdefault("task_version", "task-v0.1.0")
    task_entry.setdefault("judge_version", JUDGE_VERSION)
    task_entry.setdefault("human_approved", True)
    tasks = [t for t in reg["tasks"] if t.get("task_id") != task_entry.get("task_id")]
    tasks.append(task_entry)
    reg["tasks"] = sorted(tasks, key=lambda x: x.get("task_id", ""))
    reg["updated_at_utc"] = datetime.now(timezone.utc).isoformat()
    TASK_REGISTRY_PATH.write_text(json.dumps(reg, indent=2, ensure_ascii=False), encoding="utf-8")


def append_judge_audit(entry: dict[str, Any]) -> None:
    """Append an audit verification record to rsi/judge_audit_log.json."""
    init_rsi_store()
    audit = json.loads(JUDGE_AUDIT_LOG_PATH.read_text(encoding="utf-8"))
    entry.setdefault("judge_version", JUDGE_VERSION)
    entry.setdefault("timestamp_utc", datetime.now(timezone.utc).isoformat())
    entry.setdefault("auto_closed_loop", False)
    entry.setdefault("human_review_gate", "REQUIRED")
    audit["audit_history"].append(entry)
    JUDGE_AUDIT_LOG_PATH.write_text(json.dumps(audit, indent=2, ensure_ascii=False), encoding="utf-8")
