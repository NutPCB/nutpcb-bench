"""Pure-Python KiCad 9 (.kicad_pcb version 20241229) board builder.

Builds clean, manufacturable, KiCad-9-DRC-clean 2-layer and 4-layer boards
with footprints (including courtyards), tracks, vias, filled copper zones,
and keepout rule areas for:
  - Electrical Judge v0 known-good & mutation validation
  - Signature Track: Counterfactual Physics Variants
  - Showcase Track: Maze Current PCB prototype
"""
from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from pathlib import Path


def _uid() -> str:
    return str(uuid.uuid4())


@dataclass
class PadDef:
    number: str
    x: float  # relative to footprint center (mm)
    y: float
    w: float
    h: float
    net_code: int
    net_name: str
    pad_type: str = "smd"  # smd | thru_hole
    shape: str = "rect"  # rect | circle | oval
    drill: float = 0.0
    layers: list[str] = field(default_factory=lambda: ["F.Cu", "F.Paste", "F.Mask"])


@dataclass
class FootprintDef:
    ref: str
    value: str
    lib_id: str
    x: float
    y: float
    pads: list[PadDef]
    layer: str = "F.Cu"
    angle: float = 0.0
    courtyard_w: float = 3.0
    courtyard_h: float = 2.0


@dataclass
class TrackDef:
    x1: float
    y1: float
    x2: float
    y2: float
    width: float
    layer: str
    net_code: int


@dataclass
class ViaDef:
    x: float
    y: float
    diameter: float
    drill: float
    net_code: int
    layers: tuple[str, str] = ("F.Cu", "B.Cu")


@dataclass
class ZoneDef:
    net_code: int
    net_name: str
    layer: str
    polygon: list[tuple[float, float]]
    filled_polygons: list[list[tuple[float, float]]] = field(default_factory=list)
    is_keepout: bool = False
    clearance: float = 0.25


def _fmt_pts(pts: list[tuple[float, float]]) -> str:
    return " ".join(f"(xy {x:.4f} {y:.4f})" for x, y in pts)


def build_kicad9_pcb(
    out_path: Path,
    width_mm: float,
    height_mm: float,
    copper_layers: int,
    nets: dict[int, str],
    footprints: list[FootprintDef],
    tracks: list[TrackDef],
    vias: list[ViaDef] | None = None,
    zones: list[ZoneDef] | None = None,
    silk_texts: list[tuple[str, float, float, float]] | None = None,
    board_thickness_mm: float = 1.6,
    min_clearance_mm: float = 0.15,
    min_track_mm: float = 0.127,
) -> Path:
    """Write a complete, KiCad 9.0.9 compliant `.kicad_pcb` file."""
    vias = vias or []
    zones = zones or []
    silk_texts = silk_texts or []

    lines: list[str] = []
    lines.append('(kicad_pcb')
    lines.append('\t(version 20241229)')
    lines.append('\t(generator "openpcb_v0_builder")')
    lines.append('\t(generator_version "0.1")')
    lines.append('\t(general')
    lines.append(f'\t\t(thickness {board_thickness_mm:.3f})')
    lines.append('\t\t(legacy_teardrops no)')
    lines.append('\t)')
    lines.append('\t(paper "A4")')

    # Layers
    lines.append('\t(layers')
    lines.append('\t\t(0 "F.Cu" signal)')
    if copper_layers >= 4:
        lines.append('\t\t(1 "In1.Cu" power)')
        lines.append('\t\t(2 "In2.Cu" power)')
    if copper_layers >= 6:
        lines.append('\t\t(3 "In3.Cu" signal)')
        lines.append('\t\t(4 "In4.Cu" signal)')
    lines.append('\t\t(31 "B.Cu" signal)')
    lines.append('\t\t(32 "B.Adhes" user "B.Adhesive")')
    lines.append('\t\t(33 "F.Adhes" user "F.Adhesive")')
    lines.append('\t\t(34 "B.Paste" user)')
    lines.append('\t\t(35 "F.Paste" user)')
    lines.append('\t\t(36 "B.SilkS" user "B.Silkscreen")')
    lines.append('\t\t(37 "F.SilkS" user "F.Silkscreen")')
    lines.append('\t\t(38 "B.Mask" user)')
    lines.append('\t\t(39 "F.Mask" user)')
    lines.append('\t\t(40 "Dwgs.User" user "User.Drawings")')
    lines.append('\t\t(44 "Edge.Cuts" user)')
    lines.append('\t\t(46 "B.CrtYd" user "B.Courtyard")')
    lines.append('\t\t(47 "F.CrtYd" user "F.Courtyard")')
    lines.append('\t\t(48 "B.Fab" user)')
    lines.append('\t\t(49 "F.Fab" user)')
    lines.append('\t)')

    # Setup
    lines.append('\t(setup')
    lines.append('\t\t(pad_to_mask_clearance 0.05)')
    lines.append('\t\t(allow_soldermask_bridges_in_footprints no)')
    lines.append('\t\t(pcbplotparams')
    lines.append('\t\t\t(layerselection 0x00010fc_ffffffff)')
    lines.append('\t\t\t(plot_on_all_layers_selection 0x0000000_00000000)')
    lines.append('\t\t\t(disableapertmacros no)')
    lines.append('\t\t\t(usegerberextensions yes)')
    lines.append('\t\t\t(usegerberattributes yes)')
    lines.append('\t\t\t(usegerberadvancedattributes yes)')
    lines.append('\t\t\t(creategerberjobfile yes)')
    lines.append('\t\t\t(outputformat 1)')
    lines.append('\t\t\t(drillshape 1)')
    lines.append('\t\t\t(scaleselection 1)')
    lines.append('\t\t\t(outputdirectory "gerbers/")')
    lines.append('\t\t)')
    lines.append('\t)')

    # Nets
    if 0 not in nets:
        lines.append('\t(net 0 "")')
    for code in sorted(nets.keys()):
        lines.append(f'\t(net {code} "{nets[code]}")')

    # Board outline (Edge.Cuts rectangle from (0,0) to (width_mm, height_mm))
    corners = [(0.0, 0.0), (width_mm, 0.0), (width_mm, height_mm), (0.0, height_mm)]
    for i in range(4):
        x1, y1 = corners[i]
        x2, y2 = corners[(i + 1) % 4]
        lines.append(
            f'\t(gr_line (start {x1:.4f} {y1:.4f}) (end {x2:.4f} {y2:.4f}) '
            f'(stroke (width 0.15) (type default)) (layer "Edge.Cuts") (uuid "{_uid()}"))'
        )

    # Optional silkscreen labels
    for txt, tx, ty, sz in silk_texts:
        lines.append(
            f'\t(gr_text "{txt}" (at {tx:.4f} {ty:.4f} 0) (layer "F.SilkS") (uuid "{_uid()}") '
            f'(effects (font (size {sz:.2f} {sz:.2f}) (thickness 0.15))))'
        )

    # Footprints
    for fp in footprints:
        lines.append(f'\t(footprint "{fp.lib_id}"')
        lines.append(f'\t\t(layer "{fp.layer}")')
        lines.append(f'\t\t(uuid "{_uid()}")')
        lines.append(f'\t\t(at {fp.x:.4f} {fp.y:.4f} {fp.angle:.1f})')
        lines.append(
            f'\t\t(property "Reference" "{fp.ref}" (at 0 {-(fp.courtyard_h/2 + 1.2):.4f} 0) '
            f'(layer "F.SilkS") (uuid "{_uid()}") (effects (font (size 1.0 1.0) (thickness 0.15))))'
        )
        lines.append(
            f'\t\t(property "Value" "{fp.value}" (at 0 {(fp.courtyard_h/2 + 1.2):.4f} 0) '
            f'(layer "F.Fab") (uuid "{_uid()}") (effects (font (size 1.0 1.0) (thickness 0.15))))'
        )
        # Courtyard rectangle (keeps KiCad DRC warnings clean!)
        cw, ch = fp.courtyard_w / 2.0, fp.courtyard_h / 2.0
        cy_layer = "F.CrtYd" if fp.layer == "F.Cu" else "B.CrtYd"
        lines.append(
            f'\t\t(fp_rect (start {-cw:.4f} {-ch:.4f}) (end {cw:.4f} {ch:.4f}) '
            f'(stroke (width 0.05) (type solid)) (fill none) (layer "{cy_layer}") (uuid "{_uid()}"))'
        )
        for p in fp.pads:
            layer_str = " ".join(f'"{l}"' for l in p.layers)
            drill_str = f' (drill {p.drill:.4f})' if p.drill > 0 else ''
            lines.append(
                f'\t\t(pad "{p.number}" {p.pad_type} {p.shape} (at {p.x:.4f} {p.y:.4f}) '
                f'(size {p.w:.4f} {p.h:.4f}){drill_str} (layers {layer_str}) '
                f'(net {p.net_code} "{p.net_name}") (uuid "{_uid()}"))'
            )
        lines.append('\t)')

    # Tracks
    for tr in tracks:
        lines.append(
            f'\t(segment (start {tr.x1:.4f} {tr.y1:.4f}) (end {tr.x2:.4f} {tr.y2:.4f}) '
            f'(width {tr.width:.4f}) (layer "{tr.layer}") (net {tr.net_code}) (uuid "{_uid()}"))'
        )

    # Vias
    for v in vias:
        lines.append(
            f'\t(via (at {v.x:.4f} {v.y:.4f}) (size {v.diameter:.4f}) (drill {v.drill:.4f}) '
            f'(layers "{v.layers[0]}" "{v.layers[1]}") (net {v.net_code}) (uuid "{_uid()}"))'
        )

    # Zones (copper pours or keepouts)
    for z in zones:
        lines.append('\t(zone')
        lines.append(f'\t\t(net {z.net_code})')
        lines.append(f'\t\t(net_name "{z.net_name}")')
        lines.append(f'\t\t(layer "{z.layer}")')
        lines.append(f'\t\t(uuid "{_uid()}")')
        lines.append('\t\t(hatch edge 0.5)')
        if z.is_keepout:
            lines.append('\t\t(keepout (tracks allowed) (vias allowed) (pads allowed) (copperpour not_allowed) (footprints allowed))')
        else:
            lines.append(f'\t\t(connect_pads (clearance {z.clearance:.3f}))')
            lines.append('\t\t(min_thickness 0.25)')
            lines.append(f'\t\t(fill yes (thermal_gap 0.3) (thermal_bridge_width 0.3))')
        lines.append(f'\t\t(polygon (pts {_fmt_pts(z.polygon)}))')
        if not z.is_keepout:
            fills = z.filled_polygons if z.filled_polygons else [z.polygon]
            for fp_poly in fills:
                lines.append(f'\t\t(filled_polygon (layer "{z.layer}") (pts {_fmt_pts(fp_poly)}))')
        lines.append('\t)')

    lines.append(')')
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return out_path
