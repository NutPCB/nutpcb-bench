# Deliverable 7: OpenPCB Bench v0.2.1 Executive Feasibility Summary

- **Release Decision**:
  - Continue internal R&D & Counterfactual Physics Track development: **GO**
  - Public **Unsealed Research Preview** release: **GO** (passed independent release audit on `0024ede`)
  - Formal scientific benchmark or competitive public leaderboard: **NO-GO** (requires larger multi-board corpora and external EM / hardware calibration)
- **Pinned Stack**: `openpcb-v0.2.1-preview` | `electrical-judge-v0.2.1` | `kicad/kicad@sha256:e638b79b...` (`9.0.9`) | `Freerouting v2.6.0` | `kicad-tools v0.30.0` | **API Spend: $0 / 0 tokens**

---

## 1. Summary of Pilot Deliverables & Independent Audit Remediation

| Area | Key Empirical Result & Audit Status |
|---|---|
| **D1: Data Funnel Audit** | `open-schematics` (`n=36`): 100% KiCad 9 load, 50.0% DSN-ready, **5.6%** unpatched DRC-clean, 36.1% strong schematic-PCB consistency, incomplete upstream licensing (`4 MIT, 8 NOASSERTION/NONE, 2 GPL-3.0, 1 CC-BY-SA-4.0`). `PCBench/PCBWorld` (`n=24`, 18 `processed` + 6 `raw`): 0 schematics, 91.7% DSN-ready, **20.8%** DRC-clean. Raw scraped datasets cannot enter the main benchmark uncurated. |
| **D2: Traditional Router Baseline (60 s Budget)** | 9 stratified boards (60 s per-board timeout budget, immutable `reference_manifest` parity enforced): Freerouting v2.6.0 achieved `7/9` zero-unconnected (`4.07 s` mean) and `2/9` DRC-clean; `kct` v0.30.0 achieved `1/9` zero-unconnected and `0/9` DRC-clean (2 timeouts). Stock KiCad 9.0.9 exposes no headless PnS CLI. |
| **D3: Electrical Judge v0.2** | Independently reports Raw KiCad DRC, L1 integrity (`L1_REF_NETLIST_TAMPERED`, closed `Edge.Cuts`, `≤ 8L`, Shapely shorts, NetworkX connectivity, frozen BOM), L2 fab limits, L3 fail-closed physics proxies (`E1_AMPACITY_IPC2221_PROXY`, KCL nodal IR drop, `unary_union` subdivision-invariant return path, `Z0`, pad-to-pad decoupling, edge-rate `NEXT` crosstalk), and L4 hardware spot-check contract. Sanity check: `0/4` annotated known-good FP (95% Clopper-Pearson UB = `52.7%`), `1/1` unannotated interval, `13/13` mutations & adversarial regressions caught (`8/8` pure EFDP). |
| **D4: Signature Track (Counterfactual Physics)** | 1 base 4L board × 5 immutable `1.0 oz` variants (`CF3`/`CF4` pure single-variable; `CF1`/`CF2` compound regime activations), independently reproduced from scratch: **Physics Oracle `5/5` (`0%` EFDP)**, **Freerouting `2/5` (`CF0`+`CF4`, `60%` EFDP)**, **Naive `1/5` (`CF0`, `80%` EFDP)**, **`kct` `0/5`**. |
| **D5: Showcase Track (Maze Current)** | `80 × 80 mm` 2L FR4 prototype (`352.9 mm` unique copper path, verified `2.54 mm` `J1` pitch, dual pad-anchored wall trees `TP1`/`TP2`, 0 DRC errors, 0 unconnected, 39 warnings, short/open mutants caught, 20-file Gerber/drill zip). Excluded from main leaderboard; pending physical fab test. |
| **D6: Static Preview Site & RSI v0** | Static GitHub Pages preview ([docs/index.html](../docs/index.html)) with `UNSEALED PUBLIC PREVIEW` banner, zero secrets/hidden tests, versioned tasks (`task_version`), judge audit log (`judge_version`), and `failure_origin`-tagged failure pool (`auto_closed_loop=false`, `human_review_gate=REQUIRED`). |
| **Independent Audit Hardening** | Closed all blocking audit findings: immutable `1.0 oz` spec parity (`P0-1`), net-deletion immunity across D2 & D4 (`P0-2`, `P1-R2`), 115-segment subdivision invariance (`P0-3`), stale-artifact unlinking across DRC/D1/strip_tracks/Freerouting/`kct` (`P0-4`, `P0-R1`), explicit `kct` `PARTIAL_NONZERO_EXIT` semantics, and clean editable install (`0.2.1`) with locked dependencies and KiCad digest. |

---

## 2. Explicit Scope Boundaries & Next Steps (v0.3 -> v1)

- **Explicit Boundaries**: `n=4` known-good fixtures do **not** statistically prove FPR < 5%; `n=9` boards under a 60 s timeout budget are a small-sample baseline, not a global autorouter upper bound; L3 relies on 2D/2.5D analytical proxies not yet calibrated against 3D EM or physical bench measurements; `1/24` legacy PCBench boards (`navelino_navelino/raw.kicad_pcb`) exhibits upstream KiCad 9.0.9 DRC count jitter; repeated writes to the same DRC filename on macOS Colima intermittently produced unreadable reports. The runner now uses a unique temporary file for each call and publishes the report after validation.
- **Next Steps**:
  1. Expand to ≥ 25 license-verified multi-topology boards (power, mixed-signal, USB-C, high-speed interfaces) with schematic ground truth and physically separated Public Dev / Sealed Hidden splits.
  2. Fabricate and bench-test the Maze Current board and one Counterfactual Physics pair (flying-probe, thermal IR, TDR/scope) to calibrate L3 proxies.
  3. After explicit API budget approval, run containerized LLM agent baselines and launch the v1 **Feedback-Controlled Repair** track alongside human-gated RSI review.
