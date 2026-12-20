# Deliverable 3: Electrical Judge v0.3 Four-Layer Gate & Validation Report

- **Judge Version**: `electrical-judge-v0.3.3` | **KiCad Pin**: `kicad/kicad@sha256:e638b79b...` (`9.0.9`) | **Runtime**: 45.43 s

## 1. Independently Reported Four-Layer Gate Architecture

1. **Raw KiCad 9.0.9 DRC (`kicad_raw_drc_passed`)**: Pure containerized `kicad-cli pcb drc --all-track-errors` with 43 strict copper/DFM/topology rules promoted to `error` (plus optional `--schematic-parity`, reporting `null` when unchecked; unlinks any pre-existing output JSON before execution and enforces `returncode == 0` to prevent stale-report reuse).
2. **L1 Integrity & Topology Hard Check (`l1_integrity_passed`)**: Immutable reference netlist/footprint/pad/outline/keepout/courtyard parity (`L1_REF_NETLIST_TAMPERED`, `L1_OUTLINE_TAMPERED`, `L1_COURTYARD_TAMPERED`), unique reference designators (`L1_DUPLICATE_REFDES`, including numbered `REF1` while ignoring graphical placeholders), electrical pin-count integrity (`L1_PIN_INTEGRITY`: `≥ 2` pins for `R/C/L/FB/D/LED/F/U/IC` and `≥ 3` for `Q`), `≤ 8` copper-layer cap, true closed `Edge.Cuts` loop check, independent Shapely cross-net short detection, NetworkX connectivity graph, and frozen BOM snapshot cost model (including 2 oz surcharge).
3. **L2 Fab Capability Envelope (`l2_fab_rules_passed`)**: Parameterized by `fab_tier` (`economy`: `≥ 0.30 mm` drill, `≥ 0.127 mm` track, `≥ 0.125 mm` annular ring, `≥ 0.20 mm` drill-to-copper, `≥ 0.075 mm` mask sliver; `fine`: `≥ 0.25 mm` drill) plus collinear-merged trace bend angle check (`L2_FAB_TRACK_ANGLE`: merges collinear/overlapping straight segments per `(net, layer)` before checking `< 135°` free bends with `1.0°` tolerance while exempting arcs, genuine T-junctions, pad exits, and layer-change vias), reported independently from raw KiCad DRC.
4. **L3 Electrical Physics Proxy Checks (`l3_electrical_proxy`)**: Strictly fail-closed when any spec-declared net is missing or unrouted (`E*_NET_MISSING`):
   - `E1_AMPACITY_IPC2221_PROXY` (IPC-2221 proxy formula) & `E1_IR_DROP` (KCL nodal-conductance matrix solver handling parallel branches)
   - `E2_RETURN_PATH_SPLIT` (`unary_union` merged trace geometry subtracted against actual filled copper plane polygons — invariant to arbitrary segment subdivision)
   - `E3_IMPEDANCE_MISMATCH` (Hammerstad-Jensen microstrip / IPC-2141 stripline closed-form proxy)
   - `E4_DECOUPLING_DISTANCE` (pad-to-pad distance from IC power pad to decoupling capacitor power pad)
   - `E5_HV_CLEARANCE_IPC2221` & `E5_CROSSTALK_NEXT_PROXY` (edge-rate saturation length `L_sat = 0.5 · v_p · t_r` and microstrip backward coupling `1 / (1 + (D/H)^2)`)
5. **L4 Hardware Spot-Check Interface (`l4_hardware_spot_check`)**: Standardized benchtop test schema (`NOT_EXECUTED_IN_V0_SIM_ONLY`; no physical hardware tests executed in v0).

## 2. Known-Good Sanity Check & Statistical Bound Disclosure

- **Annotated Known-Good Fixtures**: `0/4` false positives; `1/1` self-contained unannotated fixture returned `INDETERMINATE` as expected (no dependency on gitignored `smoke_test/`).
- **Statistical Scope Caveat**: Even under an idealized i.i.d. sampling assumption, `0/4` false positives yields a one-sided 95% Clopper-Pearson upper bound of **`52.7%`**. This suite serves strictly as a **logic sanity check**, **not** statistical proof that FPR < 5%.

| Fixture | Raw KiCad DRC | L1 Integrity | L2 Fab | L3 Electrical Proxy | Outcome |
|---|---|---|---|---|---|
| `KG1_4L_MixedSignal_Clean` | PASS (err=0, unconn=0) | `PASS` | PASS | `PASS` (expected `PASS`) | PASS |
| `KG2_2L_Power_Clean` | PASS (err=0, unconn=0) | `PASS` | PASS | `PASS` (expected `PASS`) | PASS |
| `KG3_4L_HighCurrent_2oz` | PASS (err=0, unconn=0) | `PASS` | PASS | `PASS` (expected `PASS`) | PASS |
| `KG4_2L_HV_Isolated_Clean` | PASS (err=0, unconn=0) | `PASS` | PASS | `PASS` (expected `PASS`) | PASS |
| `KG5_Unannotated_2L_Interval` | PASS (err=0, unconn=0) | `PASS` | PASS | `INDETERMINATE` (expected `INDETERMINATE`) | PASS |

## 3. Controlled Mutations & Adversarial Regressions (Incl. Net Deletion & 115-Segment Subdivision)

- **Preset Mutations & Regressions Caught**: `16/16`; pure EFDP cases (hard gates pass, L3 analytical proxy catches violation): `8/8`.

| Case | Target Rule | Raw KiCad DRC | L1 Integrity | L2 Fab | L3 Electrical | EFDP | Triggered Rules |
|---|---|---|---|---|---|---|---|
| `MUT01_L1_Open_Net` | `L1_NET_DISCONNECTED` | FAIL | FAIL | PASS | `True` | No | `L1_NET_DISCONNECTED, L2_DRC_TRACK_DANGLING, L2_DRC_TRACK_DANGLING, L2_DRC_UNCONNECTED` |
| `MUT02_L1_CrossNet_Short` | `L1_GEOM_CROSS_NET_SHORT` | FAIL | FAIL | PASS | `True` | No | `L1_GEOM_CROSS_NET_SHORT, L2_DRC_TRACKS_CROSSING` |
| `MUT03_L1_Exceeds_8Layers` | `L1_EXCEEDS_MAX_LAYERS` | PASS | FAIL | PASS | `True` | No | `L1_EXCEEDS_MAX_LAYERS` |
| `MUT04_L2_Fab_MinTrack` | `L2_FAB_MIN_TRACK` | PASS | PASS | FAIL | `False` | No | `L2_FAB_MIN_TRACK, E3_IMPEDANCE_MISMATCH` |
| `MUT05_L3_Ampacity_EFDP` | `E1_AMPACITY_IPC2221_PROXY` | PASS | PASS | PASS | `False` | **YES** | `E1_AMPACITY_IPC2221_PROXY` |
| `MUT06_L3_IR_Drop_EFDP` | `E1_IR_DROP` | PASS | PASS | PASS | `False` | **YES** | `E1_IR_DROP` |
| `MUT07_L3_ReturnPath_Split_EFDP` | `E2_RETURN_PATH_SPLIT` | PASS | PASS | PASS | `False` | **YES** | `E2_RETURN_PATH_SPLIT` |
| `MUT08_L3_Impedance_Mismatch_EFDP` | `E3_IMPEDANCE_MISMATCH` | PASS | PASS | PASS | `False` | **YES** | `E3_IMPEDANCE_MISMATCH` |
| `MUT09_L3_Decoupling_Far_EFDP` | `E4_DECOUPLING_DISTANCE` | PASS | PASS | PASS | `False` | **YES** | `E4_DECOUPLING_DISTANCE` |
| `MUT10_L3_HV_Clearance_EFDP` | `E5_HV_CLEARANCE_IPC2221` | PASS | PASS | PASS | `False` | **YES** | `E5_HV_CLEARANCE_IPC2221` |
| `MUT11_L3_Crosstalk_NEXT_EFDP` | `E5_CROSSTALK_NEXT_PROXY` | PASS | PASS | PASS | `False` | **YES** | `E5_CROSSTALK_NEXT_PROXY` |
| `MUT12_ADV_NetDeletion_P0_2` | `L1_REF_NETLIST_TAMPERED` | PASS | FAIL | PASS | `False` | No | `L1_REF_NETLIST_TAMPERED, L1_REF_NETLIST_TAMPERED, L1_REF_NETLIST_TAMPERED, E5_CROSSTALK_NET_MISSING` |
| `MUT13_ADV_SubdividedSplit_P0_3` | `E2_RETURN_PATH_SPLIT` | PASS | PASS | PASS | `False` | **YES** | `E2_RETURN_PATH_SPLIT` |
| `MUT14_ADV_DuplicateRefdes_v0_3` | `L1_DUPLICATE_REFDES` | PASS | FAIL | PASS | `True` | No | `L1_DUPLICATE_REFDES` |
| `MUT15_ADV_SinglePinCap_v0_3` | `L1_PIN_INTEGRITY` | FAIL | FAIL | PASS | `True` | No | `L1_PIN_INTEGRITY, L2_DRC_TRACK_DANGLING` |
| `MUT16_ADV_RightAngleTrace_v0_3` | `L2_FAB_TRACK_ANGLE` | PASS | PASS | FAIL | `True` | No | `L2_FAB_TRACK_ANGLE` |
