# NutPCB · 板栗

[**nutpcb.com**](https://nutpcb.com/) · [中文入口](https://nutpcb.com/?lang=zh) · [English](https://nutpcb.com/?lang=en) · [GitHub](https://github.com/NutPCB/nutpcb-bench)

NutPCB is an open benchmark for PCB routing. It pairs KiCad design-rule checks with electrical checks to see which failures survive a clean DRC.

板栗是开源 PCB 布线基准。你可以从[三档布线题](https://nutpcb.com/challenges.html?lang=zh#routing-tasks)开始，或查看[通过 DRC 后仍有电气问题的案例](https://nutpcb.com/efdp.html?lang=zh#cases)。

> **UNSEALED PREVIEW · 1 LLM AGENT PILOT (SMALL-SAMPLE)** (`UNSEALED_PUBLIC_PREVIEW`) — Early feasibility prototype with locally reproducible small-sample and fixture results (traditional autorouters, synthetic + open-source human-authored real-board oracles, plus 1 preliminary LLM routing agent pilot: `PCBRouteAgent + deepseek-flash`, `$0.031` off-peak; no secrets, no hidden test sets, **not** a formal competitive leaderboard or industrial reliability claim).

[Submission rules / 提交规则](SUBMISSIONS.md) · [贡献题目 / Propose a routing task](CONTRIBUTING_TASKS.md) · [Changelog / 判定口径与版本记录](CHANGELOG.md) · [Human-Authored Oracles](reports/08_human_oracle_candidates.md) · [Source pilot](reports/source_pilot.md) · [Version-diff review pilot](reports/version_diff_review_pilot.md) · [Feedback study design](reports/feedback_study.md) · [Routing tasks / 三档布线题库](data/phase2/README.md)

---

[12 unranked routing exercises / 12 道独立扩展练习](reports/routing-extension.md) · [题面与取题命令](https://nutpcb.com/challenges.html#extension)

## Core Pilot Numbers (Small-Sample & Fixture Preview)

> **Judge Version Governance (`v0.2.2` → `v0.3.3`; full per-release criteria in [CHANGELOG.md](CHANGELOG.md))**: Hardening the judge to `electrical-judge-v0.3.3` (43-rule strict KiCad DRC `--all-track-errors`, collinear-merged `L2_FAB_TRACK_ANGLE < 135°`, `L1_DUPLICATE_REFDES` incl. numbered `REF1`, `L1_PIN_INTEGRITY` allowing 2-pin `U`/`IC` components) never silently overwrites historical `v0.2.2` scores (guarded fail-closed on older, missing-version, or corrupt ledgers by `assert_historical_ledger_immutable`). All scores are reported as **fractions with sample sizes** (`k/n`), with historical `v0.2.2` results preserved verbatim alongside explicit `v0.3.x` re-evaluation flips below.

| Track / Evaluation | Sample, Budget & Fab Tier | Key Measured Result (`k/n`) | Scope Caveat |
|---|---|---|---|
| **Signature Track — Historical `v0.2.2`** (D4) | 1 base 4L board × 5 immutable `1.0 oz` variants (`CF0–CF4`, **`economy`**) | `v0.2.2` Joint: **Oracle `5/5`** (`0/5` EFDP) · **Freerouting v2.6.0 `2/5`** (`3/5` EFDP) · **PCBRouteAgent + `deepseek-flash` `1/5`** (`2/3` EFDP · n=3 · single agent · single model · legacy v0.2.2, `$0.031`) · **Naive `1/5`** (`4/5` EFDP) · **`kct` v0.30.0 `0/5`** | Historical boards contain `<135°` bends; under `v0.3.x` re-eval all drop to `0/5` Joint (see flip table below); all 3 DeepSeek routed boards committed for offline re-audit |
| **Signature Track — Clean 135° `v0.3.x`** (D4-v0.3) | Same 5 immutable `1.0 oz` variants with 135°-chamfered reference geometry (`economy`) | `v0.3.3` Joint: **Physics Oracle `5/5`** (`0/5` EFDP) · **Naive `1/5`** (`4/5` EFDP) · **Freerouting v2.6.0 `0/5`** (`L2_FAB_TRACK_ANGLE` on `5/5`, EFDP `N/A 0/0`) · **`kct` v0.30.0 `0/5`** | Isolates L3 analytical electrical proxy checks on 135°-chamfered synthetic fixtures under `v0.3.3`; `CF3`/`CF4` pure single-variable, `CF1`/`CF2` compound |
| **Human-Authored Real-Board Oracles** (D8) | `29` repos / `30` boards screened from `awesome-kicad-projects` (`v0.3.3`) | **`3/30` admitted** (`stack-chan` 2L `economy`, `racer-sensors` 4L `fine`, `jtag-wire-adapter` 2L `economy`; L1/L2 hard gates + `--schematic-parity` errors PASS [`stack-chan`: 6 non-blocking mechanical/logo `extra_footprint` warnings]; L3 `INDETERMINATE`, L4 not executed) + `2/30` near-misses | Open-source human-authored KiCad boards verified headlessly for L1/L2 + schematic parity only (not hardware-certified); tracks stripped for solver inputs; pinned by commit + SHA-256, not redistributed in git |
| **Traditional Router Baseline (60 s Budget)** (D2) | `n=9` stratified boards, **60 s timeout**, **`economy`** (`≥0.30 mm` drill) | **Freerouting v2.6.0**: `7/9` 0-unconnected (`4.07 s` mean), `2/9` DRC-clean, Joint `[0/9, 2/9]` (`0` flips under `v0.3.x`) · **`kct` v0.30.0**: `1/9` 0-unconnected, `0/9` DRC-clean (`2` timeouts) | Fixed 60 s budget baseline only; not a global autorouter upper bound |
| **Electrical Judge Sanity & Regressions** (D3) | `n=4` annotated known-good + `n=1` unannotated + `n=16` mutations (`economy`, `v0.3.3`) | `0/4` annotated FP (95% Clopper-Pearson UB `52.7%`) · `1/1` unannotated `INDETERMINATE` · **`16/16`** mutations & adversarial regressions caught (**`8/8`** pure EFDP) | Logic sanity check, not statistical proof of FPR `< 5%` |
| **Data Funnel Audit** (D1) | `open-schematics` (`n=36`) · `PCBench/PCBWorld` (`n=24`: 18 `processed`, 6 `raw`) | Raw ref DRC-clean: `2/36` (`open-schematics`) / `5/24` (`PCBench`); DSN-ready: `18/36` / `22/24` | Raw datasets require curation & per-board license verification |
| **Showcase Track (Non-Leaderboard)** (D5) | `80 × 80 mm` 2L Maze Current PCB (`economy`) | `0` DRC errors, `0` unconnected (`39` warnings), `2.54 mm` `J1` pitch, short/open mutants caught, 20-file Gerber/drill zip | Outreach prototype; pending physical fabrication & bench test |

### Historical `v0.2.2` → `v0.3.x` Re-Evaluation Flip Ledger (No Silent Overwrites)

Re-evaluating the historical `v0.2.2` D2, D4, and D4b boards unmodified under `electrical-judge-v0.3.x` reveals exact score flips caused by strict 43-rule KiCad DRC and the collinear-merged `<135°` bend gate (full per-board records preserved inside `results/02_router_ceiling.json`, `results/04_signature_counterfactual.json`, and `results/04b_llm_agent_deepseek.json`):

| Suite / Solver (Historical Unmodified Boards) | `v0.2.2` Hard Gates | `v0.3.x` Hard Gates | `v0.2.2` Joint | `v0.3.x` Joint | `v0.2.2` EFDP | `v0.3.x` EFDP | Primary Flip Cause under `v0.3.x` |
|---|---:|---:|---:|---:|---:|---:|---|
| D4 Historical Physics Oracle (`CF0–CF4`) | `5/5` | `0/5` | `5/5` | `0/5` | `0/5` | `N/A (0/0)` | `L2_FAB_TRACK_ANGLE` (`90°` corners on historical synthetic boards; fixed in `D4-v0.3` → `5/5`) |
| D4 Historical Freerouting v2.6.0 (`CF0–CF4`) | `5/5` | `0/5` | `2/5` | `0/5` | `3/5` | `N/A (0/0)` | `L2_FAB_TRACK_ANGLE` (`1×45°` or `1×90°` bend per board) |
| D4 Historical Naive (`CF0–CF4`) | `5/5` | `0/5` | `1/5` | `0/5` | `4/5` | `N/A (0/0)` | `L2_FAB_TRACK_ANGLE` (historical `90°` & `124°` jogs; fixed in `D4-v0.3` → `5/5` Hard, `1/5` Joint, `4/5` EFDP) |
| D4 Historical `kct` v0.30.0 (`CF0–CF4`) | `0/5` | `0/5` | `0/5` | `0/5` | `N/A (0/0)` | `N/A (0/0)` | `0` flips (already `0/5`) |
| D4b Historical `PCBRouteAgent + deepseek-flash` | `3/5` | `0/5` | `1/5` | `0/5` | `2/3` · n=3 · single agent · single model · legacy v0.2.2 | `N/A (0/0)` | `CF1/CF2/CF4` all fail **both** `L2_DRC_ISOLATED_COPPER` (floating `In1.Cu` GND pour) and `L2_FAB_TRACK_ANGLE` (`90°` bend) |
| D2 Traditional Router Baseline (`n=9`, Freerouting) | `2/9` | `2/9` | `[0/9, 2/9]` | `[0/9, 2/9]` | `[0/2, 2/2]` | `[0/2, 2/2]` | `0` flips (passing boards remain clean under `v0.3.x`) |

> **Layer A vs. Layer B Attribution Note**: Real CF0–CF4 `.kicad_pcb` files had unique refdes (`U1/U2/J1/C1`) and valid multi-pin footprints (`C1` 2-pin, `U1/U2` 4-pin), while genuinely exhibiting `<135°` trace bends (**Layer A** — addressed by Judge `v0.3.0` + `D4-v0.3` + Human Oracles). Visual artifacts such as repeated `U1`/`C1` labels per pad or schematic-style symbols in static previews belong strictly to **Layer B** (website rendering) and do not affect board netlists or judge verdicts.

### Preliminary LLM Agent Pilot (`PCBRouteAgent + deepseek-flash`, CF0–CF4)

- **Configuration & Wrapper Disclosures**: Evaluated `chip-ai-agent/PCBRouteAgent` (`arXiv:2611.08175`) with GPLv3 `PCBWorld-Engine` isolated inside Docker (exchanging only `.kicad_pcb`/JSON with unmodified `electrical-judge-v0.2.2`, `economy` tier). Model: **`deepseek-flash`** (`https://api.deepseek.com`), **non-thinking mode** (`thinking={"type": "disabled"}`, `max_tokens=8192`, `repair_rounds=4`), with wrapper **`executor_calls` overridden to `640`** (paper `bench` default `max(400, 80 * n_edges)`, overriding model-proposed `40 / 40 / 400` on CF1/CF2/CF4).
- **Headline Results**: **Joint Pass `1/5` (`20.0%`)** · **Hard Gates `3/5` (`60.0%`)** · **Independent EFDP Audit `2/3` (n=3 · single agent · single model · legacy v0.2.2)** · **15 LLM calls**, **234,280 total tokens** (`213,813` prompt [`90,240` cache hit / `123,573` miss] + `20,467` completion), **`$0.031` off-peak** (`$0.031087`; `$0.062174` peak).
- **Small-Sample Preview Caveat**: Single model/config on 5 synthetic counterfactual variants from 1 base board; `CF0` and `CF3` failed `GlobalPlanner` validation after 4 repair rounds without producing a routed PCB (counted as `FAIL` in the 5-board Joint Pass Rate `1/5` and excluded from the `N_hard = 3` EFDP denominator). Do **not** extrapolate to general LLM PCB design capability or formal leaderboard claims.

| Scenario | Global Plan | Routed Edges | Hard Gates | Joint | EFDP Audit | Tokens (`In / Out`) | Off-Peak Cost | Failed Rules |
|---|---:|---:|:---:|:---:|:---:|---:|---:|---|
| `CF0_Baseline_Nominal` | FAIL (5r) | `0/8` (unrouted) | — | **FAIL** | `N/A` | `75,469 / 8,720` | `$0.0108` | `GLOBAL_PLAN_VALIDATION_FAILED` (`V2/V4/V6`) |
| `CF1_Stackup_ThickCore_H080` | PASS (2r) | `8/8` | **PASS** | **FAIL** | **True** | `26,680 / 2,295` | `$0.0045` | `E3_IMPEDANCE_MISMATCH` (`Z0=111.97 Ω` vs `50 Ω`) |
| `CF2_RefPlane_Split_Slot` | PASS (1r) | `8/8` | **PASS** | **FAIL** | **True** | `11,478 / 1,441` | `$0.0025` | `E2_RETURN_PATH_SPLIT` (`3.000 mm` split) |
| `CF3_Current_Escalation_4A` | FAIL (5r) | `0/8` (unrouted) | — | **FAIL** | `N/A` | `74,038 / 5,968` | `$0.0091` | `GLOBAL_PLAN_VALIDATION_FAILED` (`V5/V6`) |
| `CF4_FastEdge_Crosstalk_05ns` | PASS (2r) | `8/8` | **PASS** | **PASS** | **False** | `26,148 / 2,043` | `$0.0042` | — (`NEXT 0.0% ≤ 5.0%`) |
| **Total (5 boards)** | **3/5** | **3× `8/8`** | **3/5** | **1/5 (20.0%)** | **2/3** · n=3 · single agent · single model · legacy v0.2.2 | **`213,813 / 20,467`** | **`$0.0311`** | Raw record: [results/04b_llm_agent_deepseek.json](results/04b_llm_agent_deepseek.json) |

---

## Quick Start

Run from the repository root using Python 3.12 and `uv` (or a standard-library venv if you do not have `uv` — see the note after the first command block). Offline unit tests and the static preview site require neither Docker nor Freerouting.

### 1. Setup & Offline Checks

```bash
uv venv --python 3.12 .venv
uv pip install --python .venv/bin/python -r requirements.lock.txt
uv pip install --python .venv/bin/python --no-deps -e .
.venv/bin/python -m unittest discover -s tests -p 'test_reproduction.py'
.venv/bin/python scripts/06_build_leaderboard.py
```

No `uv`? The standard-library venv works as a drop-in for the three setup lines (verified on Python 3.13.12); every later command already calls `.venv/bin/python`, so nothing else changes:

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.lock.txt
.venv/bin/python -m pip install --no-deps -e .
```

### 2. Live Judge & Regression Suite (Pinned KiCad 9.0.9 Container)

Requires Docker with `linux/amd64` support:

```bash
docker pull --platform linux/amd64 kicad/kicad@sha256:e638b79b0321f29395a5b783e94bb9f3c73303e8da15da27b8f5cb4b67a37729
.venv/bin/python tests/test_determinism_and_redlines.py
.venv/bin/python scripts/03_judge_validation.py
.venv/bin/python scripts/08_human_oracle_funnel.py
.venv/bin/python scripts/05_showcase_maze.py --output-json data/samples/repro_runs/05_showcase_maze.json
```

### 3. Traditional Router Baselines (SHA-256 Verified Freerouting v2.6.0 + `kct` v0.30.0)

D2 and D4 require **Freerouting CLI v2.6.0** and `kct` v0.30.0 (from `requirements.lock.txt`). Download and verify the SHA-256-pinned Freerouting archive for your platform automatically (refuses to extract on checksum mismatch):

```bash
.venv/bin/python -m openpcb.routers --fetch-freerouting
.venv/bin/python -m openpcb.routers --verify-freerouting
.venv/bin/python scripts/04_signature_counterfactual_v030.py
.venv/bin/python scripts/02_router_ceiling.py --fetch-inputs --output-json data/samples/repro_runs/02_router_ceiling.json
.venv/bin/python scripts/06_build_leaderboard.py
```

- **Historical Ledger Immutability**: Legacy `v0.2.x` result ledgers (`results/02_router_ceiling.json`, `results/04_signature_counterfactual.json`, `results/05_showcase_maze.json`) and their board/report/RSI directories are guarded fail-closed under `electrical-judge-v0.3.3` (including on corrupt, non-object, or missing-version ledgers). Passing `--output-json` writes isolated artifacts into gitignored `data/samples/repro_runs/` without modifying historical files or `rsi/`.

- Pinned Freerouting CLI v2.6.0 archive and extracted binary SHA-256 checksums for all 5 platforms (`linux-arm64`, `linux-x64`, `macos-arm64`, `macos-x64`, `windows-x64`) live in [openpcb/versions.py](openpcb/versions.py) and are enforced fail-closed by `verify_freerouting_binary()`.
- D2 uses the committed D1 snapshot and [nine SHA-256 pinned inputs](data/router_inputs_v0.json). Review [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md) before using `--fetch-inputs`; omit `--fetch-inputs` to use local files only.
- D1 (`scripts/01_data_funnel_audit.py`) is a separate live upstream sampling script; run it in a separate checkout if comparing against the published snapshot.

---

### Freerouting S1 · project minima

[逐题对照与复跑说明 / Per-board comparison](reports/freerouting-project-minima.md) · [New baseline](docs/data/freerouting-project-minima.json) · [Frozen original](results/v0.4/freerouting_rerun.json)

Script 12 now aligns the default DSN class with each project's width, via diameter,
drill and annular-ring constraints. The nine-task rerun reduced reported KiCad
errors from 302 to 3. Hard passes remained 6/9. The runner writes a separate
`freerouting-project-minima.json` in its fresh run directory. The historical S1 and
S2 feeds stay frozen. Use commit `73bc105` for the earlier export policy.

### Rebuild the S2 Shadow evidence

Use Docker and the repository's Python dependencies. Install the pinned Freerouting binary, then run:

```bash
python -m openpcb.routers --fetch-freerouting
python scripts/12_v04_freerouting_rerun.py --run-dir data/samples/s2-replay
python scripts/14_v04_s2_shadow_leaderboard.py --run-dir data/samples/s2-replay --output-dir data/samples/s2-replay-feeds
NUTPCB_S2_RUN="$PWD/data/samples/s2-replay" python -m unittest discover -s tests -p 'test_s2_verifier.py' -v
```

The first script fetches pinned upstream commits and checks the task's file, reference manifest and stripped PCB hashes. Pass `--cache /path/to/git-objects` to reuse an upstream object cache. The second script verifies every routed PCB against the new run ledger before exporting either feed. Fresh KiCad serialization can assign new UUIDs. The new ledger records the exact hashes for that run. Use new directories for each run and export.

The public task command replays the historical oracle from Git commit `172bc1c`. Checkouts need that commit in their Git history. New benchmark verdicts report judge v0.4.1. A physical contract may declare `"differential_pairs": [{"p": "/USB_P", "n": "/USB_N"}]` for Craft classification. Electrical evaluation of a pair still uses a separate D1 rule and its limits.

## Deliverables Index

| Deliverable | Report / Artifact | Raw Results JSON | Reproducible Script |
|---|---|---|---|
| D1: Data Funnel Audit | [reports/01_data_funnel_audit.md](reports/01_data_funnel_audit.md) | [results/01_data_funnel_audit.json](results/01_data_funnel_audit.json) | `scripts/01_data_funnel_audit.py` |
| D2: Traditional Router Baseline (60 s Budget) | [reports/02_router_ceiling.md](reports/02_router_ceiling.md) | [results/02_router_ceiling.json](results/02_router_ceiling.json) | `scripts/02_router_ceiling.py --fetch-inputs --output-json data/samples/repro_runs/02_router_ceiling.json` |
| D3: Electrical Judge v0.3 | [reports/03_electrical_judge_v0.md](reports/03_electrical_judge_v0.md) | [results/03_judge_validation.json](results/03_judge_validation.json) | `scripts/03_judge_validation.py` |
| D4: Signature Track (Historical v0.2.2 Frozen + v0.3.x Flip Ledger) | [reports/04_signature_track.md](reports/04_signature_track.md) | [results/04_signature_counterfactual.json](results/04_signature_counterfactual.json) | `scripts/04_signature_counterfactual.py --output-json data/samples/repro_runs/04_sig.json` |
| D4-v0.3: Clean 135° Counterfactual Physics Baseline (v0.3.x) | README Flip Ledger & Table above | [results/04_signature_counterfactual_v030.json](results/04_signature_counterfactual_v030.json) | `scripts/04_signature_counterfactual_v030.py` |
| D4b: LLM Agent Pilot (`PCBRouteAgent + deepseek-flash`) | README section above | [results/04b_llm_agent_deepseek.json](results/04b_llm_agent_deepseek.json) | Isolated PCBRouteAgent Docker + NutPCB Judge (3 routed PCBs committed) |
| D5: Showcase Track (Maze Current PCB) | [reports/05_showcase_maze.md](reports/05_showcase_maze.md) · [Gerber ZIP](data/showcase_maze/maze_current_gerbers.zip) | [results/05_showcase_maze.json](results/05_showcase_maze.json) | `scripts/05_showcase_maze.py --output-json data/samples/repro_runs/05_showcase_maze.json` |
| D6: Static Leaderboard Preview | [docs/index.html](docs/index.html) | [docs/data.json](docs/data.json) | `scripts/06_build_leaderboard.py` |
| D7: Executive Feasibility Summary | [reports/07_executive_summary.md](reports/07_executive_summary.md) | — | — |
| D8: Human-Engineered Real-Board Oracles (`awesome-kicad-projects`) | [reports/08_human_oracle_candidates.md](reports/08_human_oracle_candidates.md) | [data/human_oracles/sources.json](data/human_oracles/sources.json) · [screening.json](data/human_oracles/screening.json) | `scripts/08_human_oracle_funnel.py` |
| D9: Version-Diff Review Pilot (Unscored, Non-Leaderboard) | [reports/version_diff_review_pilot.md](reports/version_diff_review_pilot.md) | [tasks.json](data/version_diff_review/tasks.json) · [oracle.json](data/version_diff_review/oracle.json) | `scripts/11_version_diff_review.py validate` |

---

## Evaluation Architecture, Hard Gates & Formal EFDP Definition

### Four-Layer Independently Reported Judge (`electrical-judge-v0.3.3`)

- **L1 Integrity & Anti-Cheat Hard Gate (`l1_integrity_passed`)**:
  - KiCad 9.0.9 load success, `≤ 8` copper-layer cap, closed `Edge.Cuts` loop, independent Shapely cross-net short detection, and NetworkX pad-connectivity graph.
  - **Component Reference & Pin-Count Integrity (`v0.3.3`)**:
    - Unique component reference designators (`L1_DUPLICATE_REFDES`: rejects duplicate `U1`, `R1`, `C1`, `REF1`, etc., ignoring only KiCad placeholder/graphical tokens `REF`/`REF**`/`G***`/`LOGO*`/`#*`/`FID*`)
    - Electrical pin-count integrity (`L1_PIN_INTEGRITY`: enforces `≥ 2` distinct electrical pins for `R/C/L/FB/D/LED/F/U/IC` — permitting legitimate 2-pin `U` modules — and `≥ 3` pins for transistors `Q`)
  - **Immutable Reference Parity** (verified against versioned `ref-manifest-v0.2.2`; legacy/incomplete manifests fail closed with `L1_REF_MANIFEST_INCOMPLETE`):
    - Netlist / footprint / pad parity (`L1_REF_NETLIST_TAMPERED`)
    - Board outline `Edge.Cuts` geometric parity via symmetric difference & Hausdorff distance (`L1_OUTLINE_TAMPERED`, blocks expanding or reshaping the board outline to evade routing congestion)
    - Keepout / rule-area geometric union parity per `(layer, restriction_flag)` (`L1_KEEPOUT_TAMPERED`, invariant to splitting a keepout into adjacent polygons)
    - Mounting-hole position, NPTH attribute, and full 2D round/slot drill geometry lock (`L1_MOUNTING_HOLE_TAMPERED`)
    - Footprint courtyard (`F.CrtYd` / `B.CrtYd`) lock (`L1_COURTYARD_TAMPERED`)
- **L2 Raw KiCad 9.0.9 DRC (`kicad_raw_drc_passed`) & Fab Capability Envelope (`l2_fab_rules_passed`)** (reported separately):
  - **Strict Raw KiCad DRC (`v0.3.3`)**: pinned containerized `kicad-cli pcb drc --all-track-errors` (plus `--schematic-parity` in D8 human-oracle verification; missing `schematic_parity` array fails closed when requested, and unchecked parity always reports `null`, never `0`) with 43 copper/mechanical/DFM/topology `rule_severities` promoted to `error` (excluding headless external library warnings `lib_footprint_*` and cosmetic silk/text warnings), stale-output deletion, and unique temporary report paths (`error_count == 0` and `unconnected_count == 0`). When `fab_tier="fine"` is selected, KiCad DRC automatically stages a tier-synced temporary `.kicad_pro` while preserving any task `.kicad_dru` and explicit project constraints; solver-generated `*_kct.kicad_dru` files are stripped prior to independent DRC, and unpinned `.kicad_dru`/`.kicad_pro` files in cached input directories are rejected fail-closed.
  - **L2 Fab Envelope (Parameterized by Fab Tier + Collinear-Merged `≥ 135°` Bend Gate)**: independent geometric checks against rule-relaxation tampering (`L2_FAB_MIN_TRACK`, `L2_FAB_MIN_DRILL`, `L2_FAB_MIN_ANNULAR_RING`, `L2_FAB_DRILL_TO_COPPER` with rotated pad/slot geometry and self-object exclusion, `L2_FAB_SOLDER_MASK_SLIVER` with rotated pads) plus **`L2_FAB_TRACK_ANGLE`** (`v0.3.3`: merges collinear/overlapping/contiguous straight segments per `(net, layer)` BEFORE vertex & angle analysis so collinear subdivision/duplication cannot bypass the check; rejects straight-track free interior bends `< 135°` with `1.0°` tolerance → `< 134.0°`, while explicitly exempting curved arcs `PCB_ARC`, genuine T-junctions `≥ 3` distinct directions, pad exits, and layer-change vias; same-layer via hubs still flag acute `< 89.0°` acid traps). `evaluate_board(..., fab_tier=...)` looks up limits and surcharge from `fab_tiers` in [data/frozen_bom_snapshot_v0.json](data/frozen_bom_snapshot_v0.json) (default: **`economy`**) and refuses loosening overrides below the billed tier:

| Fab Tier | Min Drill | Min Track | Min Annular Ring | Min Drill-to-Copper | Min Mask Web | Illustrative Tier Surcharge | Qualitative Cost / Yield Tradeoff |
|---|---:|---:|---:|---:|---:|---:|---|
| **`economy`** *(default; all v0.2.2 boards)* | `0.30 mm` | `0.127 mm` | `0.125 mm` | `0.20 mm` | `0.075 mm` | `+$0` | Standard budget 2L/4L mechanical drill: illustrative `$0` tier surcharge and qualitatively wider drill-registration margin; constrains dense fine-pitch fanout. |
| **`fine`** *(opt-in per task)* | `0.25 mm` | `0.10 mm` | `0.10 mm` | `0.175 mm` | `0.075 mm` | `+$12` *(illustrative)* | Fine mechanical drill & tighter pitch: unlocks denser BGA/QFN escape routing with an illustrative `+$12` assumption and qualitatively tighter drill-registration margin. |

  > **Cost & Yield Disclosure**: The +$12 fine-tier surcharge is an illustrative benchmark cost assumption. It is not a verified manufacturer quotation. Fabrication yield tradeoffs are qualitative and have not been experimentally calibrated.

  - **Per-Board Fab Tier Assignment (v0.2.2)**: Every committed pilot board (`CF0–CF4`, all 9 D2 baseline boards, D3 `KG1–KG5` & mutations, and D5 Maze Current) explicitly records and uses **`economy` (`≥ 0.30 mm` drill)** because all existing fixtures and Freerouting outputs have minimum via drill `≥ 0.30 mm`.
- **L3 Electrical Physics Proxies (`l3_electrical_proxy`)**:
  - Strictly fail-closed when any spec-declared net is missing or unrouted (`E*_NET_MISSING`): IPC-2221 ampacity proxy (`E1_AMPACITY_IPC2221_PROXY`), KCL nodal-conductance IR drop (`E1_IR_DROP`), geometry-merged (`unary_union`) subdivision-invariant reference-plane return path (`E2_RETURN_PATH_SPLIT`), Hammerstad-Jensen / IPC-2141 impedance (`E3_IMPEDANCE_MISMATCH`), pad-to-pad decoupling distance (`E4_DECOUPLING_DISTANCE`), IPC-2221B HV clearance (`E5_HV_CLEARANCE_IPC2221`), and edge-rate microstrip crosstalk proxy (`E5_CROSSTALK_NEXT_PROXY`).
  - Boards without an electrical spec return `INDETERMINATE` (never assumed to pass or fail).
- **L4 Hardware Spot-Check Interface (`l4_hardware_spot_check`)**: standardized benchtop verification contract (`NOT_EXECUTED_IN_V0_SIM_ONLY`; no physical fabrication tests executed in v0).

### Formal Definition of Hard Gates & EFDP (Meta-Benchmark Audit Layer)

EFDP (**Electrical Failure rate after DRC Pass**) is an **independent meta-benchmark audit metric** and is **excluded from main leaderboard ranking**.

1. **Exact Definition of `HardGates`** (`drc_passed` in verdict JSON):

   $$\text{HardGates}(b) \equiv \text{L1\_Integrity}(b) \land \text{L2\_RawKiCadDRC}(b) \land \text{L2\_FabEnvelope}(b)$$

2. **Exact EFDP Denominator & Interval Formula** (matching `openpcb/judge.py:aggregate_meta_metrics`):

   Let $H = \{b : \text{HardGates}(b) = \text{PASS}\}$ and $N_{\text{hard}} = |H|$. Partition $H$ into:
   - $N_{\text{efdp}} = |\{b \in H : \text{L3}(b) = \text{FAIL}\}|$ (definite electrical failures after all hard gates pass)
   - $N_{\text{indet}} = |\{b \in H : \text{L3}(b) = \text{INDETERMINATE}\}|$ (hard-gate-passing boards lacking an electrical spec)
   - $N_{\text{pass}} = |\{b \in H : \text{L3}(b) = \text{PASS}\}|$

   Then:
   - If $N_{\text{hard}} = 0$, $\text{EFDP} = \text{N/A}$ (`null`).
   - Otherwise, **`INDETERMINATE` boards remain in the denominator $N_{\text{hard}}$** and EFDP is reported as an exact `[lower, upper]` interval:

     $$\text{EFDP} \in \left[\frac{N_{\text{efdp}}}{N_{\text{hard}}},\; \frac{N_{\text{efdp}} + N_{\text{indet}}}{N_{\text{hard}}}\right]$$

   - When every hard-gate-passing board carries an electrical spec ($N_{\text{indet}} = 0$, as in the Signature Track), the interval collapses to the exact point ratio $N_{\text{efdp}} / N_{\text{hard}}$.

3. **Why retain `INDETERMINATE` boards in the denominator (interval) instead of dropping them?**
   - **Prevents denominator cherry-picking**: dropping unannotated boards silently shrinks $N_{\text{hard}}$ and makes sparsely annotated cohorts look artificially sharp.
   - **Consistent with Main Leaderboard Joint Pass Rate**: both Joint Pass Rate (`[joint_true / N, (joint_true + joint_indet) / N]`) and EFDP represent missing electrical specifications explicitly as epistemic uncertainty rather than implicit pass or silent exclusion.

---

## Audit Details, Scope Boundaries, Governance & Licensing

- **Small-Sample & Pilot Sizing Boundaries**:
  - D1 (`n=36` `open-schematics`, `n=24` `PCBench/PCBWorld`, `n=4` `PCBWorld` fixtures), D2 (`n=9` boards under a fixed 60 s per-board timeout budget), D3 (`n=4` annotated known-good fixtures -> one-sided 95% Clopper-Pearson FPR upper bound `52.7%`, plus `n=1` unannotated interval fixture and `n=13` mutations/regressions), and D4 (`1` base 4L board × `5` counterfactual variants) validate benchmark mechanics only and do **not** establish statistical ceilings or industrial-grade electrical reliability.
  - **Known upstream KiCad caveat**: `1/24` legacy PCBench boards (`navelino_navelino/raw.kicad_pcb`) exhibits upstream KiCad 9.0.9 DRC count jitter across identical runs; all controlled NutPCB fixtures and `23/24` sampled PCBench boards produce deterministic canonical DRC hashes.
- **Cost Model & Parameterized Fab Tiers**:
  - Cost uses a strictly offline **frozen BOM snapshot** ([data/frozen_bom_snapshot_v0.json](data/frozen_bom_snapshot_v0.json)) with `live_api_pricing_allowed = false`. Main leaderboard scope is capped at `≤ 8` copper layers.
  - Fab capability thresholds (`economy` `0.30 mm` vs `fine` `0.25 mm` drill) and their illustrative tier surcharges (`+$0` vs `+$12`) are read from `fab_tiers` in `frozen_bom_snapshot_v0.json`. The +$12 fine-tier surcharge is an illustrative benchmark cost assumption. It is not a verified manufacturer quotation. Fabrication yield tradeoffs are qualitative and have not been experimentally calibrated.
- **Bench RSI v0 Interfaces**:
  - Versioned `task_version`, `judge_version`, `failure_origin` tagging (`real_board_funnel` / `real_board_router` / `synthetic_mutation` / `counterfactual_fixture`), and structured failure ingestion ([rsi/failure_pool.jsonl](rsi/failure_pool.jsonl)) with **`auto_closed_loop = false`** and **`human_review_gate = REQUIRED`**.
- **Licensing & Third-Party Notices**:
  - Original code, scripts, reports, static preview UI, and self-authored fixtures are licensed under the root [LICENSE](LICENSE) (MIT). The scope note for this license lives in [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md#scope-of-the-root-mit-license).
  - External tools and third-party datasets referenced during local audits are documented in [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md); no raw third-party boards, router binaries, or model weights are redistributed in this repository.
