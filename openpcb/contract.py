"""NutPCB physical-contract / S2 schema compiler and four-state report helpers (v0.4).

Implements the normative rules from the 2026-12-23 physical-contract+S2 design:
  * qualification is always APPROXIMATE;
  * included_effects / excluded_effects are mandatory, non-empty and disjoint;
  * every numeric input and threshold has a resolvable source pointer;
  * threshold grades are exactly MANUAL / PROCESS / INFERRED;
  * any INFERRED input forces BENCHMARK_SCENARIO + SHADOW (never FROZEN_EVAL and
    never a hard gate);
  * S2 report aggregation is four-state PASS / FAIL / BLOCKED / EVALUATOR_ERROR
    with priority EVALUATOR_ERROR > FAIL > BLOCKED > PASS, plus continuous metrics.
"""
from __future__ import annotations

import hashlib
import json
import math
import re
from pathlib import Path
from typing import Any, Callable

GRADES = ("MANUAL", "PROCESS", "INFERRED")
REPORT_STATES = ("PASS", "FAIL", "BLOCKED", "EVALUATOR_ERROR")
_ID_RE = re.compile(r"^[a-zA-Z][a-zA-Z0-9_.-]*$")
_SHA256_RE = re.compile(r"^[a-f0-9]{64}$")

RULE_LIMIT_KEYS: dict[str, set[str]] = {
    "ampacity": {"max_rise_c"},
    "decoupling_loop": {"max_loop_mm", "max_vias"},
    "return_reference": {"max_void_mm", "max_stitch_mm"},
    "differential_pair": {"max_skew_mm", "gap_min_mm", "gap_max_mm", "min_coupled_fraction",
                          "z_diff_target_ohm", "z_diff_tol_pct"},
    "sensitive_exposure": {"near_mm", "max_exposed_mm"},
    "power_branch": {"max_drop_mv", "max_path_mm"},
}
RULE_SELECTOR_KEYS: dict[str, tuple[set[str], set[str]]] = {
    "ampacity": ({"net", "source_pin", "load_pin"}, set()),
    "decoupling_loop": ({"vdd", "gnd", "ic_v", "ic_g", "cap_v", "cap_g"}, set()),
    "return_reference": ({"nets"}, {"single_ended"}),
    "differential_pair": ({"p", "n", "p_from", "p_to", "n_from", "n_to"}, set()),
    "sensitive_exposure": ({"victim", "aggressors"}, set()),
    "power_branch": ({"net", "source_pin", "load_pin"}, set()),
}


class ContractError(ValueError):
    """Raised when a contract/spec/rules bundle violates the normative schema or closure."""


class VerifierError(RuntimeError):
    """Evaluator/verifier failure. Must map to EVALUATOR_ERROR, never contestant zero."""


def _fail(message: str) -> None:
    raise ContractError(message)


def _is_num(value: Any) -> bool:
    return not isinstance(value, bool) and isinstance(value, (int, float)) and math.isfinite(float(value))


def _nonempty_str(value: Any) -> bool:
    return isinstance(value, str) and bool(value.strip())


def _require_keys(obj: Any, required: set[str], optional: set[str], ctx: str) -> None:
    if not isinstance(obj, dict):
        _fail(f"{ctx}: expected object")
    extra = set(obj) - required - optional
    missing = required - set(obj)
    if extra:
        _fail(f"{ctx}: unexpected field(s) {sorted(extra)}")
    if missing:
        _fail(f"{ctx}: missing field(s) {sorted(missing)}")


def _reject_constant(value: str) -> None:
    raise ContractError(f"non-finite JSON number is forbidden: {value}")


def _no_duplicate_pairs(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for key, value in pairs:
        if key in out:
            raise ContractError(f"duplicate JSON key: {key}")
        out[key] = value
    return out


def parse_json_strict(text: str) -> Any:
    """Parse JSON rejecting duplicate object keys and NaN/Infinity/overflow constants."""
    try:
        obj = json.loads(text, object_pairs_hook=_no_duplicate_pairs, parse_constant=_reject_constant)
    except ContractError:
        raise
    except (ValueError, TypeError) as exc:
        raise ContractError(f"invalid JSON: {exc}") from exc
    _assert_finite_tree(obj, "$")
    return obj


def _assert_finite_tree(obj: Any, path: str) -> None:
    if isinstance(obj, float) and not math.isfinite(obj):
        _fail(f"{path}: non-finite number")
    elif isinstance(obj, dict):
        for k, v in obj.items():
            _assert_finite_tree(v, f"{path}.{k}")
    elif isinstance(obj, list):
        for i, v in enumerate(obj):
            _assert_finite_tree(v, f"{path}[{i}]")


def load_contract_file(path: Path | str) -> Any:
    return parse_json_strict(Path(path).read_text(encoding="utf-8"))


def canonical_json_sha256(obj: Any) -> str:
    """Stable SHA-256 over JSON with sorted keys and no NaN."""
    data = json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("utf-8")
    return hashlib.sha256(data).hexdigest()


def load_bundle(physical_path: Path | str, sources_path: Path | str, rules_path: Path | str) -> dict[str, Any]:
    """Load the three contract files and validate them as one closed bundle."""
    bundle = {
        "physical": load_contract_file(physical_path),
        "sources": load_contract_file(sources_path),
        "rules": load_contract_file(rules_path),
    }
    compile_contract(bundle)
    return bundle


def _validate_source_entry(sid: str, entry: Any) -> str:
    if not _ID_RE.fullmatch(sid):
        _fail(f"sources.entries[{sid!r}]: invalid source id")
    if not isinstance(entry, dict):
        _fail(f"sources.entries.{sid}: expected object")
    grade = entry.get("grade")
    if grade not in GRADES:
        _fail(f"sources.entries.{sid}.grade: must be MANUAL, PROCESS or INFERRED")
    if grade == "INFERRED":
        _require_keys(entry, {"grade", "revision", "locator", "reason"}, set(), f"sources.entries.{sid}")
    else:
        _require_keys(entry, {"grade", "revision", "uri", "sha256", "locator", "scope"}, set(), f"sources.entries.{sid}")
        uri = entry["uri"]
        if not isinstance(uri, str) or not uri.startswith("https://") or " " in uri:
            _fail(f"sources.entries.{sid}.uri: must be an https URI without spaces")
        if not isinstance(entry["sha256"], str) or not _SHA256_RE.fullmatch(entry["sha256"]):
            _fail(f"sources.entries.{sid}.sha256: must be 64 lowercase hex characters")
    for key in ("revision", "locator") + (("reason",) if grade == "INFERRED" else ("scope",)):
        if not _nonempty_str(entry[key]):
            _fail(f"sources.entries.{sid}.{key}: must be a non-empty string")
    return grade


def _validate_limit(limit: Any, ctx: str, sources: dict[str, Any]) -> tuple[float, str, str]:
    _require_keys(limit, {"value", "source"}, set(), ctx)
    value, source = limit["value"], limit["source"]
    if not _is_num(value) or float(value) < 0:
        _fail(f"{ctx}.value: must be a finite number >= 0")
    if not isinstance(source, str) or source not in sources:
        _fail(f"{ctx}.source: unresolved source pointer {source!r} (guessing source IDs is forbidden)")
    return float(value), source, sources[source]["grade"]


def _validate_selector(kind: str, selector: Any, ctx: str) -> None:
    required, optional = RULE_SELECTOR_KEYS[kind]
    _require_keys(selector, required, optional, f"{ctx}.selector")
    if kind == "return_reference":
        nets = selector["nets"]
        if not isinstance(nets, list) or not nets or any(not _nonempty_str(n) for n in nets) or len(set(nets)) != len(nets):
            _fail(f"{ctx}.selector.nets: non-empty unique string list required")
        if "single_ended" in selector:
            se = selector["single_ended"]
            _require_keys(se, {"target_ohm", "tol_pct"}, set(), f"{ctx}.selector.single_ended")
    elif kind == "sensitive_exposure":
        aggs = selector["aggressors"]
        if not isinstance(aggs, list) or not aggs or any(not _nonempty_str(a) for a in aggs) or len(set(aggs)) != len(aggs):
            _fail(f"{ctx}.selector.aggressors: non-empty unique string list required")
    elif kind == "differential_pair":
        if selector["p"] == selector["n"]:
            _fail(f"{ctx}.selector: differential p and n must differ (same-net pair rejected)")
    for key, value in selector.items():
        if key in {"single_ended", "nets", "aggressors"}:
            continue
        if key in required and not _nonempty_str(value):
            _fail(f"{ctx}.selector.{key}: must be a non-empty string")


def compile_contract(bundle: Any) -> dict[str, Any]:
    """Validate and compile {physical, sources, rules}; return a source-grade index + summary."""
    _require_keys(bundle, {"physical", "sources", "rules"}, set(), "bundle")
    physical, sources_doc, rules_doc = bundle["physical"], bundle["sources"], bundle["rules"]

    # ---- sources ----
    _require_keys(sources_doc, {"schema", "entries"}, set(), "sources")
    if sources_doc["schema"] != "nutpcb.sources/1":
        _fail("sources.schema must be 'nutpcb.sources/1'")
    entries = sources_doc["entries"]
    if not isinstance(entries, dict) or not entries:
        _fail("sources.entries must be a non-empty object")
    source_grades = {sid: _validate_source_entry(sid, entry) for sid, entry in entries.items()}

    # ---- physical ----
    _require_keys(
        physical,
        {"schema", "task", "revision", "scenario", "qualification", "authority", "use", "fab_tier",
         "fab_source", "stackup", "operating_point", "included_effects", "excluded_effects",
         "required_rules", "rules_file", "sources_file"},
        {"differential_pairs"}, "physical",
    )
    if physical["schema"] != "nutpcb.physical/1":
        _fail("physical.schema must be 'nutpcb.physical/1'")
    for key in ("task", "scenario"):
        if not isinstance(physical[key], str) or not _ID_RE.fullmatch(physical[key]):
            _fail(f"physical.{key}: invalid id")
    if isinstance(physical["revision"], bool) or not isinstance(physical["revision"], int) or physical["revision"] < 1:
        _fail("physical.revision: integer >= 1 required")
    if physical["qualification"] != "APPROXIMATE":
        _fail("physical.qualification: must be the constant string 'APPROXIMATE'")
    if physical["authority"] not in {"BENCHMARK_SCENARIO", "DOCUMENTED_REQUIREMENTS"}:
        _fail("physical.authority: invalid value")
    if physical["use"] not in {"SHADOW", "FROZEN_EVAL"}:
        _fail("physical.use: invalid value")
    if physical["fab_tier"] not in {"economy", "fine"}:
        _fail("physical.fab_tier: invalid value")
    if physical["rules_file"] != "s2-rules.json":
        _fail("physical.rules_file must be 's2-rules.json'")
    if physical["sources_file"] != "sources.json":
        _fail("physical.sources_file must be 'sources.json'")
    if not isinstance(physical["fab_source"], str) or physical["fab_source"] not in entries:
        _fail("physical.fab_source: unresolved source pointer")

    pairs = physical.get("differential_pairs", [])
    if not isinstance(pairs, list):
        _fail("physical.differential_pairs: expected an array")
    seen_nets = set()
    for pair in pairs:
        _require_keys(pair, {"p", "n"}, set(), "physical.differential_pairs[]")
        p_net, n_net = pair["p"], pair["n"]
        if not _nonempty_str(p_net) or not _nonempty_str(n_net) or p_net == n_net:
            _fail("physical.differential_pairs: expected two distinct net names")
        if {p_net, n_net} & seen_nets:
            _fail("physical.differential_pairs: a net may only belong to one pair")
        seen_nets.update((p_net, n_net))

    included = physical["included_effects"]
    excluded = physical["excluded_effects"]
    for name, arr in (("included_effects", included), ("excluded_effects", excluded)):
        if not isinstance(arr, list) or not arr or any(not _nonempty_str(x) for x in arr) or len(set(arr)) != len(arr):
            _fail(f"physical.{name}: mandatory non-empty unique string list")
    overlap = set(included) & set(excluded)
    if overlap:
        _fail(f"included_effects and excluded_effects must be disjoint; overlap={sorted(overlap)}")

    stack = physical["stackup"]
    _require_keys(stack, {"source", "layers", "dielectrics", "references", "via_plating_um"}, set(), "physical.stackup")
    if stack["source"] not in entries:
        _fail("physical.stackup.source: unresolved source pointer")
    layers = stack["layers"]
    if not isinstance(layers, list) or len(layers) < 2:
        _fail("physical.stackup.layers: at least 2 copper layers required")
    layer_names: list[str] = []
    for i, layer in enumerate(layers):
        _require_keys(layer, {"layer", "copper_um"}, set(), f"physical.stackup.layers[{i}]")
        if not isinstance(layer["layer"], str) or not _ID_RE.fullmatch(layer["layer"]):
            _fail(f"physical.stackup.layers[{i}].layer: invalid id")
        if layer["layer"] in layer_names:
            _fail(f"physical.stackup.layers[{i}]: duplicate layer {layer['layer']!r}")
        if not _is_num(layer["copper_um"]) or float(layer["copper_um"]) <= 0:
            _fail(f"physical.stackup.layers[{i}].copper_um: must be finite > 0")
        layer_names.append(layer["layer"])
    dies = stack["dielectrics"]
    if not isinstance(dies, list) or len(dies) != len(layers) - 1:
        _fail("physical.stackup.dielectrics: exactly n-1 dielectric entries required")
    seen_pairs = set()
    for i, d in enumerate(dies):
        _require_keys(d, {"top", "bottom", "h_mm", "er"}, set(), f"physical.stackup.dielectrics[{i}]")
        if d["top"] not in layer_names or d["bottom"] not in layer_names or d["top"] == d["bottom"]:
            _fail(f"physical.stackup.dielectrics[{i}]: adjacent layer pair references unknown/same layer")
        if not _is_num(d["h_mm"]) or float(d["h_mm"]) <= 0:
            _fail(f"physical.stackup.dielectrics[{i}].h_mm: must be finite > 0")
        if not _is_num(d["er"]) or float(d["er"]) <= 1:
            _fail(f"physical.stackup.dielectrics[{i}].er: must be finite > 1")
        pair = (d["top"], d["bottom"])
        if pair in seen_pairs or (pair[1], pair[0]) in seen_pairs:
            _fail(f"physical.stackup.dielectrics[{i}]: duplicate pair")
        seen_pairs.add(pair)
    refs = stack["references"]
    if not isinstance(refs, list) or not refs:
        _fail("physical.stackup.references: at least one per-layer reference required")
    seen_sig = set()
    for i, ref in enumerate(refs):
        _require_keys(ref, {"signal_layer", "plane_layer", "plane_net", "model"}, set(), f"physical.stackup.references[{i}]")
        if ref["signal_layer"] not in layer_names or ref["plane_layer"] not in layer_names:
            _fail(f"physical.stackup.references[{i}]: unknown layer in reference mapping")
        if ref["signal_layer"] == ref["plane_layer"]:
            _fail(f"physical.stackup.references[{i}]: signal layer cannot reference itself")
        if not _nonempty_str(ref["plane_net"]):
            _fail(f"physical.stackup.references[{i}].plane_net: must be non-empty")
        if ref["model"] not in {"outer_microstrip_v1", "symmetric_stripline_v1"}:
            _fail(f"physical.stackup.references[{i}].model: unsupported model")
        if ref["signal_layer"] in seen_sig:
            _fail(f"physical.stackup.references[{i}]: duplicate signal_layer mapping {ref['signal_layer']!r}")
        seen_sig.add(ref["signal_layer"])
    if not _is_num(stack["via_plating_um"]) or float(stack["via_plating_um"]) <= 0:
        _fail("physical.stackup.via_plating_um: must be finite > 0")

    op = physical["operating_point"]
    _require_keys(op, {"source", "load_a", "edge_ns", "copper_resistivity_ohm_m"}, {"source"}, "physical.operating_point")
    if op["source"] not in entries:
        _fail("physical.operating_point.source: unresolved source pointer")
    for key, value in op.items():
        if key == "source":
            continue
        if not _is_num(value) or float(value) <= 0:
            _fail(f"physical.operating_point.{key}: must be finite > 0")

    # ---- rules ----
    _require_keys(rules_doc, {"schema", "task", "scenario", "rules"}, set(), "rules")
    if rules_doc["schema"] != "nutpcb.rules/1":
        _fail("rules.schema must be 'nutpcb.rules/1'")
    if rules_doc["task"] != physical["task"] or rules_doc["scenario"] != physical["scenario"]:
        _fail("rules.task/scenario must match physical contract")
    rules = rules_doc["rules"]
    if not isinstance(rules, dict) or not rules:
        _fail("rules.rules must be a non-empty object")
    required_rules = physical["required_rules"]
    if not isinstance(required_rules, list) or not required_rules or any(not isinstance(r, str) for r in required_rules):
        _fail("physical.required_rules: non-empty id list required")
    if len(set(required_rules)) != len(required_rules):
        _fail("physical.required_rules: duplicate ids")
    if set(required_rules) != set(rules):
        _fail("physical.required_rules must exactly equal rules.rules keys (no silent deletion/addition)")
    for rid in rules:
        if not isinstance(rid, str) or not _ID_RE.fullmatch(rid):
            _fail(f"rules.rules key {rid!r}: invalid id")

    threshold_index: list[dict[str, Any]] = []
    inferred_rules: set[str] = set()
    for rid, rule in rules.items():
        ctx = f"rules.rules.{rid}"
        if not isinstance(rule, dict):
            _fail(f"{ctx}: expected object")
        kind = rule.get("kind")
        if kind not in RULE_LIMIT_KEYS:
            _fail(f"{ctx}.kind: unsupported rule kind {kind!r}")
        _require_keys(rule, {"kind", "selector", "depends_on", "limits"}, set(), ctx)
        _validate_selector(kind, rule["selector"], ctx)
        deps = rule["depends_on"]
        if not isinstance(deps, list) or any(not isinstance(d, str) for d in deps) or len(set(deps)) != len(deps):
            _fail(f"{ctx}.depends_on: unique string list required")
        if rid in deps:
            _fail(f"{ctx}.depends_on: self-dependency")
        limits = rule["limits"]
        if not isinstance(limits, dict):
            _fail(f"{ctx}.limits: expected object")
        expected_limits = RULE_LIMIT_KEYS[kind]
        if set(limits) != expected_limits:
            _fail(f"{ctx}.limits: must exactly contain {sorted(expected_limits)}")
        for lname, limit in limits.items():
            value, source, grade = _validate_limit(limit, f"{ctx}.limits.{lname}", entries)
            if grade not in GRADES:
                _fail(f"{ctx}.limits.{lname}: invalid grade")
            if lname == "z_diff_target_ohm" and value <= 0:
                _fail(f"{ctx}.limits.{lname}: target impedance must be > 0")
            if lname in {"z_diff_tol_pct", "tol_pct"} and not (0 < value < 100):
                _fail(f"{ctx}.limits.{lname}: tolerance must be in (0, 100)")
            if lname == "min_coupled_fraction" and not (0 <= value <= 1):
                _fail(f"{ctx}.limits.{lname}: fraction must be in [0, 1]")
            if lname == "max_vias" and float(value) != int(value):
                _fail(f"{ctx}.limits.{lname}: via count must be an integer")
            if lname in {"gap_min_mm", "gap_max_mm"} and value < 0:
                _fail(f"{ctx}.limits.{lname}: negative spacing rejected")
            threshold_index.append({
                "pointer": f"/rules/{rid}/limits/{lname}",
                "rule": rid, "limit": lname, "value": value, "unit": lname,
                "source": source, "grade": grade,
            })
            if grade == "INFERRED":
                inferred_rules.add(rid)
        for lname, limit in limits.items():
            if lname in {"gap_min_mm", "gap_max_mm"}:
                continue
        if "gap_min_mm" in limits and "gap_max_mm" in limits:
            if float(limits["gap_min_mm"]["value"]) > float(limits["gap_max_mm"]["value"]):
                _fail(f"{ctx}.limits: gap_min_mm > gap_max_mm")
    # single-ended thresholds
    for rid, rule in rules.items():
        if rule["kind"] == "return_reference":
            se = rule["selector"].get("single_ended")
            if se:
                for lname in ("target_ohm", "tol_pct"):
                    value, source, grade = _validate_limit(se[lname], f"rules.rules.{rid}.selector.single_ended.{lname}", entries)
                    threshold_index.append({
                        "pointer": f"/rules/{rid}/selector/single_ended/{lname}",
                        "rule": rid, "limit": lname, "value": value, "unit": lname,
                        "source": source, "grade": grade,
                    })
                    if grade == "INFERRED":
                        inferred_rules.add(rid)
                if float(se["target_ohm"]["value"]) <= 0:
                    _fail(f"rules.rules.{rid}.selector.single_ended.target_ohm: must be > 0")
                if not (0 < float(se["tol_pct"]["value"]) < 100):
                    _fail(f"rules.rules.{rid}.selector.single_ended.tol_pct: must be in (0,100)")

    # dependency existence + acyclicity
    for rid, rule in rules.items():
        for dep in rule["depends_on"]:
            if dep not in rules:
                _fail(f"rules.rules.{rid}.depends_on: dangling dependency {dep!r}")
    visiting: set[str] = set()
    visited: set[str] = set()

    def _visit(node: str) -> None:
        if node in visiting:
            _fail(f"rules dependency cycle involving {node!r}")
        if node in visited:
            return
        visiting.add(node)
        for dep in rules[node]["depends_on"]:
            _visit(dep)
        visiting.remove(node)
        visited.add(node)

    for rid in rules:
        _visit(rid)

    # INFERRED sources referenced anywhere force SHADOW, not FROZEN_EVAL and never hard gates.
    referenced_sources = {physical["fab_source"], stack["source"], op["source"]}
    referenced_sources.update(x["source"] for x in threshold_index)
    referenced_inferred = sorted(s for s in referenced_sources if source_grades.get(s) == "INFERRED")
    if referenced_inferred:
        if physical["use"] != "SHADOW":
            _fail("INFERRED source(s) present -> physical.use must be SHADOW (never FROZEN_EVAL)")
        if physical["authority"] != "BENCHMARK_SCENARIO":
            _fail("INFERRED source(s) present -> authority must be BENCHMARK_SCENARIO")

    grade_counts = {g: 0 for g in GRADES}
    for item in threshold_index:
        grade_counts[item["grade"]] += 1
    n_thresholds = len(threshold_index)
    inferred_share = round(grade_counts["INFERRED"] / n_thresholds, 6) if n_thresholds else 0.0
    return {
        "task": physical["task"], "revision": physical["revision"], "scenario": physical["scenario"],
        "qualification": physical["qualification"], "authority": physical["authority"], "use": physical["use"],
        "required_rules": list(required_rules),
        "threshold_index": threshold_index,
        "threshold_count": n_thresholds,
        "threshold_grade_counts": grade_counts,
        "inferred_threshold_share": inferred_share,
        "inferred_rules": sorted(inferred_rules),
        "referenced_inferred_sources": referenced_inferred,
        "gate_eligible_inferred_rule": False,
    }


# ---------------- Four-state report helpers ----------------

def aggregate_statuses(statuses: list[str]) -> tuple[str, dict[str, int]]:
    """Aggregate fixed required rule statuses. Priority: EVALUATOR_ERROR > FAIL > BLOCKED > PASS."""
    counts = {s: 0 for s in REPORT_STATES}
    for s in statuses:
        if s not in counts:
            raise ValueError(f"unknown rule status {s!r}; expected one of {REPORT_STATES}")
        counts[s] += 1
    if counts["EVALUATOR_ERROR"]:
        overall = "EVALUATOR_ERROR"
    elif counts["FAIL"]:
        overall = "FAIL"
    elif counts["BLOCKED"]:
        overall = "BLOCKED"
    else:
        overall = "PASS"
    return overall, counts


def make_rule_result(rule_id: str, status: str, *, metrics: Any = None, reason: str | None = None,
                     evidence: list[str] | None = None, source_grade: str | None = None,
                     gate_eligible: bool | None = None) -> dict[str, Any]:
    if status not in REPORT_STATES:
        raise ValueError(f"invalid rule status {status!r}")
    if source_grade is not None and source_grade not in GRADES:
        raise ValueError("source_grade must be MANUAL/PROCESS/INFERRED")
    if gate_eligible is None:
        gate_eligible = source_grade in {"MANUAL", "PROCESS"}
    if source_grade == "INFERRED":
        gate_eligible = False  # inferred thresholds are observation-only, never gate-eligible
    return {
        "id": rule_id, "status": status, "metrics": metrics, "reason": reason,
        "evidence": list(evidence or []), "source_grade": source_grade,
        "gate_eligible": bool(gate_eligible),
    }


def run_verifier(rule_id: str, verifier: Callable[[], dict[str, Any]], *, source_grade: str | None = None) -> dict[str, Any]:
    """Run a rule verifier safely. Any verifier/environment error becomes EVALUATOR_ERROR.

    It never returns a contestant-zero FAIL for an evaluator fault.
    """
    try:
        result = verifier()
        if not isinstance(result, dict) or result.get("status") not in REPORT_STATES:
            raise VerifierError("verifier returned no valid four-state result")
        result = dict(result)
        result["id"] = rule_id
        if source_grade is not None:
            result["source_grade"] = source_grade
        result["gate_eligible"] = (
            result.get("gate_eligible", True) is True
            and result.get("source_grade") in {"MANUAL", "PROCESS"}
            and result["status"] in {"PASS", "FAIL"}
        )
        return result
    except Exception as exc:  # noqa: BLE001 - verifier crash must stay evaluator fault
        return make_rule_result(
            rule_id, "EVALUATOR_ERROR", metrics=None,
            reason=f"VERIFIER_ERROR: {type(exc).__name__}: {exc}",
            evidence=[], source_grade=source_grade, gate_eligible=False,
        )


def margin_for(observed: float, limit: float, op: str) -> float:
    """Upper bound: limit-observed; lower bound: observed-limit. Includes endpoints."""
    if op in {"<=", "<"}:
        return float(limit) - float(observed)
    if op in {">=", ">"}:
        return float(observed) - float(limit)
    raise ValueError(f"unsupported comparison operator {op!r}")


def compare_with_interval(observed: float, limit: float, op: str, uncertainty: float = 0.0) -> str:
    """Classify with measurement interval; straddling the limit is BLOCKED per design §4."""
    lo, hi = float(observed) - abs(float(uncertainty)), float(observed) + abs(float(uncertainty))
    if op in {"<=", "<"}:
        if hi <= float(limit):
            return "PASS"
        if lo > float(limit):
            return "FAIL"
        return "BLOCKED"
    if op in {">=", ">"}:
        if lo >= float(limit):
            return "PASS"
        if hi < float(limit):
            return "FAIL"
        return "BLOCKED"
    raise ValueError(f"unsupported operator {op!r}")


def build_report(*, task: str, scenario: str, spec_sha256: str, integrity: str,
                 hard_gates: str, original_l3: str, rules: list[dict[str, Any]],
                 required_ids: list[str] | None = None, qualification: str = "APPROXIMATE",
                 use: str = "SHADOW", mode: str = "SHADOW_OBSERVATION",
                 evaluator_error: str | None = None, continuous_metrics: dict[str, Any] | None = None) -> dict[str, Any]:
    """Build a four-state S2 report with separate integrity / hard_gates / s2_status."""
    if qualification != "APPROXIMATE":
        _fail("report qualification is invariant APPROXIMATE")
    if integrity not in {"PASS", "BLOCKED", "EVALUATOR_ERROR", "FAIL"}:
        raise ValueError("invalid integrity status")
    if hard_gates not in {"PASS", "FAIL", "BLOCKED", "EVALUATOR_ERROR"}:
        raise ValueError("invalid hard_gates status")
    by_id = {r["id"]: r for r in rules}
    if len(by_id) != len(rules):
        raise ValueError("duplicate reported rule IDs")
    if required_ids is not None:
        if len(set(required_ids)) != len(required_ids) or set(required_ids) != set(by_id):
            raise ValueError("required rules and reported rules must match exactly")
    required = list(required_ids) if required_ids is not None else sorted(by_id)
    ordered = [by_id[rid] for rid in required]
    statuses = [r["status"] for r in ordered]
    s2_status, counts = aggregate_statuses(statuses)
    if evaluator_error is not None:
        s2_status = "EVALUATOR_ERROR"
        counts["EVALUATOR_ERROR"] = max(1, counts["EVALUATOR_ERROR"])
    # Integrity or prerequisite fault can never be hidden behind a capability PASS.
    if integrity == "EVALUATOR_ERROR" or hard_gates == "EVALUATOR_ERROR":
        s2_status = "EVALUATOR_ERROR"
    evaluated = counts["PASS"] + counts["FAIL"]
    for r in ordered:
        if use == "SHADOW" or r.get("source_grade") == "INFERRED":
            r["gate_eligible"] = False
    return {
        "schema": "nutpcb.report/1",
        "mode": mode,
        "task": task, "scenario": scenario,
        "spec_sha256": spec_sha256,
        "integrity": integrity,
        "hard_gates": hard_gates,
        "original_l3": original_l3,
        "s2_status": s2_status,
        "qualification": qualification,
        "use": use,
        "required": len(required),
        "evaluated": evaluated,
        "coverage_num": evaluated,
        "coverage_den": len(required),
        "counts": counts,
        "rules": ordered,
        "continuous_metrics": continuous_metrics or {},
        "evaluator_error": evaluator_error,
    }
