"""Offline utilities for the unscored version-diff review pilot.

The pilot publishes provenance metadata and review oracles only. Third-party board
files are materialized from pinned Git objects into ignored local directories and
must pass SHA-256 verification before they can be reviewed.
"""
from __future__ import annotations

from hashlib import sha256
import json
from pathlib import Path, PurePosixPath
import re
import subprocess
from typing import Any

SCHEMA_VERSION = "openpcb-version-diff-review-v0.1"
SCORER_VERSION = "version-diff-review-scorer-v0.2"
ALLOWED_DECISIONS = {"ADMIT", "HOLD", "REJECT"}
ALLOWED_LICENSES = {"MIT", "Apache-2.0", "BSD-2-Clause", "BSD-3-Clause", "CERN-OHL-P-2.0"}
ALLOWED_SEVERITIES = {"BLOCKER", "INFO"}
_COMMIT_RE = re.compile(r"^[0-9a-f]{40}$")
_SHA256_RE = re.compile(r"^[0-9a-f]{64}$")


def dump_json(path: Path, value: Any) -> None:
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def _safe_relpath(value: str) -> str:
    if not isinstance(value, str) or not value or "\\" in value:
        raise ValueError(f"Invalid repository-relative path: {value!r}")
    path = PurePosixPath(value)
    if path.is_absolute() or any(part in {"", ".", ".."} for part in path.parts):
        raise ValueError(f"Unsafe repository-relative path: {value!r}")
    return path.as_posix()


def read_git_blob(repo: Path, commit: str, relpath: str) -> bytes:
    """Read one immutable Git blob, rejecting unsafe paths and non-blob objects."""
    if not isinstance(commit, str) or not _COMMIT_RE.fullmatch(commit):
        raise ValueError(f"Expected a full 40-hex Git commit, got: {commit!r}")
    relpath = _safe_relpath(relpath)
    repo = repo.resolve()
    if not (repo / ".git").exists():
        raise ValueError(f"Not a Git working tree: {repo}")
    object_id = f"{commit}:{relpath}"
    kind = subprocess.run(
        ["git", "-C", str(repo), "cat-file", "-t", object_id],
        check=True,
        capture_output=True,
        text=True,
    ).stdout.strip()
    if kind != "blob":
        raise ValueError(f"Expected a blob at {object_id}, got {kind!r}")
    return subprocess.run(
        ["git", "-C", str(repo), "cat-file", "blob", object_id],
        check=True,
        capture_output=True,
    ).stdout


def _validate_file(file_spec: Any, *, where: str) -> None:
    if not isinstance(file_spec, dict):
        raise ValueError(f"{where} must be an object")
    for key in ("id", "path", "sha256"):
        if not isinstance(file_spec.get(key), str) or not file_spec[key]:
            raise ValueError(f"{where}.{key} must be a non-empty string")
    if not re.fullmatch(r"[a-z0-9][a-z0-9_-]*", file_spec["id"]):
        raise ValueError(f"{where}.id is not a safe evidence id: {file_spec['id']!r}")
    _safe_relpath(file_spec["path"])
    if not _SHA256_RE.fullmatch(file_spec["sha256"]):
        raise ValueError(f"{where}.sha256 must be a lowercase SHA-256 digest")


def validate_bank(bank: dict[str, Any], oracle: dict[str, Any]) -> None:
    """Fail closed on malformed, ranked, mutable, or ambiguous pilot metadata."""
    if not isinstance(bank, dict) or bank.get("schema_version") != SCHEMA_VERSION:
        raise ValueError(f"Unsupported bank schema; expected {SCHEMA_VERSION}")
    if bank.get("pilot_status") != "UNSCORED_REVIEW_ONLY":
        raise ValueError("Version-diff pilot must remain UNSCORED_REVIEW_ONLY")
    if bank.get("ranked") is not False or bank.get("in_main_leaderboard") is not False:
        raise ValueError("Version-diff review tasks must never be ranked or enter the main leaderboard")
    if bank.get("redline_policy", {}).get("auto_promoted") is not False:
        raise ValueError("Version-diff review tasks must never be auto-promoted")
    tasks = bank.get("tasks")
    if not isinstance(tasks, list) or not tasks:
        raise ValueError("Bank must contain at least one review task")
    task_ids: set[str] = set()
    families: set[str] = set()
    evidence_by_task: dict[str, set[str]] = {}
    for index, task in enumerate(tasks):
        where = f"tasks[{index}]"
        if not isinstance(task, dict):
            raise ValueError(f"{where} must be an object")
        for key in ("task_id", "task_version", "family", "title", "prompt"):
            if not isinstance(task.get(key), str) or not task[key].strip():
                raise ValueError(f"{where}.{key} must be a non-empty string")
        if task["task_id"] in task_ids:
            raise ValueError(f"Duplicate task_id: {task['task_id']}")
        if task["family"] in families:
            raise ValueError(f"Duplicate independent family: {task['family']}")
        task_ids.add(task["task_id"])
        families.add(task["family"])
        if task.get("ranked") is not False or task.get("in_main_leaderboard") is not False:
            raise ValueError(f"{where} must be explicitly unscored and outside the main leaderboard")
        source = task.get("source")
        if not isinstance(source, dict) or not isinstance(source.get("repository"), str):
            raise ValueError(f"{where}.source.repository is required")
        if not _COMMIT_RE.fullmatch(source.get("commit", "")):
            raise ValueError(f"{where}.source.commit must be a full 40-hex commit")
        if "license" in source:
            raise ValueError(f"{where}.source must not contain license assessments; keep them in the oracle")
        evidence = source.get("evidence")
        if not isinstance(evidence, list) or not evidence:
            raise ValueError(f"{where}.source.evidence must contain pinned evidence files")
        evidence_ids: set[str] = set()
        for file_index, file_spec in enumerate(evidence):
            _validate_file(file_spec, where=f"{where}.source.evidence[{file_index}]")
            if file_spec["id"] in evidence_ids:
                raise ValueError(f"{where} has duplicate evidence id {file_spec['id']!r}")
            evidence_ids.add(file_spec["id"])
        revisions = task.get("revisions")
        if not isinstance(revisions, dict) or set(revisions) != {"before", "after"}:
            raise ValueError(f"{where}.revisions must contain exactly before and after")
        labels: set[str] = set()
        role_sets: list[set[str]] = []
        for revision_name in ("before", "after"):
            revision = revisions[revision_name]
            if not isinstance(revision, dict):
                raise ValueError(f"{where}.revisions.{revision_name} must be an object")
            if not isinstance(revision.get("label"), str) or not revision["label"]:
                raise ValueError(f"{where}.revisions.{revision_name}.label is required")
            if revision["label"] in labels:
                raise ValueError(f"{where} revision labels must differ")
            labels.add(revision["label"])
            if not _COMMIT_RE.fullmatch(revision.get("commit", "")):
                raise ValueError(f"{where}.revisions.{revision_name}.commit must be a full 40-hex commit")
            files = revision.get("files")
            if not isinstance(files, list) or not files:
                raise ValueError(f"{where}.revisions.{revision_name}.files must be non-empty")
            roles: set[str] = set()
            for file_index, file_spec in enumerate(files):
                _validate_file(file_spec, where=f"{where}.revisions.{revision_name}.files[{file_index}]")
                if file_spec["id"] in evidence_ids:
                    raise ValueError(f"{where} has duplicate evidence id {file_spec['id']!r}")
                evidence_ids.add(file_spec["id"])
                role = file_spec.get("role")
                if not isinstance(role, str) or not role:
                    raise ValueError(f"{where} revision file role is required")
                if role in roles:
                    raise ValueError(f"{where}.{revision_name} has duplicate role {role!r}")
                roles.add(role)
            role_sets.append(roles)
        if role_sets[0] != role_sets[1]:
            raise ValueError(f"{where} before/after file roles must match")
        derived_evidence = task.get("derived_evidence")
        if not isinstance(derived_evidence, list) or not all(
            isinstance(item, str) and re.fullmatch(r"[a-z0-9][a-z0-9_-]*", item)
            for item in derived_evidence
        ):
            raise ValueError(f"{where}.derived_evidence must contain safe evidence ids")
        if evidence_ids & set(derived_evidence):
            raise ValueError(f"{where} has duplicate derived evidence ids")
        known_evidence = task.get("known_evidence")
        expected_evidence = evidence_ids | set(derived_evidence)
        if not isinstance(known_evidence, list) or set(known_evidence) != expected_evidence:
            raise ValueError(f"{where}.known_evidence must list every materializable and derived evidence id exactly once")
        if len(known_evidence) != len(set(known_evidence)):
            raise ValueError(f"{where}.known_evidence contains duplicates")
        evidence_by_task[task["task_id"]] = expected_evidence

    if not isinstance(oracle, dict) or oracle.get("schema_version") != SCHEMA_VERSION:
        raise ValueError(f"Unsupported oracle schema; expected {SCHEMA_VERSION}")
    if oracle.get("scorer_version") != SCORER_VERSION:
        raise ValueError(f"Unsupported scorer version; expected {SCORER_VERSION}")
    expected_tasks = oracle.get("tasks")
    if not isinstance(expected_tasks, dict) or set(expected_tasks) != task_ids:
        raise ValueError("Oracle task ids must match the public bank exactly")
    for task_id, expected in expected_tasks.items():
        if not isinstance(expected, dict) or expected.get("decision") not in ALLOWED_DECISIONS:
            raise ValueError(f"{task_id}: invalid expected decision")
        license_info = expected.get("license")
        if not isinstance(license_info, dict):
            raise ValueError(f"{task_id}: oracle license assessment is required")
        if not isinstance(license_info.get("declared"), str) or not license_info["declared"]:
            raise ValueError(f"{task_id}: oracle license declaration is required")
        if not isinstance(license_info.get("policy_eligible"), bool):
            raise ValueError(f"{task_id}: oracle license policy_eligible must be boolean")
        if not isinstance(license_info.get("policy_reason"), str) or not license_info["policy_reason"].strip():
            raise ValueError(f"{task_id}: oracle license policy_reason is required")
        if license_info["policy_eligible"] and license_info["declared"] not in ALLOWED_LICENSES:
            raise ValueError(f"{task_id} declares a non-allowlisted license as policy-eligible")
        license_evidence = license_info.get("evidence_ids")
        if (
            not isinstance(license_evidence, list)
            or not license_evidence
            or not all(isinstance(item, str) and item for item in license_evidence)
            or len(license_evidence) != len(set(license_evidence))
            or not set(license_evidence) <= evidence_by_task[task_id]
        ):
            raise ValueError(f"{task_id}: oracle license evidence_ids must be unique known evidence ids")
        findings = expected.get("findings")
        if not isinstance(findings, list) or not findings:
            raise ValueError(f"{task_id}: expected findings must be non-empty")
        finding_ids: set[str] = set()
        for finding in findings:
            if not isinstance(finding, dict):
                raise ValueError(f"{task_id}: finding must be an object")
            finding_id = finding.get("id")
            if not isinstance(finding_id, str) or not finding_id or finding_id in finding_ids:
                raise ValueError(f"{task_id}: missing or duplicate finding id")
            finding_ids.add(finding_id)
            if finding.get("severity") not in ALLOWED_SEVERITIES:
                raise ValueError(f"{task_id}/{finding_id}: invalid severity")
            acceptable = finding.get("acceptable_evidence")
            if not isinstance(acceptable, list) or not acceptable:
                raise ValueError(f"{task_id}/{finding_id}: acceptable_evidence must be non-empty")
            if not set(acceptable) <= evidence_by_task[task_id]:
                raise ValueError(f"{task_id}/{finding_id}: unknown acceptable evidence id")
        if expected["decision"] == "ADMIT":
            if any(f["severity"] == "BLOCKER" for f in findings):
                raise ValueError(f"{task_id}: ADMIT findings must not contain a BLOCKER")
        elif not any(f["severity"] == "BLOCKER" for f in findings):
            raise ValueError(f"{task_id}: HOLD/REJECT findings must include at least one BLOCKER")


def materialize_task(task: dict[str, Any], repo: Path, output: Path, *, repo_root: Path) -> dict[str, Any]:
    """Materialize pinned evidence into a new local directory after hash verification."""
    output = output.resolve()
    root = repo_root.resolve()
    if output == root or root in output.parents:
        samples = (root / "data" / "samples").resolve()
        if output != samples and samples not in output.parents:
            raise ValueError("Third-party evidence may only be materialized outside the repository or under data/samples/")
    if output.exists() and any(output.iterdir()):
        raise ValueError(f"Refusing to reuse a non-empty output directory: {output}")
    specs: list[tuple[str, str, str, dict[str, Any]]] = []
    source = task["source"]
    for file_spec in source["evidence"]:
        specs.append((source["commit"], source["repository"], "evidence", file_spec))
    for revision_name in ("before", "after"):
        revision = task["revisions"][revision_name]
        for file_spec in revision["files"]:
            specs.append((revision["commit"], source["repository"], revision_name, file_spec))

    verified: list[tuple[str, str, str, dict[str, Any], bytes, str]] = []
    for commit, repository, group, file_spec in specs:
        raw = read_git_blob(repo, commit, file_spec["path"])
        digest = sha256(raw).hexdigest()
        if digest != file_spec["sha256"]:
            raise ValueError(f"SHA-256 mismatch for {repository} {file_spec['path']}")
        verified.append((commit, repository, group, file_spec, raw, digest))

    output.mkdir(parents=True, exist_ok=True)
    files_dir = output / "files"
    files_dir.mkdir()
    manifest_files: list[dict[str, Any]] = []
    for commit, repository, group, file_spec, raw, digest in verified:
        suffix = PurePosixPath(file_spec["path"]).suffix
        destination = files_dir / f"{file_spec['id']}{suffix}"
        destination.write_bytes(raw)
        manifest_files.append({
            "id": file_spec["id"],
            "group": group,
            "role": file_spec.get("role"),
            "repository": repository,
            "commit": commit,
            "upstream_path": file_spec["path"],
            "sha256": digest,
            "bytes": len(raw),
            "local_path": destination.relative_to(output).as_posix(),
        })
    manifest = {
        "schema_version": SCHEMA_VERSION,
        "task_id": task["task_id"],
        "task_version": task["task_version"],
        "repository": source["repository"],
        "files": manifest_files,
        "oracle_included": False,
    }
    dump_json(output / "manifest.json", manifest)
    return manifest


def score_submission(task: dict[str, Any], expected: dict[str, Any], submission: dict[str, Any]) -> dict[str, Any]:
    """Score a structured review without invoking or mutating the electrical judge."""
    if not isinstance(submission, dict):
        raise ValueError("Submission must be a JSON object")
    if submission.get("task_id") != task["task_id"]:
        raise ValueError(f"Submission task_id must be {task['task_id']!r}")
    decision = submission.get("decision")
    if decision not in ALLOWED_DECISIONS:
        raise ValueError(f"Invalid decision: {decision!r}")
    findings = submission.get("findings")
    if not isinstance(findings, list):
        raise ValueError("Submission findings must be a list")
    seen: set[str] = set()
    submitted: dict[str, set[str]] = {}
    for finding in findings:
        if not isinstance(finding, dict) or not isinstance(finding.get("id"), str):
            raise ValueError("Each finding must be an object with a string id")
        finding_id = finding["id"]
        if finding_id in seen:
            raise ValueError(f"Duplicate submitted finding: {finding_id}")
        seen.add(finding_id)
        evidence = finding.get("evidence")
        if not isinstance(evidence, list) or not evidence or not all(isinstance(x, str) and x for x in evidence):
            raise ValueError(f"Finding {finding_id} must include non-empty evidence ids")
        unknown_evidence = set(evidence) - set(task["known_evidence"])
        if unknown_evidence:
            raise ValueError(f"Finding {finding_id} uses unknown evidence: {sorted(unknown_evidence)}")
        submitted[finding_id] = set(evidence)

    expected_by_id = {finding["id"]: finding for finding in expected["findings"]}
    unsupported = sorted(seen - set(expected_by_id))
    details: list[dict[str, Any]] = []
    earned = 25 if decision == expected["decision"] else 0
    for finding_id, finding in expected_by_id.items():
        evidence_ok = bool(submitted.get(finding_id, set()) & set(finding["acceptable_evidence"]))
        present = finding_id in submitted
        if present and evidence_ok:
            earned += 15 if finding["severity"] == "BLOCKER" else 5
        details.append({
            "id": finding_id,
            "severity": finding["severity"],
            "present": present,
            "evidence_accepted": evidence_ok,
        })
    if not unsupported:
        earned += 20
    passed = (
        decision == expected["decision"]
        and not unsupported
        and all(row["present"] and row["evidence_accepted"] for row in details)
    )
    max_score = 45 + sum(15 if finding["severity"] == "BLOCKER" else 5 for finding in expected_by_id.values())
    return {
        "task_id": task["task_id"],
        "scorer_version": SCORER_VERSION,
        "score": earned,
        "max_score": max_score,
        "passed": passed,
        "decision_correct": decision == expected["decision"],
        "unsupported_findings": unsupported,
        "findings": details,
    }
