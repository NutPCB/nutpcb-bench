# Does electrical feedback help a routing agent repair a board?

**Design only. No runs or model calls have been made for this study.** This is a paired mechanism pilot on one public parent board. It has no leaderboard consequences.

## Frozen inputs and experimental unit

Use [D4 at 3aad986](https://github.com/imyuniverse/openpcb-bench/tree/3aad986bb029768a797df44c5feadb797930a519/data/signature_counterfactual) and the unchanged judge at that commit. Start from the routed `*_naive.kicad_pcb` in each scenario with the matching `*_spec.json` and `*_ref_manifest.json`, 1 oz and economy. Copy identical bytes into fresh workspaces for each arm. Keep the manifest and scoring process outside the agent sandbox. Freeze SHA-256s for inputs, prompts, feedback adapters, agent, executor and image before running.

[Recorded Naive verdicts](../results/04_signature_counterfactual.json) identify four repair cases. CF1 fails impedance, CF2 return path, CF3 ampacity and voltage drop, CF4 crosstalk. CF0 already passes and tests for damage. CF1 and CF2 are compound changes. The experimental intervention is the feedback channel within a case. Recheck starting verdicts before any paid call and halt on drift.

Use one frozen PCBRouteAgent build with the same PCBWorld-Engine and one common edit adapter, deepseek-flash with thinking disabled, fixed sampling parameters and model revision. The adapter must accept routed input and a no-op and preserve unchanged copper. Verify this on a separate smoke fixture before launch. If it can only start from a stripped board, hold the repair study. Do not substitute a fresh-routing experiment.

Run three paired repeats per case with planned seeds 11, 23 and 47. Apply the same seed to every controllable random source within a block. If the provider cannot fix its seed, record that limitation and call these paired repetitions. Randomize block order with a recorded seed. Rotate arm order ABCD, BCDA, CDAB, DABC across successive blocks. Use a fresh context per run with no cross-arm memory, caching of responses, tuning or retries outside budget. Preserve model revision responses and stop on a revision change.

## One difference between arms

All agents see identical task requirements, starting geometry, allowed routing edits and standard KiCad DRC output. They receive their assigned feedback at turn zero and after each edit. Compute all channels in the isolated evaluator each time. Use an allowlist per arm, a common envelope and identical prompt space limits. No raw verdict files, hidden scores, solution boards, source checkout, unrestricted commands or variable stopping signals. Use anonymous case IDs.

| Arm | Additional feedback beyond the common DRC |
| --- | --- |
| A | None. |
| B | One board-level electrical pass/fail bit. No rule names or counts. |
| C | B plus aggregate measurements, limits and units per rule, e.g. impedance deviation, uncovered return length, current capacity, IR drop and NEXT proxy. Use the worst margin per rule. Strip net names, item IDs, coordinates and free text. |
| D | C plus failing net or pair, affected component and available coordinates from findings. Mark missing locations as unavailable. Never invent coordinates or supply a recommended repair. |

When electrical evaluation is unavailable, B–D show the same unavailable flag with no substitute measurements. A still sees DRC alone. Check feedback serialization for leaks on a separate fixture. Report actual localization coverage. A finding with only a net name tests net-level assistance.

## Budget and endpoint

Each run has four edit turns, one model call per turn, up to 20,000 input tokens including feedback and 8,192 output tokens per call, 640 executor calls **total** and 300 seconds wall time including evaluation. Enforce the same truncation policy and limits in each arm. No-op is allowed. Take the last explicitly submitted board at stop or turn four. Never choose the best intermediate by a hidden score. A timeout, invalid submission or missing board is a repair failure and a separate operational failure. Keep any last valid intermediate for audit only. A verifier outage invalidates the whole paired block. Suspend and report it before rescheduling within a newly approved budget.

| Planned quantity | Calculation |
| --- | --- |
| Runs | 5 cases × 3 repeats × 4 arms = 60, including 12 CF0 guards |
| Model call ceiling | 60 × 4 = 240 |
| Token ceiling | 4,800,000 input and 1,966,080 output |
| Serial runtime ceiling | 60 × 300 s = 5 h, excluding setup and analysis |
| Historical-volume scenario | 12 × 234,280 tokens = 2,811,360 tokens. At the previous cache mix, 12 × USD 0.031087 or 0.062174 ≈ USD 0.37 or 0.75. |
| Full budget, all input uncached | 4.8 × 0.15 + 1.96608 × 0.60 ≈ USD 1.90 off-peak. 4.8 × 0.30 + 1.96608 × 1.20 ≈ USD 3.80 peak. |

These are planning estimates using the [archived five-task pilot's token ledger and USD rates per million](../results/04b_llm_agent_deepseek.json). Its 15 calls used a different workflow. The historical-volume scenario is a sensitivity check. It makes no prediction of repair success or current prices. Proposed API spend cap **USD 4**. Verify actual rates before launch and reserve the worst remaining block cost before starting a block. Stop before exceeding the cap. Local compute, human preparation and analysis are excluded from API estimates and logged separately.

## Analysis fixed before launch

- **Primary repair rate** per arm = definite final joint passes on CF1–CF4 divided by all 12 assigned repair attempts, if complete. Include indeterminate results and agent failures in the denominator. Show each case and paired wins, ties and losses for B−A, C−B and D−C. Report incomplete blocks and coverage explicitly. No independent-board significance claims from repeats.
- **EFDP change** on the repair set uses the [judge](../openpcb/judge.py) unchanged at start and finish. Show `H` hard passes, `F` definite electrical failures and `U` unknown among them. Report `[F/H,(F+U)/H]` and the change interval `[post.low − pre.high, post.high − pre.low]` in percentage points. Zero H means N/A. Show hard-pass attrition and the intersection of paired hard passes alongside. Losing hard passes can lower EFDP. EFDP has no role in selection or ranking.
- **Cost** includes actual input hits, misses, output, USD, calls, executor actions and wall seconds per attempt and total USD per definite repair (N/A at zero repairs). Show board fabrication estimates separately.
- **Regressions** include CF0 losing definite pass out of three guards, fresh L1/L2 failures, new electrical failures by rule and net, and newly indeterminate outcomes. Compare final to initial and separately record transient failures at any turn. Report lost outputs separately so they cannot appear as zero new violations.
- Keep per-turn input/output hashes, feedback payload, observable action trace, costs and stop reason. Release only sanitized public-fixture evidence under the [submission rules](../SUBMISSIONS.md). Limit conclusions to descriptive paired effects on this board family.
