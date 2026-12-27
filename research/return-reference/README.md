# Multilayer return-path probes · 多层回流诊断

R1 v2 estimates geometry only. These two hand-selected traces exercise the code.
They provide no labels, population statistics or S1 scores. All geometry limits and
stack assumptions below are INFERRED, APPROXIMATE and SHADOW. The observations
cannot establish electrical compliance. The six-layer example is outside the task bank.

## Replay

With Docker and the repository environment, download the raw PCB blobs at the
fixed source links in [4l.json](4l.json) and [6l.json](6l.json). Keep them outside
the repository. Upstream licenses apply to those files.

```sh
python scripts/17_shadow_return.py research/return-reference/4l.json /path/to/4l.kicad_pcb
python scripts/17_shadow_return.py research/return-reference/6l.json /path/to/6l.kicad_pcb
```

The script checks the board digest, compiles an R1-only contract and reads the
stored fill with the pinned KiCad image. It prints the complete contract, hashes,
rule, location and threshold records. It does not run S1, DRC, refill zones, or
write a public feed. A FAIL or BLOCKED observation does not change process success.
Bad inputs and evaluator errors produce a nonzero exit.

## Observations on the two pinned files

| Board | Layer evidence | S2 observation |
|---|---|---|
| Floyd-Fish isolated supply, MIT, four layers | Net-(J105-Pin_1) at (134.22, 86.01) mm only exposes an In2.Cu track tap at one via | BLOCKED · UNRESOLVED_SIGNAL_VIA_CONTACTS. No stitch distance inferred. |
| rhkean ESP32-S3 D1 Pico, CERN-OHL-W-2.0, six layers | IO06 uses F.Cu and In2.Cu at (147.2743, 96.1572) mm on a full-depth F.Cu–B.Cu barrel. The scenario projects onto /GND on In1.Cu and In3.Cu. | FAIL · RETURN_VOID. Worst gap 0.9504 mm exceeds 0.2 mm. Nearest eligible stitch 0.9600 mm meets 1.0 mm. One spanning candidate lacked dual contact. |

The two limits retain the uncalibrated S2 trial values. The selected references,
plating, dielectric properties and operating point are illustrative. R1 uses the
layer order, mapping and geometry. It does not estimate impedance, field strength,
inductance, or device performance. These examples were selected after inspection.

## Decision boundary

- Require a declared ordered stack with matching KiCad layer count and standard
  copper names. Never invent a two-layer mapping for a multilayer board.
- Project merged signal centrelines onto the declared net's per-layer filled
  polygons, preserving holes. Voids still include antipads. No raw-outline fallback.
- Approximate circular vias by rings with 64 segments per quadrant. Use positive
  area overlap between the ring and a same-net track inside the barrel span.
  Resolve consecutive contacted layers in stack order, including internal taps.
- At each transition, use the nearest projected fill component along each incident
  run. A shared continuous reference needs no stitch. A plane change requires
  one reference-net via spanning both planes with positive annular overlap on
  both selected components. Only then compare centre-to-centre distance.
- Known missing or too-distant bridges produce FAIL. Missing fills, ambiguous
  local copper, unsupported arcs, unresolved pad/zone-only transfers, reference
  net changes and unknown spans produce BLOCKED. A voltage-plane change may
  need a capacitor model that is outside this proxy.
- Local fill overlap approximates contact. The model does not reconstruct a
  full return-current graph, multi-via paths or layer-specific padstack changes.
  All S2 rule and threshold records remain ineligible for gating.

Run the focused tests with `python -m unittest discover -s tests -p test_s2_verifier.py`
and the existing routed evidence directory set via NUTPCB_S2_RUN.
