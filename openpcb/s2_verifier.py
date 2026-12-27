"""S2 SHADOW rule verifiers (v0.4): A1, P1, C1, R1, D1 and X1.

Scope (fixed by the 2026-12-23 physical-contract/S2 design):
  * A1: IPC-2221 steady-state ampacity proxy over the single source->load copper path.
    Outer layers k=0.048, inner layers k=0.024. A_mil2 = (w_mm/0.0254)*(h_mm/0.0254).
    dT = (I / (k * A_mil2 ** 0.725)) ** (1 / 0.44). Only track segments are modelled;
    via thermal capacity and pure copper-pour conduction are NOT modelled.
  * P1: shortest copper supply path plus series DC drop. Track R = rho*L/(w*h);
    via R = rho*span / (pi*t_plating*(d+t_plating)). drop_mv = 1000 * I * R_eq.
    Copper pour is never shorted as zero ohm; only explicit tracks/vias/pads are used.
  * C1: two-leg copper decoupling loop (IC supply pin -> cap positive pin on VDD; cap
    negative pin -> IC ground pin on GND), each leg via the same shortest-copper-path
    graph, total length includes vertical via span; compares total loop length and via
    count. Measures copper path only (no device internals / ESL / loop inductance).
  * R1: per-net per-layer projection of signal centrelines onto the declared reference
    layer minus real FILLED copper of the reference net (zone fill polygons only; a raw
    zone outline is never treated as copper). Reports the worst contiguous void gap per
    net and the nearest return via contacting both local filled planes at actual track taps. Missing reference fill
    copper or reference mapping fails closed as BLOCKED; a needed return via that does
    not exist is FAIL.
  * D1: 3D leg lengths (tracks + via spans) and absolute skew, same-layer parallel
    edge-coupled overlap matching (one-to-one greedy with deterministic tie-break),
    edge spacing bounds and coupled fraction. No verified Zdiff solver/lookup table is
    available in v1, so impedance readings are NOT fabricated: without a geometric
    violation the rule fails closed as BLOCKED (Z_DIFF_MODEL_UNAVAILABLE), while an
    explicit skew/gap/coupling violation is still FAIL. A dependency that did not PASS
    blocks a would-be PASS.
  * X1: along each victim track centreline on the same layer, union of exposed
    intervals whose edge clearance to any aggressor copper is smaller than near_mm;
    compares the union length with max_exposed_mm and reports min clearance, interval
    locations and contributing aggressor nets. Geometry exposure only (no crosstalk
    voltage / NEXT percentage).

Every rule result carries: computed value(s), thresholds with source pointer + source
grade, a concrete board location (segments/vias/pins), and one of the four states
PASS / FAIL / BLOCKED / EVALUATOR_ERROR. Missing spec/selector/threshold/net/pin/path
fails closed as BLOCKED with a machine-readable reason; verifier crashes become
EVALUATOR_ERROR (never a contestant FAIL/zero). INFERRED thresholds stay gate_eligible=false
and SHADOW-only.
"""
from __future__ import annotations

import heapq
import math
from collections import defaultdict
from pathlib import Path
from typing import Any

from shapely.affinity import rotate as shapely_rotate
from shapely.geometry import LineString, Point, Polygon, box
from shapely.ops import linemerge, unary_union

from .contract import (
    ContractError,
    compile_contract,
    load_bundle,
    make_rule_result,
    margin_for,
    run_verifier,
)

S2_VERIFIER_VERSION = "s2-verifier-v0.4.3"
IMPLEMENTED_KINDS: dict[str, str] = {
    "ampacity": "A1_ampacity_ipc2221_proxy_v1",
    "power_branch": "P1_power_branch_dc_series_v1",
    "decoupling_loop": "C1_decoupling_loop_copper_path_v1",
    "return_reference": "R1_return_reference_projected_void_v2",
    "differential_pair": "D1_differential_pair_geometry_v1",
    "sensitive_exposure": "X1_sensitive_exposure_edge_clearance_v1",
}
PENDING_KINDS: tuple[str, ...] = ()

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


def _rule_grade(rule: dict[str, Any], physical: dict[str, Any], sources: dict[str, Any]) -> str:
    limits = list((rule.get("limits") or {}).values())
    single_ended = (rule.get("selector") or {}).get("single_ended")
    if isinstance(single_ended, dict):
        limits.extend(single_ended.values())
    source_ids = [limit.get("source") for limit in limits if isinstance(limit, dict)]
    source_ids.extend([physical.get("fab_source"), (physical.get("stackup") or {}).get("source")])
    if rule.get("kind") in {"ampacity", "power_branch"}:
        source_ids.append((physical.get("operating_point") or {}).get("source"))
    grades = {(sources.get(sid) or {}).get("grade", "INFERRED") for sid in source_ids}
    for grade in ("INFERRED", "PROCESS", "MANUAL"):
        if grade in grades:
            return grade
    return "INFERRED"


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


def _selector_str(rule: dict[str, Any], key: str) -> str:
    selector = rule.get("selector")
    if not isinstance(selector, dict):
        raise SpecGap("SPEC_MISSING_SELECTOR")
    value = selector.get(key)
    if not isinstance(value, str) or not value.strip():
        raise SpecGap(f"SPEC_MISSING_SELECTOR_FIELD:{key}")
    return value.strip()


def _selector_list(rule: dict[str, Any], key: str) -> list[str]:
    selector = rule.get("selector")
    if not isinstance(selector, dict):
        raise SpecGap("SPEC_MISSING_SELECTOR")
    value = selector.get(key)
    if not isinstance(value, list) or not value or any(not isinstance(x, str) or not x.strip() for x in value):
        raise SpecGap(f"SPEC_MISSING_SELECTOR_FIELD:{key}")
    out: list[str] = []
    for item in value:
        item = item.strip()
        if item not in out:
            out.append(item)
    return out


def _path_leg_evidence(path: dict[str, Any]) -> dict[str, Any]:
    track_len = float(sum(float(t.get("length_mm") or 0.0) for t in path["tracks"]))
    via_len = float(sum(float(v.get("span_mm") or 0.0) for v in path["vias"]))
    return {
        "length_mm": track_len + via_len,
        "track_length_mm": track_len,
        "via_length_mm": via_len,
        "via_count": len(path["vias"]),
        "segment_count": len(path["tracks"]),
        "layers": sorted({str(t.get("layer")) for t in path["tracks"]}),
        "segments": path["tracks"],
        "vias": path["vias"],
    }


def _implemented_result(rule_id: str, kind: str, bundle: dict[str, Any], *, status: str,
                        metrics: Any, reason: str, thresholds: list[dict[str, Any]],
                        location: Any, source_grade: str, detail: dict[str, Any] | None = None) -> dict[str, Any]:
    res = make_rule_result(
        rule_id, status, metrics=metrics, reason=reason, evidence=[],
        source_grade=source_grade, gate_eligible=source_grade != "INFERRED",
    )
    res.update({
        "kind": kind,
        "implementation": "IMPLEMENTED",
        "method": IMPLEMENTED_KINDS.get(kind),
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
    if detail:
        res["detail"] = detail
    if source_grade == "INFERRED":
        res["gate_eligible"] = False
    return res


def _unobserved_threshold(*, limit: str, value: float, unit: str, op: str,
                          source_id: str, source_entry: dict[str, Any],
                          note: str, passed: bool | None = None) -> dict[str, Any]:
    grade = source_entry.get("grade")
    return {
        "limit": limit,
        "observed": None,
        "value": float(value),
        "unit": unit,
        "op": op,
        "margin": None,
        "passed": passed,
        "applicable": False,
        "note": note,
        "source": source_id,
        "source_grade": grade,
        "source_entry": source_entry,
        "gate_eligible": grade != "INFERRED",
    }


# ---------------- C1 decoupling_loop ----------------

def _eval_decoupling_loop(geom: dict[str, Any], bundle: dict[str, Any], rule: dict[str, Any],
                          stack: dict[str, Any], sources: dict[str, Any],
                          rule_grade: str) -> dict[str, Any]:
    vdd = _selector_str(rule, "vdd")
    gnd = _selector_str(rule, "gnd")
    ic_v = _selector_str(rule, "ic_v")
    ic_g = _selector_str(rule, "ic_g")
    cap_v = _selector_str(rule, "cap_v")
    cap_g = _selector_str(rule, "cap_g")
    max_loop, loop_src, loop_entry = _require_limit(rule, sources, "max_loop_mm")
    max_vias, vias_src, vias_entry = _require_limit(rule, sources, "max_vias")
    if vdd == gnd:
        raise SpecGap("VDD_GND_SAME_NET")
    net_names = _board_net_names(geom)
    for net_name, role in ((vdd, "vdd"), (gnd, "gnd")):
        if net_name not in net_names:
            raise SpecGap(f"DECLARED_NET_ABSENT:{net_name}", {"role": role, "net": net_name})

    ic_v_pad = _resolve_pin(geom, vdd, ic_v, "ic_v")
    cap_v_pad = _resolve_pin(geom, vdd, cap_v, "cap_v")
    cap_g_pad = _resolve_pin(geom, gnd, cap_g, "cap_g")
    ic_g_pad = _resolve_pin(geom, gnd, ic_g, "ic_g")
    if ic_v_pad is cap_v_pad:
        raise SpecGap(f"SOURCE_LOAD_SAME_PAD:{ic_v}->{cap_v}")
    if cap_g_pad is ic_g_pad:
        raise SpecGap(f"SOURCE_LOAD_SAME_PAD:{cap_g}->{ic_g}")

    path_v = _build_copper_graph(geom, vdd, ic_v_pad, cap_v_pad, stack)
    path_g = _build_copper_graph(geom, gnd, cap_g_pad, ic_g_pad, stack)
    leg_v = _path_leg_evidence(path_v)
    leg_g = _path_leg_evidence(path_g)
    loop_mm = float(leg_v["length_mm"] + leg_g["length_mm"])
    via_count = int(leg_v["via_count"] + leg_g["via_count"])
    loop_ok = loop_mm <= max_loop
    vias_ok = via_count <= max_vias + 1e-12
    if loop_ok and vias_ok:
        status, reason = "PASS", "IN_RANGE"
    else:
        status = "FAIL"
        if not loop_ok and not vias_ok:
            reason = "LOOP_AND_VIAS_EXCEEDED"
        elif not loop_ok:
            reason = "LOOP_TOO_LONG"
        else:
            reason = "VIA_COUNT_EXCEEDED"

    thresholds = [
        _threshold_record(limit="max_loop_mm", observed=loop_mm, value=max_loop, unit="mm", op="<=",
                          source_id=loop_src, source_entry=loop_entry, passed=loop_ok),
        _threshold_record(limit="max_vias", observed=float(via_count), value=max_vias, unit="count", op="<=",
                          source_id=vias_src, source_entry=vias_entry, passed=vias_ok),
    ]
    metrics = {
        "loop_mm": loop_mm,
        "legs_mm": [leg_v["length_mm"], leg_g["length_mm"]],
        "vdd_leg_mm": leg_v["length_mm"],
        "gnd_leg_mm": leg_g["length_mm"],
        "via_count": via_count,
        "vdd_via_count": leg_v["via_count"],
        "gnd_via_count": leg_g["via_count"],
        "vias": via_count,
        "vdd": vdd,
        "gnd": gnd,
    }
    location = {
        "vdd": vdd,
        "gnd": gnd,
        "pins": {"ic_v": ic_v, "ic_g": ic_g, "cap_v": cap_v, "cap_g": cap_g},
        "legs_mm": [leg_v["length_mm"], leg_g["length_mm"]],
        "legs": {"vdd": leg_v, "gnd": leg_g},
        "layers": sorted(set(leg_v["layers"]) | set(leg_g["layers"])),
    }
    return _implemented_result("C1", "decoupling_loop", bundle, status=status, metrics=metrics,
                               reason=reason, thresholds=thresholds, location=location,
                               source_grade=rule_grade)


# ---------------- R1 return_reference ----------------

def _reference_map(physical: dict[str, Any]) -> dict[str, dict[str, str]]:
    stack = physical.get("stackup")
    if not isinstance(stack, dict):
        raise SpecGap("MISSING_STACKUP")
    refs = stack.get("references")
    if not isinstance(refs, list) or not refs:
        raise SpecGap("MISSING_REFERENCE_MAPPING")
    out: dict[str, dict[str, str]] = {}
    for ref in refs:
        if not isinstance(ref, dict):
            raise SpecGap("MALFORMED_REFERENCE_MAPPING")
        sig, plane, net = ref.get("signal_layer"), ref.get("plane_layer"), ref.get("plane_net")
        if not all(isinstance(x, str) and x for x in (sig, plane, net)):
            raise SpecGap("MALFORMED_REFERENCE_MAPPING")
        out[sig] = {"signal_layer": sig, "plane_layer": plane, "plane_net": net}
    return out


def _zone_fill_polygons(geom: dict[str, Any], plane_net: str, plane_layer: str) -> list[Any]:
    """Real filled copper polygons of the reference net on the plane layer.

    A raw zone outline is NEVER used as copper: only KiCad filled polygons of a filled,
    non-keepout zone whose net matches the reference net count.
    """
    polys: list[Any] = []
    for z in geom.get("zones") or []:
        if not isinstance(z, dict) or z.get("is_keepout"):
            continue
        if z.get("net_name") != plane_net or not z.get("is_filled"):
            continue
        for fp in z.get("filled_polygons_mm") or []:
            if not isinstance(fp, dict) or fp.get("layer") != plane_layer:
                continue
            ext = fp.get("exterior") or []
            if not isinstance(ext, list) or len(ext) < 3:
                continue
            holes = [h for h in (fp.get("holes") or []) if isinstance(h, list) and len(h) >= 3]
            poly = Polygon(ext, holes)
            if not poly.is_valid:
                poly = poly.buffer(0)
            if not poly.is_empty and poly.area > 0:
                polys.append(poly)
    return polys


def _line_components(geom: Any) -> list[Any]:
    if geom is None or geom.is_empty:
        return []
    gt = geom.geom_type
    if gt in ("LineString", "LinearRing"):
        return [geom]
    if hasattr(geom, "geoms"):
        out: list[Any] = []
        for part in geom.geoms:
            out.extend(_line_components(part))
        return out
    return []


def _via_span(via: dict, index: dict[str, int]) -> tuple[int, int]:
    top, bot = via.get("top_layer"), via.get("bot_layer")
    if top not in index or bot not in index or top == bot:
        raise SpecGap(f"VIA_UNKNOWN_LAYER_SPAN:{top}->{bot}")
    return min(index[top], index[bot]), max(index[top], index[bot])


def _signal_transitions(vias: list[dict], tracks: dict, index: dict[str, int]):
    """A barrel's extent only bounds possible contacts. Infer taps from annular overlap."""
    runs = {}
    for layer, segments in tracks.items():
        buckets = defaultdict(list)
        for segment in segments:
            width = segment.get("width_mm")
            if type(width) not in (int, float) or not math.isfinite(width) or width <= 0:
                raise SpecGap("UNKNOWN_SIGNAL_TRACK_WIDTH")
            buckets[width].append(LineString([(segment["x1"], segment["y1"]),
                                              (segment["x2"], segment["y2"])]))
        runs[layer] = []
        for width, lines in buckets.items():
            merged = unary_union(lines)
            if merged.geom_type == "MultiLineString":
                merged = linemerge(merged)
            runs[layer].extend((line, width / 2) for line in _line_components(merged))

    groups = {layer: {layer} for layer in runs}
    for via in vias:
        lo, hi = _via_span(via, index)
        point = Point(via["x_mm"], via["y_mm"])
        ring = _via_annulus(via)
        taps = {}
        for layer in sorted(runs, key=index.get):
            if lo <= index[layer] <= hi:
                # Offset entries can overlap the annulus without passing through its centre.
                lines = [line for line, radius in runs[layer]
                         if line.distance(point) < via["diameter_mm"] / 2 + radius
                         and line.buffer(radius, 64).intersection(ring).area > 0]
                if lines:
                    taps[layer] = lines
        if len(taps) < 2:
            raise SpecGap("UNRESOLVED_SIGNAL_VIA_CONTACTS", {
                "x_mm": point.x, "y_mm": point.y, "track_layers": list(taps)})
        joined = set.union(*(groups[layer] for layer in taps))
        for layer in joined:
            groups[layer] = joined
        for a, b in zip(taps, list(taps)[1:]):
            yield via, point, a, b, taps[a], taps[b]
    if any(len(group) != len(runs) for group in groups.values()):
        # Pad-only or zone-only layer transfers are outside this proxy.
        raise SpecGap("UNRESOLVED_SIGNAL_LAYER_TRANSFER")


def _local_plane(fill: Any, tap: Point, lines: list[Any]) -> Any:
    """Resolve the connected copper patch under the incident signal, across its antipad."""
    pieces = list(fill.geoms) if fill.geom_type == "MultiPolygon" else [fill]
    choices = []
    for piece in pieces:
        for line in lines:
            projection = line.intersection(piece)
            if projection.length > 0:
                choices.append((tap.distance(projection), piece))
    if not choices:
        raise SpecGap("NO_LOCAL_REFERENCE_AT_TRANSITION")
    nearest, patch = min(choices, key=lambda pair: pair[0])
    if any(part is not patch and d <= nearest + 1e-6 for d, part in choices):
        raise SpecGap("AMBIGUOUS_LOCAL_REFERENCE")
    return patch


def _via_annulus(via: dict) -> Any:
    drill, diameter = via.get("drill_mm"), via.get("diameter_mm")
    if not all(type(v) in (int, float) and math.isfinite(v) for v in (drill, diameter)) or not 0 < drill < diameter:
        raise SpecGap("UNKNOWN_VIA_ANNULUS")
    center = Point(via["x_mm"], via["y_mm"])
    return center.buffer(diameter / 2, 64).difference(center.buffer(drill / 2, 64))


def _eval_return_reference(geom: dict[str, Any], bundle: dict[str, Any], rule: dict[str, Any],
                           stack: dict[str, Any], sources: dict[str, Any],
                           rule_grade: str) -> dict[str, Any]:
    nets = _selector_list(rule, "nets")
    selector = rule.get("selector") or {}
    if selector.get("single_ended"):
        raise SpecGap("SINGLE_ENDED_IMPEDANCE_MODEL_UNAVAILABLE")
    max_void, void_src, void_entry = _require_limit(rule, sources, "max_void_mm")
    max_stitch, stitch_src, stitch_entry = _require_limit(rule, sources, "max_stitch_mm")
    ref_map = _reference_map(bundle.get("physical") or {})
    stack_layers: list[str] = stack["layers"]
    layer_index: dict[str, int] = stack["layer_index"]
    net_names = _board_net_names(geom)

    if geom.get("copper_layers") != len(stack_layers):
        raise SpecGap("STACKUP_LAYER_COUNT_MISMATCH")
    expected = ["F.Cu", *(f"In{i}.Cu" for i in range(1, len(stack_layers) - 1)), "B.Cu"]
    if stack_layers != expected:
        raise SpecGap("UNVERIFIED_COPPER_LAYER_ORDER")

    ref_union_cache: dict[tuple[str, str], Any] = {}

    def ref_union(plane_net: str, plane_layer: str) -> Any:
        key = (plane_net, plane_layer)
        if key not in ref_union_cache:
            polys = _zone_fill_polygons(geom, plane_net, plane_layer)
            if not polys:
                raise SpecGap(f"NO_REFERENCE_COPPER_FILL:{plane_net}:{plane_layer}", {
                    "plane_net": plane_net, "plane_layer": plane_layer,
                    "note": "no filled reference-net copper polygon on the declared plane layer; "
                            "zone outline is not copper and explicit tracks are not a plane",
                })
            ref_union_cache[key] = unary_union(polys)
        return ref_union_cache[key]

    net_details: list[dict[str, Any]] = []
    worst_void = 0.0
    worst_net: str | None = None
    total_uncovered_all = 0.0
    stitch_values: list[float] = []
    stitch_missing = False
    stitch_reasons: list[str] = []
    transitions_all: list[dict[str, Any]] = []
    references_used: dict[str, dict[str, str]] = {}

    for net in nets:
        if net not in net_names:
            raise SpecGap(f"DECLARED_NET_ABSENT:{net}")
        tracks = _canonical_tracks(geom, net)
        if not tracks:
            raise SpecGap(f"NO_TRACKS_ON_NET:{net}")
        by_layer: dict[str, list[dict[str, Any]]] = defaultdict(list)
        for tr in tracks:
            layer = str(tr.get("layer"))
            if layer not in layer_index:
                raise SpecGap(f"TRACK_LAYER_NOT_IN_STACKUP:{layer}")
            if tr.get("is_arc"):
                raise SpecGap(f"ARC_TRACK_NOT_MODELED:{layer}:{tr.get('x1')},{tr.get('y1')}->{tr.get('x2')},{tr.get('y2')}")
            by_layer[layer].append(tr)

        net_layers: list[dict[str, Any]] = []
        net_worst_void = 0.0
        net_total_uncovered = 0.0
        for layer in sorted(by_layer, key=lambda l: layer_index.get(l, 10 ** 9)):
            ref = ref_map.get(layer)
            if ref is None:
                raise SpecGap(f"NO_REFERENCE_MAPPING:{layer}")
            plane_layer, plane_net = ref["plane_layer"], ref["plane_net"]
            if plane_layer not in layer_index:
                raise SpecGap(f"REFERENCE_LAYER_NOT_IN_STACKUP:{plane_layer}")
            references_used[layer] = ref
            runs = ref_union(plane_net, plane_layer)
            lines = [
                LineString([(float(t["x1"]), float(t["y1"])), (float(t["x2"]), float(t["y2"]))])
                for t in by_layer[layer]
            ]
            unioned = unary_union(lines)
            merged = linemerge(unioned) if unioned.geom_type == "MultiLineString" else unioned
            uncovered = merged.difference(runs)
            gaps: list[dict[str, Any]] = []
            layer_total = 0.0
            layer_worst = 0.0
            for part in _line_components(uncovered):
                if part.length <= 1e-9:
                    continue
                coords = list(part.coords)
                gap = {
                    "layer": layer, "plane_layer": plane_layer, "plane_net": plane_net,
                    "x1": float(coords[0][0]), "y1": float(coords[0][1]),
                    "x2": float(coords[-1][0]), "y2": float(coords[-1][1]),
                    "length_mm": float(part.length),
                }
                gaps.append(gap)
                layer_total += float(part.length)
                layer_worst = max(layer_worst, float(part.length))
            gaps.sort(key=lambda g: (-round(g["length_mm"], 9), g["layer"], round(g["x1"], 6), round(g["y1"], 6)))
            net_worst_void = max(net_worst_void, layer_worst)
            net_total_uncovered += layer_total
            net_layers.append({
                "layer": layer,
                "plane_layer": plane_layer,
                "plane_net": plane_net,
                "void_mm": layer_worst,
                "total_uncovered_mm": layer_total,
                "gap_count": len(gaps),
                "gaps": gaps,
            })
        if worst_net is None or net_worst_void > worst_void + 1e-12:
            worst_void = net_worst_void
            worst_net = net
        total_uncovered_all += net_total_uncovered

        # ---- layer transitions: nearest same-net (reference net) return via ----
        net_vias = _canonical_vias(geom, net)
        transitions: list[dict[str, Any]] = []
        net_stitch_applicable = False
        net_stitch_missing = False
        net_stitch_values: list[float] = []
        for via, point, top, bot, incoming, outgoing in _signal_transitions(net_vias, by_layer, layer_index):
            r_top, r_bot = ref_map[top], ref_map[bot]
            if r_top["plane_net"] != r_bot["plane_net"]:
                raise SpecGap("REFERENCE_NET_CHANGE_AT_VIA")
            plane_net = r_top["plane_net"]
            old_plane, new_plane = r_top["plane_layer"], r_bot["plane_layer"]
            old_patch = _local_plane(ref_union(plane_net, old_plane), point, incoming)
            new_patch = _local_plane(ref_union(plane_net, new_plane), point, outgoing)
            if old_plane == new_plane:
                if not old_patch.equals(new_patch):
                    raise SpecGap("DISCONNECTED_SAME_LAYER_REFERENCE")
                continue
            net_stitch_applicable = True
            lo, hi = sorted((layer_index[old_plane], layer_index[new_plane]))
            best: tuple[float, dict[str, Any]] | None = None
            rejected = 0
            for cand in _canonical_vias(geom, plane_net):
                clo, chi = _via_span(cand, layer_index)
                if not (clo <= lo and chi >= hi):
                    continue
                ring = _via_annulus(cand)
                if any(not ring.intersects(patch) or ring.intersection(patch).area <= 0
                       for patch in (old_patch, new_patch)):
                    rejected += 1
                    continue
                dist = math.hypot(float(cand["x_mm"]) - point.x, float(cand["y_mm"]) - point.y)
                if best is None or dist < best[0] - 1e-12:
                    best = (dist, cand)
            evidence = {
                "x_mm": point.x, "y_mm": point.y, "top_layer": top, "bot_layer": bot,
                "barrel_layers": [via["top_layer"], via["bot_layer"]],
                "old_plane_layer": old_plane, "new_plane_layer": new_plane,
                "plane_net": plane_net, "rejected_no_dual_contact": rejected,
            }
            if best is None:
                net_stitch_missing = True
                stitch_missing = True
                transitions.append({
                    **evidence, "nearest_return_via": None,
                    "distance_mm": None, "status": "RETURN_VIA_MISSING",
                })
            else:
                net_stitch_values.append(best[0])
                stitch_values.append(best[0])
                transitions.append({
                    **evidence,
                    "nearest_return_via": {
                        "x_mm": float(best[1]["x_mm"]), "y_mm": float(best[1]["y_mm"]),
                    },
                    "distance_mm": best[0], "status": "RETURN_VIA_FOUND",
                })
        if not net_stitch_applicable:
            stitch_reasons.append(f"{net}:NO_LAYER_TRANSITION")
        net_stitch = max(net_stitch_values) if net_stitch_values else None
        transitions_all.extend(dict(t, net=net) for t in transitions)
        net_details.append({
            "net": net,
            "void_mm": net_worst_void,
            "total_uncovered_mm": net_total_uncovered,
            "layers": net_layers,
            "stitch": {
                "applicable": net_stitch_applicable,
                "stitch_mm": None if (not net_stitch_applicable or net_stitch_missing) else net_stitch,
                "missing_return_via": net_stitch_missing,
                "via_count": len(net_vias),
                "transitions": transitions,
                "reason": (
                    "NO_LAYER_TRANSITION" if not net_stitch_applicable
                    else ("RETURN_VIA_MISSING" if net_stitch_missing else "RETURN_VIA_FOUND")
                ),
            },
        })

    stitch_applicable = any(d["stitch"]["applicable"] for d in net_details)
    stitch_mm: float | None = None
    if stitch_missing:
        stitch_missing = True
    elif stitch_values:
        stitch_mm = max(stitch_values)

    void_fail = worst_void > max_void
    stitch_fail_far = bool(stitch_values) and max(stitch_values) > max_stitch
    stitch_fail = stitch_missing or stitch_fail_far
    reasons: list[str] = []
    if void_fail:
        reasons.append("RETURN_VOID")
    if stitch_missing:
        reasons.append("RETURN_VIA_MISSING")
    if stitch_fail_far:
        reasons.append("STITCH_TOO_FAR")
    if not reasons:
        status, reason = "PASS", "IN_RANGE"
    else:
        status, reason = "FAIL", "+".join(reasons)

    thresholds = [
        _threshold_record(limit="max_void_mm", observed=worst_void, value=max_void, unit="mm", op="<=",
                          source_id=void_src, source_entry=void_entry, passed=not void_fail),
    ]
    if stitch_applicable:
        if stitch_missing and stitch_mm is None:
            thresholds.append(_unobserved_threshold(
                limit="max_stitch_mm", value=max_stitch, unit="mm", op="<=",
                source_id=stitch_src, source_entry=stitch_entry,
                note="RETURN_VIA_MISSING: required return via does not exist", passed=False,
            ))
        else:
            observed_stitch = stitch_mm if stitch_mm is not None else 0.0
            passed_stitch = (not stitch_missing) and (observed_stitch <= max_stitch)
            thresholds.append(_threshold_record(
                limit="max_stitch_mm", observed=observed_stitch, value=max_stitch, unit="mm", op="<=",
                source_id=stitch_src, source_entry=stitch_entry, passed=passed_stitch,
            ))

    metrics = {
        "void_mm": worst_void,
        "total_uncovered_mm": total_uncovered_all,
        "worst_net": worst_net,
        "stitch_mm": stitch_mm,
        "stitch_applicable": stitch_applicable,
        "stitch_missing_return_via": stitch_missing,
        "net_count": len(nets),
    }
    location = {
        "nets": net_details,
        "references": [references_used[k] for k in sorted(references_used, key=lambda l: layer_index.get(l, 10 ** 9))],
        "transitions": transitions_all,
        "stitch_not_applicable_evidence": stitch_reasons,
        "worst_void_gap": next(
            (dict(gap, net=d["net"]) for d in net_details for lyr in d["layers"] for gap in lyr["gaps"]
             if abs(gap["length_mm"] - worst_void) <= 1e-12),
            None,
        ),
    }
    return _implemented_result("R1", "return_reference", bundle, status=status, metrics=metrics,
                               reason=reason, thresholds=thresholds, location=location,
                               source_grade=rule_grade)


# ---------------- X1 sensitive_exposure ----------------

def _eval_sensitive_exposure(geom: dict[str, Any], bundle: dict[str, Any], rule: dict[str, Any],
                             stack: dict[str, Any], sources: dict[str, Any],
                             rule_grade: str) -> dict[str, Any]:
    victim = _selector_str(rule, "victim")
    aggressors = _selector_list(rule, "aggressors")
    if victim in aggressors:
        raise SpecGap("INVALID_SELECTOR:VICTIM_IN_AGGRESSORS")
    near_mm, near_src, near_entry = _require_limit(rule, sources, "near_mm")
    max_exposed, exp_src, exp_entry = _require_limit(rule, sources, "max_exposed_mm")
    stack_layers: list[str] = stack["layers"]
    layer_index: dict[str, int] = stack["layer_index"]
    net_names = _board_net_names(geom)
    if victim not in net_names:
        raise SpecGap(f"DECLARED_NET_ABSENT:{victim}")
    for agg in aggressors:
        if agg not in net_names:
            raise SpecGap(f"DECLARED_NET_ABSENT:{agg}")

    # ---- aggressor copper polygons per (aggressor, layer) ----
    agg_layer: dict[str, dict[str, list[Any]]] = {a: defaultdict(list) for a in aggressors}
    for agg in aggressors:
        for tr in _canonical_tracks(geom, agg):
            layer = str(tr.get("layer"))
            if layer not in layer_index:
                raise SpecGap(f"TRACK_LAYER_NOT_IN_STACKUP:{layer}")
            if tr.get("is_arc"):
                raise SpecGap(f"ARC_TRACK_NOT_MODELED:{layer}:{tr.get('x1')},{tr.get('y1')}->{tr.get('x2')},{tr.get('y2')}")
            w = float(tr.get("width_mm") or 0.0)
            if not (w > 0):
                raise SpecGap(f"INVALID_TRACK_WIDTH:{layer}:{w}")
            line = LineString([(float(tr["x1"]), float(tr["y1"])), (float(tr["x2"]), float(tr["y2"]))])
            agg_layer[agg][layer].append(line.buffer(w / 2.0))
        for pad in _canonical_pads(geom, agg):
            poly = _pad_polygon(pad)
            for layer in _pad_layers(pad, stack_layers):
                agg_layer[agg][layer].append(poly)
        for via in _canonical_vias(geom, agg):
            top, bot = str(via.get("top_layer")), str(via.get("bot_layer"))
            if top not in layer_index or bot not in layer_index:
                raise SpecGap(f"VIA_UNKNOWN_LAYER_SPAN:{top}->{bot}")
            lo, hi = sorted((layer_index[top], layer_index[bot]))
            circle = Point(float(via["x_mm"]), float(via["y_mm"])).buffer(float(via.get("diameter_mm") or 0.0) / 2.0)
            for layer in stack_layers[lo:hi + 1]:
                agg_layer[agg][layer].append(circle)

    agg_unions: dict[tuple[str, str], Any] = {}
    any_layer_unions: dict[str, Any] = {}
    had_copper = False
    for agg in aggressors:
        for layer, polys in agg_layer[agg].items():
            if not polys:
                continue
            had_copper = True
            union = unary_union(polys)
            agg_unions[(agg, layer)] = union
            any_layer_unions[layer] = unary_union([any_layer_unions[layer], union]) if layer in any_layer_unions else union
    if not had_copper:
        raise SpecGap("NO_AGGRESSOR_COPPER", {"aggressors": aggressors})

    victim_tracks = _canonical_tracks(geom, victim)
    if not victim_tracks:
        raise SpecGap(f"NO_TRACKS_ON_NET:{victim}")

    intervals: list[dict[str, Any]] = []
    total_exposed = 0.0
    victim_length = 0.0
    min_clearance: float | None = None
    nearest_aggressor: str | None = None
    nearest_layer: str | None = None
    for tr in victim_tracks:
        layer = str(tr.get("layer"))
        if layer not in layer_index:
            raise SpecGap(f"TRACK_LAYER_NOT_IN_STACKUP:{layer}")
        if tr.get("is_arc"):
            raise SpecGap(f"ARC_TRACK_NOT_MODELED:{layer}:{tr.get('x1')},{tr.get('y1')}->{tr.get('x2')},{tr.get('y2')}")
        w = float(tr.get("width_mm") or 0.0)
        if not (w > 0):
            raise SpecGap(f"INVALID_TRACK_WIDTH:{layer}:{w}")
        line = LineString([(float(tr["x1"]), float(tr["y1"])), (float(tr["x2"]), float(tr["y2"]))])
        victim_length += float(tr.get("length_mm") or line.length)
        attack = any_layer_unions.get(layer)
        if attack is None:
            continue
        clearance = max(0.0, float(line.distance(attack)) - w / 2.0)
        if min_clearance is None or clearance < min_clearance - 1e-12:
            min_clearance = clearance
            nearest_layer = layer
            best_agg = None
            best_d = math.inf
            for agg in aggressors:
                au = agg_unions.get((agg, layer))
                if au is None:
                    continue
                d = max(0.0, float(line.distance(au)) - w / 2.0)
                if d < best_d - 1e-12:
                    best_d, best_agg = d, agg
            nearest_aggressor = best_agg
        # Edge clearance = centreline distance - victim half width; exposed when < near_mm.
        # So the centreline must lie within attack buffered by (near_mm + w/2).
        reach = near_mm + w / 2.0
        exposed_geom = line.intersection(attack.buffer(reach))
        for part in _line_components(exposed_geom):
            if part.length <= 1e-9:
                continue
            coords = list(part.coords)
            contributing = []
            for agg in aggressors:
                au = agg_unions.get((agg, layer))
                if au is not None and float(part.distance(au)) <= reach + 1e-9:
                    contributing.append(agg)
            intervals.append({
                "layer": layer,
                "x1": float(coords[0][0]), "y1": float(coords[0][1]),
                "x2": float(coords[-1][0]), "y2": float(coords[-1][1]),
                "length_mm": float(part.length),
                "aggressors": contributing,
            })
            total_exposed += float(part.length)
    intervals.sort(key=lambda s: (layer_index.get(s["layer"], 10 ** 9), round(s["x1"], 6), round(s["y1"], 6),
                                 round(s["x2"], 6), round(s["y2"], 6)))
    passed = total_exposed <= max_exposed
    status = "PASS" if passed else "FAIL"
    reason = "IN_RANGE" if passed else "EXPOSURE_EXCEEDED"
    near_record = _threshold_record(
        limit="near_mm", observed=(min_clearance if min_clearance is not None else 0.0),
        value=near_mm, unit="mm", op=">=", source_id=near_src, source_entry=near_entry,
        passed=(min_clearance is not None and min_clearance >= near_mm - 1e-12),
    ) if min_clearance is not None else _unobserved_threshold(
        limit="near_mm", value=near_mm, unit="mm", op=">=",
        source_id=near_src, source_entry=near_entry,
        note="no same-layer aggressor copper under victim routing", passed=None,
    )
    near_record["role"] = "exposure_radius"
    near_record["verdict_limit"] = "max_exposed_mm"
    thresholds = [
        _threshold_record(limit="max_exposed_mm", observed=total_exposed, value=max_exposed, unit="mm", op="<=",
                          source_id=exp_src, source_entry=exp_entry, passed=passed),
        near_record,
    ]
    metrics = {
        "exposed_mm": total_exposed,
        "min_clearance_mm": min_clearance,
        "victim_length_mm": victim_length,
        "exposed_interval_count": len(intervals),
        "aggressor_count": len(aggressors),
        "nearest_aggressor": nearest_aggressor,
        "victim": victim,
    }
    location = {
        "victim": victim,
        "aggressors": aggressors,
        "min_clearance_mm": min_clearance,
        "nearest_aggressor": nearest_aggressor,
        "nearest_layer": nearest_layer,
        "intervals": intervals,
    }
    return _implemented_result("X1", "sensitive_exposure", bundle, status=status, metrics=metrics,
                               reason=reason, thresholds=thresholds, location=location,
                               source_grade=rule_grade)


# ---------------- D1 differential_pair ----------------

def _subtract_intervals(a: float, b: float, used: list[tuple[float, float]]) -> list[tuple[float, float]]:
    segs = [(a, b)]
    for u0, u1 in sorted(used):
        nxt: list[tuple[float, float]] = []
        for s, e in segs:
            if u1 <= s + 1e-12 or u0 >= e - 1e-12:
                nxt.append((s, e))
                continue
            if u0 > s + 1e-12:
                nxt.append((s, min(e, u0)))
            if u1 < e - 1e-12:
                nxt.append((max(s, u1), e))
        segs = nxt
        if not segs:
            break
    return [(s, e) for s, e in segs if e - s > 1e-9]


def _eval_differential_pair(geom: dict[str, Any], bundle: dict[str, Any], rule: dict[str, Any],
                            stack: dict[str, Any], sources: dict[str, Any],
                            rule_grade: str, prior_results: dict[str, dict[str, Any]] | None) -> dict[str, Any]:
    net_p = _selector_str(rule, "p")
    net_n = _selector_str(rule, "n")
    if net_p == net_n:
        raise SpecGap("SAME_NET_DIFFERENTIAL_PAIR_REJECTED")
    p_from = _selector_str(rule, "p_from")
    p_to = _selector_str(rule, "p_to")
    n_from = _selector_str(rule, "n_from")
    n_to = _selector_str(rule, "n_to")
    max_skew, skew_src, skew_entry = _require_limit(rule, sources, "max_skew_mm")
    gap_min, gmin_src, gmin_entry = _require_limit(rule, sources, "gap_min_mm")
    gap_max, gmax_src, gmax_entry = _require_limit(rule, sources, "gap_max_mm")
    min_frac, frac_src, frac_entry = _require_limit(rule, sources, "min_coupled_fraction")
    z_target, zt_src, zt_entry = _require_limit(rule, sources, "z_diff_target_ohm")
    z_tol, ztol_src, ztol_entry = _require_limit(rule, sources, "z_diff_tol_pct")
    layer_index: dict[str, int] = stack["layer_index"]
    net_names = _board_net_names(geom)
    for net_name, role in ((net_p, "p"), (net_n, "n")):
        if net_name not in net_names:
            raise SpecGap(f"DECLARED_NET_ABSENT:{net_name}", {"role": role, "net": net_name})

    p_a = _resolve_pin(geom, net_p, p_from, "p_from")
    p_b = _resolve_pin(geom, net_p, p_to, "p_to")
    n_a = _resolve_pin(geom, net_n, n_from, "n_from")
    n_b = _resolve_pin(geom, net_n, n_to, "n_to")
    if p_a is p_b:
        raise SpecGap(f"SOURCE_LOAD_SAME_PAD:{p_from}->{p_to}")
    if n_a is n_b:
        raise SpecGap(f"SOURCE_LOAD_SAME_PAD:{n_from}->{n_to}")
    path_p = _build_copper_graph(geom, net_p, p_a, p_b, stack)
    path_n = _build_copper_graph(geom, net_n, n_a, n_b, stack)
    leg_p = _path_leg_evidence(path_p)
    leg_n = _path_leg_evidence(path_n)
    len_p, len_n = float(leg_p["length_mm"]), float(leg_n["length_mm"])
    skew = abs(len_p - len_n)

    def segs_of(path: dict[str, Any], prefix: str) -> list[dict[str, Any]]:
        recs = []
        for idx, tr in enumerate(path["tracks"]):
            layer = str(tr.get("layer"))
            if layer not in layer_index:
                raise SpecGap(f"TRACK_LAYER_NOT_IN_STACKUP:{layer}")
            if tr.get("is_arc"):
                raise SpecGap(f"ARC_TRACK_NOT_MODELED:{layer}:{tr.get('x1')},{tr.get('y1')}->{tr.get('x2')},{tr.get('y2')}")
            w = float(tr.get("width_mm") or 0.0)
            if not (w > 0):
                raise SpecGap(f"INVALID_TRACK_WIDTH:{layer}:{w}")
            x1, y1, x2, y2 = float(tr["x1"]), float(tr["y1"]), float(tr["x2"]), float(tr["y2"])
            geom_len = math.hypot(x2 - x1, y2 - y1)
            if geom_len <= 1e-12:
                continue
            recs.append({
                "id": f"{prefix}{idx}", "index": idx, "layer": layer,
                "x1": x1, "y1": y1, "x2": x2, "y2": y2,
                "width_mm": w, "geom_len": geom_len,
                "ux": (x2 - x1) / geom_len, "uy": (y2 - y1) / geom_len,
            })
        return recs

    segs_p = segs_of(path_p, "P")
    segs_n = segs_of(path_n, "N")

    # minimum same-layer edge clearance between P and N track copper
    min_gap: float | None = None
    min_gap_pair: dict[str, Any] | None = None
    for sp in segs_p:
        lp = LineString([(sp["x1"], sp["y1"]), (sp["x2"], sp["y2"])])
        for sn in segs_n:
            if sp["layer"] != sn["layer"]:
                continue
            ln = LineString([(sn["x1"], sn["y1"]), (sn["x2"], sn["y2"])])
            gap = max(0.0, float(lp.distance(ln)) - sp["width_mm"] / 2.0 - sn["width_mm"] / 2.0)
            if min_gap is None or gap < min_gap - 1e-12:
                min_gap = gap
                min_gap_pair = {
                    "layer": sp["layer"], "gap_mm": gap,
                    "p": {"x1": sp["x1"], "y1": sp["y1"], "x2": sp["x2"], "y2": sp["y2"]},
                    "n": {"x1": sn["x1"], "y1": sn["y1"], "x2": sn["x2"], "y2": sn["y2"]},
                }

    # same-direction parallel coupling candidates
    candidates: list[dict[str, Any]] = []
    for sp in segs_p:
        for sn in segs_n:
            if sp["layer"] != sn["layer"]:
                continue
            cross = abs(sp["ux"] * sn["uy"] - sp["uy"] * sn["ux"])
            dot = sp["ux"] * sn["ux"] + sp["uy"] * sn["uy"]
            if cross > 1e-6 or dot <= 0:
                continue
            d_line = abs(sp["ux"] * (sn["y1"] - sp["y1"]) - sp["uy"] * (sn["x1"] - sp["x1"]))
            edge_gap = d_line - (sp["width_mm"] + sn["width_mm"]) / 2.0
            if edge_gap < gap_min - 1e-12:
                continue  # too tight: separate spacing violation, not a coupling match
            if edge_gap > gap_max + 1e-12:
                continue
            s1 = (sn["x1"] - sp["x1"]) * sp["ux"] + (sn["y1"] - sp["y1"]) * sp["uy"]
            s2 = (sn["x2"] - sp["x1"]) * sp["ux"] + (sn["y2"] - sp["y1"]) * sp["uy"]
            a = max(0.0, min(s1, s2))
            b = min(sp["geom_len"], max(s1, s2))
            if b - a <= 1e-9:
                continue
            shift = (sp["x1"] - sn["x1"]) * sn["ux"] + (sp["y1"] - sn["y1"]) * sn["uy"]
            candidates.append({
                "length_mm": b - a, "layer": sp["layer"],
                "a": a, "b": b, "shift": shift, "dot": dot,
                "edge_gap_mm": edge_gap,
                "p_index": sp["index"], "n_index": sn["index"],
                "p_id": sp["id"], "n_id": sn["id"],
                "sp": sp,
            })
    candidates.sort(key=lambda c: (
        -round(c["length_mm"], 9), c["layer"], c["p_index"], c["n_index"],
        round(c["a"], 9), round(c["b"], 9),
    ))
    used_p: dict[tuple[str, int], list[tuple[float, float]]] = defaultdict(list)
    used_n: dict[tuple[str, int], list[tuple[float, float]]] = defaultdict(list)
    matched_total = 0.0
    matched_pairs: list[dict[str, Any]] = []
    for cand in candidates:
        sp = cand["sp"]
        shift, dot = cand["shift"], cand["dot"]
        if abs(dot) <= 1e-9:
            continue
        used_n_in_p = [((t0 - shift) / dot, (t1 - shift) / dot) for t0, t1 in used_n[(cand["layer"], cand["n_index"])]]
        used_n_in_p = [(min(a, b), max(a, b)) for a, b in used_n_in_p]
        free = _subtract_intervals(cand["a"], cand["b"], used_p[(cand["layer"], cand["p_index"])] + used_n_in_p)
        for s, e in free:
            used_p[(cand["layer"], cand["p_index"])].append((s, e))
            t0, t1 = shift + dot * s, shift + dot * e
            used_n[(cand["layer"], cand["n_index"])].append((min(t0, t1), max(t0, t1)))
            matched_total += (e - s)
            px1, py1 = sp["x1"] + s * sp["ux"], sp["y1"] + s * sp["uy"]
            px2, py2 = sp["x1"] + e * sp["ux"], sp["y1"] + e * sp["uy"]
            matched_pairs.append({
                "layer": cand["layer"],
                "x1": px1, "y1": py1, "x2": px2, "y2": py2,
                "length_mm": e - s, "gap_mm": cand["edge_gap_mm"],
                "p_segment": cand["p_id"], "n_segment": cand["n_id"],
            })

    coupled_fraction = 0.0
    if len_p > 0 and len_n > 0:
        coupled_fraction = min(1.0, min(matched_total / len_p, matched_total / len_n))
    coupled_gaps = [float(p["gap_mm"]) for p in matched_pairs]
    min_coupled_gap = min(coupled_gaps) if coupled_gaps else None
    max_coupled_gap = max(coupled_gaps) if coupled_gaps else None

    violations: list[str] = []
    if skew > max_skew:
        violations.append("SKEW_EXCEEDED")
    if min_gap is not None and min_gap < gap_min - 1e-12:
        violations.append("GAP_TOO_TIGHT")
    if matched_total <= 1e-9 or coupled_fraction < min_frac - 1e-12:
        violations.append("COUPLING_TOO_LOW")

    deps = rule.get("depends_on") or []
    dep_statuses: dict[str, str | None] = {}
    blocked_dep: str | None = None
    for dep in deps:
        st = (prior_results or {}).get(dep, {}).get("status") if isinstance(dep, str) else None
        dep_statuses[dep] = st
        if st != "PASS" and blocked_dep is None:
            blocked_dep = dep

    detail: dict[str, Any] = {
        "dependency_statuses": dep_statuses,
        "z_diff_model": "UNAVAILABLE_NO_VERIFIED_SOLVER_OR_LOOKUP_TABLE",
        "violations": violations,
        "gap_bounds_mm": [gap_min, gap_max],
    }
    if violations:
        status, reason = "FAIL", "+".join(violations)
    elif blocked_dep is not None:
        status = "BLOCKED"
        reason = f"DEPENDENCY:{blocked_dep}:{dep_statuses.get(blocked_dep) or 'NOT_EVALUATED'}"
    else:
        status, reason = "BLOCKED", "Z_DIFF_MODEL_UNAVAILABLE"

    thresholds: list[dict[str, Any]] = [
        _threshold_record(limit="max_skew_mm", observed=skew, value=max_skew, unit="mm", op="<=",
                          source_id=skew_src, source_entry=skew_entry, passed=skew <= max_skew),
        _threshold_record(limit="min_coupled_fraction", observed=coupled_fraction, value=min_frac,
                          unit="fraction", op=">=", source_id=frac_src, source_entry=frac_entry,
                          passed=coupled_fraction >= min_frac - 1e-12 and matched_total > 1e-9),
    ]
    if min_gap is not None:
        thresholds.insert(1, _threshold_record(
            limit="gap_min_mm", observed=min_gap, value=gap_min, unit="mm", op=">=",
            source_id=gmin_src, source_entry=gmin_entry, passed=min_gap >= gap_min - 1e-12,
        ))
    else:
        thresholds.insert(1, _unobserved_threshold(
            limit="gap_min_mm", value=gap_min, unit="mm", op=">=",
            source_id=gmin_src, source_entry=gmin_entry,
            note="no same-layer P/N track pair", passed=None,
        ))
    if max_coupled_gap is not None:
        thresholds.insert(2, _threshold_record(
            limit="gap_max_mm", observed=max_coupled_gap, value=gap_max, unit="mm", op="<=",
            source_id=gmax_src, source_entry=gmax_entry, passed=max_coupled_gap <= gap_max + 1e-12,
        ))
    else:
        thresholds.insert(2, _unobserved_threshold(
            limit="gap_max_mm", value=gap_max, unit="mm", op="<=",
            source_id=gmax_src, source_entry=gmax_entry,
            note="no same-layer parallel P/N pair within the coupling gap window", passed=None,
        ))
    thresholds.append(_unobserved_threshold(
        limit="z_diff_target_ohm", value=z_target, unit="ohm", op="<=",
        source_id=zt_src, source_entry=zt_entry,
        note="Z_DIFF_MODEL_UNAVAILABLE: no verified 2D solver or locked lookup table; no reading fabricated",
        passed=None,
    ))
    thresholds.append(_unobserved_threshold(
        limit="z_diff_tol_pct", value=z_tol, unit="pct", op="<=",
        source_id=ztol_src, source_entry=ztol_entry,
        note="Z_DIFF_MODEL_UNAVAILABLE: no verified 2D solver or locked lookup table; no reading fabricated",
        passed=None,
    ))

    metrics = {
        "skew_mm": skew,
        "p_length_mm": len_p,
        "n_length_mm": len_n,
        "min_gap_mm": min_gap,
        "min_coupled_gap_mm": min_coupled_gap,
        "max_coupled_gap_mm": max_coupled_gap,
        "matched_length_mm": matched_total,
        "coupled_fraction": coupled_fraction,
        "p_via_count": leg_p["via_count"],
        "n_via_count": leg_n["via_count"],
        "violations": violations,
        "p": net_p,
        "n": net_n,
    }
    location = {
        "p": net_p, "n": net_n,
        "pins": {"p_from": p_from, "p_to": p_to, "n_from": n_from, "n_to": n_to},
        "legs": {"p": leg_p, "n": leg_n},
        "min_gap_pair": min_gap_pair,
        "coupled_pairs": matched_pairs,
        "dependency_statuses": dep_statuses,
    }
    return _implemented_result("D1", "differential_pair", bundle, status=status, metrics=metrics,
                               reason=reason, thresholds=thresholds, location=location,
                               source_grade=rule_grade, detail=detail)



def _evaluate_implemented_rule(geom: dict[str, Any], bundle: dict[str, Any], rule_id: str,
                               rule: dict[str, Any], rule_grade: str,
                               prior_results: dict[str, dict[str, Any]] | None = None) -> dict[str, Any]:
    kind = rule.get("kind")
    if kind not in IMPLEMENTED_KINDS:
        raise SpecGap(f"UNSUPPORTED_KIND:{kind}")
    physical = bundle.get("physical") or {}
    sources = (bundle.get("sources") or {}).get("entries")
    if not isinstance(sources, dict) or not sources:
        raise SpecGap("SPEC_MISSING_SOURCES")
    # Validate required limits early so missing spec never depends on geometry.
    if kind == "ampacity":
        _require_limit(rule, sources, "max_rise_c")
    elif kind == "power_branch":
        _require_limit(rule, sources, "max_drop_mv")
        _require_limit(rule, sources, "max_path_mm")
    elif kind == "decoupling_loop":
        _require_limit(rule, sources, "max_loop_mm")
        _require_limit(rule, sources, "max_vias")
    elif kind == "return_reference":
        _require_limit(rule, sources, "max_void_mm")
        _require_limit(rule, sources, "max_stitch_mm")
    elif kind == "differential_pair":
        for lname in ("max_skew_mm", "gap_min_mm", "gap_max_mm", "min_coupled_fraction",
                      "z_diff_target_ohm", "z_diff_tol_pct"):
            _require_limit(rule, sources, lname)
    elif kind == "sensitive_exposure":
        _require_limit(rule, sources, "near_mm")
        _require_limit(rule, sources, "max_exposed_mm")

    if not isinstance(geom, dict) or geom.get("load_ok") is False:
        raise SpecGap("BOARD_GEOMETRY_UNAVAILABLE")
    stack = _stackup_model(physical)

    if kind in ("ampacity", "power_branch"):
        net, source_pin, load_pin = _require_selector(rule)
        if source_pin == load_pin:
            raise SpecGap(f"SOURCE_LOAD_SAME_PIN:{source_pin}")
        if net not in _board_net_names(geom):
            raise SpecGap(f"DECLARED_NET_ABSENT:{net}")
        op = _operating_point(physical)
        source_pad = _resolve_pin(geom, net, source_pin, "source")
        load_pad = _resolve_pin(geom, net, load_pin, "load")
        if source_pad is load_pad:
            raise SpecGap(f"SOURCE_LOAD_SAME_PAD:{source_pin}")
        path = _build_copper_graph(geom, net, source_pad, load_pad, stack)
        if kind == "ampacity":
            return _eval_ampacity(geom, bundle, rule, net, source_pin, load_pin, path, stack, op, sources, rule_grade)
        return _eval_power_branch(geom, bundle, rule, net, source_pin, load_pin, path, stack, op, sources, rule_grade)
    if kind == "decoupling_loop":
        return _eval_decoupling_loop(geom, bundle, rule, stack, sources, rule_grade)
    if kind == "return_reference":
        return _eval_return_reference(geom, bundle, rule, stack, sources, rule_grade)
    if kind == "sensitive_exposure":
        return _eval_sensitive_exposure(geom, bundle, rule, stack, sources, rule_grade)
    return _eval_differential_pair(geom, bundle, rule, stack, sources, rule_grade, prior_results)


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
    results: dict[str, dict[str, Any]] = {}
    visiting: set[str] = set()

    def evaluate_rule(rid: str) -> dict[str, Any]:
        if rid in results:
            return results[rid]
        rule = rules_doc.get(rid)
        if not isinstance(rule, dict) or rid in visiting:
            return _blocked_result(rid, None, "INFERRED", f"SPEC_INVALID_RULE:{rid}",
                                   bundle=bundle, implementation="PENDING")
        kind = rule.get("kind")
        grade = _rule_grade(rule, physical, sources)
        if kind not in IMPLEMENTED_KINDS:
            return _blocked_result(rid, kind, grade, f"S2_VERIFIER_NOT_IMPLEMENTED:{kind}",
                                   bundle=bundle, implementation="PENDING")
        if physical.get("use") != "SHADOW" and grade == "INFERRED":
            return _blocked_result(rid, kind, grade, "INFERRED_RULE_REQUIRES_SHADOW", bundle=bundle)

        visiting.add(rid)
        dependencies = {dep: evaluate_rule(dep) for dep in rule.get("depends_on", [])}
        visiting.remove(rid)
        failed_dep = next(((dep, result["status"]) for dep, result in dependencies.items()
                           if result["status"] != "PASS"), None)
        if failed_dep and kind != "differential_pair":
            dep, status = failed_dep
            res = _blocked_result(rid, kind, grade, f"DEPENDENCY:{dep}:{status}", bundle=bundle)
        else:
            # D1 can prove a geometric violation even if a dependency prevents a full pass.
            def run() -> dict[str, Any]:
                try:
                    return _evaluate_implemented_rule(geom, bundle, rid, rule, grade, dependencies)
                except SpecGap as gap:
                    return _blocked_result(rid, kind, grade, gap.reason, gap.detail, bundle=bundle)

            res = run_verifier(rid, run, source_grade=grade)
        if res.get("implementation") is None:
            res["implementation"] = "IMPLEMENTED"
        res.setdefault("kind", kind)
        res.setdefault("thresholds", [])
        res.setdefault("location", None)
        res.setdefault("method", IMPLEMENTED_KINDS.get(kind))
        # S2 is diagnostic only, including rules with fully sourced thresholds.
        res["gate_eligible"] = False
        for threshold in res["thresholds"]:
            threshold["gate_eligible"] = False
        results[rid] = res
        return res

    return [evaluate_rule(rid) for rid in compiled["required_rules"]]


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
        elif r.get("implementation") == "IMPLEMENTED" and str(r.get("reason") or "").startswith((
            "PIN_", "SPEC_", "DECLARED_NET", "NO_COPPER", "SOURCE_LOAD", "MISSING_", "INVALID_",
            "VIA_", "ARC_", "TRACK_", "NO_TRACK", "NO_REFERENCE", "NO_AGGRESSOR", "VDD_GND",
            "SAME_NET", "DEPENDENCY", "Z_DIFF", "SINGLE_ENDED", "REFERENCE_",
        )):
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
