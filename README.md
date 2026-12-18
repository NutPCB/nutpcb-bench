# OpenPCB Bench v0.2.1 — Physics-Grounded PCB Benchmark Feasibility Prototype

> Renamed from OpenPCB to **OpenPCB Bench** on 2026-12-19 to avoid confusion with the unrelated OpenPCB.app desktop EDA editor; this project is a benchmark, not an editor, and is not affiliated with it.


> **UNSEALED RESEARCH PREVIEW · SMALL-SAMPLE & FIXTURE PILOT RESULTS**
>
> 1. **Unsealed Preview Scope (`UNSEALED_PUBLIC_PREVIEW`)**: This repository is an early feasibility prototype for physics-grounded PCB evaluation. It contains **no secrets, no API tokens, and no hidden test sets**, and is **not** a formal competitive leaderboard.
> 2. **Small-Sample & Fixture Pilot Numbers**: All metrics reported in this repository come from small-sample audits and controlled synthetic fixtures:
>    - **Data Funnel Audit**: `bshada/open-schematics` sample (`n=36`), `PCBench/PCBWorld` sample (`n=24`: 18 `processed` + 6 `raw`), and `PCBWorld` fixtures (`n=4`);
>    - **Traditional Router Ceiling**: stratified sample (`n=9` boards, 60 s timeout budget — insufficient to establish global autorouter ceilings across arbitrary industrial boards);
>    - **Electrical Judge Sanity & Regression Suite**: annotated known-good fixtures (`n=4`; 0/4 false positives corresponds to a one-sided 95% Clopper-Pearson upper bound of ~52.7%, **not** statistical proof of FPR < 5%) + unannotated interval fixture (`n=1`) + controlled mutations and adversarial regressions (`n=13`);
>    - **Signature Track (Counterfactual Physics Variants)**: 1 base 4-layer board × 5 controlled counterfactual variants under immutable `1.0 oz` specs (pure single-variable perturbations `CF3`/`CF4` and compound regime activations `CF1`/`CF2`; mechanism demonstration only).
> 3. **Scoring & Policy Constraints**: Cost uses a **frozen BOM snapshot** ([data/frozen_bom_snapshot_v0.json](data/frozen_bom_snapshot_v0.json)) with live distributor pricing disabled; main leaderboard scope is capped at `≤ 8` copper layers; total LLM API spend in v0 is `$0 / 0 tokens`.
> 4. **Licensing**: Original code, scripts, reports, static preview UI, and self-authored fixtures are licensed under the root [LICENSE](LICENSE) (MIT). External tools and third-party datasets referenced during local audits are documented in [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md) (no raw third-party boards, router binaries, or model weights are redistributed in this repo).

---

## Architecture & Highlights

- **Four-Layer Independently Reported Gate (`electrical-judge-v0.2.1`)**:
  - **Raw KiCad 9.0.9 DRC (`kicad_raw_drc_passed`)**: containerized `kicad-cli pcb drc` with pinned SHA-256 digest and stale-output deletion.
  - **L1 Integrity & Topology (`l1_integrity_passed`)**: immutable reference netlist/footprint/pad parity (`L1_REF_NETLIST_TAMPERED`), true closed `Edge.Cuts` loop check, `≤ 8` copper-layer cap, independent Shapely short detection, NetworkX connectivity graph, and frozen BOM cost estimation.
  - **L2 Fab Capability Envelope (`l2_fab_rules_passed`)**: minimum track width (`≥ 0.127 mm`) and minimum via drill (`≥ 0.25 mm`), reported separately from raw KiCad DRC.
  - **L3 Electrical Physics Proxies (`l3_electrical_proxy`)**: fail-closed on missing declared nets; includes IPC-2221 ampacity proxy (`E1_AMPACITY_IPC2221_PROXY`), KCL nodal-conductance IR drop (`E1_IR_DROP`), geometry-merged (`unary_union`) subdivision-invariant reference-plane return path (`E2_RETURN_PATH_SPLIT`), Hammerstad-Jensen / IPC-2141 impedance (`E3_IMPEDANCE_MISMATCH`), pad-to-pad decoupling distance (`E4_DECOUPLING_DISTANCE`), IPC-2221B HV clearance (`E5_HV_CLEARANCE_IPC2221`), and edge-rate-dependent microstrip crosstalk proxy (`E5_CROSSTALK_NEXT_PROXY`). Boards lacking an electrical spec explicitly report `INDETERMINATE` (interval scoring).
  - **L4 Hardware Spot-Check Interface (`l4_hardware_spot_check`)**: standardized benchtop verification contract (`NOT_EXECUTED_IN_V0_SIM_ONLY`; no physical fabrication test performed yet).
- **Signature Track — Counterfactual Physics Variants**: All solvers share the exact same immutable `spec.json` and `ref_manifest.json`. `CF0` is a low-stress nominal baseline passed by both Naive and Freerouting; `CF3` (load current `0.4 A -> 4.0 A` at `1.0 oz`) and `CF4` (signal edge rate `50 ns -> 0.5 ns` with no added `Z0`) are pure single-variable perturbations; `CF1` (dielectric height `H` + `50 Ω` impedance spec) and `CF2` (reference-plane split + `1 ns` return-path check, no `Z0`) are compound regime activations.
- **Independent Meta-Benchmark Audit Layer (EFDP)**: `EFDP = P(Electrical Fail | Hard Gates Pass)` is tracked separately as a meta-benchmark audit metric and is excluded from main leaderboard ranking.
- **Showcase Track (Non-Leaderboard)**: **Maze Current PCB** — an `80 × 80 mm` 2-layer fabrication-ready prototype with standard `2.54 mm` `J1` header pitch, dual pad-anchored isolated copper wall trees (`TP1`/`TP2`), short/open mutant verification, and a 20-file Gerber + Excellon drill package (pending physical fabrication verification).
- **Bench RSI v0 Interfaces**: Versioned `task_version`, `judge_version`, `failure_origin` tagging (distinguishing real-board failures from synthetic fixtures), and structured failure ingestion ([rsi/failure_pool.jsonl](rsi/failure_pool.jsonl)) with **`auto_closed_loop = false`** and **`human_review_gate = REQUIRED`**.

---

## Deliverables Index

| Deliverable | Report / Artifact | Raw Results JSON | Reproducible Script |
|---|---|---|---|
| D1: Data Funnel Audit | [reports/01_data_funnel_audit.md](reports/01_data_funnel_audit.md) | [results/01_data_funnel_audit.json](results/01_data_funnel_audit.json) | `scripts/01_data_funnel_audit.py` |
| D2: Traditional Router Ceiling | [reports/02_router_ceiling.md](reports/02_router_ceiling.md) | [results/02_router_ceiling.json](results/02_router_ceiling.json) | `scripts/02_router_ceiling.py` |
| D3: Electrical Judge v0.2 | [reports/03_electrical_judge_v0.md](reports/03_electrical_judge_v0.md) | [results/03_judge_validation.json](results/03_judge_validation.json) | `scripts/03_judge_validation.py` |
| D4: Signature Track (Counterfactual Physics) | [reports/04_signature_track.md](reports/04_signature_track.md) | [results/04_signature_counterfactual.json](results/04_signature_counterfactual.json) | `scripts/04_signature_counterfactual.py` |
| D5: Showcase Track (Maze Current PCB) | [reports/05_showcase_maze.md](reports/05_showcase_maze.md) · [Gerber ZIP](data/showcase_maze/maze_current_gerbers.zip) | [results/05_showcase_maze.json](results/05_showcase_maze.json) | `scripts/05_showcase_maze.py` |
| D6: Static Leaderboard Preview | [docs/index.html](docs/index.html) | [docs/data.json](docs/data.json) | `scripts/06_build_leaderboard.py` |
| D7: Executive Feasibility Summary | [reports/07_executive_summary.md](reports/07_executive_summary.md) | — | — |

---

## Local reproduction

Run from the repository root. The included JSON snapshots are sufficient to rebuild the preview. The experiments below regenerate files in the checkout, so use a separate clone to compare with the published run.

### Setup and core checks

Use Python 3.12 and uv. Only the live checks and experiments need Docker with Linux AMD64 support. The static site and offline tests can run without Docker or Freerouting.

```bash
uv venv --python 3.12 .venv
uv pip install --python .venv/bin/python -r requirements.lock.txt
uv pip install --python .venv/bin/python --no-deps -e .
.venv/bin/python -m unittest discover -s tests -p 'test_reproduction.py'
.venv/bin/python scripts/06_build_leaderboard.py
```

For the live regression suite, judge validation and maze demonstration, pull the pinned KiCad image. These checks use the installed Python dependencies, including kct.

```bash
docker pull --platform linux/amd64 kicad/kicad@sha256:e638b79b0321f29395a5b783e94bb9f3c73303e8da15da27b8f5cb4b67a37729
.venv/bin/python tests/test_determinism_and_redlines.py
.venv/bin/python scripts/03_judge_validation.py
.venv/bin/python scripts/05_showcase_maze.py
```

### Router experiments

**D2 and D4 both require Freerouting CLI v2.6.0**, the pinned KiCad image and kct v0.30.0 from the Python lockfile. Extract the executable for your platform from the [Freerouting release](https://github.com/freerouting/freerouting/releases/tag/v2.6.0) to `tools/freerouting/freerouting-cli`. Both scripts check the executables before running.

D4 uses the included synthetic fixtures. D2 uses the committed D1 snapshot and [nine pinned inputs](data/router_inputs_v0.json). Review the [third-party notices](THIRD_PARTY_NOTICES.md) before downloading. The first D2 run below downloads missing boards from GitHub and Hugging Face into the ignored `data/samples/` directory. Omit `--fetch-inputs` to use only local files. A missing board, SHA-256 mismatch or failed track removal stops the run and preserves the previous D2 summary. Existing boards are never overwritten by the downloader.

```bash
chmod +x tools/freerouting/freerouting-cli
.venv/bin/python scripts/04_signature_counterfactual.py
.venv/bin/python scripts/02_router_ceiling.py --fetch-inputs
.venv/bin/python scripts/06_build_leaderboard.py
```

D1 is a separate, live data audit. Running `scripts/01_data_funnel_audit.py` refreshes the sample from upstream services and can change the selection. Use a separate checkout for that audit. If upstream content drifts, D2 requires the original files matching the published hashes.
