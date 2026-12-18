# Deliverable 1: OpenPCB Bench v0 Data Funnel Audit Report

- **Data Capture Version**: `openpcb-v0.1.0` (`results/01_data_funnel_audit.json`, captured 2026-12-18) | **Script & Report Revision**: `openpcb-v0.2.1-preview` (`electrical-judge-v0.2.1`) | **KiCad Pin**: `kicad/kicad@sha256:e638b79b...` (`9.0.9`)
- **Audit Runtime**: 231.78 s (zero API spend, zero external tokens; raw third-party samples are not redistributed in this repository)

## 1. Data Sources & License Provenance Audit

| Source | Total Scale | Declared License | Empirical Upstream Sample Audit & Risk | Direct Main-Leaderboard Eligibility? |
|---|---:|---|---|---|
| `bshada/open-schematics` (HF) | 87,931 rows (355 GB) | `CC-BY-4.0` (Dataset Card) | Audited 15 upstream GitHub repos: `{"MIT": 4, "NOASSERTION/NONE": 8, "GPL-3.0": 2, "CC-BY-SA-4.0": 1}`. **Incomplete upstream licensing metadata; redistribution risk** — the dataset card declares `CC-BY-4.0`, which cannot automatically confirm redistribution rights for each upstream hardware design (`NOASSERTION/NONE` indicates GitHub API detected no standard SPDX license, not confirmed absence of license). | **No direct bulk ingestion**; requires per-repo license verification, allowlisting, and attribution tracking |
| `PCBench/PCBench` (PCBWorld D3 upstream) | 2,365 `.kicad_pcb` files (~1,182 board folders containing `raw` and `processed` files) | `MIT` (repo wrapper) | Ships `.kicad_pcb` files only; **0 folders include schematics (`.kicad_sch`/`.sch`)**. Per-board original hardware licenses still require verification. The 24 sampled files consist of **18 `processed` + 6 `raw`** files and must not be conflated as raw boards. | **Routing baseline / research reference only**; formal public benchmark requires per-board license provenance |
| `LGAI-Research/PCBWorld` | Env + synth + D3 index (677 boards) | Env `BSD-3-Clause` / Engine `GPLv3` / Checkpoints `EXAONE 1.2 NC` | Separate licensing terms apply to environment (`BSD-3-Clause`) vs engine (`GPLv3`); HF weights are **Non-Commercial (NC)** and are **not used** in OpenPCB Bench. | Env & D3 metadata usable as reference; **do not use NC checkpoints** |

## 2. End-to-End Survival Funnel

| Funnel Stage | `open-schematics` (n=36) | `PCBench/PCBWorld` (n=24) | `PCBWorld Fixtures` (n=4) |
|---|---:|---:|---:|
| 0. Raw sample | 36 (100.0%) | 24 (100.0%) | 4 (100.0%) |
| 1. Contains `.kicad_pcb` | 36 (100.0%) | 24 (100.0%) | 4 (100.0%) |
| 2. Headless KiCad 9.0.9 load succeeded | 36 (100.0%) | 24 (100.0%) | 4 (100.0%) |
| 3. Valid geometry & scope (≤8L, Edge.Cuts, ≥2 routable nets) | 29 (80.6%) | 23 (95.8%) | 1 (25.0%) |
| 4. Specctra DSN exportable (autorouter-ready) | **18 (50.0%)** | **22 (91.7%)** | **1 (25.0%)** |
| 5. Reference layout KiCad 9 DRC clean (0 err, 0 unconn) | **2 (5.6%)** | **5 (20.8%)** | 1 (25.0%) *(unrouted fixtures)* |

> **PCBWorld D3 Population Reference**: Out of ~1,182 upstream `PCBench` boards, PCBWorld's `convert_v9` + `drc_fix_v9` + `sort_prefix` pipeline retains **677 boards (57.3%)** in `d3.json` (Easy train=99 / test D3-A=99, Medium train=286 / test D3-B=10, Hard train=292 / test D3-C=10).

## 3. Schematic-to-PCB Netlist Consistency Audit

- **`open-schematics`**:
  - Entries with schematics: 36 / 36
  - `kicad-cli sch export netlist` succeeded: 31 / 36 (legacy KiCad 5 `.sch`, missing symbol libraries, or hierarchical sub-sheets fail export)
  - Mean component reference Jaccard: `0.628`; mean net-name overlap: `0.586`
  - **Strong consistency rate (Ref Jaccard ≥ 0.8 and Net Overlap ≥ 0.8)**: **13 / 36 (36.1%)**
  - **Root cause**: `open-schematics` pairs a single `.kicad_sch` with arbitrary `.kicad_pcb` files found in the same repository (multi-board repos, workshop lessons, library demos), causing frequent schematic-to-PCB mismatch.
- **`PCBench/PCBWorld`**:
  - Directories with schematics: **0**. PCBench/PCBWorld contains `.kicad_pcb` files only, so schematic-to-PCB netlist consistency cannot be audited; PCB pad net assignments must be treated as given.

## 4. Complexity Tiering, Format Drift & Determinism Scope

- **`open-schematics` tiers**: `{"T2_Medium": 12, "EXCLUDED_DEGENERATE": 7, "T3_Hard": 15, "T1_Simple": 2}` | Copper layers: `{"2L": 31, "4L": 4, "6L": 1}` | Format version prefixes: `{"2024": 11, "2022": 6, "2017": 1, "2021": 18}`
- **`PCBench/PCBWorld` tiers**: `{"T1_Simple": 10, "T2_Medium": 7, "T3_Hard": 6, "EXCLUDED_DEGENERATE": 1}` | Copper layers: `{"2L": 24}` | Format version prefixes: `{"4": 9, "2017": 15}`
- **Layer-cap enforcement**: No 70–80 layer boards appeared in sampling, and the judge/ingestion pipeline enforces `copper_layers <= 8` in code (boards exceeding 8 layers are classified as `EXCLUDED_GT8L` and blocked from the main leaderboard).
- **KiCad 9.0.9 determinism scope**: When loading legacy `.kicad_pcb` files lacking field UUIDs, KiCad 9.0.9 generates fresh random UUIDs per load. `openpcb.kicad_runner.canonicalize_drc()` strips UUIDs and sorts violations, stabilizing canonical hashes on **15/15 controlled OpenPCB Bench fixtures and 23/24 sampled PCBench boards**. However, independent testing observed upstream KiCad DRC count jitter on **1/24 legacy PCBench boards** (`navelino_navelino/raw.kicad_pcb`: 37–38 errors, 15–16 shorts across repeated runs; verdict remained FAIL in all 8 runs). Therefore, UUID canonicalization is effective within verified fixtures but cannot be claimed as universally deterministic across arbitrary legacy third-party boards.

## 5. Key Takeaways for OpenPCB Bench

1. **Raw scraped corpora cannot be used directly as benchmark suites**: Unpatched KiCad 9 DRC cleanliness is low (`open-schematics`: 5.6%; `PCBench` mixed `processed`/`raw` sample: 20.8%), alongside schematic-to-PCB mismatches and incomplete upstream license metadata.
2. **Viable curation strategy**: Combine **per-board license-verified open-source boards** with **parametric, controlled real-circuit reference templates** so every main-leaderboard task carries clear licensing, immutable netlist ground truth, and explicit electrical specifications.
3. **RSI v0 intake logged**: 5 data-funnel failure records are ingested into `rsi/failure_pool.jsonl` (`failure_origin=real_board_funnel`, `candidate_status=PENDING_HUMAN_REVIEW`, `human_review_gate=REQUIRED`, `auto_promoted=false`).
