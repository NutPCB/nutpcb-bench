#!/usr/bin/env python3
"""Backfill v0.4 SHADOW contract bundles for the 9 public routing tasks.

Honesty constraints (design 2026-12-23 §2, §5):
  * every threshold is INFERRED here: we have no signed manual/fab evidence for
    rated load, current rise, drop budget, return-path limits or impedance targets;
  * FAB (fab tier floor) is PROCESS pointing at the frozen BOM snapshot in this repo;
  * stackup values are taken from the upstream KiCad board setup where declared,
    otherwise assumed, and are always labelled INFERRED (not fab-confirmed);
  * no board, no S1 data and no historical score is modified here.
"""
from __future__ import annotations

from copy import deepcopy
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from openpcb.contract import canonical_json_sha256, compile_contract  # noqa: E402

OUT = ROOT / "specs" / "s2-shadow-v1"
CATALOG = ROOT / "docs" / "data" / "routing-tasks.json"
REPO_COMMIT = "172bc1c4d3f44321c0aba285cdbe02d60da74064"
FAB_URI = f"https://github.com/NutPCB/nutpcb-bench/blob/{REPO_COMMIT}/data/frozen_bom_snapshot_v0.json"
FAB_SHA = "15db78df2984d9bf69ce6f2300937e384e22b97c77100cfe265c5b851c590194"

SCENARIO = "shadow-nominal-v1"
REVISION = 1

# Selectors were read from the frozen (stripped) board files; every pin exists on that
# net in the upstream board. They are endpoints for analysis, not verified loads.
TASK_SPECS: dict[str, dict] = {
    "temperature-display": {
        "power_net": "/+3.3V", "source_pin": "J1.5", "load_pin": "P2.1",
        "ground_net": "/GND", "r1_nets": ["/TX", "/RX"],
        "x1": {"victim": "/TX", "aggressors": ["/RX"]},
        "stackup_declared": True,
    },
    "solar-sensor": {
        "power_net": "+3.3V", "source_pin": "J4.1", "load_pin": "U1.8",
        "ground_net": "GND", "r1_nets": ["Net-(D1-K)"],
        "c1": {"vdd": "+3.3V", "gnd": "GND", "ic_v": "U1.8", "ic_g": "U1.4",
               "cap_v": "C3.2", "cap_g": "C3.1"},
        "x1": {"victim": "Net-(D1-K)", "aggressors": ["+3.3V"]},
        "stackup_declared": True,
    },
    "vpp-maker": {
        "power_net": "VOUT", "source_pin": "L1.1", "load_pin": "J4.3",
        "ground_net": "GND", "r1_nets": ["VPP_SW"],
        "x1": {"victim": "VPP_SW", "aggressors": ["VOUT"]},
        "stackup_declared": False,
    },
    "sop-flash": {
        "power_net": "VCC_CHIP", "source_pin": "SW1.2", "load_pin": "J3.12",
        "ground_net": "GND", "r1_nets": ["SCLK", "CS"],
        "x1": {"victim": "SCLK", "aggressors": ["CS"]},
        "stackup_declared": False,
    },
    "pico-rgb": {
        "power_net": "+12V", "source_pin": "J5.13", "load_pin": "J1.1",
        "ground_net": "GND", "r1_nets": ["/UART_TX", "/UART_RX"],
        "x1": {"victim": "/UART_TX", "aggressors": ["/UART_RX"]},
        "stackup_declared": True,
    },
    "uni-s3": {
        "power_net": "/+3.3V", "source_pin": "J2.2", "load_pin": "U1.2",
        "ground_net": "GND", "r1_nets": ["/SCL", "/SDA"],
        "c1": {"vdd": "/+3.3V", "gnd": "GND", "ic_v": "U2.2", "ic_g": "U2.1",
               "cap_v": "C2.1", "cap_g": "C2.2"},
        "x1": {"victim": "/SCL", "aggressors": ["/SDA"]},
        "stackup_declared": True,
        "diff_pair": {"p": "/USB_P", "n": "/USB_N",
                      "p_from": "U1.14", "p_to": "J1.A6",
                      "n_from": "U1.13", "n_to": "J1.A7"},
    },
    "power-mon": {
        "power_net": "+3V3", "source_pin": "J20.2", "load_pin": "U1.1",
        "ground_net": "GND", "r1_nets": ["P0", "P1"],
        "x1": {"victim": "P0", "aggressors": ["P1"]},
        "stackup_declared": False,
    },
    "drum-io": {
        "power_net": "+12V", "source_pin": "PS1.6", "load_pin": "U2.8",
        "ground_net": "GND", "r1_nets": ["SCL", "SDA"],
        "c1": {"vdd": "+12V", "gnd": "GND", "ic_v": "U2.8", "ic_g": "U2.3",
               "cap_v": "C11.1", "cap_g": "C11.2"},
        "x1": {"victim": "SCL", "aggressors": ["SDA"]},
        "stackup_declared": True,
    },
    "pressure-control": {
        "power_net": "+3.3V", "source_pin": "U4.1", "load_pin": "U5.2",
        "ground_net": "GND", "r1_nets": ["RST"],
        "c1": {"vdd": "+3.3V", "gnd": "GND", "ic_v": "U2.1", "ic_g": "U2.2",
               "cap_v": "C2.1", "cap_g": "C2.2"},
        "x1": {"victim": "RST", "aggressors": ["+3.3V"]},
        "stackup_declared": True,
    },
}


def build_bundle(task: str, spec: dict) -> dict:
    override = spec.get("stackup")
    count = spec.get("layers", 2)
    if type(count) is not int or count < 2 or (count != 2 and override is None):
        raise ValueError("Multilayer boards require an explicit ordered stackup")
    if override is not None:
        if (not isinstance(override, dict) or override.get("source") != "ST"
                or len(override.get("layers", [])) != count
                or not isinstance(spec.get("stackup_reason"), str) or not spec["stackup_reason"].strip()):
            raise ValueError("Explicit stackup requires matching layers, ST source and stackup_reason")
    stack_reason = (
        "KiCad board setup in the upstream project declares 2-layer FR4, 35um copper, "
        "1.51mm dielectric, Er 4.5; not fab-confirmed and no fab stackup document. "
        "SHADOW benchmark scenario only."
        if spec.get("stackup_declared")
        else "Board file declares no stackup; assumed 2-layer FR4, 35um copper, 1.51mm "
             "dielectric, Er 4.5 as an explicit SHADOW benchmark scenario assumption. "
             "Not a project or fab requirement."
    )
    via_reason = "Assumed 20um via plating for the SHADOW scenario; board does not declare it."

    if override is not None:
        stack_reason = spec["stackup_reason"].strip()
        via_reason = "Explicit stack and plating are SHADOW assumptions only."

    sources = {
        "FAB": {
            "grade": "PROCESS", "revision": REPO_COMMIT, "uri": FAB_URI, "sha256": FAB_SHA,
            "locator": f"/fab_tiers/{spec['fab_tier']}", "scope": "benchmark_fab_floor_only",
        },
        "ST": {"grade": "INFERRED", "revision": SCENARIO, "locator": f"{task}/{SCENARIO}/stackup",
               "reason": stack_reason + " " + via_reason},
        "OP": {"grade": "INFERRED", "revision": SCENARIO, "locator": f"{task}/{SCENARIO}/operating_point",
               "reason": "SHADOW scenario assumption: 0.5A single load, 5ns edge, 1.72e-8 ohm-m "
                         "copper resistivity. Not device ratings or project requirements."},
        "LIM_A1": {"grade": "INFERRED", "revision": SCENARIO, "locator": f"{task}/{SCENARIO}/A1",
                   "reason": "Uncalibrated SHADOW bound (max_rise_c=10C), not a datasheet value."},
        "LIM_P1": {"grade": "INFERRED", "revision": SCENARIO, "locator": f"{task}/{SCENARIO}/P1",
                   "reason": "Uncalibrated SHADOW bounds (max_drop_mv=50, max_path_mm=35), "
                             "not a project requirement."},
        "LIM_R1": {"grade": "INFERRED", "revision": SCENARIO, "locator": f"{task}/{SCENARIO}/R1",
                   "reason": "Uncalibrated SHADOW bounds (max_void_mm=0.2, max_stitch_mm=1.0), "
                             "not a project requirement."},
        "LIM_C1": {"grade": "INFERRED", "revision": SCENARIO, "locator": f"{task}/{SCENARIO}/C1",
                   "reason": "Uncalibrated SHADOW bounds (max_loop_mm=6, max_vias=2) for the "
                             "copper-path decoupling loop proxy; not a datasheet value."},
        "LIM_X1": {"grade": "INFERRED", "revision": SCENARIO, "locator": f"{task}/{SCENARIO}/X1",
                   "reason": "Uncalibrated SHADOW bounds (near_mm=0.4, max_exposed_mm=2) for "
                             "geometry-only exposure; not a crosstalk or project requirement."},
    }
    if not isinstance(spec["r1_nets"], list):
        raise ValueError("r1_nets must be a list")
    r1 = {
        "kind": "return_reference",
        "selector": {"nets": list(spec["r1_nets"])},
        "depends_on": [],
        "limits": {"max_void_mm": {"value": 0.2, "source": "LIM_R1"},
                   "max_stitch_mm": {"value": 1.0, "source": "LIM_R1"}},
    }
    if spec.get("r1_only") is True:
        if override is None or any(key in spec for key in ("diff_pair", "c1", "x1")):
            raise ValueError("Standalone R1 needs a stackup and no other rule selectors")
        sources = {key: sources[key] for key in ("FAB", "ST", "OP", "LIM_R1")}
        rules = {"R1": r1}
        included = ["projected_reference"]
        required = ["R1"]
    else:
        rules: dict[str, dict] = {
            "A1": {
                "kind": "ampacity",
                "selector": {"net": spec["power_net"], "source_pin": spec["source_pin"],
                             "load_pin": spec["load_pin"]},
                "depends_on": [],
                "limits": {"max_rise_c": {"value": 10, "source": "LIM_A1"}},
            },
            "P1": {
                "kind": "power_branch",
                "selector": {"net": spec["power_net"], "source_pin": spec["source_pin"],
                             "load_pin": spec["load_pin"]},
                "depends_on": [],
                "limits": {"max_drop_mv": {"value": 50, "source": "LIM_P1"},
                           "max_path_mm": {"value": 35, "source": "LIM_P1"}},
            },
            "R1": r1,
        }
        included = ["steady_ampacity_proxy", "two_leg_copper_path", "projected_reference", "dc_path"]
        required = ["A1", "P1", "R1"]
    if "diff_pair" in spec:
        dp = spec["diff_pair"]
        sources["LIM_D1"] = {
            "grade": "INFERRED", "revision": SCENARIO, "locator": f"{task}/{SCENARIO}/D1",
            "reason": "Uncalibrated SHADOW differential bounds; not a USB/project requirement.",
        }
        rules["D1"] = {
            "kind": "differential_pair",
            "selector": {k: dp[k] for k in ("p", "n", "p_from", "p_to", "n_from", "n_to")},
            "depends_on": ["R1"],
            "limits": {
                "max_skew_mm": {"value": 0.5, "source": "LIM_D1"},
                "gap_min_mm": {"value": 0.15, "source": "LIM_D1"},
                "gap_max_mm": {"value": 0.25, "source": "LIM_D1"},
                "min_coupled_fraction": {"value": 0.8, "source": "LIM_D1"},
                "z_diff_target_ohm": {"value": 100, "source": "LIM_D1"},
                "z_diff_tol_pct": {"value": 10, "source": "LIM_D1"},
            },
        }
        included.append("edge_coupled_zdiff")
        required.append("D1")
    if "c1" in spec:
        c1 = spec["c1"]
        rules["C1"] = {
            "kind": "decoupling_loop",
            "selector": {k: c1[k] for k in ("vdd", "gnd", "ic_v", "ic_g", "cap_v", "cap_g")},
            "depends_on": [],
            "limits": {
                "max_loop_mm": {"value": 6, "source": "LIM_C1"},
                "max_vias": {"value": 2, "source": "LIM_C1"},
            },
        }
        included.append("copper_loop_path")
        required.append("C1")
    if "x1" in spec:
        x1 = spec["x1"]
        rules["X1"] = {
            "kind": "sensitive_exposure",
            "selector": {"victim": x1["victim"], "aggressors": list(x1["aggressors"])},
            "depends_on": [],
            "limits": {
                "near_mm": {"value": 0.4, "source": "LIM_X1"},
                "max_exposed_mm": {"value": 2.0, "source": "LIM_X1"},
            },
        }
        included.append("signal_edge_clearance")
        required.append("X1")

    physical = {
        "schema": "nutpcb.physical/1",
        "task": task,
        "revision": REVISION,
        "scenario": SCENARIO,
        "qualification": "APPROXIMATE",
        "authority": "BENCHMARK_SCENARIO",
        "use": "SHADOW",
        "fab_tier": spec["fab_tier"],
        "fab_source": "FAB",
        "stackup": deepcopy(override) if override is not None else {
            "source": "ST",
            "layers": [{"layer": "F.Cu", "copper_um": 35}, {"layer": "B.Cu", "copper_um": 35}],
            "dielectrics": [{"top": "F.Cu", "bottom": "B.Cu", "h_mm": 1.51, "er": 4.5}],
            "references": [
                {"signal_layer": "F.Cu", "plane_layer": "B.Cu", "plane_net": spec["ground_net"],
                 "model": "outer_microstrip_v1"},
                {"signal_layer": "B.Cu", "plane_layer": "F.Cu", "plane_net": spec["ground_net"],
                 "model": "outer_microstrip_v1"},
            ],
            "via_plating_um": 20,
        },
        "operating_point": {
            "source": "OP", "load_a": 0.5, "edge_ns": 5.0,
            "copper_resistivity_ohm_m": 1.72e-08,
        },
        "included_effects": included,
        "excluded_effects": [
            "thermal_field", "capacitor_esl_esr", "via_discontinuity", "dielectric_loss",
            "xtalk_waveform", "package_contact", "hardware_certification",
        ],
        "required_rules": required,
        "rules_file": "s2-rules.json",
        "sources_file": "sources.json",
    }
    return {
        "physical": physical,
        "sources": {"schema": "nutpcb.sources/1", "entries": sources},
        "rules": {"schema": "nutpcb.rules/1", "task": task, "scenario": SCENARIO, "rules": rules},
    }


def write_json(path: Path, obj: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def main() -> None:
    catalog = json.loads(CATALOG.read_text(encoding="utf-8"))
    entries = {t["id"]: t for t in catalog["tasks"]}
    missing = sorted(set(entries) - set(TASK_SPECS))
    extra = sorted(set(TASK_SPECS) - set(entries))
    if missing or extra:
        raise SystemExit(f"task coverage mismatch missing={missing} extra={extra}")

    catalog_rows = []
    lines = [
        "# S2 SHADOW spec provenance (v1)",
        "",
        "Generated by `scripts/13_v04_backfill_specs.py`. Cohort `s2-shadow-v1`, judge `electrical-judge-v0.4.0`.",
        "",
        "> Every threshold in these bundles is **INFERRED** (uncalibrated benchmark scenario); **no rule is gate-eligible**.",
        "> `qualification` is always `APPROXIMATE`; `authority` is `BENCHMARK_SCENARIO`; `use` is `SHADOW`.",
        "> These are observation-only inputs. They do not replace S1, historical L3, datasheets or hardware validation.",
        "",
        "## Evidence inventory per task",
        "",
        "| task | fab tier | upstream stackup declared | power net | endpoints | missing manual evidence |",
        "|---|---|---|---|---|---|",
    ]
    for task in [t["id"] for t in catalog["tasks"]]:
        spec = dict(TASK_SPECS[task], layers=entries[task]["layers"], fab_tier=entries[task]["fab_tier"])
        bundle = build_bundle(task, spec)
        compiled = compile_contract(bundle)
        spec_sha = canonical_json_sha256(bundle)
        out = OUT / task
        write_json(out / "physical-contract.json", bundle["physical"])
        write_json(out / "sources.json", bundle["sources"])
        write_json(out / "s2-rules.json", bundle["rules"])
        write_json(out / "compiled.json", {
            "schema": "nutpcb.compiled-contract/1",
            "spec_sha256": spec_sha,
            **compiled,
        })
        catalog_rows.append({
            "task_id": task,
            "revision": REVISION,
            "scenario": SCENARIO,
            "fab_tier": spec["fab_tier"],
            "input_sha256": entries[task]["stripped_sha256"],
            "contract_sha256": spec_sha,
            "stackup_declared_upstream": spec["stackup_declared"],
            "threshold_count": compiled["threshold_count"],
            "threshold_grade_counts": compiled["threshold_grade_counts"],
            "inferred_threshold_share": compiled["inferred_threshold_share"],
            "inferred_rules": compiled["inferred_rules"],
            "required_rules": compiled["required_rules"],
        })
        lines.append(
            f"| `{task}` | {spec['fab_tier']} | {'yes' if spec['stackup_declared'] else 'no (assumed)'} "
            f"| `{spec['power_net']}` | `{spec['source_pin']}` -> `{spec['load_pin']}` "
            f"| rated load, rise/drop budgets, return path limits, impedance targets, fab stackup doc |"
        )

    write_json(OUT / "catalog.json", {
        "schema": "nutpcb.s2-spec-catalog/1",
        "cohort": "s2-shadow-v1",
        "judge_revision": "electrical-judge-v0.4.0",
        "qualification": "APPROXIMATE",
        "authority": "BENCHMARK_SCENARIO",
        "use": "SHADOW",
        "note": "All thresholds INFERRED and gate-ineligible; spec backfill only, no S1 data touched.",
        "tasks": catalog_rows,
    })
    lines += [
        "",
        "## Source grades",
        "",
        "- `FAB` = PROCESS, pinned to `data/frozen_bom_snapshot_v0.json` at commit "
        f"`{REPO_COMMIT}` (sha256 `{FAB_SHA}`), scope `benchmark_fab_floor_only` (fab tier floor, not board stackup proof).",
        "- `ST`, `OP`, `LIM_A1`, `LIM_P1`, `LIM_R1`, `LIM_D1` (uni-s3 only), `LIM_C1` and `LIM_X1` = INFERRED with explicit locator + reason.",
        "- Threshold grade counts per task: all `MANUAL=0`, `PROCESS=0`; `inferred_threshold_share=1.0`.",
        "",
        "## Rule applicability notes",
        "",
        "- `A1` ampacity and `P1` power_branch: included for all 9 on the main supply net above.",
        "- `R1` return_reference: included for all 9 on named signal net(s). For 2-layer boards the reference "
        "plane declaration (`B.Cu`/`F.Cu` -> GND) is an unverified SHADOW assumption; evaluator must check real ground copper.",
        "- `D1` differential_pair: included only for `uni-s3` (`/USB_P` / `/USB_N`); other 8 tasks have no verified differential pair.",
        "- `C1` decoupling_loop: included where the frozen board has a real IC supply/ground pin pair and a "
        "capacitor on the same supply net (solar-sensor, uni-s3, drum-io, pressure-control). Tasks without an "
        "IC+capacitor pair on a supply net (temperature-display, vpp-maker, sop-flash, pico-rgb, power-mon) "
        "have no C1 rule rather than a fabricated one.",
        "- `X1` sensitive_exposure: included for all 9 with victim = declared signal net and aggressors = the "
        "paired declared signal net (or main supply net where only one signal net exists). Geometry exposure "
        "only; no crosstalk voltage / NEXT is claimed.",
        "",
    ]
    (OUT / "PROVENANCE.md").write_text("\n".join(lines), encoding="utf-8")
    print(f"wrote {len(catalog_rows)} task bundles under {OUT}")
    for row in catalog_rows:
        print(row["task_id"], row["threshold_count"], row["threshold_grade_counts"], row["inferred_threshold_share"])


if __name__ == "__main__":
    main()
