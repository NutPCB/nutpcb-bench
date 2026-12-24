#!/usr/bin/env python3
"""Generate docs/data/s1-v04-leaderboard.json from v0.4 rerun + catalog + s2-shadow.

Read-only over historical results and specs; never modifies results/*.json or docs/data.json.
"""
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CATALOG = ROOT / "docs" / "data" / "routing-tasks.json"
RERUN = ROOT / "results" / "v0.4" / "freerouting_rerun.json"
S2_SHADOW = ROOT / "docs" / "data" / "s2-shadow.json"
OUT = ROOT / "docs" / "data" / "s1-v04-leaderboard.json"


def main() -> None:
    catalog = json.loads(CATALOG.read_text(encoding="utf-8"))
    rerun = json.loads(RERUN.read_text(encoding="utf-8"))
    s2 = json.loads(S2_SHADOW.read_text(encoding="utf-8"))

    by_id = {t["id"]: t for t in rerun["tasks"]}
    tasks = []
    for entry in catalog["tasks"]:
        tid = entry["id"]
        rr = by_id[tid]
        craft = rr.get("track_angle_craft") or {}
        tasks.append({
            "id": tid,
            "name": entry["name"],
            "level": entry["level"],
            "layers": entry["layers"],
            "pads": entry["pads"],
            "nets": entry["nets"],
            "parts": entry["parts"],
            "title_zh": entry["zh"]["title"],
            "title_en": entry["en"]["title"],
            "freerouting": {
                "status": rr["status"],
                "hard": bool(rr["hard"]),
                "raw_drc": bool(rr["raw_drc"]),
                "opens": int(rr["opens"]),
                "length_mm": round(float(rr["length_mm"]), 3),
                "vias": int(rr["vias"]),
                "route_seconds": round(float(rr["route_seconds"]), 3),
                "craft_score_100": craft.get("score_100"),
                "craft_violations": craft.get("total_violations"),
                "failures": list(rr.get("failures") or []),
            },
        })

    tiers = {"entry": [0, 0], "intermediate": [0, 0], "challenge": [0, 0]}
    for t in tasks:
        tiers[t["level"]][1] += 1
        if t["freerouting"]["hard"]:
            tiers[t["level"]][0] += 1

    hard_pass = sum(1 for t in tasks if t["freerouting"]["hard"])
    mean_time = round(sum(t["freerouting"]["route_seconds"] for t in tasks) / len(tasks), 3)
    mean_craft = round(
        sum(t["freerouting"]["craft_score_100"] for t in tasks if t["freerouting"]["craft_score_100"] is not None)
        / sum(1 for t in tasks if t["freerouting"]["craft_score_100"] is not None),
        1,
    )

    payload = {
        "schema": "nutpcb.s1-v04-leaderboard/1",
        "judge_version": rerun["judge_version"],
        "cohort": "s1-routing-v1",
        "n_tasks": len(tasks),
        "generated_from": {
            "catalog": "docs/data/routing-tasks.json",
            "rerun": "results/v0.4/freerouting_rerun.json",
            "s2_shadow": "docs/data/s2-shadow.json",
        },
        "tier_order": ["entry", "intermediate", "challenge"],
        "solvers": [
            {
                "id": "freerouting",
                "name": "Freerouting 2.6.0",
                "role": "reference",
                "ranking_eligible": False,
                "self_reported": False,
                "tokens": 0,
                "cost_usd_total": 0.0,
                "hard_pass": hard_pass,
                "legacy_v033_hard_pass": int((rerun.get("under_legacy_v033") or {}).get("hard_gate_pass", 0)),
                "n_tasks": len(tasks),
                "mean_route_seconds": mean_time,
                "mean_craft_score_100": mean_craft,
                "by_tier": {k: {"pass": v[0], "n": v[1]} for k, v in tiers.items()},
                "s2_a1_status": "BLOCKED",
                "s2_p1_status": "BLOCKED",
                "s2_note": "未重跑（待接实板几何）",
                "per_task": {t["id"]: t["freerouting"] for t in tasks},
            }
        ],
        "placeholder_models": [
            {"id": "claude", "name": "Claude", "vendor": "Anthropic", "status": "pending"},
            {"id": "gpt", "name": "GPT", "vendor": "OpenAI", "status": "pending"},
            {"id": "gemini", "name": "Gemini", "vendor": "Google", "status": "pending"},
            {"id": "deepseek", "name": "DeepSeek", "vendor": "DeepSeek", "status": "pending"},
            {"id": "qwen", "name": "Qwen", "vendor": "Alibaba", "status": "pending"},
        ],
        "s2_summary": {
            "evaluated": int(s2["summary"]["s2_evaluated"]),
            "total": int(s2["summary"]["rules_total"]),
            "inferred_share": float(s2["summary"]["inferred_threshold_share_weighted"]),
            "rule_families": [
                {"code": "A1", "kind": "ampacity", "stage": "developing", "name_zh": "载流能力", "name_en": "Ampacity", "note_zh": "验证器已实现，未重跑实板", "note_en": "Verifier ready, board rerun pending"},
                {"code": "P1", "kind": "power_branch", "stage": "developing", "name_zh": "电源压降", "name_en": "Power branch drop", "note_zh": "验证器已实现，未重跑实板", "note_en": "Verifier ready, board rerun pending"},
                {"code": "C1", "kind": "decoupling_loop", "stage": "planned", "name_zh": "去耦回路", "name_en": "Decoupling loop", "note_zh": "规划中，缺 IC/电容配对输入", "note_en": "Planned; IC/cap pairs not yet registered"},
                {"code": "R1", "kind": "return_reference", "stage": "planned", "name_zh": "跨分割回流", "name_en": "Return reference", "note_zh": "规划中，待实现参考面投影核验", "note_en": "Planned; reference-plane verifier pending"},
                {"code": "D1", "kind": "differential_pair", "stage": "planned", "name_zh": "差分对", "name_en": "Differential pair", "note_zh": "规划中，仅 uni-s3 声明差分网", "note_en": "Planned; declared only on uni-s3"},
                {"code": "X1", "kind": "sensitive_exposure", "stage": "planned", "name_zh": "敏感信号隔离", "name_en": "Sensitive exposure", "note_zh": "规划中，缺受害/干扰网清单", "note_en": "Planned; victim/aggressor sets pending"},
            ],
        },
        "tasks": tasks,
    }
    OUT.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"wrote {OUT} (hard_pass={hard_pass}/{len(tasks)}, tiers={tiers}, s2={payload['s2_summary']['evaluated']}/{payload['s2_summary']['total']})")


if __name__ == "__main__":
    main()
