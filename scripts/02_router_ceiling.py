#!/usr/bin/env python3
"""Deliverable 2: Traditional Router Baseline (60 s Budget) — Freerouting v2.6.0, kct 0.30.0, KiCad PnS audit.

Runs traditional routers on a stratified set of real open-source boards (from Deliverable 1 audit)
plus a PCBWorld fixture, under a strict wall-clock budget.
Evaluates every routed board with containerized KiCad 9.0.9 DRC + Electrical Judge v0.
"""
from __future__ import annotations

import argparse
import json
import sys
import tempfile
import time
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from openpcb.judge import aggregate_meta_metrics, evaluate_board, extract_reference_manifest
from openpcb.kicad_runner import strip_tracks_for_routing
from openpcb.router_inputs import check_cohort, prepare_inputs
from openpcb.routers import require_routers, run_freerouting, run_kct_router
from openpcb.rsi import ingest_failure_case, init_rsi_store, register_task
from openpcb.versions import (
    BENCH_VERSION,
    BOM_SNAPSHOT_VERSION,
    FREEROUTING_VERSION,
    JUDGE_VERSION,
    KCT_VERSION,
    KICAD_VERSION_PIN,
    assert_historical_ledger_immutable,
)

RESULTS_DIR = ROOT / "results"
REPORTS_DIR = ROOT / "reports"
WORK_DIR = ROOT / "data" / "router_ceiling_runs"


def select_benchmark_boards(audit_json: Path) -> list[dict[str, Any]]:
    """Pick a deterministic stratified pilot set (T1 Simple / T2 Medium / T3 Hard) from real audited boards."""
    data = json.loads(audit_json.read_text(encoding="utf-8"))
    recs = [r for r in data["records"] if r.get("routable_ready")]

    selected: list[dict[str, Any]] = []
    seen_ids: set[str] = set()

    def add_board(rec: dict[str, Any], label: str, spec: dict[str, Any] | None = None) -> None:
        if rec["sample_id"] in seen_ids:
            return
        seen_ids.add(rec["sample_id"])
        selected.append({
            "task_id": label,
            "task_version": "task-v0.1.0",
            "source": rec["source"],
            "tier": rec["complexity_tier"],
            "copper_layers": rec["copper_layers"],
            "footprint_count": rec["footprint_count"],
            "routable_net_count": rec["routable_net_count"],
            "pad_count": rec["pad_count"],
            "area_cm2": rec["area_cm2"],
            "orig_pcb_path": rec["pcb_path"],
            "electrical_spec": spec,
        })

    # 1. Include up to two routable PCBWorld fixtures (T1)
    fixtures = [
        r for r in recs if r["source"] == "PCBWorld-Fixture"
        and ("simple_routing" in r["sample_id"] or "crossover" in r["sample_id"])
    ]
    for r in sorted(fixtures, key=lambda x: x["routable_net_count"])[:2]:
        add_board(r, f"canon_fix_{r['sample_id']}", None)

    # 2. Pick real PCBench/PCBWorld boards across T1, T2, T3 (sorted by routable nets for determinism)
    pc_recs = [r for r in recs if r["source"] == "PCBench/PCBWorld"]
    for tier, quota in [("T1_Simple", 2), ("T2_Medium", 2), ("T3_Hard", 2)]:
        cand = sorted([r for r in pc_recs if r["complexity_tier"] == tier], key=lambda x: (x["routable_net_count"], x["pad_count"]))
        for r in cand[:quota]:
            add_board(r, f"real_pcbench_{tier.lower()}_{r['sample_id'][:28]}", None)

    # 3. Pick real open-schematics boards (T1/T2)
    os_recs = [r for r in recs if r["source"] == "open-schematics" and r["complexity_tier"] in ("T1_Simple", "T2_Medium")]
    for r in sorted(os_recs, key=lambda x: (x["routable_net_count"], x["pad_count"]))[:2]:
        add_board(r, f"real_opensch_{r['complexity_tier'].lower()}_{r['sample_id'][:24]}", None)

    return selected


def failure_stage(status: str) -> str:
    if status == "TIMEOUT":
        return "router_timeout"
    if status in {"OK", "DRC_FAIL"}:
        return "L2_drc"
    return "router_error"


def compute_main_leaderboard_score_flips(
    prev_results_path: Path,
    per_board_results: list[dict[str, Any]],
) -> int | None:
    """Dynamically count main-leaderboard (drc_passed, joint_passed) verdict flips vs prior D2 JSON."""
    if not prev_results_path.is_file():
        return None
    try:
        prev = json.loads(prev_results_path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if not isinstance(prev, dict) or not isinstance(prev.get("per_board"), list):
        return None
    prev_by_task = {
        row["board"]["task_id"]: row
        for row in prev["per_board"]
        if isinstance(row, dict) and isinstance(row.get("board"), dict) and "task_id" in row["board"]
    }
    flips = 0
    for row in per_board_results:
        tid = row["board"]["task_id"]
        prior = prev_by_task.get(tid)
        if prior is None:
            continue
        for jkey in ("freerouting_judge", "kct_judge"):
            cur_j = row.get(jkey) or {}
            prv_j = prior.get(jkey) or {}
            if (cur_j.get("drc_passed"), cur_j.get("joint_passed")) != (
                prv_j.get("drc_passed"),
                prv_j.get("joint_passed"),
            ):
                flips += 1
    return flips


def main(*, fetch_inputs: bool = False, output_json: Path | None = None, work_dir: Path | None = None) -> None:
    t0 = time.perf_counter()
    default_json = (RESULTS_DIR / "02_router_ceiling.json").resolve()
    target_json = Path(output_json).resolve() if output_json is not None else default_json
    is_redirected = (target_json != default_json)
    assert_historical_ledger_immutable(
        target_json,
        JUDGE_VERSION,
        alternative_hint="Pass --output-json data/samples/repro_runs/02_router_ceiling.json to preserve the historical v0.2.x ledger.",
    )
    active_work_dir = Path(work_dir).resolve() if work_dir is not None else (
        target_json.parent / f"{target_json.stem}_work" if is_redirected else WORK_DIR
    )
    audit_path = RESULTS_DIR / "01_data_funnel_audit.json"
    if not audit_path.is_file():
        raise SystemExit("Restore results/01_data_funnel_audit.json from the pilot snapshot.")
    boards = select_benchmark_boards(audit_path)
    try:
        check_cohort(boards)
        prepare_inputs(ROOT, fetch=fetch_inputs)
    except ValueError as exc:
        raise SystemExit(str(exc)) from exc
    require_routers()
    if not is_redirected:
        init_rsi_store()
    active_work_dir.mkdir(parents=True, exist_ok=True)
    target_json.parent.mkdir(parents=True, exist_ok=True)
    if not is_redirected:
        REPORTS_DIR.mkdir(parents=True, exist_ok=True)

    print(f"Selected {len(boards)} stratified boards for Traditional Router Baseline (60 s budget):")
    for b in boards:
        print(f"  - {b['task_id']} [{b['tier']}] {b['copper_layers']}L, {b['footprint_count']} fp, {b['routable_net_count']} nets, {b['pad_count']} pads")

    per_board_results = []
    fr_verdicts = []
    kct_verdicts = []

    for b in boards:
        tid = b["task_id"]
        bdir = active_work_dir / tid
        bdir.mkdir(parents=True, exist_ok=True)
        orig_pcb = ROOT / b["orig_pcb_path"]
        unrouted_pcb = bdir / f"{tid}_unrouted.kicad_pcb"
        # Clean stale sibling rules/projects next to stripped input to prevent cache pollution
        for ext in (".kicad_dru", ".kicad_pro"):
            unrouted_pcb.with_suffix(ext).unlink(missing_ok=True)

        if not is_redirected:
            register_task({
                "task_id": tid,
                "task_version": b["task_version"],
                "track": "canonical_baseline_router_ceiling",
                "source": b["source"],
                "difficulty_tier": b["tier"],
                "copper_layers": b["copper_layers"],
                "routable_net_count": b["routable_net_count"],
                "has_electrical_spec": b["electrical_spec"] is not None,
            })

        print(f"\n=== Board: {tid} ({b['tier']}, {b['copper_layers']}L, {b['routable_net_count']} nets) ===")
        st = strip_tracks_for_routing(orig_pcb, unrouted_pcb)
        if not st["ok"]:
            raise SystemExit(f"D2 stopped at {tid}: strip_tracks failed. Previous results retained. {st['stderr']}")

        # P1-R2 FIX: Extract immutable reference netlist/footprint/pad manifest BEFORE routing!
        ref_manifest = extract_reference_manifest(unrouted_pcb)
        (bdir / f"{tid}_ref_manifest.json").write_text(json.dumps(ref_manifest, indent=2), encoding="utf-8")

        # 1. Freerouting CLI v2.6.0
        print("  -> Running Freerouting v2.6.0...")
        fr_res = run_freerouting(unrouted_pcb, bdir / "freerouting", max_passes=15, timeout_s=60, threads=4)
        fr_verdict = None
        if fr_res.get("routed_pcb"):
            fr_verdict = evaluate_board(
                Path(fr_res["routed_pcb"]), task_id=tid, task_version=b["task_version"],
                electrical_spec=b["electrical_spec"], reference_manifest=ref_manifest,
            )
            fr_verdicts.append(fr_verdict)
        else:
            fr_verdict = {"task_id": tid, "kicad_raw_drc_passed": False, "drc_passed": False, "electrical_passed": False, "joint_passed": False, "efdp_case": False}
            fr_verdicts.append(fr_verdict)
        print(f"     Freerouting: status={fr_res['status']} clean={fr_res.get('drc_clean')} err={fr_res.get('drc_errors')} unconn={fr_res.get('drc_unconnected')} time={fr_res.get('route_elapsed_s')}s")

        if not is_redirected and not fr_verdict["drc_passed"]:
            ingest_failure_case(
                task_id=tid, task_version=b["task_version"], solver_id=f"freerouting_{FREEROUTING_VERSION}",
                track="router_ceiling", failure_stage=failure_stage(fr_res["status"]),
                drc_passed=False, electrical_passed=fr_verdict.get("electrical_passed"),
                root_cause_codes=[f"FR_{fr_res['status']}", f"DRC_ERR_{fr_res.get('drc_errors')}", f"UNCONN_{fr_res.get('drc_unconnected')}"],
                diagnostic_summary=f"Freerouting failed on {tid} ({b['tier']}): status={fr_res['status']} err={fr_res.get('drc_errors')} unconn={fr_res.get('drc_unconnected')}",
                board_path=str(fr_res.get("routed_pcb") or unrouted_pcb),
                repro_command="python scripts/02_router_ceiling.py",
                failure_origin="real_board_router",
                proposed_difficulty_tier=b["tier"],
            )

        # 2. kicad-tools (`kct route --strategy negotiated`)
        print("  -> Running kct route (negotiated)...")
        kct_res = run_kct_router(unrouted_pcb, bdir / "kct", strategy="negotiated", timeout_s=60)
        kct_verdict = None
        if kct_res.get("routed_pcb"):
            kct_verdict = evaluate_board(
                Path(kct_res["routed_pcb"]), task_id=tid, task_version=b["task_version"],
                electrical_spec=b["electrical_spec"], reference_manifest=ref_manifest,
            )
            kct_verdicts.append(kct_verdict)
        else:
            kct_verdict = {"task_id": tid, "kicad_raw_drc_passed": False, "drc_passed": False, "electrical_passed": False, "joint_passed": False, "efdp_case": False}
            kct_verdicts.append(kct_verdict)
        print(f"     kct: status={kct_res['status']} clean={kct_res.get('drc_clean')} err={kct_res.get('drc_errors')} unconn={kct_res.get('drc_unconnected')} time={kct_res.get('route_elapsed_s')}s")

        if not is_redirected and not kct_verdict["drc_passed"]:
            ingest_failure_case(
                task_id=tid, task_version=b["task_version"], solver_id=f"kct_{KCT_VERSION}",
                track="router_ceiling", failure_stage=failure_stage(kct_res["status"]),
                drc_passed=False, electrical_passed=kct_verdict.get("electrical_passed"),
                root_cause_codes=[f"KCT_{kct_res['status']}", f"DRC_ERR_{kct_res.get('drc_errors')}", f"UNCONN_{kct_res.get('drc_unconnected')}"],
                diagnostic_summary=f"kct failed on {tid} ({b['tier']}): status={kct_res['status']} err={kct_res.get('drc_errors')} unconn={kct_res.get('drc_unconnected')}",
                board_path=str(kct_res.get("routed_pcb") or unrouted_pcb),
                repro_command="python scripts/02_router_ceiling.py",
                failure_origin="real_board_router",
                proposed_difficulty_tier=b["tier"],
            )

        for run in (fr_res, kct_res):
            if run.get("routed_pcb"):
                run["routed_pcb"] = Path(run["routed_pcb"]).relative_to(ROOT).as_posix()
        per_board_results.append({
            "board": {k: v for k, v in b.items() if k != "electrical_spec"},
            "fab_tier": (fr_verdict.get("fab_tier") or {}).get("tier", "economy"),
            "freerouting": fr_res,
            "kct_negotiated": kct_res,
            "freerouting_judge": {
                "fab_tier": (fr_verdict.get("fab_tier") or {}).get("tier", "economy"),
                "layers": fr_verdict.get("layers"),
                "drc_passed": fr_verdict["drc_passed"],
                "joint_passed": fr_verdict["joint_passed"],
                "cost_usd": (fr_verdict.get("cost_frozen_bom") or {}).get("total_estimated_usd"),
            },
            "kct_judge": {
                "fab_tier": (kct_verdict.get("fab_tier") or {}).get("tier", "economy"),
                "layers": kct_verdict.get("layers"),
                "drc_passed": kct_verdict["drc_passed"],
                "joint_passed": kct_verdict["joint_passed"],
                "cost_usd": (kct_verdict.get("cost_frozen_bom") or {}).get("total_estimated_usd"),
            },
        })

    check_cohort([row["board"] for row in per_board_results])

    # Aggregate by router & tier
    def _agg(key: str) -> dict[str, Any]:
        n = len(per_board_results)
        clean = sum(1 for r in per_board_results if r[key].get("drc_clean"))
        zero_unconn = sum(1 for r in per_board_results if r[key].get("drc_unconnected") == 0)
        times = [r[key].get("route_elapsed_s", 0.0) for r in per_board_results if r[key].get("route_elapsed_s") is not None]
        by_tier: dict[str, dict[str, int]] = {}
        for r in per_board_results:
            t = r["board"]["tier"]
            by_tier.setdefault(t, {"n": 0, "drc_clean": 0, "zero_unconn": 0})
            by_tier[t]["n"] += 1
            if r[key].get("drc_clean"):
                by_tier[t]["drc_clean"] += 1
            if r[key].get("drc_unconnected") == 0:
                by_tier[t]["zero_unconn"] += 1
        return {
            "n_boards": n,
            "drc_clean_count": clean,
            "drc_clean_rate": round(clean / max(1, n), 4),
            "zero_unconnected_count": zero_unconn,
            "zero_unconnected_rate": round(zero_unconn / max(1, n), 4),
            "mean_route_time_s": round(sum(times) / max(1, len(times)), 3),
            "by_tier": by_tier,
        }

    score_flips = compute_main_leaderboard_score_flips(RESULTS_DIR / "02_router_ceiling.json", per_board_results)
    summary = {
        "bench_version": BENCH_VERSION,
        "judge_version": JUDGE_VERSION,
        "bom_snapshot_version": BOM_SNAPSHOT_VERSION,
        "kicad_version": KICAD_VERSION_PIN,
        "fab_tier": "economy",
        "reevaluation": {
            "judge_version": JUDGE_VERSION,
            "bom_snapshot_version": BOM_SNAPSHOT_VERSION,
            "fab_tier": "economy",
            "main_leaderboard_score_flips": score_flips,
        },
        "timeout_budget_s": 60,
        "elapsed_s": round(time.perf_counter() - t0, 2),
        "routers": {
            "freerouting": {**_agg("freerouting"), "version": FREEROUTING_VERSION, "meta_metrics": aggregate_meta_metrics(fr_verdicts)},
            "kct_negotiated": {**_agg("kct_negotiated"), "version": KCT_VERSION, "meta_metrics": aggregate_meta_metrics(kct_verdicts)},
            "kicad_pns_headless": {
                "status": "NOT_EXPOSED_IN_STOCK_KICAD_CLI",
                "explanation": (
                    "Stock KiCad 9.0.9 (kicad-cli + pcbnew Python) does not expose headless Push-and-Shove (PnS) auto-routing; "
                    "PnS is an interactive GUI tool (PNS::ROUTER). Headless PnS requires building LGAI-Research/PCBWorld-Engine (GPLv3 C++ KiCad fork)."
                ),
                "external_literature_reference_not_rerun": {
                    "source": "PCBWorld (arXiv:2607.05915, Table 3, D3-A 99 small PCBench boards)",
                    "freerouting_cp": 0.80,
                    "krt_cp": 0.74,
                    "ppo_pns_agent_cp": 0.86,
                    "gpt54_pns_agent_cp": 0.65,
                },
            },
        },
        "per_board": per_board_results,
    }

    # Write Markdown Report
    fr_agg = summary["routers"]["freerouting"]
    kct_agg = summary["routers"]["kct_negotiated"]
    rows_md = []
    for r in per_board_results:
        b = r["board"]
        fr = r["freerouting"]
        kc = r["kct_negotiated"]
        rows_md.append(
            f"| `{b['task_id']}` | `{b['tier']}` | {b['copper_layers']}L / {b['routable_net_count']} nets | "
            f"{'PASS' if fr.get('drc_clean') else 'FAIL'} (err={fr.get('drc_errors')}, unconn={fr.get('drc_unconnected')}, {fr.get('route_elapsed_s')}s) | "
            f"{'PASS' if kc.get('drc_clean') else 'FAIL'} (err={kc.get('drc_errors')}, unconn={kc.get('drc_unconnected')}, {kc.get('route_elapsed_s')}s) |"
        )

    md = f"""# Deliverable 2: Traditional Router Baseline Report (60 s Budget)

- **Bench Version**: `{BENCH_VERSION}` | **KiCad DRC Pin**: `{KICAD_VERSION_PIN}` | **Per-Board Timeout Budget**: `60 s` | **Total Runtime**: {summary['elapsed_s']} s
- **Evaluation Protocol**: {len(per_board_results)} stratified real open-source and fixture boards. Existing tracks/vias are stripped via `pcbnew`, an immutable `reference_manifest` is extracted prior to routing, each router routes from scratch under a **60 s per-board timeout budget**, and outputs are judged by containerized KiCad 9.0.9 DRC + Electrical Judge `{JUDGE_VERSION}`.

D2 requires every board in [the pinned pilot](../data/router_inputs_v0.json). Missing or changed inputs stop the run. Router failures and timeouts stay in the denominator. Connectivity and DRC columns describe the output board. A fresh board from a nonzero `kct` exit is labeled `PARTIAL_NONZERO_EXIT` and inspected separately.

## 1. Aggregate 60 s Budget Baseline Summary (Small Sample, n={len(per_board_results)})

| Traditional Router | Version | 100% Connectivity (0 Unconn) | KiCad 9 DRC Clean | Mean Route Time | Joint Pass Rate Interval (Unannotated Specs) |
|---|---|---:|---:|---:|---|
| **Freerouting CLI** | `v{FREEROUTING_VERSION}` | {fr_agg['zero_unconnected_count']}/{fr_agg['n_boards']} ({fr_agg['zero_unconnected_rate']*100:.1f}%) | **{fr_agg['drc_clean_count']}/{fr_agg['n_boards']} ({fr_agg['drc_clean_rate']*100:.1f}%)** | {fr_agg['mean_route_time_s']} s | `{fr_agg['meta_metrics']['joint_pass_rate_interval']}` |
| **kicad-tools (`kct route`)** | `v{KCT_VERSION}` (`negotiated`) | {kct_agg['zero_unconnected_count']}/{kct_agg['n_boards']} ({kct_agg['zero_unconnected_rate']*100:.1f}%) | **{kct_agg['drc_clean_count']}/{kct_agg['n_boards']} ({kct_agg['drc_clean_rate']*100:.1f}%)** | {kct_agg['mean_route_time_s']} s | `{kct_agg['meta_metrics']['joint_pass_rate_interval']}` |
| **KiCad PnS (Headless)** | Stock KiCad `9.0.9` | N/A (not exposed headlessly) | N/A | N/A | Requires building `PCBWorld-Engine` (GPLv3 C++ fork) |

> **Headless KiCad PnS Blocker**: Stock KiCad 9.0.9 (`kicad-cli` + `pcbnew` Python API) does **not** expose headless Push-and-Shove (PnS) autorouting (`PNS::ROUTER` resides in the interactive GUI tool layer). Running KiCad PnS headlessly requires compiling LG AI Research's `PCBWorld-Engine` (GPLv3 C++ fork). External literature reference (*not locally re-run*, from PCBWorld arXiv:2607.05915 Table 3, D3-A 99 small boards): Freerouting CP=0.80, KRT CP=0.74, PPO+PnS CP=0.86, GPT-5.4+PnS CP=0.65.

## 2. Breakdown by Complexity Tier

- **Freerouting CLI**: `{json.dumps(fr_agg['by_tier'])}`
- **kicad-tools (`kct`)**: `{json.dumps(kct_agg['by_tier'])}`

## 3. Per-Board Empirical Results

| Task ID | Tier | Board Spec (Layers / Nets) | Freerouting v{FREEROUTING_VERSION} | kct v{KCT_VERSION} (`negotiated`) |
|---|---|---|---|---|
{chr(10).join(rows_md)}

## 4. Key Engineering Findings (Scoped to n={len(per_board_results)} Pilot)

1. **Pilot sizing & 60 s budget caveat**: This {len(per_board_results)}-board run under a fixed **60 s per-board timeout budget** is a feasibility baseline only—not a global upper bound for traditional autorouters across arbitrary boards or longer compute budgets. Within this sample, Freerouting achieved {fr_agg['zero_unconnected_count']}/{fr_agg['n_boards']} full connectivity ({fr_agg['mean_route_time_s']} s mean) vs `kct` {kct_agg['zero_unconnected_count']}/{kct_agg['n_boards']}, indicating `kct` is currently better suited as an analysis/tooling utility than as a high-complexity autorouter baseline.
2. **Pre-existing footprint DRC noise on raw open-source boards**: Several sampled PCBench (`processed`/`raw`) and `open-schematics` boards carry pre-existing footprint/clearance DRC errors unrelated to routing; formal Canonical Suite tasks must verify DRC=0 reference baselines prior to inclusion.
3. **Immutable netlist parity & interval reporting enforced**: Every D2 board is verified against its pre-routing `reference_manifest`. Because these raw open-source boards lack electrical specs, Electrical Judge reports `L3=INDETERMINATE` and bounds joint pass rate as `[0.0, hard_gate_pass_rate]`.
"""
    # Complete all evaluation and rendering before replacing the previous reports.
    payload = json.dumps(summary, indent=2, ensure_ascii=False)
    target_json.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=target_json.parent) as staging:
        results = Path(staging) / target_json.name
        report = Path(staging) / "02_router_ceiling.md"
        results.write_text(payload, encoding="utf-8")
        report.write_text(md, encoding="utf-8")
        if not is_redirected:
            report.replace(REPORTS_DIR / report.name)
        results.replace(target_json)
    print("\n=== Deliverable 2 Complete ===")
    print("Freerouting:", fr_agg["drc_clean_count"], "/", fr_agg["n_boards"], "clean | kct:", kct_agg["drc_clean_count"], "/", kct_agg["n_boards"], "clean")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fetch-inputs", action="store_true",
                        help="Download missing third-party boards and verify their SHA-256 before routing.")
    parser.add_argument("--output-json", default=None,
                        help="Output JSON path (required when current JUDGE_VERSION differs from frozen results/02_router_ceiling.json).")
    parser.add_argument("--work-dir", default=None,
                        help="Isolated working directory for stripped/routed boards (defaults next to --output-json when redirected).")
    ns = parser.parse_args()
    main(
        fetch_inputs=ns.fetch_inputs,
        output_json=Path(ns.output_json) if ns.output_json else None,
        work_dir=Path(ns.work_dir) if ns.work_dir else None,
    )
