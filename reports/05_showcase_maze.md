# Deliverable 5: Showcase Track Prototype Report — Maze Current PCB

- **Track Role**: `Showcase Track` (**outreach/demonstration only — excluded from Main Leaderboard scoring**; **fabrication-ready prototype pending physical bench verification**)
- **Board Specification**: `80 mm × 80 mm` 2-layer standard FR4 (1 oz copper, `0.45 mm` trace width, `≥ 0.45 mm` wall isolation gap, standard `2.54 mm` `J1` header pitch)
- **Circuit Topology**: `5V IN (J1)` -> **11×11 spanning-tree unique copper maze corridor (`352.9 mm`)** -> `330 Ω current-limiting resistor (R1)` -> `Goal indicator LED (D1)` -> `B.Cu GND return`, surrounded by 106 isolated copper maze-wall segments partitioned into two pad-anchored test trees (`TP1` / `TP2`).
- **Estimated Electrical Parameters (Unverified Physically)**: Estimated copper path DC resistance ≈ `0.389 Ω`; estimated LED current ≈ `9.08 mA` at 5 V assuming green LED `Vf ≈ 2.0 V`. Digital verification passed with **0 DRC errors, 0 unconnected items, and 39 non-blocking warnings** (dangling dead-end wall stubs and custom footprint library notices); physical fabrication and power-on testing are pending.

## 1. Connectivity, Short-Circuit & Manufacturability Verification

| Test Artifact | L1 Integrity / Topology | L2 KiCad 9.0.9 DRC | L3 Electrical Proxy | Verdict |
|---|---|---|---|---|
| **Valid Maze Board (`maze_current_valid.kicad_pcb`)** | `PASS` | `PASS` (err=0, unconn=0, warn=39) | `PASS` | **PASS (Fab-Ready Prototype)** |
| **Shorted Mutant (`maze_current_shorted_mutant`)** | `FAIL` | `FAIL` | `FAIL` | **Short Caught** (`L1_GEOM_CROSS_NET_SHORT, L2_DRC_TRACKS_CROSSING, E5_HV_CLEARANCE_IPC2221`) |
| **Broken Mutant (`maze_current_broken_mutant`)** | `FAIL` | `FAIL` | `PASS` | **Open Caught** (`L1_NET_DISCONNECTED, L2_DRC_UNCONNECTED`) |

## 2. Fabrication-Ready Deliverables

- KiCad 9 source file: `data/showcase_maze/maze_current_valid.kicad_pcb`
- Gerber + Excellon drill archive: `data/showcase_maze/maze_current_gerbers.zip` (20 standard manufacturing files: `maze_current_valid-B_Adhesive.gba, maze_current_valid-B_Courtyard.gbr, maze_current_valid-B_Cu.gbl, maze_current_valid-B_Fab.gbr, maze_current_valid-B_Mask.gbs, maze_current_valid-B_Paste.gbp, maze_current_valid-B_Silkscreen.gbo, maze_current_valid-Edge_Cuts.gm1, maze_current_valid-F_Adhesive.gta, maze_current_valid-F_Courtyard.gbr, maze_current_valid-F_Cu.gtl, maze_current_valid-F_Fab.gbr, maze_current_valid-F_Mask.gts, maze_current_valid-F_Paste.gtp, maze_current_valid-F_Silkscreen.gto, maze_current_valid-Margin.gbr, maze_current_valid-User_Drawings.gbr, maze_current_valid-drl_map.pdf, maze_current_valid-job.gbrjob, maze_current_valid.drl`)
- Vector & PNG previews: `data/showcase_maze/fab_output/maze_current_valid.svg`, `data/showcase_maze/maze_current_preview.png`
- Frozen BOM snapshot estimate: `US$4.63` (2L 80×80 mm standard fab, 3 priced components and 2 unpriced test points)
