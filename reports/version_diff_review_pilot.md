# Version-diff review pilot · intake decisions

## Outcome

This pilot adds **three unscored, review-only controls**: two OLIMEX negative controls and one Stack-chan `ADMIT` positive control. It admits **zero** new real-board tasks to the ranked bank. The review outcomes do not enter the leaderboard, historical sample counts, or EFDP denominator.

| Candidate | Fixed upstream commit(s) | Reviewed versions | License gate | Native KiCad pair | Original L1/L2 | Decision |
|---|---|---|---|---|---|---|
| `OLIMEX/OLINUXINO` A64-OLinuXino | `85eee9c17ee13af65617d73bdd94de7ec49cfb42` | G1 → H | **FAIL** — root README declares `CC-BY-SA-3.0-US`; ShareAlike is outside the current allowlist | **FAIL** — zero `.kicad_sch` files in the pinned tree; only legacy `.sch` | **FAIL** on both revisions | **REJECT** |
| `OLIMEX/DIY-LAPTOP` TERES-I mainboard | `36193de48e5ff86c6fa309eb75bd450a9f88c4c7` | Rev.B → Rev.C | **PASS** — root `LICENSE` is Apache-2.0 with no hardware-directory exception | **FAIL** — zero `.kicad_sch` files in the pinned tree; only legacy `.sch` | **FAIL** on both revisions; Rev.C also regresses to 187 unconnected items | **REJECT** |
| `stack-chan/stack-chan` M5 Pan/Tilt | `c03cdfc1ec6b39acd05d3caecfc70a6461fdbb68` → `af24b49352ea9989819a95d0a1bf989df5404a1e` | pinned Git revisions | **PASS** — root `LICENSE` is Apache-2.0 with no hardware-directory exception | **PASS** — native `.kicad_pcb`, `.kicad_sch`, and `.kicad_pro` at both revisions | **PASS** on both revisions in economy and fine tiers | **ADMIT** |

`ADMIT` here is the review task's intake answer, not automatic promotion. The top-level bank remains `UNSCORED_REVIEW_ONLY`, `ranked=false`, `in_main_leaderboard=false`, and `auto_promoted=false`; human review is still required.

The historical `data/phase2/recovery.json` states are not reused as current facts. `OLINUXINO` is no longer `clone_failed`, and `DIY-LAPTOP` is no longer accurately described as having no native board file: both fixed trees contain `.kicad_pcb`. Their blocking native-format issue is the absence of `.kicad_sch`.

## Fixed evidence and licensing

The public bank pins every reviewed file by full Git commit and SHA-256. No third-party board, schematic, or project file is committed. `scripts/11_version_diff_review.py materialize` reads immutable Git blobs, verifies every digest before writing anything, and refuses output inside the repository except under ignored `data/samples/`.

### OLINUXINO

- Root `README.md` SHA-256: `12075e80a710bba6d7a73f186aa0d3d7fa7fabdd2b40e630a01abe3bb129b1e4`.
- Hardware `README.md` SHA-256: `b83939856b5fb21cc9b3cb1fd2204d2b7b89bfe6efd2b92278747ca63101cab7`.
- The root README's Licensing → Hardware section explicitly declares **CC-BY-SA 3.0 United States**. General “open-source” and “permissive” prose elsewhere does not override that declaration.
- Result: **license REJECT under the current allowlist**. Reconsideration requires an explicit allowlist decision or a separate hardware license from the rights holder; this pilot does not infer either.

### DIY-LAPTOP

- Root `LICENSE` SHA-256: `b40930bbcf80744c86c46a12bc9da056641d722716c378f5659b9e555ef833e1`.
- Root `README.md` SHA-256: `235a25f44ae11da27b31c57d6afc19d626e4c9405e8f606171dabe6df0c73d72`.
- Hardware `README.md` SHA-256: `f182b44ed29a338d049f74c1027c3ee0d94321ddc4b485f0d525f3fc73e52f82`.
- The root file is the standard Apache-2.0 text. No hardware-directory license exception was found.
- Result: **license gate passes**. This does not compensate for the missing native schematic or failing original-board gates.

### Stack-chan

- Root `LICENSE` SHA-256 at `af24b49352ea9989819a95d0a1bf989df5404a1e`: `5123845c54a384c407e364dcc45f7680ed12afe01cbc7a851a164d3370a35a04`.
- Root `README.md` SHA-256 at the same commit: `593ff8c06018720325d4e8e6f14936d6f8e8ecf052d128f7fc75958a5099964e`.
- The root `LICENSE` blob is identical at both pinned revisions and contains the standard Apache-2.0 text. No hardware-directory exception narrows its scope.
- The upstream commit subjects **“Upgrade to KiCad 7”** and **“Improve power function of the board”**, and the detailed diff interpretation, are recorded only in `oracle.json` and this report. They are not present in the public prompt, title, labels, or review checklist.

## Original-board measurements

Measurements use the repository's pinned `electrical-judge-v0.3.3` and KiCad `9.0.9` image. Counts below are the judge's canonical strict-DRC counts, not a separate raw KiCad report. Every original board loads successfully without repair.

| Board | Footprints | Pads | Tracks | Vias | Zones | Routable nets | DRC errors | Warnings | Unconnected | Parity errors | L1 | L2 raw DRC | L2 fab |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---|---|
| A64-OLinuXino G1 | 451 | 2,872 | 16,778 | 1,140 | 67 | 412 | 590 | 930 | 0 | n/a | FAIL | FAIL | FAIL |
| A64-OLinuXino H | 459 | 2,913 | 17,062 | 1,130 | 68 | 414 | 584 | 931 | 0 | n/a | FAIL | FAIL | FAIL |
| TERES-I Rev.B | 437 | 2,040 | 13,060 | 1,291 | 58 | 366 | 1,065 | 924 | 0 | n/a | FAIL | FAIL | FAIL |
| TERES-I Rev.C | 453 | 2,118 | 15,612 | 1,594 | 65 | 414 | 1,105 | 1,304 | 187 | n/a | FAIL | FAIL | FAIL |
| Stack-chan `c03cdfc1ec6b` | 38 | 147 | 302 | 105 | 2 | 39 | 0 | 51 | 0 | 0 | PASS | PASS | PASS |
| Stack-chan `af24b49352ea` | 38 | 145 | 285 | 114 | 2 | 40 | 0 | 47 | 0 | 0 | PASS | PASS | PASS |

Failed-rule families for the OLIMEX boards are recorded in `data/version_diff_review/oracle.json`. They include `L1_PIN_INTEGRITY` on all four boards, `L1_DUPLICATE_REFDES` on both TERES revisions, `L2_DRC_ANNULAR_WIDTH`, and the existing fab-envelope rules. Rev.C additionally fails `L2_DRC_UNCONNECTED`.

The two Stack-chan revisions also pass all hard gates in the `fine` tier. Their canonical DRC hashes are unchanged between tiers: `6e89c2f4cdd43ca3` before and `f54a07fbf5ae35ab` after. Both have 5 schematic-parity warnings and 2 copper layers. Minimum track width is 0.1524 mm and minimum via drill is 0.3 mm in both revisions.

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

### Stack-chan M5 Pan/Tilt

- `D2` is added and `J4` is removed.
- `D1` changes from value `D` to `SS54`.
- `C1` pin 2, `C2` pin 2, `C3` pin 1, `C4` pin 2, `J3` pin 2, and `J8` pin 2 move from `+5V` to `Net-(D2-K)`; `D2` pin 1 joins that net and pin 2 joins `+5V`.
- `SW1` moves from `B.Cu` to `F.Cu`; its pin 1/pin 3 GND and unconnected assignments swap.
- Placement and routing are substantially revised: footprint count remains 38, pad count falls by 2, track count falls by 17, via count rises by 9, and routable-net count rises by 1.
- Both revisions remain clean under the unchanged judge.

## Candidate-selection record

The initially proposed ESP32-POE Rev M → M1 pair was not admitted as a positive: both original boards had 16 strict DRC errors and failed the fab envelope. A later Stack-chan branch revision (`1ad49472feee45251ab6cea032c5de48fc0d5b4b`) was also excluded after measurement found 96 strict DRC errors and 109 unconnected items. The intermediate `5c9aa40e29eaae1f5b0fdac17601003cffa6ccf9` revision only adds LCSC identifiers and has the same canonical DRC hash as its predecessor, so it was not selected. Only the fully measured `c03cdfc1ec6b` → `af24b49352ea` pair is included.

## Pilot mechanics

Public task inputs live in `data/version_diff_review/tasks.json`. The reference oracle and measurements are committed in `data/version_diff_review/oracle.json` for reproducible local validation and scoring, but are not included in materialized review packets (`oracle_included=false`). They are **not access-controlled or hidden from repository readers**; any solver deployment that requires answer confidentiality must define separate access controls. Each task asks for `ADMIT`, `HOLD`, or `REJECT`, structured finding IDs, and evidence IDs.

The deterministic scorer awards:

- 25 points for the correct decision;
- 15 points per expected blocker finding with acceptable evidence;
- 5 points per expected informational finding with acceptable evidence;
- 20 points for no unsupported findings.

The maximum is dynamic: `45 + 15 × blockers + 5 × infos`. The two OLIMEX tasks remain 100 points each; the six-INFO Stack-chan task is 75 points. `ADMIT` tasks may contain INFO findings but no BLOCKER findings; `HOLD`/`REJECT` tasks require at least one BLOCKER. A submission passes only if the decision is correct, every expected finding has acceptable evidence, and no unsupported finding is present. Unknown evidence IDs, duplicate findings, missing evidence, and malformed submissions fail closed. The scorer does not invoke or mutate `electrical-judge-v0.3.3`.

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

python scripts/11_version_diff_review.py materialize \
  --task-id stack-chan-m5-pantilt-version-diff-review \
  --repo /path/to/stack-chan-checkout \
  --output data/samples/version_diff_stack_chan_review

python -m unittest discover -s tests -p 'test_version_diff_review.py' -v
```

The local checkouts must contain the pinned commit objects. A mutable default-branch checkout is not sufficient. The materializer reads `commit:path` Git objects and rejects SHA-256 mismatches before writing evidence.

## Red lines and limitations

- No judge code, judge version, historical result, leaderboard denominator, EFDP definition, or RSI policy changed.
- No candidate board directly enters a ranked task bank.
- No raw third-party board, schematic, or project file is committed.
- No model API, paid service, merge, deployment, or external routing action was executed during verification. Only fixed upstream Git objects already present in local checkouts were read.
- The two OLIMEX tasks are review-quality negative controls; Stack-chan is a review-quality positive control. None is evidence that an agent can design or route PCB revisions.
- No statistical claim is made from three candidates. No physical hardware verification was performed.
- Legacy `.sch` files were not converted to `.kicad_sch`; conversion would be a separate reviewed intake action and would not retroactively make the original OLIMEX boards clean.
