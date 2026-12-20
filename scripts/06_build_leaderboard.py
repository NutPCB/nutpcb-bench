#!/usr/bin/env python3
"""Deliverable 6: Build Static GitHub Pages Leaderboard MVP (`docs/`).

Strictly static display (HTML/CSS/JS + data.json). Holds NO secrets, NO API keys,
and NO hidden test cases. Sealed evaluation is future work.
Explicitly displays UNSEALED PUBLIC PREVIEW banner, Joint Pass Rate (with intervals),
independent Meta-Audit EFDP layer, Showcase Track (non-scored), Frozen BOM version,
and RSI v0 task/judge versioning & failure-pool index (human gate required).
"""
from __future__ import annotations

import json
import shutil
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from openpcb.bom_snapshot import load_frozen_bom_snapshot
from openpcb.router_inputs import check_cohort
from openpcb.versions import (
    BENCH_VERSION,
    BOM_SNAPSHOT_VERSION,
    FREEROUTING_VERSION,
    JUDGE_VERSION,
    KCT_VERSION,
    KICAD_IMAGE,
    KICAD_VERSION_PIN,
    MAX_MAIN_LEADERBOARD_LAYERS,
    RSI_POLICY,
    SCHEMA_VERSION,
    VERIFICATION_STATUS,
)

RESULTS_DIR = ROOT / "results"
RSI_DIR = ROOT / "rsi"
DOCS_DIR = ROOT / "docs"


def load_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def load_jsonl(path: Path) -> list[dict[str, Any]]:
    if not path.exists():
        return []
    out = []
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line:
            out.append(json.loads(line))
    return out


def build_data_payload() -> dict[str, Any]:
    r_funnel = load_json(RESULTS_DIR / "01_data_funnel_audit.json")
    r_router = load_json(RESULTS_DIR / "02_router_ceiling.json")
    boards = [row["board"] for row in r_router["per_board"]]
    check_cohort(boards)
    for solver in ("freerouting", "kct_negotiated"):
        summary = r_router["routers"][solver]
        if summary["n_boards"] != len(boards) or summary["meta_metrics"].get("n_tasks") != len(boards):
            raise ValueError(f"Inconsistent D2 sample count for {solver}. Re-run D2 before building the site.")
    r_judge = load_json(RESULTS_DIR / "03_judge_validation.json")
    r_sig = load_json(RESULTS_DIR / "04_signature_counterfactual.json")
    sig_v030_path = RESULTS_DIR / "04_signature_counterfactual_v030.json"
    r_sig_v030 = load_json(sig_v030_path) if sig_v030_path.exists() else None
    llm_ds_path = RESULTS_DIR / "04b_llm_agent_deepseek.json"
    r_llm_ds = load_json(llm_ds_path) if llm_ds_path.exists() else None
    human_oracles_path = ROOT / "data" / "human_oracles" / "sources.json"
    r_human_oracles = load_json(human_oracles_path) if human_oracles_path.exists() else None
    r_maze = load_json(RESULTS_DIR / "05_showcase_maze.json")

    task_reg = load_json(RSI_DIR / "task_registry.json")
    judge_audit = load_json(RSI_DIR / "judge_audit_log.json")
    failure_pool = load_jsonl(RSI_DIR / "failure_pool.jsonl")

    bom_snap = load_frozen_bom_snapshot()
    default_fab_tier = bom_snap.get("default_fab_tier", "economy")
    fab_tiers = bom_snap.get("fab_tiers", {})
    pricing_disclaimer = bom_snap.get(
        "pricing_disclaimer",
        "The +$12 fine-tier surcharge is an illustrative benchmark cost assumption. "
        "It is not a verified manufacturer quotation. Fabrication yield tradeoffs are qualitative "
        "and have not been experimentally calibrated.",
    )

    def _tier_badge(tier_name: str) -> str:
        t = fab_tiers.get(tier_name)
        if not t:
            return tier_name
        return f"{tier_name} (≥{float(t['min_drill_mm']):.2f} mm)"

    def _cohort_tier(tier_list: list[str]) -> tuple[str, str]:
        uniq = sorted({t for t in tier_list if t})
        if not uniq:
            return "unrecorded", "unrecorded"
        if len(uniq) == 1:
            return uniq[0], _tier_badge(uniq[0])
        return "mixed", "mixed (" + "/".join(uniq) + ")"

    d2_boards_meta = []
    for row in r_router["per_board"]:
        row_tier = (
            row.get("fab_tier")
            or (row.get("freerouting_judge") or {}).get("fab_tier")
            or (row.get("board") or {}).get("fab_tier")
            or default_fab_tier
        )
        d2_boards_meta.append({
            "task_id": row["board"]["task_id"],
            "tier": row["board"]["tier"],
            "copper_layers": row["board"]["copper_layers"],
            "routable_net_count": row["board"]["routable_net_count"],
            "fab_tier": row_tier,
            "fab_tier_badge": _tier_badge(row_tier),
        })
    d2_cohort_tier, d2_cohort_badge = _cohort_tier([b["fab_tier"] for b in d2_boards_meta])

    llm_ds_by_sid = {s["scenario_id"]: s for s in (r_llm_ds or {}).get("scenarios", [])}
    sig_scenarios = []
    for sc in r_sig["scenarios"]:
        sc_tier = (
            sc.get("fab_tier")
            or (sc.get("physics_oracle") or {}).get("fab_tier")
            or default_fab_tier
        )
        merged_sc = {**sc, "fab_tier": sc_tier, "fab_tier_badge": _tier_badge(sc_tier)}
        if sc["scenario_id"] in llm_ds_by_sid:
            merged_sc["pcbrouteagent_deepseek"] = llm_ds_by_sid[sc["scenario_id"]]
        sig_scenarios.append(merged_sc)
    sig_cohort_tier, sig_cohort_badge = _cohort_tier([sc["fab_tier"] for sc in sig_scenarios])

    maze_tier = (
        r_maze.get("fab_tier")
        or (r_maze.get("verifications", {}).get("valid_board") or {}).get("fab_tier")
        or default_fab_tier
    )
    maze_badge = _tier_badge(maze_tier)

    # Assemble Main Leaderboard Entries (strictly from real measured runs — NEVER fabricated)
    fr_r = r_router["routers"]["freerouting"]
    kct_r = r_router["routers"]["kct_negotiated"]
    sig_agg = r_sig["aggregate"]

    fr_mm = fr_r["meta_metrics"]
    fr_efdp = fr_mm["meta_audit_efdp"]
    kct_mm = kct_r["meta_metrics"]
    kct_efdp = kct_mm["meta_audit_efdp"]

    leaderboard_canonical = [
        {
            "solver": f"Freerouting CLI v{FREEROUTING_VERSION}",
            "category": "Traditional Autorouter",
            "track": "Canonical Baseline (Real+Fixture, 60 s Budget)",
            "fab_tier": d2_cohort_tier,
            "fab_tier_badge": d2_cohort_badge,
            "tasks_n": fr_r["n_boards"],
            "zero_unconn_count": fr_r.get("zero_unconnected_count", round(fr_r["zero_unconnected_rate"] * fr_r["n_boards"])),
            "zero_unconn_rate": fr_r["zero_unconnected_rate"],
            "drc_clean_count": fr_r.get("drc_clean_count", round(fr_r["drc_clean_rate"] * fr_r["n_boards"])),
            "drc_pass_rate": fr_r["drc_clean_rate"],
            "hard_gate_pass_count": fr_mm["hard_gate_pass_count"],
            "efdp_failures_n": fr_efdp["efdp_failures_n"],
            "efdp_indeterminate_n": fr_efdp["efdp_indeterminate_n"],
            "efdp_rate_interval": fr_efdp["efdp_rate_interval"],
            "joint_pass_interval": fr_mm["joint_pass_rate_interval"],
            "mean_latency_s": fr_r["mean_route_time_s"],
            "api_tokens_used": 0,
            "verification": "UNSEALED (Local Container Repro)",
            "repro_cmd": ".venv/bin/python scripts/02_router_ceiling.py --fetch-inputs --output-json data/samples/repro_runs/02_router_ceiling.json",
        },
        {
            "solver": f"kicad-tools kct v{KCT_VERSION} (negotiated)",
            "category": "Traditional Autorouter",
            "track": "Canonical Baseline (Real+Fixture, 60 s Budget)",
            "fab_tier": d2_cohort_tier,
            "fab_tier_badge": d2_cohort_badge,
            "tasks_n": kct_r["n_boards"],
            "zero_unconn_count": kct_r.get("zero_unconnected_count", round(kct_r["zero_unconnected_rate"] * kct_r["n_boards"])),
            "zero_unconn_rate": kct_r["zero_unconnected_rate"],
            "drc_clean_count": kct_r.get("drc_clean_count", round(kct_r["drc_clean_rate"] * kct_r["n_boards"])),
            "drc_pass_rate": kct_r["drc_clean_rate"],
            "hard_gate_pass_count": kct_mm["hard_gate_pass_count"],
            "efdp_failures_n": kct_efdp["efdp_failures_n"],
            "efdp_indeterminate_n": kct_efdp["efdp_indeterminate_n"],
            "efdp_rate_interval": kct_efdp["efdp_rate_interval"],
            "joint_pass_interval": kct_mm["joint_pass_rate_interval"],
            "mean_latency_s": kct_r["mean_route_time_s"],
            "api_tokens_used": 0,
            "verification": "UNSEALED (Local Container Repro)",
            "repro_cmd": ".venv/bin/python scripts/02_router_ceiling.py --fetch-inputs --output-json data/samples/repro_runs/02_router_ceiling.json",
        },
    ]

    leaderboard_signature = []
    for key, label, cat in [
        ("physics_oracle", "Physics-Repaired Reference Oracle", "Reference Upper Bound"),
        ("freerouting", f"Freerouting CLI v{FREEROUTING_VERSION} (Geometry-Only)", "Traditional Autorouter"),
        ("naive_unadapted", "Unadapted Nominal Layout (DRC-Only Baseline)", "Static Baseline"),
        ("kct_negotiated", f"kicad-tools kct v{KCT_VERSION} (Geometry-Only)", "Traditional Autorouter"),
    ]:
        a = sig_agg[key]
        efdp_info = a["meta_audit_efdp"]
        leaderboard_signature.append({
            "solver": label,
            "category": cat,
            "fab_tier": sig_cohort_tier,
            "fab_tier_badge": sig_cohort_badge,
            "tasks_n": a["n_tasks"],
            "drc_pass_rate": a["drc_pass_rate"],
            "joint_pass_definite": a["joint_pass_definite"],
            "joint_pass_interval": a["joint_pass_rate_interval"],
            "efdp_audit_rate_interval": efdp_info["efdp_rate_interval"],
            "efdp_audit_counts": f"{efdp_info['efdp_failures_n']}/{efdp_info['drc_passed_n']}",
            "api_tokens_used": 0,
            "api_cost_offpeak_usd": 0.0,
            "api_cost_display": "0 ($0)",
            "verification": "UNSEALED (Local Container Repro)",
            "repro_cmd": ".venv/bin/python scripts/04_signature_counterfactual_v030.py",
        })

    if r_llm_ds is not None:
        a_llm = r_llm_ds["aggregate"]
        efdp_llm = a_llm["meta_audit_efdp"]
        tok = r_llm_ds["token_and_cost_totals"]
        llm_tier = r_llm_ds.get("fab_tier", default_fab_tier)
        leaderboard_signature.insert(2, {
            "solver": r_llm_ds["solver"]["display_name"],
            "category": r_llm_ds["solver"]["category"],
            "fab_tier": llm_tier,
            "fab_tier_badge": _tier_badge(llm_tier),
            "tasks_n": a_llm["n_tasks"],
            "drc_pass_rate": a_llm["drc_pass_rate"],
            "joint_pass_definite": a_llm["joint_pass_definite"],
            "joint_pass_interval": a_llm["joint_pass_rate_interval"],
            "efdp_audit_rate_interval": efdp_llm["efdp_rate_interval"],
            "efdp_audit_counts": f"{efdp_llm['efdp_failures_n']}/{efdp_llm['drc_passed_n']}",
            "api_tokens_used": tok["total_tokens"],
            "api_cost_offpeak_usd": tok["est_cost_offpeak_usd"],
            "api_cost_peak_usd": tok["est_cost_peak_usd"],
            "api_cost_display": f"{tok['total_tokens']:,} (${tok['est_cost_offpeak_usd']:.3f} off-peak)",
            "config_disclosure": (
                "deepseek-flash (thinking=disabled, max_tokens=8192, repair=4); "
                "wrapper executor_calls=640 (paper bench default); CF0/CF3 failed global plan validation (unrouted)."
            ),
            "verification": "UNSEALED (Isolated Docker + DeepSeek API)",
            "repro_cmd": "results/04b_llm_agent_deepseek.json (PCBRouteAgent Docker)",
        })

    return {
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "meta": {
            "bench_version": BENCH_VERSION,
            "judge_version": JUDGE_VERSION,
            "schema_version": SCHEMA_VERSION,
            "bom_snapshot_version": BOM_SNAPSHOT_VERSION,
            "default_fab_tier": default_fab_tier,
            "fab_tiers": fab_tiers,
            "pricing_disclaimer": pricing_disclaimer,
            "result_provenance": {
                "d2_router_baseline": {
                    "collected_bench_version": r_router.get("bench_version"),
                    "collected_judge_version": r_router.get("judge_version"),
                    "reevaluated_judge_version": (r_router.get("reevaluation") or {}).get("judge_version", r_router.get("judge_version")),
                    "fab_tier": d2_cohort_tier,
                },
                "d3_judge_validation": {
                    "collected_bench_version": r_judge.get("bench_version"),
                    "collected_judge_version": r_judge.get("judge_version"),
                    "reevaluated_judge_version": r_judge.get("judge_version"),
                    "fab_tier": default_fab_tier,
                },
                "d4_signature_counterfactual": {
                    "collected_bench_version": r_sig.get("bench_version"),
                    "collected_judge_version": r_sig.get("judge_version"),
                    "reevaluated_judge_version": (r_sig.get("reevaluation") or {}).get("judge_version", r_sig.get("judge_version")),
                    "fab_tier": sig_cohort_tier,
                },
                "d4b_llm_agent_deepseek": {
                    "collected_bench_version": r_llm_ds.get("bench_version") if r_llm_ds else None,
                    "collected_judge_version": r_llm_ds.get("judge_version") if r_llm_ds else None,
                    "reevaluated_judge_version": r_llm_ds.get("judge_version") if r_llm_ds else None,
                    "fab_tier": r_llm_ds.get("fab_tier") if r_llm_ds else None,
                },
                "d5_showcase_maze": {
                    "collected_bench_version": r_maze.get("bench_version"),
                    "collected_judge_version": r_maze.get("judge_version"),
                    "reevaluated_judge_version": (r_maze.get("reevaluation") or {}).get("judge_version", r_maze.get("judge_version")),
                    "fab_tier": maze_tier,
                },
            },
            "kicad_image": KICAD_IMAGE,
            "kicad_version_pin": KICAD_VERSION_PIN,
            "freerouting_version": FREEROUTING_VERSION,
            "kct_version": KCT_VERSION,
            "d2_budget_s": 60,
            "d4_budget_s": 45,
            "git_ref": "main",
            "max_main_leaderboard_layers": MAX_MAIN_LEADERBOARD_LAYERS,
            "verification_status": VERIFICATION_STATUS,
            "rsi_policy": RSI_POLICY,
        },
        "data_funnel": {
            "funnels": r_funnel["funnels"],
            "pcbworld_population": r_funnel["pcbworld_population_stats"],
            "upstream_license_audit": r_funnel["open_schematics_upstream_license_audit"],
        },
        "judge_validation": r_judge["summary"],
        "leaderboard_canonical": leaderboard_canonical,
        "leaderboard_signature": leaderboard_signature,
        "canonical_boards": d2_boards_meta,
        "signature_scenarios": sig_scenarios,
        "signature_v030_clean_baseline": r_sig_v030,
        "v0_3_0_historical_reevaluation": {
            "d2_router_ceiling": r_router.get("v0_3_0_reevaluation"),
            "d4_signature_counterfactual": r_sig.get("v0_3_0_historical_reevaluation"),
            "d4b_llm_agent_deepseek": r_llm_ds.get("v0_3_0_historical_reevaluation") if r_llm_ds else None,
        },
        "human_oracles": r_human_oracles,
        "llm_agent_pilot": r_llm_ds,
        "showcase_maze": {**r_maze, "fab_tier": maze_tier, "fab_tier_badge": maze_badge},
        "rsi": {
            "task_count": len(task_reg.get("tasks", [])),
            "tasks": task_reg.get("tasks", []),
            "failure_pool_count": len(failure_pool),
            "failure_pool_sample": failure_pool[:15],
            "historical_router_sample": [c for c in failure_pool if c.get("track") == "router_ceiling"][:3],
            "judge_audit_history": judge_audit.get("audit_history", []),
        },
        "reproducibility_index": [
            {"deliverable": "D1: Data Funnel Audit", "script": "scripts/01_data_funnel_audit.py", "report": "reports/01_data_funnel_audit.md", "json": "results/01_data_funnel_audit.json"},
            {"deliverable": "D2: Traditional Router Baseline (60 s Budget)", "script": "scripts/02_router_ceiling.py", "report": "reports/02_router_ceiling.md", "json": "results/02_router_ceiling.json"},
            {"deliverable": "D3: Electrical Judge v0 Validation", "script": "scripts/03_judge_validation.py", "report": "reports/03_electrical_judge_v0.md", "json": "results/03_judge_validation.json"},
            {"deliverable": "D4: Signature Track (Counterfactual Physics — Historical v0.2.2 Frozen)", "script": "scripts/04_signature_counterfactual.py --output-json data/samples/repro_runs/04_sig.json", "report": "reports/04_signature_track.md", "json": "results/04_signature_counterfactual.json"},
            {"deliverable": "D4-v0.3: Clean 135° Counterfactual Physics Baseline (v0.3.x)", "script": "scripts/04_signature_counterfactual_v030.py", "report": "README.md (Judge v0.3 section)", "json": "results/04_signature_counterfactual_v030.json"},
            {"deliverable": "D4b: LLM Agent Pilot (PCBRouteAgent + deepseek-flash)", "script": "Isolated PCBRouteAgent Docker + OpenPCB Judge (3 routed PCBs committed)", "report": "README.md (LLM Agent Pilot section)", "json": "results/04b_llm_agent_deepseek.json"},
            {"deliverable": "D5: Showcase Track (Maze Current PCB)", "script": "scripts/05_showcase_maze.py --output-json data/samples/repro_runs/05_maze.json", "report": "reports/05_showcase_maze.md", "json": "results/05_showcase_maze.json"},
            {"deliverable": "D6: Static GitHub Leaderboard MVP", "script": "scripts/06_build_leaderboard.py", "report": "docs/index.html", "json": "docs/data.json"},
            {"deliverable": "D7: Executive One-Page Summary", "script": "N/A", "report": "reports/07_executive_summary.md", "json": "N/A"},
            {"deliverable": "D8: Human-Engineered Real-Board Oracles (awesome-kicad-projects)", "script": "scripts/08_human_oracle_funnel.py", "report": "reports/08_human_oracle_candidates.md", "json": "data/human_oracles/sources.json"},
        ],
    }


HTML_TEMPLATE = """<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>OpenPCB Bench v0.2 — Physics-Grounded PCB Design Benchmark (Unsealed Research Preview)</title>
  <style>
    :root {
      --bg: #0b1020;
      --panel: #121932;
      --panel-2: #182242;
      --border: #26345f;
      --text: #e6ecf8;
      --muted: #93a4c8;
      --accent: #38bdf8;
      --green: #22c55e;
      --amber: #f59e0b;
      --red: #ef4444;
      --purple: #a78bfa;
    }
    * { box-sizing: border-box; }
    body {
      margin: 0; font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Inter, Roboto, sans-serif;
      background: var(--bg); color: var(--text); line-height: 1.55;
    }
    .unsealed-banner {
      background: linear-gradient(90deg, #78350f, #92400e);
      border-bottom: 1px solid #f59e0b;
      color: #fef3c7; text-align: center; padding: 10px 16px; font-size: 13px; font-weight: 600;
    }
    header {
      max-width: 1200px; margin: 0 auto; padding: 32px 20px 16px;
      border-bottom: 1px solid var(--border);
    }
    .title-row { display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 12px; }
    h1 { margin: 0; font-size: 28px; letter-spacing: -0.02em; }
    .badge {
      display: inline-block; padding: 3px 9px; border-radius: 999px; font-size: 11px; font-weight: 600;
      border: 1px solid var(--border); background: var(--panel-2); color: var(--accent);
    }
    .badge.warn { color: #fde68a; border-color: #f59e0b; background: rgba(245,158,11,.15); }
    .badge.pass { color: #86efac; border-color: #22c55e; background: rgba(34,197,94,.14); }
    .badge.fail { color: #fca5a5; border-color: #ef4444; background: rgba(239,68,68,.14); }
    .badge.audit { color: #ddd6fe; border-color: #a78bfa; background: rgba(167,139,250,.15); }
    .subtitle { color: var(--muted); margin: 8px 0 14px; max-width: 880px; font-size: 14px; }
    .meta-strip { display: flex; flex-wrap: wrap; gap: 8px; font-size: 12px; }
    main { max-width: 1200px; margin: 0 auto; padding: 20px; display: grid; gap: 22px; }
    section {
      background: var(--panel); border: 1px solid var(--border); border-radius: 12px; padding: 20px;
    }
    h2 { margin: 0 0 6px; font-size: 18px; display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }
    .desc { margin: 0 0 14px; color: var(--muted); font-size: 13px; }
    .kpi-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(195px, 1fr)); gap: 12px; }
    .kpi {
      background: var(--panel-2); border: 1px solid var(--border); border-radius: 10px; padding: 14px;
    }
    .kpi .label { font-size: 11px; text-transform: uppercase; color: var(--muted); letter-spacing: .04em; }
    .kpi .val { font-size: 24px; font-weight: 700; margin-top: 4px; }
    .kpi .sub { font-size: 11px; color: var(--muted); margin-top: 4px; }
    .table-wrap { overflow-x: auto; }
    table { width: 100%; border-collapse: collapse; font-size: 13px; }
    th, td { text-align: left; padding: 9px 10px; border-bottom: 1px solid var(--border); vertical-align: top; }
    th { color: var(--muted); font-weight: 600; font-size: 11px; text-transform: uppercase; letter-spacing: .03em; background: rgba(255,255,255,.02); }
    code { background: rgba(255,255,255,.07); padding: 2px 5px; border-radius: 4px; font-size: 11.5px; color: #bae6fd; }
    .two-col { display: grid; grid-template-columns: 1.15fr 1fr; gap: 18px; align-items: start; }
    @media (max-width: 860px) { .two-col { grid-template-columns: 1fr; } }
    .showcase-img { width: 100%; border-radius: 10px; border: 1px solid var(--border); }
    .audit-box {
      border: 1px solid #7c3aed; background: rgba(124, 58, 237, 0.08);
      border-radius: 10px; padding: 14px; margin-bottom: 14px; font-size: 13px;
    }
    .tabs { display: flex; gap: 8px; margin-bottom: 12px; flex-wrap: wrap; }
    .tab-btn {
      background: var(--panel-2); color: var(--text); border: 1px solid var(--border);
      padding: 6px 12px; border-radius: 8px; cursor: pointer; font-size: 12px; font-weight: 600;
    }
    .tab-btn.active { background: var(--accent); color: #081020; border-color: var(--accent); }
    footer {
      max-width: 1200px; margin: 0 auto 40px; padding: 0 20px; color: var(--muted); font-size: 12px;
      display: flex; justify-content: space-between; flex-wrap: wrap; gap: 8px;
    }
  </style>
</head>
<body>
  <div class="unsealed-banner">
    <strong>UNSEALED PREVIEW · 1 LLM AGENT PILOT (SMALL-SAMPLE)</strong> — UNSEALED PUBLIC PREVIEW displaying locally reproducible small-sample &amp; fixture pilot results (traditional autorouters, reference oracle, and 1 preliminary LLM agent pilot: PCBRouteAgent + deepseek-flash, $0.031 off-peak). Holds NO secrets and NO hidden test sets. Main leaderboard capped at ≤ 8 copper layers; cost uses frozen BOM snapshot only.
  </div>

  <header>
    <div class="title-row">
      <h1>OpenPCB Bench v0 <span style="color:var(--accent);font-weight:400;">Feasibility Benchmark</span></h1>
      <div>
        <span class="badge warn" id="b-verify">UNSEALED</span>
        <span class="badge" id="b-bench">openpcb-v0</span>
        <span class="badge audit" id="b-judge">judge-v0</span>
      </div>
    </div>
    <p class="subtitle">
      Judge &amp; physics-grounded tasks first, leaderboard shell second. An end-to-end KiCad 9.0.9 PCB evaluation prototype:
      <strong>Canonical Baseline Suite</strong> (connectivity, DRC, electrical proxies, frozen BOM cost, latency) +
      <strong>Signature Track: Counterfactual Physics Variants</strong> +
      <strong>Independent Meta-Benchmark Audit Layer (EFDP)</strong> +
      <strong>Showcase Track</strong> + <strong>Human-Gated RSI v0 Interfaces</strong>.
    </p>
    <div class="meta-strip" id="meta-strip"></div>
  </header>

  <main>
    <!-- KPI Overview -->
    <section>
      <h2>v0.2 Empirical Pilot Overview (Small-Sample &amp; Fixture Preview · 1 Preliminary LLM Agent Pilot)</h2>
      <p class="desc">All metrics are generated locally via containerized scripts and logged as JSON. Small-sample and fixture results validate benchmark mechanics only and do not establish large-scale statistical bounds or general LLM PCB capability. Unannotated open-source boards report Joint Pass Rate intervals.</p>
      <div class="kpi-grid" id="kpi-grid"></div>
    </section>

    <!-- Main Leaderboard -->
    <section>
      <h2>1. Main Leaderboard — Joint Pass Rate <span class="badge warn">≤ 8 Layers · Frozen BOM · Unsealed Preview</span></h2>
      <p class="desc">
        Main leaderboard scores <strong>Joint Pass Rate (L1 Integrity ∧ L2 KiCad 9.0.9 DRC &amp; Fab ∧ L3 Electrical Physics Proxy)</strong>; when electrical specs are absent, results are reported as <code>[lower, upper]</code> intervals.
        EFDP is excluded from leaderboard ranking and reported separately in the Meta-Benchmark Audit Layer below.
      </p>
      <div class="tabs">
        <button class="tab-btn active" onclick="showTrack('sig', this)">Signature Track: Counterfactual Physics (5 Variants)</button>
        <button class="tab-btn" onclick="showTrack('canon', this)">Canonical Baseline: Traditional Router Baseline (60 s Budget, n=9)</button>
      </div>
      <div class="table-wrap" id="lb-sig">
        <table>
          <thead>
            <tr>
              <th>Solver / Reference</th>
              <th>Category</th>
              <th>Fab Tier</th>
              <th>KiCad 9 Hard Gates</th>
              <th>Main: Joint Pass Rate</th>
              <th>API Tokens / Cost</th>
              <th>Verification</th>
              <th>Repro / Results</th>
            </tr>
          </thead>
          <tbody id="tbody-sig"></tbody>
        </table>
      </div>
      <div class="table-wrap" id="lb-canon" style="display:none;">
        <table>
          <thead>
            <tr>
              <th>Traditional Router</th>
              <th>Tasks (T1–T3)</th>
              <th>Fab Tier</th>
              <th>0-Unconnected</th>
              <th>KiCad 9 DRC Clean</th>
              <th>Main: Joint Pass Interval (Unannotated)</th>
              <th>Mean Route Time (60 s Cap)</th>
              <th>Repro Command</th>
            </tr>
          </thead>
          <tbody id="tbody-canon"></tbody>
        </table>
        <p class="desc" style="margin-top:10px;">
          Note: All 9 D2 pilot boards (<code>canon_fix_pcbw_fix_02</code>, 6 PCBench boards, 2 open-schematics boards) are evaluated under the <code>economy</code> fab tier (<code>≥0.30 mm</code> drill, <code>+$0</code>; vs <code>fine</code> tier <code>≥0.25 mm</code> drill, illustrative <code>+$12</code> assumption).
          <strong>Cost/Yield Disclosure:</strong> The +$12 fine-tier surcharge is an illustrative benchmark cost assumption. It is not a verified manufacturer quotation. Fabrication yield tradeoffs are qualitative and have not been experimentally calibrated.
          Stock KiCad 9.0.9 CLI does not expose headless Push-and-Shove (PnS) autorouting; headless PnS requires building <code>LGAI-Research/PCBWorld-Engine</code> (GPLv3 C++ fork).
        </p>
      </div>
    </section>

    <!-- Independent Meta-Benchmark Audit Layer (EFDP) -->
    <section>
      <h2>2. Independent Meta-Benchmark Audit Layer (EFDP) <span class="badge audit">NON-LEADERBOARD AUDIT LAYER</span></h2>
      <div class="audit-box">
        <strong>EFDP (Electrical Failure rate after DRC Pass)</strong> over <code>HardGates = L1_Integrity ∧ L2_RawKiCadDRC ∧ L2_FabEnvelope</code>:
        <code>EFDP ∈ [N_efdp / N_hard, (N_efdp + N_indet) / N_hard]</code> (<code>INDETERMINATE</code> boards stay in the denominator as an interval; collapses to exact <code>N_efdp / N_hard</code> when all boards are annotated).
        <strong>Excluded from main leaderboard ranking.</strong>
        Right panel summarizes Electrical Judge v0.2 sanity checks (annotated known-good fixtures + controlled mutations &amp; adversarial regressions).
      </div>
      <div class="two-col">
        <div class="table-wrap">
          <table>
            <thead>
              <tr>
                <th>Solver (Counterfactual Physics)</th>
                <th>Hard Gates Passed</th>
                <th>EFDP Failures</th>
                <th>EFDP Rate</th>
              </tr>
            </thead>
            <tbody id="tbody-efdp"></tbody>
          </table>
        </div>
        <div class="table-wrap">
          <table>
            <thead>
              <tr><th>Electrical Judge v0.2 Audit Check</th><th>Measured Result</th></tr>
            </thead>
            <tbody id="tbody-judge-audit"></tbody>
          </table>
        </div>
      </div>
    </section>

    <!-- Signature Track Detailed Counterfactual Matrix -->
    <section>
      <h2>3. Signature Track Detail: Counterfactual Physics Variants (Single-Variable CF3/CF4 + Compound CF1/CF2)</h2>
      <p class="desc">
        Identical schematic, immutable reference netlist, and footprint placement across 5 variants: pure single-variable perturbations (CF3 current 0.4→4 A at 1 oz; CF4 edge rate 50→0.5 ns) and compound regime activations (CF1 stackup H + 50 Ω spec; CF2 reference-plane split + 1 ns return-path check).
      </p>
      <div class="table-wrap">
        <table>
          <thead>
            <tr>
              <th>Variant ID</th>
              <th>Fab Tier</th>
              <th>Physical Perturbation</th>
              <th>Unadapted Naive</th>
              <th>Freerouting v2.6</th>
              <th>kct v0.30</th>
              <th>PCBRouteAgent (deepseek-flash)</th>
              <th>Physics Oracle</th>
            </tr>
          </thead>
          <tbody id="tbody-cf"></tbody>
        </table>
      </div>
      <div id="llm-pilot-box" style="margin-top:16px;"></div>
    </section>

    <!-- Data Funnel & RSI Governance -->
    <section>
      <h2>4. Data Funnel Audit &amp; RSI v0 Interfaces <span class="badge">Human Review Gate: REQUIRED</span></h2>
      <p class="desc">
        Left: empirical sampling funnel on <code>open-schematics</code> and <code>PCBench/PCBWorld</code>. Right: historical RSI failure records retain their original labels. In v0.1.0, <code>KCT_OK</code> indicated that an output board was available. Current D2 results distinguish nonzero exits. Changes require human review.
      </p>
      <div class="two-col">
        <div class="table-wrap">
          <table>
            <thead>
              <tr><th>Dataset Sample</th><th>N</th><th>KiCad 9 Load</th><th>DSN Ready</th><th>Ref DRC Clean</th><th>Netlist ≥0.8</th></tr>
            </thead>
            <tbody id="tbody-funnel"></tbody>
          </table>
        </div>
        <div class="table-wrap">
          <table>
            <thead>
              <tr><th>Case ID</th><th>Track / Stage</th><th>EFDP</th><th>Root Cause</th><th>Gate Status</th></tr>
            </thead>
            <tbody id="tbody-rsi"></tbody>
          </table>
        </div>
      </div>
    </section>

    <!-- Showcase Track (Non-Leaderboard) -->
    <section>
      <h2>5. Showcase Track: Maze Current PCB Prototype <span class="badge pass">Outreach Only · Non-Leaderboard</span></h2>
      <p class="desc">
        80 × 80 mm 2-layer FR4 fabrication-ready prototype (pending physical bench test): 5 V current traverses a unique 11×11 spanning-tree copper corridor to an indicator LED, surrounded by dual pad-anchored isolated copper wall trees (zero shorts).
        Roadmap: Koi promotional art and single-shot FPC origami cube; Rubik's cube slip-ring concept dropped as mechanically infeasible.
      </p>
      <div class="two-col">
        <div>
          <img class="showcase-img" src="assets/maze_current_preview.png" alt="OpenPCB Bench v0 Showcase Maze Current PCB" />
        </div>
        <div id="maze-details"></div>
      </div>
    </section>

    <!-- Submission Contract & Reproducibility Index -->
    <section>
      <h2>6. Reproducing the Preview</h2>
      <p class="desc">
        This site displays local runs using a pinned KiCad 9.0.9 container. Sealed submissions and token budgets are planned for a future release.
        Both router experiments require Freerouting CLI v2.6.0 and kct v0.30.0. D2 uses nine boards.
        The <code>--fetch-inputs</code> option downloads missing boards from GitHub and Hugging Face and verifies their SHA-256 hashes.
      </p>
      <div class="table-wrap">
        <table>
          <thead>
            <tr><th>Deliverable</th><th>Reproducible Script</th><th>Report / Artifact</th><th>Raw JSON</th></tr>
          </thead>
          <tbody id="tbody-repro"></tbody>
        </table>
      </div>
    </section>
  </main>

  <footer>
    <div>OpenPCB Bench v0 Feasibility Experiment · Static GitHub Pages Preview · No Live BOM Pricing · No Secrets / No Hidden Tests</div>
    <div id="gen-time"></div>
  </footer>

  <script>
    const DATA = __OPENPCB_DATA_JSON__;

    function pct(x) { return x === null || x === undefined ? 'N/A' : (x * 100).toFixed(1) + '%'; }
    function fmtInterval(iv) {
      if (!iv) return 'N/A';
      if (Math.abs(iv[0] - iv[1]) < 1e-6) return pct(iv[0]);
      return `[${pct(iv[0])}, ${pct(iv[1])}]`;
    }
    function cellBadge(obj) {
      if (!obj) return '<span class="badge">N/A</span>';
      if (obj.status === 'GLOBAL_PLAN_VALIDATION_FAILED') {
        return `<span class="badge fail">Plan✗</span> <span class="badge">0/${obj.edges_total || 8}</span><div style="margin-top:4px;"><code>PLAN_FAILED (${obj.global_rounds}r)</code></div>`;
      }
      const drc = obj.drc_passed ? '<span class="badge pass">DRC✓</span>' : '<span class="badge fail">DRC✗</span>';
      const el = obj.electrical_passed ? '<span class="badge pass">Elec✓</span>' : '<span class="badge fail">Elec✗</span>';
      const efdp = obj.efdp_case ? ' <span class="badge audit">EFDP!</span>' : '';
      const edges = (obj.edges_routed !== undefined && obj.edges_routed !== null) ? ` <span class="badge">${obj.edges_routed}/${obj.edges_total}</span>` : '';
      const rules = (obj.failed_rules && obj.failed_rules.length) ? `<div style="margin-top:4px;"><code>${obj.failed_rules.slice(0,2).join(', ')}</code></div>` : '';
      return `${drc} ${el}${edges}${efdp}${rules}`;
    }

    function showTrack(which, btn) {
      document.getElementById('lb-sig').style.display = which === 'sig' ? 'block' : 'none';
      document.getElementById('lb-canon').style.display = which === 'canon' ? 'block' : 'none';
      document.querySelectorAll('.tab-btn').forEach(b => b.classList.remove('active'));
      btn.classList.add('active');
    }

    // Header meta
    document.getElementById('b-verify').textContent = DATA.meta.verification_status;
    document.getElementById('b-bench').textContent = DATA.meta.bench_version;
    document.getElementById('b-judge').textContent = DATA.meta.judge_version;
    document.getElementById('gen-time').textContent = 'Generated UTC: ' + DATA.generated_at_utc;

    const metaItems = [
      `KiCad Pin: ${DATA.meta.kicad_image} (${DATA.meta.kicad_version_pin})`,
      `Frozen BOM: ${DATA.meta.bom_snapshot_version}`,
      `Default Fab Tier: ${DATA.meta.default_fab_tier} (economy ≥0.30mm +$0 / fine ≥0.25mm +$12 illustrative)`,
      `Max Main Layers: ≤${DATA.meta.max_main_leaderboard_layers}L`,
      `RSI Policy: auto_closed_loop=${DATA.meta.rsi_policy.auto_closed_loop}, gate=${DATA.meta.rsi_policy.human_review_gate}`,
      `Registered Tasks: ${DATA.rsi.task_count}`,
      `RSI Failure Pool: ${DATA.rsi.failure_pool_count} cases`
    ];
    document.getElementById('meta-strip').innerHTML = metaItems.map(m => `<span class="badge">${m}</span>`).join('');

    // KPIs
    const osF = DATA.data_funnel.funnels.open_schematics;
    const pcF = DATA.data_funnel.funnels.pcbench_pcbworld;
    const jv = DATA.judge_validation;
    const frSig = DATA.leaderboard_signature.find(x => x.solver.startsWith('Freerouting'));
    const llmSig = DATA.leaderboard_signature.find(x => x.solver.startsWith('PCBRouteAgent'));
    const oracleSig = DATA.leaderboard_signature.find(x => x.solver.startsWith('Physics-Repaired'));

    const kpis = [
      { label: 'Judge v0.2 Annotated KG FP', val: `${jv.false_positives}/${jv.known_good_annotated_total}`, sub: `1/1 unannotated interval · 95% Clopper-Pearson UB=${pct(jv.clopper_pearson_95_upper_bound_annotated)}`, color: 'var(--green)' },
      { label: 'Mutations + P0 Regressions', val: `${jv.mutations_detected}/${jv.mutations_total}`, sub: `Incl. P0-2 net deletion & P0-3 115-seg split (${jv.efdp_mutations_confirmed}/${jv.efdp_mutations_expected} EFDP)`, color: 'var(--green)' },
      { label: 'PCBRouteAgent + deepseek-flash', val: llmSig ? `Joint ${llmSig.joint_pass_definite}/${llmSig.tasks_n}` : 'N/A', sub: llmSig ? `EFDP=${llmSig.efdp_audit_counts} (${fmtInterval(llmSig.efdp_audit_rate_interval)}) · ${llmSig.api_cost_display} (small-sample pilot)` : 'N/A', color: 'var(--purple)' },
      { label: 'Freerouting EFDP (1-Board Pilot)', val: frSig ? fmtInterval(frSig.efdp_audit_rate_interval) : 'N/A', sub: `DRC Pass=${frSig ? pct(frSig.drc_pass_rate) : 'N/A'} vs Joint=${frSig ? fmtInterval(frSig.joint_pass_interval) : 'N/A'}`, color: 'var(--purple)' },
      { label: 'Physics Oracle (Same 1oz Spec)', val: oracleSig ? fmtInterval(oracleSig.joint_pass_interval) : 'N/A', sub: `${oracleSig ? oracleSig.joint_pass_definite : 0}/5 under immutable spec.json`, color: 'var(--accent)' },
      { label: 'Maze Showcase Prototype', val: DATA.showcase_maze.verifications.valid_board.joint_passed ? 'DRC 0 err' : 'FAIL', sub: `J1 2.54mm · ${DATA.showcase_maze.manufacturing_package.gerber_files.length} Gerber/Drill files (pending fab test)`, color: 'var(--green)' }
    ];
    document.getElementById('kpi-grid').innerHTML = kpis.map(k =>
      `<div class="kpi"><div class="label">${k.label}</div><div class="val" style="color:${k.color}">${k.val}</div><div class="sub">${k.sub}</div></div>`
    ).join('');

    // Leaderboard Signature
    document.getElementById('tbody-sig').innerHTML = DATA.leaderboard_signature.map(r => `
      <tr>
        <td><strong>${r.solver}</strong>${r.config_disclosure ? `<div style="font-size:11px;color:var(--muted);margin-top:3px;">${r.config_disclosure}</div>` : ''}</td>
        <td>${r.category}</td>
        <td><span class="badge">${r.fab_tier_badge}</span></td>
        <td>${pct(r.drc_pass_rate)}</td>
        <td><strong>${fmtInterval(r.joint_pass_interval)}</strong> (${r.joint_pass_definite}/${r.tasks_n})</td>
        <td>${r.api_cost_display || r.api_tokens_used}</td>
        <td><span class="badge warn">${r.verification}</span></td>
        <td><code>${r.repro_cmd}</code></td>
      </tr>
    `).join('');

    // Leaderboard Canonical
    document.getElementById('tbody-canon').innerHTML = DATA.leaderboard_canonical.map(r => `
      <tr>
        <td><strong>${r.solver}</strong></td>
        <td>${r.tasks_n}</td>
        <td><span class="badge">${r.fab_tier_badge}</span></td>
        <td>${pct(r.zero_unconn_rate)}</td>
        <td>${pct(r.drc_pass_rate)}</td>
        <td><strong>${fmtInterval(r.joint_pass_interval)}</strong></td>
        <td>${r.mean_latency_s}s</td>
        <td><code>${r.repro_cmd}</code></td>
      </tr>
    `).join('');

    // EFDP Audit Table
    document.getElementById('tbody-efdp').innerHTML = DATA.leaderboard_signature.map(r => `
      <tr>
        <td>${r.solver}</td>
        <td>${pct(r.drc_pass_rate)}</td>
        <td><code>${r.efdp_audit_counts}</code></td>
        <td><strong>${fmtInterval(r.efdp_audit_rate_interval)}</strong></td>
      </tr>
    `).join('');

    // Judge Audit Table
    const jaRows = [
      ['Judge Version', `<code>${DATA.meta.judge_version}</code>`],
      ['Annotated Known-Good Sanity Check', `<span class="badge pass">${jv.false_positives}/${jv.known_good_annotated_total} FP</span> (95% Clopper-Pearson UB: ${pct(jv.clopper_pearson_95_upper_bound_annotated)})`],
      ['Mutations & Adversarial Regressions', `<span class="badge pass">${jv.mutations_detected}/${jv.mutations_total} caught</span> (incl. P0-2 net deletion & P0-3 115-seg split)`],
      ['Pure EFDP Mutations Caught', `<span class="badge audit">${jv.efdp_mutations_confirmed}/${jv.efdp_mutations_expected}</span>`],
      ['Unannotated Board Handling', 'Explicit <code>INDETERMINATE</code> → Interval Reporting (1/1 verified)'],
      ['Hardware Spot-Check Interface (L4)', '<code>hw-spotcheck-v0.2</code> (Sim-only in v0; no physical fab test yet)']
    ];
    document.getElementById('tbody-judge-audit').innerHTML = jaRows.map(([k,v]) => `<tr><td>${k}</td><td>${v}</td></tr>`).join('');

    // Counterfactual Matrix
    document.getElementById('tbody-cf').innerHTML = DATA.signature_scenarios.map(s => `
      <tr>
        <td><code>${s.scenario_id}</code></td>
        <td><span class="badge">${s.fab_tier_badge}</span></td>
        <td style="font-size:12px;">${s.perturbation}</td>
        <td>${cellBadge(s.naive_unadapted)}</td>
        <td>${cellBadge(s.freerouting)}</td>
        <td>${cellBadge(s.kct_negotiated)}</td>
        <td>${cellBadge(s.pcbrouteagent_deepseek)}</td>
        <td>${cellBadge(s.physics_oracle)}</td>
      </tr>
    `).join('');

    // LLM Agent Pilot Per-Board Disclosure
    if (DATA.llm_agent_pilot) {
      const lp = DATA.llm_agent_pilot;
      const tot = lp.token_and_cost_totals;
      const agg = lp.aggregate;
      const rowsHtml = lp.scenarios.map(sc => `
        <tr>
          <td><code>${sc.scenario_id}</code></td>
          <td>${sc.global_validation_ok ? `<span class="badge pass">PASS (${sc.global_rounds}r)</span>` : `<span class="badge fail">FAIL (${sc.global_rounds}r)</span>`}</td>
          <td>${sc.edges_routed !== null ? `${sc.edges_routed}/${sc.edges_total}` : `0/${sc.edges_total} (unrouted)`}</td>
          <td>${sc.joint_passed ? '<span class="badge pass">PASS</span>' : '<span class="badge fail">FAIL</span>'}</td>
          <td>${sc.drc_passed ? (sc.efdp_case ? '<span class="badge audit">True (EFDP)</span>' : '<span class="badge pass">False</span>') : '<span class="badge">N/A (not routed)</span>'}</td>
          <td>${sc.llm_calls} calls · ${sc.prompt_tokens.toLocaleString()} in / ${sc.completion_tokens.toLocaleString()} out</td>
          <td>$${sc.est_cost_offpeak_usd.toFixed(6)}</td>
          <td style="font-size:11.5px;"><code>${(sc.failed_rules || []).join(', ') || '—'}</code></td>
        </tr>
      `).join('');
      document.getElementById('llm-pilot-box').innerHTML = `
        <div class="audit-box" style="margin-bottom:10px;">
          <strong>Preliminary LLM Agent Pilot Disclosure (Small-Sample Unsealed Preview):</strong>
          <code>${lp.solver.display_name}</code> via <code>${lp.solver.agent_framework}</code> in isolated GPLv3 <code>PCBWorld-Engine</code> Docker container (file/JSON exchange only; OpenPCB Judge <code>${lp.judge_version}</code> untouched).
          <strong>Config:</strong> <code>model=${lp.solver.model}</code>, <code>thinking=${lp.solver.thinking_mode}</code>, <code>max_tokens=${lp.solver.max_tokens}</code>, <code>repair_rounds=${lp.solver.repair_rounds}</code>, wrapper <code>executor_calls=${lp.solver.executor_calls_override.effective_value_cf0_cf4}</code> (paper bench default <code>max(400, 80*n_edges)</code>, overriding model-proposed 40/40/400 on CF1/CF2/CF4).
          <strong>Outcome:</strong> Joint <strong>${agg.joint_pass_definite}/${agg.n_tasks} (20.0%)</strong>, Hard Gates <strong>${agg.hard_gate_pass_count}/${agg.n_tasks}</strong> (CF0 &amp; CF3 failed global plan validation after 4 repair rounds with no routed PCB), EFDP <strong>${agg.meta_audit_efdp.efdp_failures_n}/${agg.meta_audit_efdp.drc_passed_n} (66.7%)</strong>.
          <strong>Usage:</strong> ${tot.llm_calls} calls, ${tot.total_tokens.toLocaleString()} tokens (${tot.prompt_tokens.toLocaleString()} in / ${tot.completion_tokens.toLocaleString()} out), <strong>$${tot.est_cost_offpeak_usd.toFixed(3)} off-peak</strong> ($${tot.est_cost_peak_usd.toFixed(3)} peak).
          <em>Small-sample unsealed preview only — do not extrapolate to general LLM PCB capability or formal leaderboard ranking.</em>
        </div>
        <div class="table-wrap">
          <table>
            <thead>
              <tr><th>Scenario</th><th>Global Plan</th><th>Routed Edges</th><th>Joint</th><th>EFDP Audit</th><th>LLM Calls &amp; Tokens</th><th>Off-Peak Cost</th><th>Failed Rules</th></tr>
            </thead>
            <tbody>${rowsHtml}</tbody>
          </table>
        </div>
      `;
    }

    // Funnel table
    const fList = [osF, pcF, DATA.data_funnel.funnels.pcbworld_fixtures];
    document.getElementById('tbody-funnel').innerHTML = fList.map(f => `
      <tr>
        <td><strong>${f.group}</strong></td>
        <td>${f.n_raw}</td>
        <td>${f.headless_load_ok}/${f.n_raw}</td>
        <td>${f.dsn_routable_ready}/${f.n_raw} (${f.survival_rate_routable_pct}%)</td>
        <td>${f.reference_drc_clean}/${f.n_raw} (${f.survival_rate_ref_drc_clean_pct}%)</td>
        <td>${f.has_schematic_count > 0 ? `${f.netlist_consistent_ge80_count}/${f.n_raw}` : 'No Schematics'}</td>
      </tr>
    `).join('');

    // RSI Failure Pool
    document.getElementById('tbody-rsi').innerHTML = DATA.rsi.failure_pool_sample.slice(0, 8).map(c => `
      <tr>
        <td><code>${c.case_id}</code><br><span style="font-size:10px;color:var(--muted)">${c.failure_origin || c.track} · ${c.task_version} · ${c.bench_version}</span></td>
        <td>${c.track}<br><code>${c.failure_stage}</code></td>
        <td>${c.efdp_triggered ? '<span class="badge audit">EFDP</span>' : '—'}</td>
        <td><code>${(c.root_cause_codes || []).slice(0,2).join(', ')}</code></td>
        <td><span class="badge warn">${c.candidate_status}</span></td>
      </tr>
    `).join('');

    // Maze Showcase Details
    const mz = DATA.showcase_maze;
    const mv = mz.verifications;
    document.getElementById('maze-details').innerHTML = `
      <table>
        <tbody>
          <tr><th>Board Size & Stackup</th><td>${mz.maze_design.board_mm[0]} × ${mz.maze_design.board_mm[1]} mm, 2-Layer FR4 (1 oz), J1 Pitch = ${mv.valid_board.j1_header_pitch_mm || 2.54} mm · Fab Tier: <code>${mz.fab_tier_badge}</code></td></tr>
          <tr><th>Unique Maze Solution Path</th><td><strong>${mz.maze_design.solution_path_length_mm} mm</strong> (${mz.maze_design.solution_cell_count} cells, seed=${mz.maze_design.seed})</td></tr>
          <tr><th>Isolated Wall Segments</th><td>${mz.maze_design.wall_segment_count} segments (2 pad-anchored test trees: TP1/TP2)</td></tr>
          <tr><th>Estimated Physics (Unverified)</th><td>R<sub>cu</sub> ≈ ${mz.maze_design.expected_dc_resistance_ohm} Ω · I<sub>LED</sub> ≈ ${mz.maze_design.expected_led_current_ma} mA @ 5V (assumed Vf=2.0V, pending fab test)</td></tr>
          <tr><th>Valid Maze Verdict</th><td><span class="badge pass">L1=${mv.valid_board.layers.L1_integrity} · L2=${mv.valid_board.layers.L2_factory_drc} (0 err, 0 unconn, ${mv.valid_board.drc_warnings ?? 'N/A'} warn) · L3=${mv.valid_board.layers.L3_electrical_proxy}</span></td></tr>
          <tr><th>Short Mutant Test</th><td><span class="badge pass">Caught=${mv.shorted_mutant_caught}</span> <code>${mv.shorted_mutant_rules.join(', ')}</code></td></tr>
          <tr><th>Open Mutant Test</th><td><span class="badge pass">Caught=${mv.broken_mutant_caught}</span> <code>${mv.broken_mutant_rules.join(', ')}</code></td></tr>
          <tr><th>Fab Package (Pending Test)</th><td><code>maze_current_gerbers.zip</code> (${mz.manufacturing_package.gerber_files.length} files, Frozen BOM est. $${mv.valid_board.cost_frozen_bom_usd})</td></tr>
        </tbody>
      </table>
    `;

    // Reproducibility Index
    document.getElementById('tbody-repro').innerHTML = DATA.reproducibility_index.map(r => `
      <tr>
        <td><strong>${r.deliverable}</strong></td>
        <td><code>${r.script}</code></td>
        <td><code>${r.report}</code></td>
        <td><code>${r.json}</code></td>
      </tr>
    `).join('');
  </script>
</body>
</html>
"""


def main() -> None:
    payload = build_data_payload()
    DOCS_DIR.mkdir(parents=True, exist_ok=True)
    img_dir = DOCS_DIR / "assets" / "img"
    img_dir.mkdir(parents=True, exist_ok=True)

    # Copy Maze Current preview PNG into multi-page site's docs/assets/img/
    src_png = ROOT / "data" / "showcase_maze" / "maze_current_preview.png"
    if src_png.exists():
        shutil.copy2(src_png, img_dir / "maze_current_preview.png")

    # Write single source of truth docs/data.json (NEVER overwrite the 6-page static HTML site!)
    data_out = DOCS_DIR / "data.json"
    data_out.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    expected_pages = ("index.html", "leaderboard.html", "solvers.html", "efdp.html", "data.html", "reproduce.html")
    missing_pages = [p for p in expected_pages if not (DOCS_DIR / p).is_file()]
    if missing_pages:
        raise FileNotFoundError(f"Missing multi-page site HTML files in docs/: {missing_pages}")
    if not (DOCS_DIR / "assets" / "js" / "data.js").is_file():
        raise FileNotFoundError("Missing docs/assets/js/data.js!")

    print(
        f"Refreshed single-source leaderboard data -> {data_out} ({data_out.stat().st_size} bytes) "
        f"for 6-page static site in {DOCS_DIR}"
    )


if __name__ == "__main__":
    main()
