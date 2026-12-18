# Deliverable 4: Signature Track Prototype Report — Counterfactual Physics Variants (v0.2.1)

- **Selected Track**: `Counterfactual Physics Variants` (selected over Feedback-Controlled Repair for v0 because it requires zero API token spend, is locally reproducible, and directly demonstrates EFDP under controlled physical boundary changes; Feedback-Controlled Repair is deferred to v1)
- **Bench Version**: `openpcb-v0.2.1-preview` | **Judge Version**: `electrical-judge-v0.2.1` | **Runtime**: 100.91 s
- **Fairness & Causal Attribution Scope**:
  1. **Single immutable `spec.json` and `ref_manifest.json` per scenario** shared identically across Naive, Freerouting, `kct`, and Physics Oracle (including `CF3` at `1.0 oz` copper, where Oracle passes fairly via `2.25 mm` copper trace width).
  2. **Deconfounded causal attribution**: `CF2` and `CF4` do **not** include confounding `50 Ω` impedance constraints. **`CF3` (current `0.4 A -> 4.0 A`) and `CF4` (edge rate `50 ns -> 0.5 ns`) are pure single-variable perturbations**, whereas **`CF1` (stackup `H` + `50 Ω` impedance spec) and `CF2` (plane split + `1 ns` return-path spec) are compound regime activations**.
  3. **Pilot scope caveat**: This experiment evaluates **1 base 4-layer board × 5 controlled counterfactual variants** to demonstrate the benchmark mechanism and should not be extrapolated as a universal statistic across arbitrary industrial boards.

## 1. Main Leaderboard Joint Pass Rate vs Independent Meta-Audit Layer (EFDP)

| Solver / Reference | Raw KiCad DRC | Hard Gate (L1∧L2) | Main Leaderboard: Joint Pass | Meta-Audit Layer: EFDP |
|---|---:|---:|---:|---:|
| **Physics-Repaired Oracle (same 1 oz spec)** | 5/5 | 5/5 (100%) | **5/5 (100%)** | 0/5 (0%) |
| **Freerouting CLI v2.6.0 (geometry autorouter)** | 5/5 | 5/5 (100%) | **2/5 (40%)** | 3/5 (60%) |
| **Unadapted Naive Layout (fixed base geometry)** | 5/5 | 5/5 (100%) | **1/5 (20%)** | 4/5 (80%) |
| **kicad-tools kct v0.30.0 (geometry autorouter)** | 0/5 | 0/5 (0%) | **0/5 (0%)** | N/A |

## 2. Per-Scenario Counterfactual Physics Results

| Variant ID | Physical Perturbation (Single-Variable CF3/CF4; Compound CF1/CF2) | Unadapted Naive | Freerouting v2.6.0 | kct v0.30.0 | Physics Oracle |
|---|---|---|---|---|---|
| `CF0_Baseline_Nominal` | Nominal low-stress 4L FR4 (H=0.20mm, 1oz, solid GND, 0.40A PWR, slow 50ns edge, no controlled Z0) | DRC✓ / Elec✓ | DRC✓ / Elec✓ | DRC✗ / Elec✓ (`L1_NET_DISCONNECTED`) | DRC✓ / Elec✓ |
| `CF1_Stackup_ThickCore_H080` | Stackup H: 0.20 -> 0.80mm AND activate 50Ω ±15% controlled-impedance spec (1oz, 0.40A, 50ns) | DRC✓ / Elec✗ **EFDP!** (`E3_IMPEDANCE_MISMATCH`) | DRC✓ / Elec✗ **EFDP!** (`E3_IMPEDANCE_MISMATCH`) | DRC✗ / Elec✗ (`L1_NET_DISCONNECTED`) | DRC✓ / Elec✓ |
| `CF2_RefPlane_Split_Slot` | In1.Cu 3mm GND slot at x=[29.5,32.5], y=[1,30] AND activate 1.0ns return-path check (no Z0 constraint -> isolates return path) | DRC✓ / Elec✗ **EFDP!** (`E2_RETURN_PATH_SPLIT`) | DRC✓ / Elec✗ **EFDP!** (`E2_RETURN_PATH_SPLIT`) | DRC✗ / Elec✗ (`L1_NET_DISCONNECTED`) | DRC✓ / Elec✓ |
| `CF3_Current_Escalation_4A` | Perturb ONLY load current PWR_5V: 0.40A -> 4.0A at IMMUTABLE 1.0 oz copper (all other spec fields identical to CF0) | DRC✓ / Elec✗ **EFDP!** (`E1_AMPACITY_IPC2221_PROXY,E1_IR_DROP`) | DRC✓ / Elec✗ **EFDP!** (`E1_AMPACITY_IPC2221_PROXY,E1_IR_DROP`) | DRC✗ / Elec✓ (`L1_NET_DISCONNECTED`) | DRC✓ / Elec✓ |
| `CF4_FastEdge_Crosstalk_05ns` | Perturb ONLY signal edge rate: 50ns -> 0.5ns (no Z0/ref-plane added -> pure crosstalk sensitivity on identical CF0 naive geometry) | DRC✓ / Elec✗ **EFDP!** (`E5_CROSSTALK_NEXT_PROXY`) | DRC✓ / Elec✓ | DRC✗ / Elec✓ (`L1_NET_DISCONNECTED`) | DRC✓ / Elec✓ |
