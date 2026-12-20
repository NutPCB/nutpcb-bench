# Deliverable 8: Open-Source Human-Authored Real-Board Oracles (`awesome-kicad-projects` Funnel)

- **Judge Version**: `electrical-judge-v0.3.3` (43-rule strict KiCad 9.0.9 DRC + `--schematic-parity` + `L1_DUPLICATE_REFDES` + `L1_PIN_INTEGRITY` + collinear-merged `L2_FAB_TRACK_ANGLE >= 135°`)
- **Upstream Catalog**: [`way2pramil/awesome-kicad-projects`](https://github.com/way2pramil/awesome-kicad-projects)
- **Redistribution Policy**: Third-party KiCad boards are **not** committed to git. Only pinned upstream URLs, commits, SHA-256 digests, licenses, and reproducible fetch+verify+strip tooling (`scripts/08_human_oracle_funnel.py`) are tracked.

## 1. Screening Funnel Summary (29 Repos / 30 Boards Inspected)

To address the limitation of relying solely on synthetic/self-routed oracle references, we screened 29 real open-source KiCad hardware repositories (30 `.kicad_pcb` boards) from `awesome-kicad-projects` under a strict 6-stage admission gate:

1. **Permissive open-source license** (MIT, Apache-2.0, BSD, CERN-OHL-P-2.0 — excluding copyleft GPL/CC-BY-SA, unlicensed `NONE`, and custom licenses)
2. **Native KiCad `.kicad_pcb` + `.kicad_sch` pair** (loads headlessly in pinned KiCad 9.0.9)
3. **Zero schematic parity `error`s** (`kicad-cli pcb drc --schematic-parity`: `missing_footprint`, `net_conflict`, `duplicate_footprints`, `footprint_type_mismatch`; non-blocking mechanical/graphical `extra_footprint` warnings such as PCB-only mounting holes or silkscreen logos are transparently recorded)
4. **Zero strict 43-rule KiCad 9.0.9 DRC errors** and **0 unconnected nets**
5. **Unique refdes & pin-count integrity** (`L1_DUPLICATE_REFDES`, `L1_PIN_INTEGRITY`)
6. **Zero `<135°` free straight-track bends** (`L2_FAB_TRACK_ANGLE`, collinear-merged) and clean `economy` or `fine` fab-tier envelope

- **Result**: **`3/30` inspected boards** (`3/29` repos) pass all `electrical-judge-v0.3.3` **L1/L2 hard gates and `--schematic-parity` error checks** (note: **L3 electrical proxies are `INDETERMINATE`** without per-board electrical specs, **L4 hardware testing is not executed**, and `stack-chan` carries 6 non-blocking mechanical/graphical `extra_footprint` warnings); **`2/30`** are documented near-misses.
- **Role in OpenPCB Bench**: Open-source human-authored real boards provide real component topology, schematic-parity-checked netlists, and human-authored reference layouts (stripped of tracks/vias via `strip_tracks_for_routing` to form solver inputs; headless DRC/parity checks do not certify commercial production readiness or physical hardware sign-off). The counterfactual physics suite (`CF0–CF4`) is retained alongside them to isolate controlled physical perturbations (`H`, plane split, current, edge rate) that cannot be independently varied on a single fixed real board.

## 2. Admitted Human-Authored Oracles (`3/3` L1/L2 Hard-Gate & Parity-Error Clean under `v0.3.3`)

| ID | Upstream Repo & Pinned Commit | License | Layers | Footprints (ICs/Q) | Segs / Vias | Min Drill | Fab Tier | Strict DRC / Sch Parity / `<135°` |
|---|---|---|---:|---:|---:|---:|---|---:|
| `stack-chan` | `stack-chan/stack-chan` @ `3906ecf` (`schematics/m5-pantilt/m5-pantilt.kicad_pcb`) | Apache-2.0 | 2L | 39 (3) | 285 / 114 | 0.30 mm | `economy` | 0 / 0 (6 mech/logo warn) / 0 (**PASS**) |
| `racer-sensors` | `StuckAtPrototype/Racer` @ `846dd3e` (`hardware/racer-sensors/sensors.kicad_pcb`) | Apache-2.0 | 4L | 14 (2) | 75 / 12 | 0.254 mm | `fine` | 0 / 0 / 0 (**PASS**) |
| `jtag-wire-adapter` | `islandcontroller/jtag-wire-adapter` @ `4b26477` (`pcb/jtag-wire-adapter.kicad_pcb`) | CERN-OHL-P-2.0 | 2L | 2 (0) | 27 / 17 | 0.40 mm | `economy` | 0 / 0 / 0 (**PASS**) |

## 3. Documented Near-Misses (Not Admitted)

| ID | Repo & Commit | License | Layers / FP | Strict DRC / `<135°` | Exclusion Reason |
|---|---|---|---:|---:|---|
| `pico-12vrgb-hid` | `bluekeyes/pico-12vrgb-hid-controller` @ `925ff18` | MIT | 2L / 20 (14 ICs/Q) | 0 / 0 | Single `L2_FAB_DRILL_TO_COPPER` (`0.1275 mm < 0.20 mm`) on un-netted mounting hole `REF**`. |
| `tokay-lite` | `maxlab-io/tokay-lite-pcb` @ `fd04d94` | CERN-OHL-P-2.0 | 4L / 178 (22 ICs/Q) | 0 / 5 | High-complexity AI camera board (0 strict DRC errors, 0 schematic parity errors) with 5 free `<135°` bends (`4×90°`, `1×acute`). |

## 4. Reproducible Preparation Command

```bash
python scripts/08_human_oracle_funnel.py
```

This fetches the pinned commits into gitignored `data/samples/human_oracles_run/`, verifies every SHA-256 digest in [`data/human_oracles/sources.json`](../data/human_oracles/sources.json), rejects any unpinned `.kicad_dru`/`.kicad_pro`/`.kicad_sch` files in the cached input directory, validates each original human PCB against L1/L2 hard gates and `--schematic-parity` under `electrical-judge-v0.3.3`, and strips tracks/vias into solver inputs while asserting zero netlist parity drift.
