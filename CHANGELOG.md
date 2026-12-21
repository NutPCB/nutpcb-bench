# Changelog — Judge Criteria & Release History

This file is the authoritative record of judging criteria, rule changes and internal
hardening work behind each NutPCB release. The public site shows a condensed version
history (five releases, capability highlights only, major.minor version numbers); full
patch versions and judging details live here.

See [docs/changelog.html](docs/changelog.html) for the public version updates page.

---

## Current judging criteria snapshot (`electrical-judge-v0.3.3`)

The judge reports four independent layers; `HardGates` is the conjunction of the first
three sub-checks (L1 integrity, L2 raw KiCad DRC, L2 fab envelope):

- **L1 Integrity & anti-cheat (`l1_integrity_passed`)**
  - KiCad 9.0.9 load, `<= 8` copper-layer cap, closed `Edge.Cuts` loop, independent
    cross-net short detection, pad-connectivity graph.
  - Unique reference designators (`L1_DUPLICATE_REFDES`, including numbered `REF1`-style
    duplicates; placeholder/graphical tokens such as `REF`, `G***`, `LOGO*`, `#*`, `FID*`
    are ignored).
  - Pin-count integrity (`L1_PIN_INTEGRITY`: `>= 2` distinct electrical pins for
    `R/C/L/FB/D/LED/F/U/IC`, `>= 3` for transistors `Q`; valid two-pin `U`/`IC` modules
    are accepted).
  - Immutable reference parity against `ref-manifest-v0.2.2` (legacy or incomplete
    manifests fail closed with `L1_REF_MANIFEST_INCOMPLETE`): netlist/footprint/pad
    parity (`L1_REF_NETLIST_TAMPERED`), board-outline geometry (`L1_OUTLINE_TAMPERED`),
    keepout/rule-area union (`L1_KEEPOUT_TAMPERED`), mounting-hole position and drill
    geometry (`L1_MOUNTING_HOLE_TAMPERED`), footprint courtyards
    (`L1_COURTYARD_TAMPERED`).
- **L2 Raw KiCad DRC (`kicad_raw_drc_passed`)**
  - Pinned containerized `kicad-cli pcb drc --all-track-errors` (plus
    `--schematic-parity` for D8 human-oracle verification; a missing `schematic_parity`
    array fails closed when requested, and unchecked parity reports `null`, never `0`).
  - 43 copper/mechanical/DFM/topology rule severities promoted to `error` (headless
    external-library warnings and cosmetic silk/text warnings excluded).
  - Stale output deletion and unique temporary report paths; requires
    `error_count == 0` and `unconnected_count == 0`.
  - Solver-generated `*_kct.kicad_dru` files are stripped before independent DRC;
    unpinned `.kicad_dru`/`.kicad_pro` files in cached input directories are rejected
    fail-closed.
- **L2 Fab envelope (`l2_fab_rules_passed`)**
  - Tier-parameterized limits from `fab_tiers` in `data/frozen_bom_snapshot_v0.json`;
    loosening overrides below the billed tier are refused.
  - `economy` (default): min drill `0.30 mm`, track `0.127 mm`, annular ring `0.125 mm`,
    drill-to-copper `0.20 mm`, mask web `0.075 mm`.
  - `fine`: min drill `0.25 mm`, track `0.10 mm`, annular ring `0.10 mm`,
    drill-to-copper `0.175 mm`, mask web `0.075 mm` (illustrative `+$12` surcharge).
  - Geometric checks: `L2_FAB_MIN_TRACK`, `L2_FAB_MIN_DRILL`, `L2_FAB_MIN_ANNULAR_RING`,
    `L2_FAB_DRILL_TO_COPPER` (rotated pad/slot geometry, self-object exclusion),
    `L2_FAB_SOLDER_MASK_SLIVER`.
  - `L2_FAB_TRACK_ANGLE`: collinear/overlapping/contiguous straight segments are merged
    per `(net, layer)` before vertex and angle analysis; free interior bends below 135°
    fail with `1.0°` tolerance (`< 134.0°`). Arcs (`PCB_ARC`), genuine T-junctions
    (`>= 3` distinct directions), pad exits and layer-change vias are exempt; same-layer
    via hubs still flag acute `< 89.0°` acid traps.
- **L3 Electrical physics proxies (`l3_electrical_proxy`)**
  - Fail-closed when any spec-declared net is missing or unrouted (`E*_NET_MISSING`).
  - IPC-2221 ampacity (`E1_AMPACITY_IPC2221_PROXY`), KCL nodal-conductance IR drop
    (`E1_IR_DROP`), subdivision-invariant return path (`E2_RETURN_PATH_SPLIT`),
    Hammerstad-Jensen / IPC-2141 impedance (`E3_IMPEDANCE_MISMATCH`), pad-to-pad
    decoupling distance (`E4_DECOUPLING_DISTANCE`), IPC-2221B HV clearance
    (`E5_HV_CLEARANCE_IPC2221`), edge-rate microstrip crosstalk
    (`E5_CROSSTALK_NEXT_PROXY`).
  - Boards without an electrical spec return `INDETERMINATE` (never assumed pass/fail).
- **L4 Hardware spot-check interface (`l4_hardware_spot_check`)**
  - Benchtop verification contract, `NOT_EXECUTED_IN_V0_SIM_ONLY` in v0.

### Scoring and meta-metrics

- `HardGates(b) = L1_Integrity(b) AND L2_RawKiCadDRC(b) AND L2_FabEnvelope(b)`.
- Joint pass rate is reported as an interval when unannotated boards exist:
  `[joint_true / N, (joint_true + joint_indet) / N]`.
- EFDP (`Electrical Failure rate after DRC Pass`) is an audit-only meta-metric excluded
  from ranking. `INDETERMINATE` boards stay in the denominator:
  `EFDP in [N_efdp / N_hard, (N_efdp + N_indet) / N_hard]`; `N_hard = 0` yields `N/A`.
- Historical `v0.2.2` ledgers are immutable and never silently overwritten; `v0.3.x`
  re-evaluation results are reported alongside the original verdicts.

---

## Release history

### v0.3.3 — 2026-12-20 (`5a1297c`)

Judge: `electrical-judge-v0.3.3`.

- Fail-closed guard for corrupt, non-object or missing-version historical result
  ledgers: the judge stops writing instead of emitting a verdict
  (`assert_historical_ledger_immutable`).
- Tightened report and README scope wording.
- Consolidated strict judge criteria shipped across the v0.3 line: 43-rule strict KiCad
  DRC, collinear-merged `<135°` track-angle gate, `L1_DUPLICATE_REFDES` (including
  numbered `REF1`), `L1_PIN_INTEGRITY` (two-pin `U`/`IC` modules accepted), schematic
  parity fail-closed semantics, and cached input rule-file pollution guards.

### v0.3.2 — 2026-12-20 (`04cb07b`)

- Replays load only rule files listed in the manifest; unpinned `.kicad_dru` /
  `.kicad_pro` files in cached input directories are rejected fail-closed.
- Missing DRC or ledger fields fail closed: the judge withholds a pass verdict when
  required data is missing.
- Redirected reproduction runs are isolated; replay outputs are stored separately from
  historical results.
- Report wording aligned with the strict judge behavior.

### v0.3.1 — 2026-12-20 (`b2b1c20`)

- Bend check merges collinear/overlapping/contiguous straight segments before vertex and
  angle analysis, closing the collinear-split angle bypass.
- Historical ledgers guarded against silent overwrite.
- Human-oracle verification enforces `--schematic-parity`; unexecuted parity reports
  `null`, never `0`.
- Solver-generated `*_kct.kicad_dru` files are stripped before independent DRC.
- `L1_DUPLICATE_REFDES` catches numbered duplicate references (`REF1`); `L1_PIN_INTEGRITY`
  accepts valid two-pin modules.
- Fixed `U1`/`C1` reference handling, D4b boards and null cost fields.

### v0.3.0 — 2026-12-19 (`44f06aa`)

Judge: `electrical-judge-v0.3.0`.

- Judge hardened to four independently reported layers: L1 integrity, L2 strict KiCad
  DRC (`--all-track-errors`) + fab envelope, L3 electrical proxies, L4 bench interface.
- Added component reference, pin-count and `<135°` track-angle checks.
- Historical flip ledger: historical `v0.2.2` boards re-evaluated unmodified under
  `v0.3.x` with per-board flip records, preserving original scores verbatim.
- Clean 135° counterfactual baseline (`D4-v0.3`) and three human-engineered real-board
  oracles (D8).
- Fab tiers parameterized by board (`economy` / `fine`); loosening overrides below the
  billed tier are refused.

### v0.2.2 — 2026-12-19 (`0ae8309`, `a9153a3`)

Judge: `electrical-judge-v0.2.2`.

- Closed v0.2.1 audit P0/P1/P2 findings: fine-tier rule preservation, strict inputs and
  provenance fields.
- Added board outline, keepout and mounting-hole checks; minimum drill size depends on
  the selected fabrication tier.
- Freerouting CLI archive and binary SHA-256 pinned for all five platforms and verified
  before use.
- Fixed copper thickness (1.0 oz); judge catches false passes caused by deleted nets or
  split traces; each run regenerates routing and DRC results fresh.
- D2 inputs pinned; incomplete runs rejected; KiCad reports isolated; Windows
  Freerouting path resolution isolated; D2 score flips computed dynamically.
- Published the first single-agent pilot (`PCBRouteAgent + deepseek-flash`, CF0–CF4)
  with an immutable legacy judge version.

### v0.2.1 — 2026-12-19 (`0024ede`, `7514e50`, `45814c8`)

Judge: `electrical-judge-v0.2.1`.

- Hardened L1/L2 judge checks; parameterized fab tiers; pinned Freerouting SHA-256.
- Added `strip_tracks` stale guard and `kct` status semantics; synchronized
  copy/version labels.
- Pinned D2 inputs, rejected incomplete runs and isolated KiCad reports.

### v0.1.0 — 2026-12-18 (initial preview; earliest preserved commit `0024ede`)

Judge: `electrical-judge-v0.1.0`.

- Published the first open-board screening records, routing baselines and electrical
  check examples.
- Added economy / fine fabrication rules and the local judge.
- Launched the bilingual preview site and local result-file validation.
- Established versioned task/judge metadata, failure-origin tagging and the structured
  failure pool (`auto_closed_loop = false`, `human_review_gate = REQUIRED`).
