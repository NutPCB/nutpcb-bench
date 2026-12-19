# Third-Party Notices & Provenance Ledger

This repository (`openpcb-v0`) does **not** redistribute raw third-party PCB corpora (`data/samples/` and `data/router_ceiling_runs/` are excluded via `.gitignore`), third-party router binaries (`tools/freerouting/`), or third-party model weights.

Below is the provenance and license ledger for external tools and datasets referenced during local evaluation:

| Component / Dataset | Upstream URL | Pinned Version / Digest | Upstream License | Usage in OpenPCB Bench v0 |
|---|---|---|---|---|
| **KiCad** (Docker headless image) | https://hub.docker.com/r/kicad/kicad | `9.0.9` (`kicad/kicad@sha256:e638b79b0321f29395a5b783e94bb9f3c73303e8da15da27b8f5cb4b67a37729`) | GPL-3.0-or-later | Executed out-of-process in Docker container via `kicad-cli` / `pcbnew` |
| **Freerouting CLI** | https://github.com/freerouting/freerouting | `v2.6.0` | GPL-3.0 | Executed out-of-process as local CLI binary (not committed) |
| **kicad-tools (`kct`)** | https://github.com/2AMLogic/kicad-tools | `0.30.0` (PyPI) | MIT | Installed in local Python venv |
| **bshada/open-schematics** | https://huggingface.co/datasets/bshada/open-schematics | Dynamic HF preview rows sampled 2026-12-18 (not committed) | Dataset card declares `CC-BY-4.0`; individual upstream GitHub repos carry heterogeneous or undetected licenses | Metadata/funnel audit only; **no raw files redistributed** |
| **PCBench/PCBench** | https://github.com/PCBench/PCBench | `main` sampled 2026-12-18 (not committed) | Repository wrapper declares `MIT`; upstream board origins require per-board verification | Funnel & router ceiling audit only; **no raw files redistributed** |
| **LGAI-Research/PCBWorld** | https://github.com/LGAI-Research/PCBWorld | `v1.2.2` (`configs/datasets/d3.json` & fixtures sampled 2026-12-18, not committed) | Environment: `BSD-3-Clause`; Engine submodule: `GPL-3.0`; HF checkpoints: `EXAONE 1.2 NC` (non-commercial, **not used**) | Metadata comparison & fixture smoke test only |

## Public source pilot & Human-Engineered Real-Board Oracles (v0.3.0)

The [pilot ledger](data/source_pilot/sources.json) pins upstream projects from [awesome-kicad-projects](https://github.com/way2pramil/awesome-kicad-projects) and identifies the [NUEDC 2025 collection](https://oshwhub.com/recommend/nuedc-2025) exports. The two source-pilot tasks are derived from [islandcontroller's JTAG Wire Adapter](https://github.com/islandcontroller/jtag-wire-adapter) and [Maxlab's Tokay Lite](https://github.com/maxlab-io/tokay-lite-pcb) (both `CERN-OHL-P-2.0`).

In `v0.3.0`, the [human-engineered oracle catalog](data/human_oracles/sources.json) (screened across 29 repositories / 30 boards in [screening.json](data/human_oracles/screening.json)) admits three permissively licensed designs that pass `electrical-judge-v0.3.0` cleanly with 0 strict DRC errors, 0 schematic parity errors, and 0 `<135°` bends:
- [stack-chan/stack-chan](https://github.com/stack-chan/stack-chan) (`3906ecfa92402bc8074c9f9914d45b6b62556a89`, `schematics/m5-pantilt/m5-pantilt.kicad_pcb`) — **Apache-2.0** (`economy` tier)
- [StuckAtPrototype/Racer](https://github.com/StuckAtPrototype/Racer) (`846dd3e61d09326e859afb4a6e73fecdc2f2f016`, `hardware/racer-sensors/sensors.kicad_pcb`) — **Apache-2.0** (`fine` tier)
- [islandcontroller/jtag-wire-adapter](https://github.com/islandcontroller/jtag-wire-adapter) (`4b26477537907ae5d50559cb28061297db2d99b9`, `pcb/jtag-wire-adapter.kicad_pcb`) — **CERN-OHL-P-2.0** (`economy` tier)

No raw third-party source boards are redistributed in this repository; `scripts/08_human_oracle_funnel.py` fetches pinned upstream commits locally, verifies SHA-256 digests, and strips tracks/vias into solver inputs. See [reports/source_pilot.md](reports/source_pilot.md) and [reports/08_human_oracle_candidates.md](reports/08_human_oracle_candidates.md).
