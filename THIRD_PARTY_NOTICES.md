# Third-Party Notices & Provenance Ledger

This repository (`NutPCB/nutpcb-bench`) does **not** redistribute raw third-party PCB corpora (`data/samples/` and `data/router_ceiling_runs/` are excluded via `.gitignore`), third-party router binaries (`tools/freerouting/`), or third-party model weights.

## Scope of the root MIT License

This MIT License applies to the original Python code, scripts, reports, static
leaderboard assets, and self-authored KiCad validation/counterfactual/showcase
fixtures created in this repository. External tools and third-party datasets
referenced by the audit scripts are governed by their respective licenses; see
the provenance and license ledger below.

Below is the provenance and license ledger for external tools and datasets referenced during local evaluation:

| Component / Dataset | Upstream URL | Pinned Version / Digest | Upstream License | Usage in NutPCB v0 |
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

## Phase-two public routing tasks

The [catalog](docs/data/routing-tasks.json) lists the upstream file paths and SHA-256 digests. Only metadata, measurements and preparation code are published here. The local preparation command removes routing copper from a verified copy. Keep upstream notices and follow the linked license when sharing any derived hardware sources.

| Task | Upstream version | Credit | Upstream license |
|---|---|---|---|
| temperature-display | [Temperature Display @ 70ea3d30b1](https://github.com/RobThree/TemperatureDisplay/tree/70ea3d30b1a6ac6d6aa7452c2dc07123e6bccd22) | Rob Janssen (2025) | [MIT](https://github.com/RobThree/TemperatureDisplay/blob/70ea3d30b1a6ac6d6aa7452c2dc07123e6bccd22/LICENSE) |
| solar-sensor | [OreSat Solar Simulator @ a71b88f613](https://github.com/oresat/oresat-solar-simulator-hardware/tree/a71b88f613243dfbcb8cef192e0b9b718e1a0136) | OreSat / PSAS · Bendjy Faurestal, Adam Martinez, Cesar Ordaz-Coronel, Charles Nasser | [CERN-OHL-S-2.0](https://github.com/oresat/oresat-solar-simulator-hardware/blob/a71b88f613243dfbcb8cef192e0b9b718e1a0136/LICENSE.md) |
| vpp-maker | [Bus Pirate VPP Maker @ acb9cd667c](https://github.com/DangerousPrototypes/BusPirate5-hardware/tree/acb9cd667ce608e7eb560a663938787343b424c4) | Ian Lesnet, Where Labs LLC (2023) | [MIT](https://github.com/DangerousPrototypes/BusPirate5-hardware/blob/acb9cd667ce608e7eb560a663938787343b424c4/LICENSE.TXT) |
| sop-flash | [Bus Pirate SOP Flash @ acb9cd667c](https://github.com/DangerousPrototypes/BusPirate5-hardware/tree/acb9cd667ce608e7eb560a663938787343b424c4) | Ian Lesnet, Where Labs LLC (2023) | [MIT](https://github.com/DangerousPrototypes/BusPirate5-hardware/blob/acb9cd667ce608e7eb560a663938787343b424c4/LICENSE.TXT) |
| pico-rgb | [Pico 12V RGB HID @ 925ff1833e](https://github.com/bluekeyes/pico-12vrgb-hid-controller/tree/925ff1833e14ab349132de19b9d01b77bfd11551) | Billy Keyes (2022) | [MIT](https://github.com/bluekeyes/pico-12vrgb-hid-controller/blob/925ff1833e14ab349132de19b9d01b77bfd11551/LICENSE) |
| uni-s3 | [Uni-S3 @ 4bbe655a51](https://github.com/OatMealXXII/Uni-S3/tree/4bbe655a51ab9c2d336c5ff727707d3277f2c0e9) | OatMealXXII (2026) | [MIT](https://github.com/OatMealXXII/Uni-S3/blob/4bbe655a51ab9c2d336c5ff727707d3277f2c0e9/LICENSE) |
| power-mon | [PowerMon @ 72027160f0](https://github.com/baldufal/power_mon/tree/72027160f071bbdf29b05e50a5babdc8c2cc8cd6) | Falk Balduf (2025) | [MIT](https://github.com/baldufal/power_mon/blob/72027160f071bbdf29b05e50a5babdc8c2cc8cd6/LICENSE) |
| drum-io | [DonCon2040 @ f6edcc2edc](https://github.com/ravinrabbid/DonCon2040/tree/f6edcc2edcf1ff30bb5ebe515b26a70f7afb1d83) | Frederik Walk (2025) | [MIT](https://github.com/ravinrabbid/DonCon2040/blob/f6edcc2edcf1ff30bb5ebe515b26a70f7afb1d83/LICENSE) |
| pressure-control | [ESP-12 Pressure Control @ d1047ca0ba](https://github.com/Mohamed-U3/Pressure-measuring-and-control-Board/tree/d1047ca0ba1cc5696cd8727dd791a6300dbc592f) | Mohamed Yousry Ragab (2025) | [MIT](https://github.com/Mohamed-U3/Pressure-measuring-and-control-Board/blob/d1047ca0ba1cc5696cd8727dd791a6300dbc592f/LICENSE) |

## Version-diff review pilot: negative and positive controls

The [version-diff review pilot](reports/version_diff_review_pilot.md) uses two fixed OLIMEX source trees as unscored, review-only negative controls and one Stack-chan revision pair as an unscored positive control. The OLIMEX candidates are `REJECT`; Stack-chan is `ADMIT` for review only. None enters the ranked routing bank, leaderboard, historical sample counts, or EFDP denominator.

| Upstream source | Pinned commit(s) | Upstream hardware license | Usage and intake decision |
|---|---|---|---|
| [OLIMEX/OLINUXINO](https://github.com/OLIMEX/OLINUXINO) | `85eee9c17ee13af65617d73bdd94de7ec49cfb42` | `CC-BY-SA-3.0-US` declared in the root README; **outside** the current permissive allowlist | A64-OLinuXino G1 → H metadata, immutable blob hashes, and review oracle only; license gate fails, no native `.kicad_sch` in the pinned tree, original L1/L2 fail; **REJECT** |
| [OLIMEX/DIY-LAPTOP](https://github.com/OLIMEX/DIY-LAPTOP) | `36193de48e5ff86c6fa309eb75bd450a9f88c4c7` | `Apache-2.0` in the root `LICENSE`; license gate passes | TERES-I Rev.B → Rev.C metadata, immutable blob hashes, and review oracle only; no native `.kicad_sch` in the pinned tree, original L1/L2 fail; **REJECT** |
| [stack-chan/stack-chan](https://github.com/stack-chan/stack-chan) | `c03cdfc1ec6b39acd05d3caecfc70a6461fdbb68` → `af24b49352ea9989819a95d0a1bf989df5404a1e` | `Apache-2.0` in the root `LICENSE`; license gate passes | M5 Pan/Tilt metadata, immutable blob hashes, measurements, and review oracle only; native KiCad triples and original L1/L2 pass in economy/fine tiers; **ADMIT for review only** |

Only fixed URLs, commits, SHA-256 digests, measurements, original code, and reports are committed. No raw third-party board, schematic, or project file is redistributed. `scripts/11_version_diff_review.py materialize` verifies every pinned Git blob and permits repository-local review material only under ignored `data/samples/`; keep upstream license and attribution notices when using those local materials. The ShareAlike license is recorded as an intake blocker, not relicensed or waived by this repository's MIT License.

## Unranked routing extension

Source and licence links identify the upstream works. Projects and stripped derivatives are built locally and are not distributed here. Upstream terms apply to those files.

- [motor-bridge](https://github.com/abhishek-xi/KiCad-DRV8833-Motor-Driver/tree/9c45ea86c1884f3ac335470cc8cd3f3891e9c803) — Abhishek B Kumbar, [MIT](https://github.com/abhishek-xi/KiCad-DRV8833-Motor-Driver/blob/9c45ea86c1884f3ac335470cc8cd3f3891e9c803/LICENSE)
- [mouse-tracker](https://github.com/badjeff/paw3395-pcb/tree/b71e346fc04ef18c26e0e8638ce0333395d41a14) — badjeff, [CERN-OHL-P-2.0](https://github.com/badjeff/paw3395-pcb/blob/b71e346fc04ef18c26e0e8638ce0333395d41a14/LICENSE)
- [can-distributor](https://github.com/cybergear-robotics/cybergear-canbus-pcb/tree/c77961e8f9f7ea973cbf4f625253ff424d6ded09) — Johannes Fischer, [MIT](https://github.com/cybergear-robotics/cybergear-canbus-pcb/blob/c77961e8f9f7ea973cbf4f625253ff424d6ded09/LICENSE)
- [camera-imu](https://github.com/ckemere/usb-imu/tree/650b8a5788fc58174877b546cc2ad194dce58d1c) — ckemere, [CERN-OHL-P-2.0](https://github.com/ckemere/usb-imu/blob/650b8a5788fc58174877b546cc2ad194dce58d1c/LICENSE)
- [loop-preamp](https://github.com/charlieh0tel/emi_magloop/tree/686c5bbbfc29a6cd7478391bccd4d74d08c5aa53) — Christopher Hoover, [BSD-3-Clause](https://github.com/charlieh0tel/emi_magloop/blob/686c5bbbfc29a6cd7478391bccd4d74d08c5aa53/LICENSE)
- [usb-uart](https://github.com/Shadaab1904/usb-to-uart-cp2102n/tree/3ca5e30e7b5019a9e48a46127c9c07ceb5bcb999) — Shadaab1904, [MIT](https://github.com/Shadaab1904/usb-to-uart-cp2102n/blob/3ca5e30e7b5019a9e48a46127c9c07ceb5bcb999/LICENSE)
- [lora-hat](https://github.com/charlieh0tel/rpi_hats/tree/39a6ae2f33cdbd79eebae8602299a1eb8364de98) — Christopher Hoover, [BSD-3-Clause](https://github.com/charlieh0tel/rpi_hats/blob/39a6ae2f33cdbd79eebae8602299a1eb8364de98/LICENSE)
- [body-controller](https://github.com/Aanuoluwap/can-body-control-node/tree/97338dfd8896df1d6e4ba1d4de77001103e6511b) — Aanuoluwapo Oniyide, [MIT](https://github.com/Aanuoluwap/can-body-control-node/blob/97338dfd8896df1d6e4ba1d4de77001103e6511b/LICENSE)
- [servo-robot](https://github.com/baraug21/stm32-servo-robot/tree/fa7a6ef73428f271575d16a6dfb8b14cb06eb8a2) — baraug21, [MIT](https://github.com/baraug21/stm32-servo-robot/blob/fa7a6ef73428f271575d16a6dfb8b14cb06eb8a2/LICENSE)
- [fan-controller](https://github.com/joubiti/stm32-fan-ctrl/tree/5d661b30015b1ca7d8798b994592f05fdec13bfd) — joubiti, [MIT](https://github.com/joubiti/stm32-fan-ctrl/blob/5d661b30015b1ca7d8798b994592f05fdec13bfd/LICENSE)
- [isolated-ldo](https://github.com/Floyd-Fish/Isolated-Power-Supply-and-LDO-Verification/tree/1ac95e76726017f76321cd23d7d318e5328a653b) — Floydfish, [MIT](https://github.com/Floyd-Fish/Isolated-Power-Supply-and-LDO-Verification/blob/1ac95e76726017f76321cd23d7d318e5328a653b/LICENSE)
- [macro-pad](https://github.com/HiggsQi/agentpad-s3-hardware/tree/bb12d2ffde96bf4639a8a60984505115c283aa07) — HiggsQi, [MIT](https://github.com/HiggsQi/agentpad-s3-hardware/blob/bb12d2ffde96bf4639a8a60984505115c283aa07/LICENSE)
