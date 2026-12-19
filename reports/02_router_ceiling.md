# Deliverable 2: Traditional Router Baseline Report (60 s Budget)

- **Bench Version**: `openpcb-v0.2.1-preview` | **KiCad DRC Pin**: `9.0.9` | **Per-Board Timeout Budget**: `60 s` | **Total Runtime**: 314.04 s
- **Evaluation Protocol**: 9 stratified real open-source and fixture boards. All existing tracks and vias are stripped via `pcbnew`, an immutable `reference_manifest` is extracted prior to routing, each traditional router routes from scratch under a 60 s timeout, and outputs are evaluated by containerized KiCad 9.0.9 DRC + Electrical Judge v0.2.1.

D2 requires every board in [the pinned pilot](../data/router_inputs_v0.json). Missing or changed inputs stop the run. Router failures and timeouts stay in the denominator. Connectivity and DRC columns describe the output board. A fresh board from a nonzero `kct` exit is labeled `PARTIAL_NONZERO_EXIT` and inspected separately.

## 1. Aggregate 60 s Budget Baseline Summary (Small Sample, n=9)

| Traditional Router | Version | 100% Connectivity (0 Unconn) | KiCad 9 DRC Clean | Mean Route Time | Joint Pass Rate Interval (Unannotated Specs) |
|---|---|---:|---:|---:|---|
| **Freerouting CLI** | `v2.6.0` | 7/9 (77.8%) | **2/9 (22.2%)** | 4.071 s | `[0.0, 0.2222]` |
| **kicad-tools (`kct route`)** | `v0.30.0` (`negotiated`) | 1/9 (11.1%) | **0/9 (0.0%)** | 21.802 s | `[0.0, 0.0]` |
| **KiCad PnS (Headless)** | Stock KiCad `9.0.9` | N/A (not exposed headlessly) | N/A | N/A | Requires building `PCBWorld-Engine` (GPLv3 C++ fork) |

> **Headless KiCad PnS Blocker**: Stock KiCad 9.0.9 (`kicad-cli` + `pcbnew` Python API) does **not** expose headless Push-and-Shove (PnS) autorouting (`PNS::ROUTER` resides in the interactive GUI tool layer). Running KiCad PnS headlessly requires compiling LG AI Research's `PCBWorld-Engine` (GPLv3 C++ fork). External literature reference (*not locally re-run*, from PCBWorld arXiv:2607.05915 Table 3, D3-A 99 small boards): Freerouting CP=0.80, KRT CP=0.74, PPO+PnS CP=0.86, GPT-5.4+PnS CP=0.65.

The archived run had seven nonzero `kct` exits with output and two timeouts. The single zero-unconnected output still had one DRC error. The JSON status labels have been corrected using the recorded exit codes. All measurements and timings are unchanged.

## 2. Breakdown by Complexity Tier

- **Freerouting CLI**: `{"T1_Simple": {"n": 4, "drc_clean": 2, "zero_unconn": 3}, "T2_Medium": {"n": 3, "drc_clean": 0, "zero_unconn": 2}, "T3_Hard": {"n": 2, "drc_clean": 0, "zero_unconn": 2}}`
- **kicad-tools (`kct`)**: `{"T1_Simple": {"n": 4, "drc_clean": 0, "zero_unconn": 1}, "T2_Medium": {"n": 3, "drc_clean": 0, "zero_unconn": 0}, "T3_Hard": {"n": 2, "drc_clean": 0, "zero_unconn": 0}}`

## 3. Per-Board Empirical Results

| Task ID | Tier | Board Spec (Layers / Nets) | Freerouting v2.6.0 | kct v0.30.0 (`negotiated`) |
|---|---|---|---|---|
| `canon_fix_pcbw_fix_02_crossover_board` | `T1_Simple` | 2L / 3 nets | PASS (err=0, unconn=0, 2.679 s) | FAIL (err=0, unconn=7, 4.745 s) |
| `real_pcbench_t1_simple_pcb_005_easy_kitspace_grove_` | `T1_Simple` | 2L / 4 nets | PASS (err=0, unconn=0, 2.488 s) | FAIL (err=0, unconn=2, 5.149 s) |
| `real_pcbench_t1_simple_pcb_020_not_in_d3_Practicas-` | `T1_Simple` | 2L / 4 nets | FAIL (err=1, unconn=0, 2.198 s) | FAIL (err=1, unconn=0, 2.277 s) |
| `real_pcbench_t2_medium_pcb_019_not_in_d3_Hardware_P` | `T2_Medium` | 2L / 8 nets | FAIL (err=5, unconn=0, 2.487 s) | FAIL (err=14, unconn=39, 21.114 s) |
| `real_pcbench_t2_medium_pcb_011_medium_kitspace_esp8` | `T2_Medium` | 2L / 10 nets | FAIL (err=102, unconn=0, 3.184 s) | FAIL (err=24, unconn=37, 12.375 s) |
| `real_pcbench_t3_hard_pcb_016_hard_fan_controller_` | `T3_Hard` | 2L / 37 nets | FAIL (err=3, unconn=0, 3.695 s) | FAIL (err=5, unconn=68, 22.154 s) |
| `real_pcbench_t3_hard_pcb_018_not_in_d3_16x12-bits` | `T3_Hard` | 2L / 46 nets | FAIL (err=26, unconn=0, 3.013 s) | FAIL (err=None, unconn=None, 60.0 s) |
| `real_opensch_t2_medium_os_015_LordsBoards_OPT40` | `T2_Medium` | 4L / 7 nets | FAIL (err=119, unconn=1, 3.651 s) | FAIL (err=4, unconn=27, 8.404 s) |
| `real_opensch_t1_simple_os_035_koki0517_ThylaThy` | `T1_Simple` | 2L / 11 nets | FAIL (err=1, unconn=7, 13.248 s) | FAIL (err=None, unconn=None, 60.0 s) |

## 4. Key Engineering Findings (Scoped to n=9 Pilot)

1. **Pilot sizing & 60 s budget caveat**: This 9-board run under a fixed **60 s per-board timeout budget** is a feasibility baseline only—not a global upper bound for traditional autorouters across arbitrary boards or longer compute budgets. Within this sample, Freerouting achieved 7/9 full connectivity (4.071 s mean) vs `kct` 1/9 (with 2 timeouts), indicating `kct` is currently better suited as a KiCad analysis/tooling utility than as a high-complexity autorouter baseline.
2. **Pre-existing footprint DRC noise on raw open-source boards**: Several sampled PCBench (`processed`/`raw`) and `open-schematics` boards carry pre-existing footprint/clearance DRC errors unrelated to routing; formal Canonical Suite tasks must verify DRC=0 reference baselines prior to inclusion.
3. **Immutable netlist parity & interval reporting enforced**: Every D2 board is verified against its pre-routing `reference_manifest` (preventing net-deletion gaming). Because these raw open-source boards lack electrical specs, Electrical Judge reports `L3=INDETERMINATE` and bounds joint pass rate as `[0.0, hard_gate_pass_rate]`.
