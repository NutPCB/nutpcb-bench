"""S2 SHADOW rule verifiers (v0.4): A1 ampacity proxy and P1 power-branch DC budget.

Scope (fixed by the 2026-12-23 physical-contract/S2 design):
  * A1: IPC-2221 steady-state ampacity proxy over the single source->load copper path.
    Outer layers k=0.048, inner layers k=0.024. A_mil2 = (w_mm/0.0254)*(h_mm/0.0254).
    dT = (I / (k * A_mil2 ** 0.725)) ** (1 / 0.44). Only track segments are modelled;
    via thermal capacity and pure copper-pour conduction are NOT modelled.
  * P1: shortest copper supply path plus series DC drop. Track R = rho*L/(w*h);
    via R = rho*span / (pi*t_plating*(d+t_plating)). drop_mv = 1000 * I * R_eq.
    Copper pour is never shorted as zero ohm; only explicit tracks/vias/pads are used.

Every rule result carries: computed value(s), thresholds with source pointer + source
grade, a concrete board location (segments/vias/pins), and one of the four states
PASS / FAIL / BLOCKED / EVALUATOR_ERROR. Missing spec/selector/threshold/net/pin/path
fails closed as BLOCKED with a machine-readable reason; verifier crashes become
EVALUATOR_ERROR (never a contestant FAIL/zero). INFERRED thresholds stay gate_eligible=false
and SHADOW-only.

The other four S2 rule kinds (C1 decoupling, R1 return reference, D1 differential pair,
X1 sensitive exposure) remain BLOCKED with S2_VERIFIER_NOT_IMPLEMENTED.
"""
from __future__ import annotations

import heapq
import math
from pathlib import Path
from typing import Any

from shapely.affinity import rotate as shapely_rotate
from shapely.geometry import LineString, Point, box

from .contract import (
    ContractError,
    compile_contract,
    load_bundle,
    make_rule_result,
    margin_for,
    run_verifier,
)

S2_VERIFIER_VERSION = "s2-verifier-v0.4.0"
IMPLEMENTED_KINDS: dict[str, str] = {
    "ampacity": "A1_ampacity_ipc2221_proxy_v1",
    "power_branch": "P1_power_branch_dc_series_v1",
}
PENDING_KINDS = ("decoupling_loop", "return_reference", "differential_pair", "sensitive_exposure")

# Frozen geometry configuration (v1). Coordinates are quantised to 1e-4 mm only for
# graph node identity; all length/area/resistance comparisons use unrounded values.
QUANT_MM = 4
SNAP_EPS_MM = 0.03       # track endpoint / T-junction / crossing snap radius
VIA_CONTACT_MM = 0.15    # track endpoint or via-to-pad contact radius
PAD_CONTACT_MM = 0.05    # pad copper edge contact tolerance
VIA_SPAN_MIN_MM = 1e-6


class SpecGap(Exception):
    """Declared spec/geometry gap -> rule BLOCKED (fail-closed, not evaluator error)."""

    def __init__(self, reason: str, detail: dict[str, Any] | None = None) -> None:
        super().__init__(reason)
        self.reason = reason
        self.detail = detail or {}


def _q(v: float) -> float:
    return round(float(v), QUANT_MM)


def load_spec_bundle(spec_dir: Path | str) -> tuple[dict[str, Any], dict[str, Any]]:
    """Load + validate the three contract files for one task. Raises ContractError on gap/corruption."""
    base = Path(spec_dir)
    bundle = load_bundle(
        base / "physical-contract.json",
        base / "sources.json",
        base / "s2-rules.json",
    )
    return bundle, compile_contract(bundle)


def _rule_grade(rule: dict[str, Any], sources: dict[str, Any]) -> str:
    grades: set[str] = set()
    for limit in (rule.get("limits") or {}).values():
        if isinstance(limit, dict):
            entry = sources.get(limit.get("source"))
            if isinstance(entry, dict) and entry.get("grade"):
                grades.add(entry["grade"])
    if "INFERRED" in grades:
        return "INFERRED"
    if "PROCESS" in grades:
        return "PROCESS"
    if "MANUAL" in grades:
        return "MANUAL"
    return "INFERRED"  # fail-closed default: unknown grade is never gate-eligible


def _source_evidence(source_id: str, entry: dict[str, Any]) -> dict[str, Any]:
    out = {
        "id": source_id,
        "grade": entry.get("grade"),
        "revision": entry.get("revision"),
        "locator": entry.get("locator"),
    }
    for key in ("reason", "uri", "sha256", "scope"):
        if entry.get(key) is not None:
            out[key] = entry[key]
    return out


def _require_limit(rule: dict[str, Any], sources: dict[str, Any], name: str) -> tuple[float, str, dict[str, Any]]:
    limits = rule.get("limits")
    if not isinstance(limits, dict) or name not in limits:
        raise SpecGap(f"SPEC_MISSING_LIMIT:{name}")
    item = limits.get(name)
    if not isinstance(item, dict):
        raise SpecGap(f"SPEC_MALFORMED_LIMIT:{name}")
    value = item.get("value")
    source_id = item.get("source")
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(float(value)) or float(value) < 0:
        raise SpecGap(f"SPEC_INVALID_LIMIT_VALUE:{name}")
    if not isinstance(source_id, str) or source_id not in sources:
        raise SpecGap(f"SPEC_UNRESOLVED_LIMIT_SOURCE:{name}:{source_id}")
    entry = sources[source_id]
    if not isinstance(entry, dict) or entry.get("grade") not in {"MANUAL", "PROCESS", "INFERRED"}:
        raise SpecGap(f"SPEC_INVALID_LIMIT_SOURCE:{name}:{source_id}")
    return float(value), source_id, _source_evidence(source_id, entry)


def _require_selector(rule: dict[str, Any]) -> tuple[str, str, str]:
    selector = rule.get("selector")
    if not isinstance(selector, dict):
        raise SpecGap("SPEC_MISSING_SELECTOR")
    values = []
    for key in ("net", "source_pin", "load_pin"):
        v = selector.get(key)
        if not isinstance(v, str) or not v.strip():
            raise SpecGap(f"SPEC_MISSING_SELECTOR_FIELD:{key}")
        values.append(v.strip())
    return values[0], values[1], values[2]


def _stackup_model(physical: dict[str, Any]) -> dict[str, Any]:
    stack = physical.get("stackup")
    if not isinstance(stack, dict):
        raise SpecGap("MISSING_STACKUP")
    raw_layers = stack.get("layers")
    if not isinstance(raw_layers, list) or len(raw_layers) < 2:
        raise SpecGap("MISSING_STACKUP_LAYERS")
    layers: list[str] = []
    copper_um: dict[str, float] = {}
    for item in raw_layers:
        if not isinstance(item, dict):
            raise SpecGap("MALFORMED_STACKUP_LAYER")
        layer = item.get("layer")
        cu = item.get("copper_um")
        if not isinstance(layer, str) or not layer:
            raise SpecGap("MALFORMED_STACKUP_LAYER")
        if isinstance(cu, bool) or not isinstance(cu, (int, float)) or not math.isfinite(float(cu)) or float(cu) <= 0:
            raise SpecGap(f"MISSING_STACKUP_COPPER:{layer}")
        layers.append(layer)
        copper_um[layer] = float(cu)
    dielectrics = stack.get("dielectrics")
    if not isinstance(dielectrics, list):
        raise SpecGap("MISSING_STACKUP_DIELECTRICS")
    diel_by_pair: dict[tuple[str, str], float] = {}
    for item in dielectrics:
        if not isinstance(item, dict):
            continue
        top, bottom, h = item.get("top"), item.get("bottom"), item.get("h_mm")
        if isinstance(top, str) and isinstance(bottom, str) and isinstance(h, (int, float)) and not isinstance(h, bool):
            if math.isfinite(float(h)) and float(h) > 0:
                diel_by_pair[(top, bottom)] = float(h)
                diel_by_pair[(bottom, top)] = float(h)
    z_mid: dict[str, float] = {}
    z = 0.0
    for i, layer in enumerate(layers):
        th_mm = copper_um[layer] / 1000.0
        z_mid[layer] = z + th_mm / 2.0
        z += th_mm
        if i < len(layers) - 1:
            nxt = layers[i + 1]
            h = diel_by_pair.get((layer, nxt))
            if h is None:
                raise SpecGap(f"MISSING_DIELECTRIC_BETWEEN:{layer}:{nxt}")
            z += h
    plating = stack.get("via_plating_um")
    if isinstance(plating, bool) or not isinstance(plating, (int, float)) or not math.isfinite(float(plating)) or float(plating) <= 0:
        raise SpecGap("MISSING_VIA_PLATING")
    return {
        "layers": layers,
        "layer_index": {name: i for i, name in enumerate(layers)},
        "copper_um": copper_um,
        "z_mid": z_mid,
        "via_plating_um": float(plating),
    }


def _operating_point(physical: dict[str, Any]) -> dict[str, float]:
    op = physical.get("operating_point")
    if not isinstance(op, dict):
        raise SpecGap("MISSING_OPERATING_POINT")
    out: dict[str, float] = {}
    for key in ("load_a", "copper_resistivity_ohm_m"):
        v = op.get(key)
        if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(float(v)) or float(v) <= 0:
            raise SpecGap(f"MISSING_OPERATING_POINT_VALUE:{key}")
        out[key] = float(v)
    return out


def _pad_layers(pad: dict[str, Any], stack_layers: list[str]) -> list[str]:
    if pad.get("is_th") is True:
        return list(stack_layers)
    allowed = set(pad.get("layer_set") or [])
    return [layer for layer in stack_layers if layer in allowed]


def _pad_polygon(pad: dict[str, Any]) -> Any:
    """Rotated pad copper polygon in KiCad Y-down coordinates (matches judge convention)."""
    x, y = float(pad["x_mm"]), float(pad["y_mm"])
    w = max(float(pad.get("w_mm", 0.0)), 0.10)
    h = max(float(pad.get("h_mm", 0.0)), 0.10)
    orient = float(pad.get("orientation_deg", 0.0) or 0.0)
    shape = pad.get("shape")
    if shape == "circle":
        return Point(x, y).buffer(max(w, h) / 2.0)
    if shape == "oval":
        r_x, r_y = w / 2.0, h / 2.0
        if abs(r_x - r_y) <= 1e-4:
            return Point(x, y).buffer(r_x)
        if r_x > r_y:
            geom = LineString([(x - (r_x - r_y), y), (x + (r_x - r_y), y)]).buffer(r_y)
        else:
            geom = LineString([(x, y - (r_y - r_x)), (x, y + (r_y - r_x))]).buffer(r_x)
        if abs(orient % 360.0) > 1e-3:
            geom = shapely_rotate(geom, -orient, origin=(x, y))
        return geom
    geom = box(x - w / 2.0, y - h / 2.0, x + w / 2.0, y + h / 2.0)
    if abs(orient % 360.0) > 1e-3:
        geom = shapely_rotate(geom, -orient, origin=(x, y))
    return geom


def _pad_polygons_for_net(geom: dict[str, Any], net: str) -> dict[int, Any]:
    out: dict[int, Any] = {}
    for i, pad in enumerate(geom.get("pads") or []):
        if pad.get("net_name") == net:
            out[i] = _pad_polygon(pad)
    return out


def _canonical_pads(geom: dict[str, Any], net: str) -> list[dict[str, Any]]:
    pads = [p for p in (geom.get("pads") or []) if p.get("net_name") == net]
    pads.sort(key=lambda p: (
        str(p.get("ref")), str(p.get("pad")), _q(p.get("x_mm", 0.0)), _q(p.get("y_mm", 0.0)),
        _q(p.get("w_mm", 0.0)), _q(p.get("h_mm", 0.0)), _q(p.get("orientation_deg", 0.0) or 0.0),
        str(p.get("shape")), bool(p.get("is_th")),
    ))
    return pads


def _canonical_tracks(geom: dict[str, Any], net: str) -> list[dict[str, Any]]:
    tracks = [t for t in (geom.get("tracks") or []) if t.get("net_name") == net]
    tracks.sort(key=lambda t: (
        str(t.get("layer")), _q(t.get("x1", 0.0)), _q(t.get("y1", 0.0)),
        _q(t.get("x2", 0.0)), _q(t.get("y2", 0.0)), _q(t.get("width_mm", 0.0)),
        round(float(t.get("length_mm") or 0.0), 6),
    ))
    return tracks


def _canonical_vias(geom: dict[str, Any], net: str) -> list[dict[str, Any]]:
    vias = [v for v in (geom.get("vias") or []) if v.get("net_name") == net]
    vias.sort(key=lambda v: (
        _q(v.get("x_mm", 0.0)), _q(v.get("y_mm", 0.0)), str(v.get("top_layer")),
        str(v.get("bot_layer")), _q(v.get("diameter_mm", 0.0)), _q(v.get("drill_mm", 0.0)),
    ))
    return vias


def _resolve_pin(geom: dict[str, Any], net: str, pin: str, role: str) -> dict[str, Any]:
    if "." not in pin:
        raise SpecGap(f"INVALID_PIN_REFERENCE:{role}:{pin}")
    ref, num = pin.rsplit(".", 1)
    if not ref or not num:
        raise SpecGap(f"INVALID_PIN_REFERENCE:{role}:{pin}")
    matches = [p for p in (geom.get("pads") or [])
               if str(p.get("ref")) == ref and str(p.get("pad")) == num and p.get("net_name") == net]
    if not matches:
        other_net = [p for p in (geom.get("pads") or [])
                     if str(p.get("ref")) == ref and str(p.get("pad")) == num]
        if other_net:
            raise SpecGap(f"PIN_NOT_ON_NET:{role}:{pin}:{net}", {
                "pin": pin, "expected_net": net,
                "actual_nets": sorted({str(p.get("net_name")) for p in other_net}),
            })
        raise SpecGap(f"PIN_NOT_FOUND:{role}:{pin}", {"pin": pin, "net": net})
    if len(matches) > 1:
        raise SpecGap(f"PIN_AMBIGUOUS:{role}:{pin}:{len(matches)}", {
            "pin": pin, "net": net, "matches": len(matches),
            "candidates": [
                {"ref": p.get("ref"), "pad": p.get("pad"), "x_mm": p.get("x_mm"), "y_mm": p.get("y_mm"),
                 "shape": p.get("shape"), "w_mm": p.get("w_mm"), "h_mm": p.get("h_mm")}
                for p in matches
            ],
        })
    return matches[0]


def _board_net_names(geom: dict[str, Any]) -> set[str]:
    names: set[str] = set()
    for n in geom.get("nets") or []:
        if isinstance(n, dict) and n.get("name") is not None:
            names.add(str(n["name"]))
        elif isinstance(n, str):
            names.add(n)
    for key in ("pads", "tracks", "vias"):
        for item in geom.get(key) or []:
            if item.get("net_name") is not None:
                names.add(str(item["net_name"]))
    return names


def _point_seg_projection(px: float, py: float, x1: float, y1: float, x2: float, y2: float) -> tuple[float, float, float]:
    """Return (t, foot_x, foot_y) of point projected onto segment."""
    dx, dy = x2 - x1, y2 - y1
    l2 = dx * dx + dy * dy
    if l2 <= 0.0:
        return 0.0, x1, y1
    t = ((px - x1) * dx + (py - y1) * dy) / l2
    tc = max(0.0, min(1.0, t))
    return tc, x1 + tc * dx, y1 + tc * dy


def _segment_intersection(x1: float, y1: float, x2: float, y2: float,
                          x3: float, y3: float, x4: float, y4: float) -> tuple[float, float] | None:
    r_x, r_y = x2 - x1, y2 - y1
    s_x, s_y = x4 - x3, y4 - y3
    denom = r_x * s_y - r_y * s_x
    if abs(denom) <= 1e-12:
        return None
    qpx, qpy = x3 - x1, y3 - y1
    t = (qpx * s_y - qpy * s_x) / denom
    u = (qpx * r_y - qpy * r_x) / denom
    if 1e-9 < t < 1.0 - 1e-9 and 1e-9 < u < 1.0 - 1e-9:
        return x1 + t * r_x, y1 + t * r_y
    return None


def _grid_key(x: float, y: float, cell: float) -> tuple[int, int]:
    return (int(math.floor(x / cell)), int(math.floor(y / cell)))


def _build_copper_graph(geom: dict[str, Any], net: str, source_pad: dict[str, Any],
                        load_pad: dict[str, Any], stack: dict[str, Any]) -> dict[str, Any]:
    """Build a deterministic same-net copper graph and return the shortest source->load path."""
    stack_layers: list[str] = stack["layers"]
    layer_index: dict[str, int] = stack["layer_index"]
    pads = _canonical_pads(geom, net)
    src_idx = next((i for i, p in enumerate(pads) if p is source_pad), None)
    dst_idx = next((i for i, p in enumerate(pads) if p is load_pad), None)
    if src_idx is None or dst_idx is None:
        raise SpecGap("PIN_NOT_IN_CANONICAL_PAD_SET")

    tracks = _canonical_tracks(geom, net)
    vias = _canonical_vias(geom, net)

    adj: dict[tuple[Any, ...], list[tuple[tuple[Any, ...], float, dict[str, Any]]]] = {}

    def add_edge(u: tuple[Any, ...], v: tuple[Any, ...], w: float, meta: dict[str, Any]) -> None:
        if u == v:
            return
        adj.setdefault(u, []).append((v, float(w), meta))
        adj.setdefault(v, []).append((u, float(w), meta))

    # ---- track breakpoints (endpoints, T-junctions, same-net crossings) ----
    for i, t in enumerate(tracks):
        if t.get("is_arc"):
            continue  # arc geometry is not modelled by this polyline graph; blocked if used
    endpoints: list[tuple[float, float]] = []
    for t in tracks:
        endpoints.append((float(t["x1"]), float(t["y1"])))
        endpoints.append((float(t["x2"]), float(t["y2"])))
    endpoints_q = sorted({(_q(x), _q(y)) for x, y in endpoints})

    splits: list[list[tuple[float, float, float, float, float]]] = []
    for i, t in enumerate(tracks):
        x1, y1, x2, y2 = float(t["x1"]), float(t["y1"]), float(t["x2"]), float(t["y2"])
        pts: list[tuple[float, float, float, float]] = [(0.0, _q(x1), _q(y1), 0.0)]
        end_t = 0.0 if (x1 - x2) == 0 and (y1 - y2) == 0 else 1.0
        pts.append((end_t, _q(x2), _q(y2), 0.0))
        # T-junctions: any endpoint of the same net on the same layer near this segment.
        # Compare against quantised own endpoints so a quantisation-noise difference
        # (<=5e-5 mm) never creates a spurious near-end split that loses trace length.
        qx1, qy1, qx2, qy2 = _q(x1), _q(y1), _q(x2), _q(y2)
        for ex, ey in endpoints_q:
            if (ex == qx1 and ey == qy1) or (ex == qx2 and ey == qy2):
                continue
            dx, dy = ex - x1, ey - y1
            if dx * dx + dy * dy <= 1e-12:
                continue
            tc, fx, fy = _point_seg_projection(ex, ey, x1, y1, x2, y2)
            if 1e-9 < tc < 1.0 - 1e-9:
                dist2 = (fx - ex) ** 2 + (fy - ey) ** 2
                if dist2 <= SNAP_EPS_MM ** 2:
                    pts.append((tc, _q(fx), _q(fy), 0.0))
        splits.append([(tt, xx, yy, 0.0) for tt, xx, yy, _ in pts])

    # Same-net same-layer proper crossings split both tracks (copper is electrically joined).
    for i in range(len(tracks)):
        ti = tracks[i]
        for j in range(i + 1, len(tracks)):
            tj = tracks[j]
            if ti.get("layer") != tj.get("layer"):
                continue
            inter = _segment_intersection(
                float(ti["x1"]), float(ti["y1"]), float(ti["x2"]), float(ti["y2"]),
                float(tj["x1"]), float(tj["y1"]), float(tj["x2"]), float(tj["y2"]),
            )
            if inter is None:
                continue
            ix, iy = _q(inter[0]), _q(inter[1])
            for idx, t in ((i, ti), (j, tj)):
                x1, y1, x2, y2 = float(t["x1"]), float(t["y1"]), float(t["x2"]), float(t["y2"])
                tc, fx, fy = _point_seg_projection(ix, iy, x1, y1, x2, y2)
                if 1e-9 < tc < 1.0 - 1e-9 and (fx - ix) ** 2 + (fy - iy) ** 2 <= SNAP_EPS_MM ** 2:
                    splits[idx].append((tc, ix, iy, 0.0))

    for i, t in enumerate(tracks):
        layer = str(t["layer"])
        total_len = float(t.get("length_mm") or 0.0)
        if total_len <= 0.0:
            x1, y1, x2, y2 = float(t["x1"]), float(t["y1"]), float(t["x2"]), float(t["y2"])
            total_len = math.hypot(x2 - x1, y2 - y1)
        # Deduplicate split points by t (and point identity) deterministically.
        uniq: list[tuple[float, float, float]] = []
        for tt, xx, yy, _ in sorted(splits[i], key=lambda s: (round(s[0], 9), s[1], s[2])):
            if uniq and abs(uniq[-1][0] - tt) <= 1e-9 and uniq[-1][1] == xx and uniq[-1][2] == yy:
                continue
            uniq.append((tt, xx, yy))
        # Register every split point as a graph node (even if a zero-length piece is skipped)
        # so snap edges can still connect nearby breakpoints on the same layer.
        for _tt, xx, yy in uniq:
            adj.setdefault(("P", layer, xx, yy), [])
        # Ensure monotone increasing t strictly; drop collapsed duplicates keeping first/last.
        if len(uniq) < 2:
            continue
        for k in range(len(uniq) - 1):
            t0, ax, ay = uniq[k]
            t1, bx, by = uniq[k + 1]
            dt = max(0.0, min(1.0, t1) - max(0.0, t0))
            if dt <= 1e-12 and (ax == bx and ay == by):
                continue
            piece_len = total_len * dt
            if piece_len <= 1e-12:
                continue
            u = ("P", layer, ax, ay)
            v = ("P", layer, bx, by)
            add_edge(u, v, piece_len, {
                "kind": "track", "track_index": i, "piece_length_mm": piece_len,
                "original_length_mm": total_len, "layer": layer, "width_mm": float(t.get("width_mm") or 0.0),
                "x1": float(t["x1"]), "y1": float(t["y1"]), "x2": float(t["x2"]), "y2": float(t["y2"]),
                "is_arc": bool(t.get("is_arc")),
            })

    # ---- same-layer endpoint snap edges (<= SNAP_EPS_MM) ----
    p_nodes_by_layer: dict[str, list[tuple[tuple[Any, ...], float, float]]] = {}
    for node in adj:
        if node[0] == "P":
            p_nodes_by_layer.setdefault(node[1], []).append((node, float(node[2]), float(node[3])))
    for layer, nodes in p_nodes_by_layer.items():
        nodes.sort(key=lambda n: (n[0][2], n[0][3]))
        cells: dict[tuple[int, int], list[tuple[tuple[Any, ...], float, float]]] = {}
        for node, x, y in nodes:
            cells.setdefault(_grid_key(x, y, SNAP_EPS_MM), []).append((node, x, y))
        for node, x, y in nodes:
            cx, cy = _grid_key(x, y, SNAP_EPS_MM)
            for gx in (cx - 1, cx, cx + 1):
                for gy in (cy - 1, cy, cy + 1):
                    for other, ox, oy in cells.get((gx, gy), []):
                        if other == node:
                            continue
                        if math.hypot(x - ox, y - oy) <= SNAP_EPS_MM:
                            # add_edge dedupes by direction; zero-weight snap
                            adj.setdefault(node, []).append((other, 0.0, {"kind": "snap"}))

    # ---- vias (only layers within declared top..bot span) ----
    for vi, via in enumerate(vias):
        top, bot = str(via.get("top_layer")), str(via.get("bot_layer"))
        if top not in layer_index or bot not in layer_index:
            continue  # invalid span; blocked if traversed (never silently bridges)
        lo, hi = sorted((layer_index[top], layer_index[bot]))
        span_layers = stack_layers[lo:hi + 1]
        vx, vy = float(via["x_mm"]), float(via["y_mm"])
        vnode = ("V", vi)
        for layer in span_layers:
            for node, x, y in p_nodes_by_layer.get(layer, []):
                if math.hypot(x - vx, y - vy) <= VIA_CONTACT_MM:
                    adj.setdefault(vnode, []).append((node, 0.0, {"kind": "via", "via_index": vi}))
                    adj.setdefault(node, []).append((vnode, 0.0, {"kind": "via", "via_index": vi}))

    # ---- pads ----
    def _is_collinear_pass_through(node: tuple[Any, ...]) -> bool:
        """True when node is only a degree-2 straight continuation of same-width track copper.

        Such nodes are artefacts of segment subdivision (e.g. a track split inside a pad);
        letting a pad tap there would shorten the counted path relative to the unsplit track.
        Real terminals (degree 1), corners, branches and via junctions are never suppressed.
        """
        incident = adj.get(node, [])
        track_edges = [e for e in incident if e[2].get("kind") == "track"]
        if len(track_edges) != 2 or len(incident) != 2:
            return False
        (n1, w1, m1), (n2, w2, m2) = track_edges
        if n1[0] != "P" or n2[0] != "P":
            return False
        if n1[1] != node[1] or n2[1] != node[1]:
            return False
        if abs(float(m1.get("width_mm") or 0.0) - float(m2.get("width_mm") or 0.0)) > 1e-9:
            return False
        vx1, vy1 = float(node[2]) - float(n1[2]), float(node[3]) - float(n1[3])
        vx2, vy2 = float(node[2]) - float(n2[2]), float(node[3]) - float(n2[3])
        cross = abs(vx1 * vy2 - vy1 * vx2)
        l1 = math.hypot(vx1, vy1)
        l2 = math.hypot(vx2, vy2)
        if l1 <= 0.0 or l2 <= 0.0:
            return False
        # Opposite directions (straight continuation) within angular tolerance.
        return cross <= 1e-9 * l1 * l2 and (vx1 * vx2 + vy1 * vy2) < 0.0

    pad_nodes: dict[int, tuple[Any, ...]] = {}
    for i, pad in enumerate(pads):
        pnode = ("PAD", i)
        pad_nodes[i] = pnode
        layers = _pad_layers(pad, stack_layers)
        if not layers:
            continue
        poly = _pad_polygon(pad)
        px, py = float(pad["x_mm"]), float(pad["y_mm"])
        contacts: list[tuple[tuple[Any, ...], str]] = []
        seen_contact: set[tuple[Any, ...]] = set()
        for layer in layers:
            for node, x, y in p_nodes_by_layer.get(layer, []):
                if node in seen_contact:
                    continue
                if poly.distance(Point(x, y)) <= PAD_CONTACT_MM:
                    seen_contact.add(node)
                    contacts.append((node, layer))
        # Per-layer preference: if a layer has real terminals/corners/branches touching
        # the pad, do not let the pad tap an interior collinear subdivision node on that
        # same layer (that would shorten the counted path inconsistently across
        # equivalent segmentations). Layers whose only contact is such an interior node
        # MUST stay connected: on a TH pad they carry the layer transition.
        by_layer: dict[str, list[tuple[Any, ...]]] = {}
        for node, layer in contacts:
            by_layer.setdefault(layer, []).append(node)
        chosen: list[tuple[tuple[Any, ...], str]] = []
        for layer in sorted(by_layer, key=lambda l: layer_index.get(l, 10**9)):
            nodes_l = by_layer[layer]
            real_l = [n for n in nodes_l if not _is_collinear_pass_through(n)]
            for node in (real_l if real_l else nodes_l):
                chosen.append((node, layer))
        for node, layer in chosen:
            adj.setdefault(pnode, []).append((node, 0.0, {"kind": "pad", "pad_index": i}))
            adj.setdefault(node, []).append((pnode, 0.0, {"kind": "pad", "pad_index": i}))
        for vi, via in enumerate(vias):
            top, bot = str(via.get("top_layer")), str(via.get("bot_layer"))
            if top not in layer_index or bot not in layer_index:
                continue
            lo, hi = sorted((layer_index[top], layer_index[bot]))
            span_layers = set(stack_layers[lo:hi + 1])
            if not (span_layers & set(layers)):
                continue
            if poly.distance(Point(float(via["x_mm"]), float(via["y_mm"]))) <= PAD_CONTACT_MM:
                vnode = ("V", vi)
                adj.setdefault(pnode, []).append((vnode, 0.0, {"kind": "pad", "pad_index": i}))
                adj.setdefault(vnode, []).append((pnode, 0.0, {"kind": "pad", "pad_index": i}))

    start, goal = pad_nodes[src_idx], pad_nodes[dst_idx]
    if start == goal:
        raise SpecGap("SOURCE_LOAD_SAME_PAD")

    # ---- deterministic Dijkstra ----
    dist: dict[tuple[Any, ...], float] = {start: 0.0}
    hops: dict[tuple[Any, ...], int] = {start: 0}
    prev: dict[tuple[Any, ...], tuple[tuple[Any, ...], dict[str, Any]]] = {}
    heap: list[tuple[float, int, tuple[Any, ...]]] = [(0.0, 0, start)]
    while heap:
        d, h, u = heapq.heappop(heap)
        if abs(d - dist.get(u, math.inf)) > 1e-12 or h != hops.get(u):
            continue
        if u == goal:
            break
        edges = sorted(
            adj.get(u, []),
            key=lambda e: (e[1], str(e[2].get("kind")), int(e[2].get("track_index", e[2].get("via_index", e[2].get("pad_index", -1)))),
                           str(e[0])),
        )
        for v, w, meta in edges:
            nd = d + w
            nh = h + 1
            old = dist.get(v)
            if old is None or nd < old - 1e-12 or (abs(nd - old) <= 1e-12 and nh < hops.get(v, 10 ** 9)):
                dist[v] = nd
                hops[v] = nh
                prev[v] = (u, meta)
                heapq.heappush(heap, (nd, nh, v))

    if goal not in dist:
        raise SpecGap(f"NO_COPPER_PATH:{net}:{source_pad.get('ref')}.{source_pad.get('pad')}->{load_pad.get('ref')}.{load_pad.get('pad')}")

    # Reconstruct path edges/nodes.
    path_nodes: list[tuple[Any, ...]] = [goal]
    path_edges: list[tuple[tuple[Any, ...], tuple[Any, ...], dict[str, Any]]] = []
    cur = goal
    while cur != start:
        u, meta = prev[cur]
        path_edges.append((u, cur, meta))
        path_nodes.append(u)
        cur = u
    path_edges.reverse()
    path_nodes.reverse()

    # Aggregate tracked pieces per original track index, preserving deterministic order.
    track_map: dict[int, dict[str, Any]] = {}
    for u, v, meta in path_edges:
        if meta.get("kind") != "track":
            continue
        idx = int(meta["track_index"])
        if idx not in track_map:
            t = tracks[idx]
            track_map[idx] = {
                "track_index": idx,
                "layer": str(t.get("layer")),
                "width_mm": float(t.get("width_mm") or 0.0),
                "x1": float(t["x1"]), "y1": float(t["y1"]), "x2": float(t["x2"]), "y2": float(t["y2"]),
                "length_mm": 0.0,
                "is_arc": bool(t.get("is_arc")),
            }
        track_map[idx]["length_mm"] += float(meta.get("piece_length_mm") or 0.0)
    path_tracks = [track_map[i] for i in sorted(track_map)]
    for tr in path_tracks:
        if tr["is_arc"]:
            raise SpecGap(f"ARC_TRACK_NOT_MODELED:{tr['layer']}:{tr['x1']},{tr['y1']}->{tr['x2']},{tr['y2']}")

    via_indices = sorted({int(n[1]) for n in path_nodes if n[0] == "V"})
    path_vias = []
    for vi in via_indices:
        v = vias[vi]
        top, bot = str(v.get("top_layer")), str(v.get("bot_layer"))
        if top not in layer_index or bot not in layer_index:
            raise SpecGap(f"VIA_UNKNOWN_LAYER_SPAN:{top}->{bot}")
        span_mm = abs(stack["z_mid"][bot] - stack["z_mid"][top])
        if span_mm < VIA_SPAN_MIN_MM:
            raise SpecGap(f"VIA_ZERO_SPAN:{top}->{bot}")
        path_vias.append({
            "via_index": vi,
            "x_mm": float(v["x_mm"]), "y_mm": float(v["y_mm"]),
            "diameter_mm": float(v.get("diameter_mm") or 0.0),
            "drill_mm": float(v.get("drill_mm") or 0.0),
            "top_layer": top, "bot_layer": bot,
            "span_mm": span_mm,
        })
    return {
        "tracks": path_tracks,
        "vias": path_vias,
        "node_count": len(path_nodes),
        "network_length_mm": float(dist[goal]),
        "intermediate_pad_indices": sorted({int(n[1]) for n in path_nodes if n[0] == "PAD" and n[1] not in (src_idx, dst_idx)}),
    }


def _threshold_record(*, limit: str, observed: float, value: float, unit: str, op: str,
                      source_id: str, source_entry: dict[str, Any], passed: bool) -> dict[str, Any]:
    grade = source_entry.get("grade")
    return {
        "limit": limit,
        "observed": observed,
        "value": value,
        "unit": unit,
        "op": op,
        "margin": margin_for(observed, value, op),
        "passed": passed,
        "source": source_id,
        "source_grade": grade,
        "source_entry": source_entry,
        "gate_eligible": grade != "INFERRED",
    }


def _selector_location(net: str, source_pin: str, load_pin: str, path: dict[str, Any] | None = None) -> dict[str, Any]:
    loc: dict[str, Any] = {"net": net, "source_pin": source_pin, "load_pin": load_pin}
    if path is not None:
        loc["layers"] = sorted({t["layer"] for t in path["tracks"]})
        loc["via_count"] = len(path["vias"])
    return loc


def _eval_ampacity(geom: dict[str, Any], bundle: dict[str, Any], rule: dict[str, Any],
                   net: str, source_pin: str, load_pin: str, path: dict[str, Any],
                   stack: dict[str, Any], op: dict[str, float], sources: dict[str, Any],
                   rule_grade: str) -> dict[str, Any]:
    limit_value, source_id, source_entry = _require_limit(rule, sources, "max_rise_c")
    tracks = path["tracks"]
    if not tracks:
        raise SpecGap("NO_TRACK_SEGMENTS_ON_PATH")
    load_a = op["load_a"]
    stack_layers = stack["layers"]
    copper_um = stack["copper_um"]
    layer_index = stack["layer_index"]
    seg_details: list[dict[str, Any]] = []
    worst: dict[str, Any] | None = None
    min_allowable = math.inf
    for tr in tracks:
        layer = tr["layer"]
        if layer not in copper_um:
            raise SpecGap(f"TRACK_LAYER_NOT_IN_STACKUP:{layer}")
        width = tr["width_mm"]
        if not (width > 0):
            raise SpecGap(f"INVALID_TRACK_WIDTH:{layer}:{width}")
        thickness_mm = copper_um[layer] / 1000.0
        idx = layer_index[layer]
        k = 0.048 if idx in (0, len(stack_layers) - 1) else 0.024
        w_mil = width / 0.0254
        h_mil = thickness_mm / 0.0254
        area_mil2 = w_mil * h_mil
        if not (area_mil2 > 0):
            raise SpecGap("INVALID_TRACK_AREA")
        rise_c = (load_a / (k * (area_mil2 ** 0.725))) ** (1.0 / 0.44)
        allowable_a = k * (area_mil2 ** 0.725) * (limit_value ** 0.44)
        min_allowable = min(min_allowable, allowable_a)
        detail = {
            "layer": layer,
            "x1": tr["x1"], "y1": tr["y1"], "x2": tr["x2"], "y2": tr["y2"],
            "width_mm": width,
            "copper_um": copper_um[layer],
            "length_mm": tr["length_mm"],
            "layer_k": k,
            "area_mil2": area_mil2,
            "rise_c": rise_c,
            "allowable_current_a": allowable_a,
            "current_a": load_a,
        }
        seg_details.append(detail)
        if worst is None or rise_c > worst["rise_c"]:
            worst = detail
    max_rise = float(worst["rise_c"]) if worst else 0.0
    passed = max_rise <= limit_value
    status = "PASS" if passed else "FAIL"
    reason = "IN_RANGE" if passed else "AMPACITY_RISE_EXCEEDED"
    thresholds = [_threshold_record(
        limit="max_rise_c", observed=max_rise, value=limit_value, unit="C", op="<=",
        source_id=source_id, source_entry=source_entry, passed=passed,
    )]
    metrics = {
        "rise_c": max_rise,
        "load_a": load_a,
        "min_allowable_current_a": min_allowable,
        "segment_count": len(seg_details),
        "bottleneck": {
            "layer": worst["layer"], "x1": worst["x1"], "y1": worst["y1"], "x2": worst["x2"], "y2": worst["y2"],
            "width_mm": worst["width_mm"], "copper_um": worst["copper_um"],
            "rise_c": worst["rise_c"], "allowable_current_a": worst["allowable_current_a"],
        } if worst else None,
    }
    location = _selector_location(net, source_pin, load_pin, path)
    location["segments"] = seg_details
    location["bottleneck"] = metrics["bottleneck"]
    location["vias_on_path"] = path["vias"]
    res = make_rule_result(
        "A1", status, metrics=metrics, reason=reason, evidence=[],
        source_grade=rule_grade, gate_eligible=rule_grade != "INFERRED",
    )
    res.update({
        "kind": "ampacity",
        "implementation": "IMPLEMENTED",
        "method": IMPLEMENTED_KINDS["ampacity"],
        "verifier_version": S2_VERIFIER_VERSION,
        "thresholds": thresholds,
        "location": location,
        "authority": bundle["physical"].get("authority"),
        "use": bundle["physical"].get("use"),
        "qualification": bundle["physical"].get("qualification"),
        "geometry_config": {
            "quant_mm": QUANT_MM, "snap_eps_mm": SNAP_EPS_MM,
            "via_contact_mm": VIA_CONTACT_MM, "pad_contact_mm": PAD_CONTACT_MM,
        },
    })
    if rule_grade == "INFERRED":
        res["gate_eligible"] = False
    return res


def _eval_power_branch(geom: dict[str, Any], bundle: dict[str, Any], rule: dict[str, Any],
                       net: str, source_pin: str, load_pin: str, path: dict[str, Any],
                       stack: dict[str, Any], op: dict[str, float], sources: dict[str, Any],
                       rule_grade: str) -> dict[str, Any]:
    drop_limit, drop_source_id, drop_source_entry = _require_limit(rule, sources, "max_drop_mv")
    path_limit, path_source_id, path_source_entry = _require_limit(rule, sources, "max_path_mm")
    load_a = op["load_a"]
    rho = op["copper_resistivity_ohm_m"]
    copper_um = stack["copper_um"]
    plating_mm = stack["via_plating_um"] / 1000.0

    seg_details: list[dict[str, Any]] = []
    track_len = 0.0
    r_tracks = 0.0
    for tr in path["tracks"]:
        layer = tr["layer"]
        if layer not in copper_um:
            raise SpecGap(f"TRACK_LAYER_NOT_IN_STACKUP:{layer}")
        width = tr["width_mm"]
        if not (width > 0):
            raise SpecGap(f"INVALID_TRACK_WIDTH:{layer}:{width}")
        thickness_m = copper_um[layer] * 1e-6
        width_m = width * 1e-3
        length_m = tr["length_mm"] * 1e-3
        r_ohm = rho * length_m / (width_m * thickness_m)
        drop_mv = 1000.0 * load_a * r_ohm
        track_len += tr["length_mm"]
        r_tracks += r_ohm
        seg_details.append({
            "kind": "track", "layer": layer,
            "x1": tr["x1"], "y1": tr["y1"], "x2": tr["x2"], "y2": tr["y2"],
            "width_mm": width, "copper_um": copper_um[layer], "length_mm": tr["length_mm"],
            "resistance_ohm": r_ohm, "drop_mv": drop_mv,
        })

    via_details: list[dict[str, Any]] = []
    via_len = 0.0
    r_vias = 0.0
    for via in path["vias"]:
        drill_m = via["drill_mm"] * 1e-3
        if not (drill_m > 0):
            raise SpecGap(f"INVALID_VIA_DRILL:{via['x_mm']},{via['y_mm']}")
        span_m = via["span_mm"] * 1e-3
        r_ohm = rho * span_m / (math.pi * plating_mm * 1e-3 * (drill_m + plating_mm * 1e-3))
        drop_mv = 1000.0 * load_a * r_ohm
        via_len += via["span_mm"]
        r_vias += r_ohm
        via_details.append({
            "kind": "via",
            "x_mm": via["x_mm"], "y_mm": via["y_mm"],
            "diameter_mm": via["diameter_mm"], "drill_mm": via["drill_mm"],
            "top_layer": via["top_layer"], "bot_layer": via["bot_layer"],
            "span_mm": via["span_mm"], "resistance_ohm": r_ohm, "drop_mv": drop_mv,
        })

    total_r = r_tracks + r_vias
    total_len = track_len + via_len
    drop_mv = 1000.0 * load_a * total_r
    drop_passed = drop_mv <= drop_limit
    path_passed = total_len <= path_limit
    if drop_passed and path_passed:
        status, reason = "PASS", "IN_RANGE"
    else:
        status = "FAIL"
        if not drop_passed and not path_passed:
            reason = "DROP_AND_PATH_EXCEEDED"
        elif not drop_passed:
            reason = "DROP_EXCEEDED"
        else:
            reason = "PATH_TOO_LONG"

    thresholds = [
        _threshold_record(limit="max_drop_mv", observed=drop_mv, value=drop_limit, unit="mV", op="<=",
                          source_id=drop_source_id, source_entry=drop_source_entry, passed=drop_passed),
        _threshold_record(limit="max_path_mm", observed=total_len, value=path_limit, unit="mm", op="<=",
                          source_id=path_source_id, source_entry=path_source_entry, passed=path_passed),
    ]
    all_edges = seg_details + via_details
    worst_edge = max(all_edges, key=lambda e: e["drop_mv"]) if all_edges else None
    if worst_edge is not None:
        # copy so location/report can share safely
        worst_edge = dict(worst_edge)
        worst_edge["drop_share_fraction"] = (worst_edge["drop_mv"] / drop_mv) if drop_mv > 0 else 0.0

    metrics = {
        "drop_mv": drop_mv,
        "path_mm": total_len,
        "resistance_ohm": total_r,
        "track_resistance_ohm": r_tracks,
        "via_resistance_ohm": r_vias,
        "track_length_mm": track_len,
        "via_length_mm": via_len,
        "track_count": len(seg_details),
        "via_count": len(via_details),
        "load_a": load_a,
        "worst_edge": worst_edge,
    }
    location = _selector_location(net, source_pin, load_pin, path)
    location["segments"] = seg_details
    location["vias"] = via_details
    location["worst_edge"] = worst_edge
    res = make_rule_result(
        "P1", status, metrics=metrics, reason=reason, evidence=[],
        source_grade=rule_grade, gate_eligible=rule_grade != "INFERRED",
    )
    res.update({
        "kind": "power_branch",
        "implementation": "IMPLEMENTED",
        "method": IMPLEMENTED_KINDS["power_branch"],
        "verifier_version": S2_VERIFIER_VERSION,
        "thresholds": thresholds,
        "location": location,
        "authority": bundle["physical"].get("authority"),
        "use": bundle["physical"].get("use"),
        "qualification": bundle["physical"].get("qualification"),
        "geometry_config": {
            "quant_mm": QUANT_MM, "snap_eps_mm": SNAP_EPS_MM,
            "via_contact_mm": VIA_CONTACT_MM, "pad_contact_mm": PAD_CONTACT_MM,
        },
    })
    if rule_grade == "INFERRED":
        res["gate_eligible"] = False
    return res


def _evaluate_implemented_rule(geom: dict[str, Any], bundle: dict[str, Any], rule_id: str,
                               rule: dict[str, Any], rule_grade: str) -> dict[str, Any]:
    kind = rule.get("kind")
    if kind not in IMPLEMENTED_KINDS:
        raise SpecGap(f"UNSUPPORTED_KIND:{kind}")
    physical = bundle.get("physical") or {}
    sources = (bundle.get("sources") or {}).get("entries")
    if not isinstance(sources, dict) or not sources:
        raise SpecGap("SPEC_MISSING_SOURCES")
    net, source_pin, load_pin = _require_selector(rule)
    if source_pin == load_pin:
        raise SpecGap(f"SOURCE_LOAD_SAME_PIN:{source_pin}")
    # Validate required limits early so missing spec never depends on geometry.
    if kind == "ampacity":
        _require_limit(rule, sources, "max_rise_c")
    elif kind == "power_branch":
        _require_limit(rule, sources, "max_drop_mv")
        _require_limit(rule, sources, "max_path_mm")

    if not isinstance(geom, dict) or geom.get("load_ok") is False:
        raise SpecGap("BOARD_GEOMETRY_UNAVAILABLE")
    if net not in _board_net_names(geom):
        raise SpecGap(f"DECLARED_NET_ABSENT:{net}")
    stack = _stackup_model(physical)
    op = _operating_point(physical)
    source_pad = _resolve_pin(geom, net, source_pin, "source")
    load_pad = _resolve_pin(geom, net, load_pin, "load")
    if source_pad is load_pad:
        raise SpecGap(f"SOURCE_LOAD_SAME_PAD:{source_pin}")
    path = _build_copper_graph(geom, net, source_pad, load_pad, stack)
    if kind == "ampacity":
        return _eval_ampacity(geom, bundle, rule, net, source_pin, load_pin, path, stack, op, sources, rule_grade)
    return _eval_power_branch(geom, bundle, rule, net, source_pin, load_pin, path, stack, op, sources, rule_grade)


def _blocked_result(rule_id: str, kind: str | None, grade: str, reason: str,
                    detail: dict[str, Any] | None = None, bundle: dict[str, Any] | None = None,
                    implementation: str = "IMPLEMENTED") -> dict[str, Any]:
    res = make_rule_result(
        rule_id, "BLOCKED", metrics=None, reason=reason, evidence=[],
        source_grade=grade, gate_eligible=False,
    )
    physical = (bundle or {}).get("physical") or {}
    res.update({
        "kind": kind,
        "implementation": implementation,
        "method": IMPLEMENTED_KINDS.get(kind) if implementation == "IMPLEMENTED" else None,
        "verifier_version": S2_VERIFIER_VERSION if implementation == "IMPLEMENTED" else None,
        "thresholds": [],
        "location": None,
        "detail": detail or {},
        "authority": physical.get("authority"),
        "use": physical.get("use"),
        "qualification": physical.get("qualification"),
    })
    return res


def evaluate_s2(geom: dict[str, Any], bundle: dict[str, Any],
                compiled: dict[str, Any] | None = None) -> list[dict[str, Any]]:
    """Evaluate every required S2 rule on one board geometry; returns ordered rule results."""
    if compiled is None:
        compiled = compile_contract(bundle)
    physical = bundle.get("physical") or {}
    sources = ((bundle.get("sources") or {}).get("entries")) or {}
    rules_doc = (bundle.get("rules") or {}).get("rules") or {}
    out: list[dict[str, Any]] = []
    for rid in compiled["required_rules"]:
        rule = rules_doc.get(rid)
        if not isinstance(rule, dict):
            out.append(_blocked_result(rid, None, "INFERRED", f"SPEC_MISSING_RULE:{rid}",
                                       bundle=bundle, implementation="PENDING"))
            continue
        kind = rule.get("kind")
        grade = _rule_grade(rule, sources)
        if kind not in IMPLEMENTED_KINDS:
            res = make_rule_result(
                rid, "BLOCKED", metrics=None,
                reason=f"S2_VERIFIER_NOT_IMPLEMENTED:{kind}",
                evidence=[], source_grade=grade, gate_eligible=False,
            )
            res.update({
                "kind": kind,
                "implementation": "PENDING",
                "method": None,
                "verifier_version": None,
                "thresholds": [],
                "location": None,
                "detail": {"pending_kind": kind, "implemented_kinds": sorted(IMPLEMENTED_KINDS)},
                "authority": physical.get("authority"),
                "use": physical.get("use"),
                "qualification": physical.get("qualification"),
                "gate_eligible": False,
            })
            out.append(res)
            continue
        if physical.get("use") != "SHADOW" and "INFERRED" in {
            (sources.get(l.get("source")) or {}).get("grade") for l in (rule.get("limits") or {}).values()
            if isinstance(l, dict)
        }:
            out.append(_blocked_result(
                rid, kind, grade, "INFERRED_RULE_REQUIRES_SHADOW", bundle=bundle,
            ))
            continue

        def _run(r=rule, k=kind, g=grade) -> dict[str, Any]:
            try:
                return _evaluate_implemented_rule(geom, bundle, rid, r, g)
            except SpecGap as gap:
                return _blocked_result(rid, k, g, gap.reason, gap.detail, bundle=bundle)

        res = run_verifier(rid, _run, source_grade=grade)
        if res.get("implementation") is None:
            res["implementation"] = "IMPLEMENTED"
        res.setdefault("kind", kind)
        res.setdefault("thresholds", [])
        res.setdefault("location", None)
        res.setdefault("method", IMPLEMENTED_KINDS.get(kind))
        if grade == "INFERRED":
            res["gate_eligible"] = False
        out.append(res)
    return out


def summarize_rules(rules: list[dict[str, Any]], *, required_ids: list[str] | None = None) -> dict[str, Any]:
    """Coverage/summary helper distinguishing implemented vs pending vs blocked-by-spec."""
    counts = {"PASS": 0, "FAIL": 0, "BLOCKED": 0, "EVALUATOR_ERROR": 0}
    by_kind: dict[str, dict[str, Any]] = {}
    implemented = evaluated = pending = blocked_selector = 0
    for r in rules:
        counts[r["status"]] += 1
        if r.get("implementation") == "PENDING":
            pending += 1
        else:
            implemented += 1
        if r["status"] in {"PASS", "FAIL"}:
            evaluated += 1
        elif r.get("implementation") == "IMPLEMENTED" and str(r.get("reason") or "").startswith(("PIN_", "SPEC_", "DECLARED_NET", "NO_COPPER", "SOURCE_LOAD", "MISSING_", "INVALID_", "VIA_", "ARC_", "TRACK_", "NO_TRACK")):
            blocked_selector += 1
        kind = r.get("kind") or "unknown"
        slot = by_kind.setdefault(kind, {
            "kind": kind,
            "implementation": r.get("implementation"),
            "rules": [], "PASS": 0, "FAIL": 0, "BLOCKED": 0, "EVALUATOR_ERROR": 0,
        })
        if r["id"] not in slot["rules"]:
            slot["rules"].append(r["id"])
        slot[r["status"]] += 1
        if r.get("implementation") == "IMPLEMENTED":
            slot["implementation"] = "IMPLEMENTED"
    n = len(required_ids) if required_ids is not None else len(rules)
    return {
        "required": n,
        "counts": counts,
        "evaluated": evaluated,
        "coverage": {"num": evaluated, "den": n},
        "implemented_rules": implemented,
        "pending_rules": pending,
        "blocked_by_spec_or_geometry": blocked_selector,
        "by_kind": by_kind,
        "s2_verifier_version": S2_VERIFIER_VERSION,
    }


def load_geometry_error_report_rule(task: str, error: str) -> list[dict[str, Any]]:
    """Task-level contract load/compile failure -> EVALUATOR_ERROR (never a contestant zero)."""
    res = make_rule_result(
        "CONTRACT", "EVALUATOR_ERROR", metrics=None,
        reason=f"CONTRACT_LOAD_OR_VALIDATION_FAILED: {error}", evidence=[],
        source_grade=None, gate_eligible=False,
    )
    res.update({
        "kind": "contract", "implementation": "IMPLEMENTED", "method": None,
        "verifier_version": S2_VERIFIER_VERSION, "thresholds": [], "location": None,
        "detail": {"task": task},
    })
    return [res]
