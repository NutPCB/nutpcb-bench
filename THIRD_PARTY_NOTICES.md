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

## Public source pilot

The [pilot ledger](data/source_pilot/sources.json) pins upstream projects from [awesome-kicad-projects](https://github.com/way2pramil/awesome-kicad-projects) and identifies the [NUEDC 2025 collection](https://oshwhub.com/recommend/nuedc-2025) exports. The two local routing tasks are derived from [islandcontroller's JTAG Wire Adapter](https://github.com/islandcontroller/jtag-wire-adapter) and [Maxlab's Tokay Lite](https://github.com/maxlab-io/tokay-lite-pcb). Both declare CERN-OHL-P-2.0. The local builder preserves their license files and removes tracks and vias. Other designs were screened only. See the [conversion and licensing notes](reports/source_pilot.md). No original or converted designs are distributed here.
