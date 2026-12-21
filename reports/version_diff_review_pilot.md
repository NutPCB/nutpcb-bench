# Version-diff review pilot · OLIMEX intake decisions

## Outcome

This pilot adds **two unscored, review-only negative controls** for auditing candidate board-version diffs. It admits **zero** new real-board tasks. Both OLIMEX candidates are `REJECT` under the current intake policy; neither is added to the routing bank, leaderboard, historical sample counts, or EFDP denominator.

| Candidate | Fixed upstream commit | Reviewed versions | License gate | Native KiCad pair | Original L1/L2 | Decision |
|---|---|---|---|---|---|---|
| `OLIMEX/OLINUXINO` A64-OLinuXino | `85eee9c17ee13af65617d73bdd94de7ec49cfb42` | G1 → H | **FAIL** — root README declares `CC-BY-SA-3.0-US`; ShareAlike is outside the current permissive allowlist | **FAIL** — zero `.kicad_sch` files in the pinned tree; only legacy `.sch` | **FAIL** on both revisions | **REJECT** |
| `OLIMEX/DIY-LAPTOP` TERES-I mainboard | `36193de48e5ff86c6fa309eb75bd450a9f88c4c7` | Rev.B → Rev.C | **PASS** — root `LICENSE` is Apache-2.0 with no hardware-directory exception | **FAIL** — zero `.kicad_sch` files in the pinned tree; only legacy `.sch` | **FAIL** on both revisions; Rev.C also regresses to 187 unconnected items | **REJECT** |

The historical `data/phase2/recovery.json` states are not reused as current facts. `OLINUXINO` is no longer `clone_failed`, and `DIY-LAPTOP` is no longer accurately described as having no native board file: both fixed trees contain `.kicad_pcb`. The current blocking native-format issue is the absence of `.kicad_sch`, not the absence of `.kicad_pcb`.

## Fixed evidence and licensing

The public bank pins every reviewed file by full Git commit and SHA-256. No third-party board or schematic is committed. `scripts/11_version_diff_review.py materialize` reads immutable Git blobs, verifies every digest before writing anything, and refuses output inside the repository except under ignored `data/samples/`.

### OLINUXINO

- Root `README.md` SHA-256: `12075e80a710bba6d7a73f186aa0d3d7fa7fabdd2b40e630a01abe3bb129b1e4`.
- Hardware `README.md` SHA-256: `b83939856b5fb21cc9b3cb1fd2204d2b7b89bfe6efd2b92278747ca63101cab7`.
- The root README's Licensing → Hardware section explicitly declares **CC-BY-SA 3.0 United States**. General “open-source” and “permissive” prose elsewhere in the README does not override that declaration.
- `DOCUMENTS/OLIMAGE/LICENSE-CC-BY-SA.md` applies to the image documentation directory and is not treated as a separate hardware grant.
- Result: **license HOLD/REJECT under the current allowlist**. Reconsideration requires an explicit allowlist decision or a separate hardware license from the rights holder; this pilot does not infer either.

### DIY-LAPTOP

- Root `LICENSE` SHA-256: `b40930bbcf80744c86c46a12bc9da056641d722716c378f5659b9e555ef833e1`.
- Root `README.md` SHA-256: `235a25f44ae11da27b31c57d6afc19d626e4c9405e8f606171dabe6df0c73d72`.
- Hardware `README.md` SHA-256: `f182b44ed29a338d049f74c1027c3ee0d94321ddc4b485f0d525f3fc73e52f82`.
- The root file is the standard Apache-2.0 text. No hardware-directory license exception was found.
- Result: **license gate passes**. This does not compensate for the missing native schematic or failing original-board gates.

## Original-board measurements

Measurements use the repository's pinned `electrical-judge-v0.3.3` and KiCad `9.0.9` image at `economy` tier. Counts below are the judge's canonical strict-DRC counts, not a separate raw KiCad report. All four boards load successfully and have six copper layers.

| Board | Footprints | Pads | Tracks | Vias | Zones | Routable nets | DRC errors | Warnings | Unconnected | L1 | L2 raw DRC | L2 fab |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---|---|
| A64-OLinuXino G1 | 451 | 2,872 | 16,778 | 1,140 | 67 | 412 | 590 | 930 | 0 | FAIL | FAIL | FAIL |
| A64-OLinuXino H | 459 | 2,913 | 17,062 | 1,130 | 68 | 414 | 584 | 931 | 0 | FAIL | FAIL | FAIL |
| TERES-I Rev.B | 437 | 2,040 | 13,060 | 1,291 | 58 | 366 | 1,065 | 924 | 0 | FAIL | FAIL | FAIL |
| TERES-I Rev.C | 453 | 2,118 | 15,612 | 1,594 | 65 | 414 | 1,105 | 1,304 | 187 | FAIL | FAIL | FAIL |

Failed-rule families are recorded in `data/version_diff_review/oracle.json`. They include `L1_PIN_INTEGRITY` on all four boards, `L1_DUPLICATE_REFDES` on both TERES revisions, `L2_DRC_ANNULAR_WIDTH`, and the existing fab-envelope rules. Rev.C additionally fails `L2_DRC_UNCONNECTED`.

No electrical specification was supplied. L3 therefore remains `INDETERMINATE`; L4 remains `NOT_EXECUTED_IN_V0_SIM_ONLY`. No board was repaired, normalized, or re-routed to make it pass.

## Material version changes

### A64-OLinuXino G1 → H

- Added references: `FET3`, `FET4`, `R20`, `R22`, `R24`, `Sign_CE`, `TVS1`, `TVS2`, `U16`.
- Removed reference: `FUSE1`.
- `D3` changes from `1N5822\SS34/SMA` to `1N5819(S4SOD-123)`.
- `Q3`/`Q4` change crystal values and footprints; `C185`, `C187`, `C212`, and `C213` change from 33pF to 27pF.
- `HDMI1` and `USB-OTG1` footprints change.
- Board area and outline bounding box remain unchanged; footprint count rises by 8, track count by 284, and via count falls by 10.

### TERES-I Rev.B → Rev.C

- Added references include `C98`, `C201`, `C212`–`C216`, `CON2`–`CON4`, `R64`, `R111`–`R117`, `T2`, `U20`, `U21`, and `WP1`.
- Removed references: `D5`, `EUEXT1`, `LED3`, `PB1`, `RM6`, `USB-OTG1`.
- `U6` changes from `SY6280AAC(SOT23-5)` to `TS5A23159`.
- `UBOOT1` changes from `IT1185AU2` pushbutton to an `Open` jumper footprint.
- `C204`/`C206` change from 2.2uF/50V to 22uF/25V; several resistor values also change.
- Debug/GPIO, audio, lid-switch, UART, USB-ID, and power-button nets are added or renamed.
- Width increases by 10 mm; footprint count rises by 16, track count by 2,552, and via count by 303.
- **Regression:** unconnected items rise from 0 to 187 and strict DRC errors rise by 40.

## Pilot mechanics

Public task inputs live in `data/version_diff_review/tasks.json`. The reference oracle and measurements are committed in `data/version_diff_review/oracle.json` for reproducible local validation and scoring, but are not included in materialized review packets (`oracle_included=false`). They are **not access-controlled or hidden from repository readers**; any solver deployment that requires answer confidentiality must define separate access controls. Each task asks for `ADMIT`, `HOLD`, or `REJECT`, structured finding IDs, and evidence IDs.

The deterministic scorer awards:

- 25 points for the correct decision;
- 15 points per expected blocker finding with acceptable evidence;
- 5 points per expected informational finding with acceptable evidence;
- 20 points for no unsupported findings.

A submission passes only if the decision is correct, every expected finding has acceptable evidence, and no unsupported finding is present. Unknown evidence IDs, duplicate findings, missing evidence, and malformed submissions fail closed. The scorer does not invoke or mutate `electrical-judge-v0.3.3`.

## Reproduction

Run from the repository root with the locked Python environment:

```sh
python scripts/11_version_diff_review.py validate

python scripts/11_version_diff_review.py materialize \
  --task-id olimex-a64-olinuxino-g1-to-h-intake-review \
  --repo /path/to/OLINUXINO-checkout \
  --output data/samples/version_diff_olinuxino_review

python scripts/11_version_diff_review.py materialize \
  --task-id olimex-teres-main-b-to-c-intake-review \
  --repo /path/to/DIY-LAPTOP-checkout \
  --output data/samples/version_diff_teres_review

python -m unittest discover -s tests -p 'test_version_diff_review.py' -v
```

The local checkouts must contain the pinned commit objects. A mutable default-branch checkout is not sufficient. The materializer reads `commit:path` Git objects and rejects SHA-256 mismatches before writing evidence.

## Red lines and limitations

- No judge code, judge version, historical result, leaderboard denominator, EFDP definition, or RSI policy changed.
- No candidate board directly enters a ranked task bank.
- No raw third-party board or schematic is committed.
- No model API, paid service, merge, deployment, or external routing action was executed during verification. Only fixed upstream Git objects already present in local checkouts were read.
- The two tasks are **review-quality negative controls**, not evidence that an agent can design or route PCB revisions.
- No statistical claim is made from two candidates. No physical hardware verification was performed.
- Legacy `.sch` files were not converted to `.kicad_sch`; conversion would be a separate reviewed intake action and would not retroactively make the original boards clean.
