"""S2 electrical rule verifiers (v0.4): A1 (ampacity) & P1 (power_branch).

Design guarantees:
  * Strictly four-state outputs via ``openpcb.contract.make_rule_result``:
    ``PASS`` / ``FAIL`` / ``BLOCKED`` / ``EVALUATOR_ERROR``.
  * Fail-closed: missing nets, endpoint pins, copper thickness, resistivity,
    or pure-pour-only paths return ``BLOCKED`` (never silent defaults or PASS).
  * ``INFERRED`` thresholds always carry ``gate_eligible=False`` and stay
    ``SHADOW`` observation-only (never hard gates).
  * Subdivision- and order-invariant copper graph: track segments are split at
    interior pad/via/junction coordinates before IPC-2221 ampacity, KCL nodal
    resistance, and Dijkstra shortest-path calculations.
  * Unimplemented S2 rule families (``R1``, ``D1``, ``C1``, ``X1``) return
    honest ``BLOCKED`` results with zero fabricated metrics.
"""
from __future__ import annotations

import math
from typing import Any

import networkx as nx
import numpy as np

from openpcb.contract import (
    build_report,
    canonical_json_sha256,
    compare_with_interval,
    compile_contract,
    make_rule_result,
    margin_for,
    run_verifier,
)

# Standard IPC-2221 external/internal ampacity proxy constants:
# I [A] = k * dT[°C]^0.44 * A[mil^2]^0.725
_IPC2221_B = 0.44
_IPC2221_C = 0.725
_MM_PER_MIL = 0.0254
_VIA_BARREL_RESISTANCE_OHM = 0.001  # approximate 1 mOhm per plated through-via barrel
_SNAP_SCALE = 1000.0  # 0.001 mm snapping grid for deterministic graph nodes
_POINT_ON_SEG_TOL_MM = 0.05
_MIN_SEG_LEN_MM = 1e-6


def _is_pos_num(v: Any) -> bool:
    return not isinstance(v, bool) and isinstance(v, (int, float)) and math.isfinite(float(v)) and float(v) > 0.0


def _is_nonneg_num(v: Any) -> bool:
    return not isinstance(v, bool) and isinstance(v, (int, float)) and math.isfinite(float(v)) and float(v) >= 0.0


def _effective_rule_grade(rule_id: str, compiled: dict[str, Any]) -> str:
    grades = [x["grade"] for x in compiled.get("threshold_index", []) if x.get("rule") == rule_id]
    if "INFERRED" in grades:
        return "INFERRED"
    if "PROCESS" in grades:
        return "PROCESS"
    return "MANUAL" if grades else "INFERRED"


def _layer_copper_map(stackup: dict[str, Any]) -> dict[str, float]:
    out: dict[str, float] = {}
    for item in stackup.get("layers") or []:
        name = item.get("layer")
        cu_um = item.get("copper_um")
        if isinstance(name, str) and name.strip() and _is_pos_num(cu_um):
            out[name] = float(cu_um)
    return out


def _is_internal_layer(layer: str, copper_layers: list[str]) -> bool:
    if layer in {"F.Cu", "B.Cu"}:
        return False
    if layer.startswith("In") and layer.endswith(".Cu"):
        return True
    if len(copper_layers) >= 3 and layer in copper_layers[1:-1]:
        return True
    return False


def _pad_ref(pad: dict[str, Any]) -> str:
    ref = str(pad.get("ref", "")).strip()
    num = str(pad.get("pad", "")).strip()
    return f"{ref}.{num}" if ref and num else ""


def _seg_len(x1: float, y1: float, x2: float, y2: float) -> float:
    return math.hypot(x2 - x1, y2 - y1)


def _snap_pt(x: float, y: float) -> tuple[int, int]:
    return (round(x * _SNAP_SCALE), round(y * _SNAP_SCALE))


def _project_param_on_segment(
    px: float, py: float, x1: float, y1: float, x2: float, y2: float, tol: float = _POINT_ON_SEG_TOL_MM
) -> float | None:
    dx, dy = x2 - x1, y2 - y1
    l2 = dx * dx + dy * dy
    if l2 <= _MIN_SEG_LEN_MM * _MIN_SEG_LEN_MM:
        return None
    t = ((px - x1) * dx + (py - y1) * dy) / l2
    if t <= 1e-6 or t >= 1.0 - 1e-6:
        return None
    proj_x = x1 + t * dx
    proj_y = y1 + t * dy
    if math.hypot(px - proj_x, py - proj_y) <= tol:
        return t
    return None


def _build_net_copper_graph(
    tracks: list[dict[str, Any]],
    vias: list[dict[str, Any]],
    net_pads: list[dict[str, Any]],
    layer_cu_um: dict[str, float],
    rho_ohm_m: float,
    copper_layers: list[str],
) -> tuple[nx.Graph, dict[str, list[tuple[int, int, str]]]]:
    """Build a subdivision- and order-invariant conductance/length graph for one net."""
    rho_ohm_mm = rho_ohm_m * 1000.0
    # Collect candidate split points per layer (endpoints, vias, pads).
    layer_points: dict[str, set[tuple[int, int]]] = {}
    pad_coords: dict[str, list[tuple[float, float, list[str]]]] = {}

    for p in net_pads:
        pref = _pad_ref(p)
        px, py = float(p["x_mm"]), float(p["y_mm"])
        layers = [ly for ly in (p.get("layer_set") or []) if ly in layer_cu_um]
        if not layers:
            continue
        pad_coords.setdefault(pref, []).append((px, py, layers))
        pt = _snap_pt(px, py)
        for ly in layers:
            layer_points.setdefault(ly, set()).add(pt)

    valid_tracks: list[tuple[str, float, float, float, float, float]] = []
    for tr in tracks:
        ly = tr.get("layer")
        if ly not in layer_cu_um:
            continue
        x1, y1 = float(tr["x1"]), float(tr["y1"])
        x2, y2 = float(tr["x2"]), float(tr["y2"])
        w = float(tr.get("width_mm", 0.0))
        ln = float(tr.get("length_mm", _seg_len(x1, y1, x2, y2)))
        if not (_is_pos_num(w) and _is_pos_num(ln)):
            continue
        valid_tracks.append((ly, x1, y1, x2, y2, w))
        layer_points.setdefault(ly, set()).add(_snap_pt(x1, y1))
        layer_points.setdefault(ly, set()).add(_snap_pt(x2, y2))

    via_pts: list[tuple[int, int]] = []
    for v in vias:
        vx, vy = float(v["x_mm"]), float(v["y_mm"])
        pt = _snap_pt(vx, vy)
        via_pts.append(pt)
        for ly in layer_cu_um:
            layer_points.setdefault(ly, set()).add(pt)

    # Canonical sorted tracks and points ensure exact order invariance.
    valid_tracks.sort()
    G = nx.Graph()

    for ly, x1, y1, x2, y2, w in valid_tracks:
        t_mm = layer_cu_um[ly] / 1000.0
        pts_on_layer = sorted(layer_points.get(ly, set()))
        splits: list[tuple[float, tuple[int, int]]] = [(0.0, _snap_pt(x1, y1)), (1.0, _snap_pt(x2, y2))]
        for ix, iy in pts_on_layer:
            px, py = ix / _SNAP_SCALE, iy / _SNAP_SCALE
            t_param = _project_param_on_segment(px, py, x1, y1, x2, y2)
            if t_param is not None:
                splits.append((t_param, (ix, iy)))
        splits.sort(key=lambda item: (item[0], item[1]))
        # Deduplicate adjacent snapped nodes
        dedup: list[tuple[int, int]] = []
        for _, pt in splits:
            if not dedup or dedup[-1] != pt:
                dedup.append(pt)
        for a, b in zip(dedup, dedup[1:]):
            if a == b:
                continue
            seg_len_mm = math.hypot((b[0] - a[0]) / _SNAP_SCALE, (b[1] - a[1]) / _SNAP_SCALE)
            if seg_len_mm <= _MIN_SEG_LEN_MM:
                continue
            u = (a[0], a[1], ly)
            v = (b[0], b[1], ly)
            r_ohm = rho_ohm_mm * seg_len_mm / (w * t_mm)
            g_cond = 1.0 / max(r_ohm, 1e-12)
            if G.has_edge(u, v):
                ed = G[u][v]
                ed["g"] += g_cond
                ed["length_mm"] = min(ed["length_mm"], seg_len_mm)
                ed["width_mm"] = ed["width_mm"] + w  # parallel identical-segment copper adds
                ed["is_via"] = False
            else:
                G.add_edge(
                    u, v,
                    g=g_cond,
                    length_mm=seg_len_mm,
                    width_mm=w,
                    layer=ly,
                    copper_um=layer_cu_um[ly],
                    internal=_is_internal_layer(ly, copper_layers),
                    is_via=False,
                )

    # Connect via barrels across copper layers present on the board.
    ordered_layers = [ly for ly in copper_layers if ly in layer_cu_um]
    if not ordered_layers:
        ordered_layers = sorted(layer_cu_um)
    via_g = 1.0 / _VIA_BARREL_RESISTANCE_OHM
    for pt in sorted(set(via_pts)):
        present_nodes = [(pt[0], pt[1], ly) for ly in ordered_layers if (pt[0], pt[1], ly) in G]
        if len(present_nodes) < 2:
            # Also bridge through intermediate layers if tracks only hit top/bottom
            for a, b in zip(ordered_layers, ordered_layers[1:]):
                u = (pt[0], pt[1], a)
                v = (pt[0], pt[1], b)
                if not G.has_edge(u, v):
                    G.add_edge(u, v, g=via_g, length_mm=0.0, width_mm=float("inf"), is_via=True, layer="VIA")
        else:
            for u, v in zip(present_nodes, present_nodes[1:]):
                if not G.has_edge(u, v):
                    G.add_edge(u, v, g=via_g, length_mm=0.0, width_mm=float("inf"), is_via=True, layer="VIA")

    # Map each pad ref to its matching graph nodes (within tolerance on same layer).
    pad_nodes: dict[str, list[tuple[int, int, str]]] = {}
    for pref, locs in pad_coords.items():
        found: set[tuple[int, int, str]] = set()
        for px, py, layers in locs:
            pt = _snap_pt(px, py)
            for ly in layers:
                exact = (pt[0], pt[1], ly)
                if exact in G:
                    found.add(exact)
                else:
                    # Fallback: nearest node on matching layer within pad tolerance
                    best_nd, best_d = None, _POINT_ON_SEG_TOL_MM
                    for nd in G.nodes():
                        if nd[2] != ly:
                            continue
                        d = math.hypot(nd[0] / _SNAP_SCALE - px, nd[1] / _SNAP_SCALE - py)
                        if d <= best_d:
                            best_d, best_nd = d, nd
                    if best_nd is not None:
                        found.add(best_nd)
        if found:
            pad_nodes[pref] = sorted(found)

    return G, pad_nodes


def _solve_kcl_resistance(G: nx.Graph, src: tuple[int, int, str], dst: tuple[int, int, str]) -> float:
    if src == dst:
        return 0.0
    if not nx.has_path(G, src, dst):
        return float("inf")
    comp = sorted(nx.node_connected_component(G, src))
    idx = {nd: i for i, nd in enumerate(comp)}
    m = len(comp)
    L = np.zeros((m, m), dtype=float)
    for u, v, data in G.subgraph(comp).edges(data=True):
        iu, iv = idx[u], idx[v]
        g = float(data["g"])
        L[iu, iu] += g
        L[iv, iv] += g
        L[iu, iv] -= g
        L[iv, iu] -= g
    dst_i = idx[dst]
    keep = [i for i in range(m) if i != dst_i]
    L_red = L[np.ix_(keep, keep)]
    rhs = np.zeros(len(keep), dtype=float)
    src_pos = keep.index(idx[src])
    rhs[src_pos] = 1.0
    v_sol = np.linalg.solve(L_red, rhs)
    return float(max(0.0, v_sol[src_pos]))


def _ipc2221_temp_rise_c(load_a: float, width_mm: float, copper_um: float, internal: bool) -> float:
    """Invert I = k * dT^0.44 * A_mil2^0.725 -> dT [°C]."""
    w_mil = width_mm / _MM_PER_MIL
    t_mil = (copper_um / 1000.0) / _MM_PER_MIL
    area_mil2 = w_mil * t_mil
    k = 0.024 if internal else 0.048
    denom = k * (area_mil2 ** _IPC2221_C)
    return float((load_a / denom) ** (1.0 / _IPC2221_B))


def _ipc2221_ampacity_a(width_mm: float, copper_um: float, delta_t_c: float, internal: bool) -> float:
    w_mil = width_mm / _MM_PER_MIL
    t_mil = (copper_um / 1000.0) / _MM_PER_MIL
    area_mil2 = w_mil * t_mil
    k = 0.024 if internal else 0.048
    return float(k * (delta_t_c ** _IPC2221_B) * (area_mil2 ** _IPC2221_C))


def _extract_common_inputs(
    geom: dict[str, Any], bundle: dict[str, Any], rule_id: str
) -> tuple[dict[str, Any] | None, dict[str, Any] | None]:
    """Validate common net/endpoint/stackup/operating-point inputs; return (inputs, blocked_result)."""
    compiled = compile_contract(bundle)
    grade = _effective_rule_grade(rule_id, compiled)
    gate_ok = grade in {"MANUAL", "PROCESS"}
    rules = bundle["rules"]["rules"]
    rule = rules[rule_id]
    sel = rule["selector"]
    net = sel["net"]
    src_pin = sel["source_pin"]
    dst_pin = sel["load_pin"]

    physical = bundle["physical"]
    stackup = physical["stackup"]
    op = physical["operating_point"]
    load_a = op.get("load_a")
    rho_ohm_m = op.get("copper_resistivity_ohm_m")

    if not _is_pos_num(load_a):
        return None, make_rule_result(
            rule_id, "BLOCKED", reason="INVALID_OPERATING_CURRENT",
            source_grade=grade, gate_eligible=gate_ok,
        )
    if not _is_pos_num(rho_ohm_m):
        return None, make_rule_result(
            rule_id, "BLOCKED", reason="INVALID_COPPER_RESISTIVITY",
            source_grade=grade, gate_eligible=gate_ok,
        )
    layer_cu = _layer_copper_map(stackup)
    if not layer_cu:
        return None, make_rule_result(
            rule_id, "BLOCKED", reason="MISSING_STACKUP_COPPER_UM",
            source_grade=grade, gate_eligible=gate_ok,
        )

    pads = geom.get("pads")
    tracks = geom.get("tracks")
    vias = geom.get("vias")
    zones = geom.get("zones") or []
    if not isinstance(pads, list) or not isinstance(tracks, list) or not isinstance(vias, list):
        return None, make_rule_result(
            rule_id, "BLOCKED", reason="MISSING_BOARD_GEOMETRY",
            source_grade=grade, gate_eligible=gate_ok,
        )

    net_pads = [p for p in pads if p.get("net_name") == net]
    if not net_pads:
        return None, make_rule_result(
            rule_id, "BLOCKED", reason=f"MISSING_NET:{net}",
            source_grade=grade, gate_eligible=gate_ok,
        )
    pad_refs = {_pad_ref(p) for p in net_pads}
    missing_pins = [p for p in (src_pin, dst_pin) if p not in pad_refs]
    if missing_pins:
        return None, make_rule_result(
            rule_id, "BLOCKED", reason=f"MISSING_ENDPOINT_PIN:{','.join(missing_pins)}",
            source_grade=grade, gate_eligible=gate_ok,
        )

    net_tracks = [tr for tr in tracks if tr.get("net_name") == net and not tr.get("is_arc")]
    net_vias = [v for v in vias if v.get("net_name") == net]
    has_pour = any(
        (not z.get("is_keepout")) and z.get("net_name") == net and bool(z.get("filled_polygons_mm"))
        for z in zones
    )
    if not net_tracks:
        if has_pour:
            return None, make_rule_result(
                rule_id, "BLOCKED", reason="POUR_ONLY_UNSUPPORTED",
                source_grade=grade, gate_eligible=gate_ok,
            )
        return None, make_rule_result(
            rule_id, "FAIL",
            metrics={"net": net, "source_pin": src_pin, "load_pin": dst_pin, "load_a": float(load_a)},
            reason="NO_COPPER_PATH",
            evidence=[net, src_pin, dst_pin],
            source_grade=grade,
            gate_eligible=gate_ok,
        )

    copper_layers = [item["layer"] for item in stackup.get("layers") or [] if isinstance(item.get("layer"), str)]
    # Check every layer used by routed tracks has declared copper thickness.
    missing_cu_layers = sorted({str(tr.get("layer")) for tr in net_tracks if tr.get("layer") not in layer_cu})
    if missing_cu_layers:
        return None, make_rule_result(
            rule_id, "BLOCKED", reason=f"MISSING_LAYER_COPPER_UM:{','.join(missing_cu_layers)}",
            source_grade=grade, gate_eligible=gate_ok,
        )

    return {
        "grade": grade,
        "gate_ok": gate_ok,
        "rule": rule,
        "net": net,
        "src_pin": src_pin,
        "dst_pin": dst_pin,
        "load_a": float(load_a),
        "rho_ohm_m": float(rho_ohm_m),
        "layer_cu": layer_cu,
        "copper_layers": copper_layers,
        "net_pads": net_pads,
        "net_tracks": net_tracks,
        "net_vias": net_vias,
    }, None


def verify_a1_ampacity(geom: dict[str, Any], bundle: dict[str, Any], rule_id: str = "A1") -> dict[str, Any]:
    """Verify A1 ampacity (IPC-2221 steady-state temperature rise proxy) with four-state semantics."""
    compiled = compile_contract(bundle)
    grade = _effective_rule_grade(rule_id, compiled)

    def _run() -> dict[str, Any]:
        ctx, blocked = _extract_common_inputs(geom, bundle, rule_id)
        if blocked is not None:
            return blocked
        lim = ctx["rule"]["limits"]["max_rise_c"]["value"]
        if not _is_pos_num(lim):
            return make_rule_result(
                rule_id, "BLOCKED", reason="INVALID_MAX_RISE_LIMIT",
                source_grade=ctx["grade"], gate_eligible=ctx["gate_ok"],
            )
        max_rise_c = float(lim)
        G, pad_nodes = _build_net_copper_graph(
            ctx["net_tracks"], ctx["net_vias"], ctx["net_pads"],
            ctx["layer_cu"], ctx["rho_ohm_m"], ctx["copper_layers"],
        )
        srcs = pad_nodes.get(ctx["src_pin"], [])
        dsts = pad_nodes.get(ctx["dst_pin"], [])
        if not srcs or not dsts:
            return make_rule_result(
                rule_id, "FAIL",
                metrics={"net": ctx["net"], "source_pin": ctx["src_pin"], "load_pin": ctx["dst_pin"]},
                reason="ENDPOINT_NOT_CONNECTED_TO_COPPER",
                evidence=[ctx["net"], ctx["src_pin"], ctx["dst_pin"]],
                source_grade=ctx["grade"], gate_eligible=ctx["gate_ok"],
            )
        # Verify an actual routed path exists between source_pin and load_pin.
        best_path = None
        best_len = float("inf")
        for s in srcs:
            for d in dsts:
                if nx.has_path(G, s, d):
                    pl = nx.shortest_path_length(G, s, d, weight="length_mm")
                    if pl < best_len:
                        best_len = float(pl)
                        best_path = (s, d)
        if best_path is None:
            return make_rule_result(
                rule_id, "FAIL",
                metrics={"net": ctx["net"], "source_pin": ctx["src_pin"], "load_pin": ctx["dst_pin"]},
                reason="DISCONNECTED_POWER_BRANCH",
                evidence=[ctx["net"], ctx["src_pin"], ctx["dst_pin"]],
                source_grade=ctx["grade"], gate_eligible=ctx["gate_ok"],
            )

        # Evaluate narrowest track edge in the connected component carrying source->load.
        comp_nodes = nx.node_connected_component(G, best_path[0])
        worst_rise = -1.0
        worst_edge: dict[str, Any] | None = None
        for _, _, ed in G.subgraph(comp_nodes).edges(data=True):
            if ed.get("is_via"):
                continue
            rise = _ipc2221_temp_rise_c(ctx["load_a"], ed["width_mm"], ed["copper_um"], bool(ed["internal"]))
            if rise > worst_rise:
                worst_rise = rise
                worst_edge = ed
        if worst_edge is None:
            return make_rule_result(
                rule_id, "BLOCKED", reason="NO_TRACE_SEGMENTS_IN_PATH",
                source_grade=ctx["grade"], gate_eligible=ctx["gate_ok"],
            )

        i_cap = _ipc2221_ampacity_a(
            worst_edge["width_mm"], worst_edge["copper_um"], max_rise_c, bool(worst_edge["internal"])
        )
        status = compare_with_interval(worst_rise, max_rise_c, "<=", 0.0)
        return make_rule_result(
            rule_id, status,
            metrics={
                "net": ctx["net"],
                "source_pin": ctx["src_pin"],
                "load_pin": ctx["dst_pin"],
                "load_a": round(ctx["load_a"], 4),
                "min_width_mm": round(float(worst_edge["width_mm"]), 4),
                "copper_um": round(float(worst_edge["copper_um"]), 2),
                "layer": worst_edge["layer"],
                "estimated_rise_c": round(worst_rise, 3),
                "max_rise_c": round(max_rise_c, 3),
                "margin_c": round(margin_for(worst_rise, max_rise_c, "<="), 3),
                "ampacity_a_at_limit": round(i_cap, 3),
            },
            reason=None if status == "PASS" else f"IPC2221_TEMP_RISE_EXCEEDED:{worst_rise:.2f}C>{max_rise_c:.2f}C",
            evidence=[ctx["net"], ctx["src_pin"], ctx["dst_pin"], worst_edge["layer"]],
            source_grade=ctx["grade"],
            gate_eligible=ctx["gate_ok"],
        )

    return run_verifier(rule_id, _run, source_grade=grade)


def verify_p1_power_branch(geom: dict[str, Any], bundle: dict[str, Any], rule_id: str = "P1") -> dict[str, Any]:
    """Verify P1 power_branch (KCL DC drop + shortest copper path length) with four-state semantics."""
    compiled = compile_contract(bundle)
    grade = _effective_rule_grade(rule_id, compiled)

    def _run() -> dict[str, Any]:
        ctx, blocked = _extract_common_inputs(geom, bundle, rule_id)
        if blocked is not None:
            return blocked
        lim_drop = ctx["rule"]["limits"]["max_drop_mv"]["value"]
        lim_path = ctx["rule"]["limits"]["max_path_mm"]["value"]
        if not (_is_pos_num(lim_drop) and _is_pos_num(lim_path)):
            return make_rule_result(
                rule_id, "BLOCKED", reason="INVALID_POWER_BRANCH_LIMITS",
                source_grade=ctx["grade"], gate_eligible=ctx["gate_ok"],
            )
        max_drop_mv = float(lim_drop)
        max_path_mm = float(lim_path)
        G, pad_nodes = _build_net_copper_graph(
            ctx["net_tracks"], ctx["net_vias"], ctx["net_pads"],
            ctx["layer_cu"], ctx["rho_ohm_m"], ctx["copper_layers"],
        )
        srcs = pad_nodes.get(ctx["src_pin"], [])
        dsts = pad_nodes.get(ctx["dst_pin"], [])
        if not srcs or not dsts:
            return make_rule_result(
                rule_id, "FAIL",
                metrics={"net": ctx["net"], "source_pin": ctx["src_pin"], "load_pin": ctx["dst_pin"]},
                reason="ENDPOINT_NOT_CONNECTED_TO_COPPER",
                evidence=[ctx["net"], ctx["src_pin"], ctx["dst_pin"]],
                source_grade=ctx["grade"], gate_eligible=ctx["gate_ok"],
            )

        best_r = float("inf")
        best_path_mm = float("inf")
        for s in srcs:
            for d in dsts:
                if nx.has_path(G, s, d):
                    r_ij = _solve_kcl_resistance(G, s, d)
                    pl_ij = float(nx.shortest_path_length(G, s, d, weight="length_mm"))
                    if r_ij < best_r:
                        best_r = r_ij
                    if pl_ij < best_path_mm:
                        best_path_mm = pl_ij
        if not math.isfinite(best_r) or not math.isfinite(best_path_mm):
            return make_rule_result(
                rule_id, "FAIL",
                metrics={"net": ctx["net"], "source_pin": ctx["src_pin"], "load_pin": ctx["dst_pin"]},
                reason="DISCONNECTED_POWER_BRANCH",
                evidence=[ctx["net"], ctx["src_pin"], ctx["dst_pin"]],
                source_grade=ctx["grade"], gate_eligible=ctx["gate_ok"],
            )

        drop_mv = ctx["load_a"] * best_r * 1000.0
        st_drop = compare_with_interval(drop_mv, max_drop_mv, "<=", 0.0)
        st_path = compare_with_interval(best_path_mm, max_path_mm, "<=", 0.0)
        if "FAIL" in (st_drop, st_path):
            status = "FAIL"
        elif "BLOCKED" in (st_drop, st_path):
            status = "BLOCKED"
        else:
            status = "PASS"

        reasons = []
        if st_drop == "FAIL":
            reasons.append(f"DROP_EXCEEDED:{drop_mv:.2f}mV>{max_drop_mv:.2f}mV")
        if st_path == "FAIL":
            reasons.append(f"PATH_EXCEEDED:{best_path_mm:.2f}mm>{max_path_mm:.2f}mm")

        return make_rule_result(
            rule_id, status,
            metrics={
                "net": ctx["net"],
                "source_pin": ctx["src_pin"],
                "load_pin": ctx["dst_pin"],
                "load_a": round(ctx["load_a"], 4),
                "r_eff_ohm": round(best_r, 6),
                "drop_mv": round(drop_mv, 3),
                "max_drop_mv": round(max_drop_mv, 3),
                "margin_mv": round(margin_for(drop_mv, max_drop_mv, "<="), 3),
                "path_mm": round(best_path_mm, 3),
                "max_path_mm": round(max_path_mm, 3),
                "margin_path_mm": round(margin_for(best_path_mm, max_path_mm, "<="), 3),
            },
            reason=";".join(reasons) if reasons else None,
            evidence=[ctx["net"], ctx["src_pin"], ctx["dst_pin"]],
            source_grade=ctx["grade"],
            gate_eligible=ctx["gate_ok"],
        )

    return run_verifier(rule_id, _run, source_grade=grade)


def verify_s2_contract(
    geom: dict[str, Any],
    bundle: dict[str, Any],
    *,
    integrity: str = "PASS",
    hard_gates: str = "PASS",
    original_l3: str = "INDETERMINATE",
) -> dict[str, Any]:
    """Run all implemented S2 verifiers (A1, P1) for a contract bundle; others stay BLOCKED."""
    compiled = compile_contract(bundle)
    spec_sha = canonical_json_sha256(bundle)
    physical = bundle["physical"]
    rules_map = bundle["rules"]["rules"]
    results: list[dict[str, Any]] = []

    for rid in compiled["required_rules"]:
        kind = rules_map[rid]["kind"]
        grade = _effective_rule_grade(rid, compiled)
        if kind == "ampacity":
            results.append(verify_a1_ampacity(geom, bundle, rule_id=rid))
        elif kind == "power_branch":
            results.append(verify_p1_power_branch(geom, bundle, rule_id=rid))
        else:
            results.append(make_rule_result(
                rid, "BLOCKED", metrics=None,
                reason=f"S2_VERIFIER_PLANNED_NOT_IMPLEMENTED:{kind}",
                evidence=[], source_grade=grade, gate_eligible=False,
            ))

    return build_report(
        task=physical["task"],
        scenario=physical["scenario"],
        spec_sha256=spec_sha,
        integrity=integrity,
        hard_gates=hard_gates,
        original_l3=original_l3,
        rules=results,
        required_ids=compiled["required_rules"],
        qualification=compiled["qualification"],
        use=compiled["use"],
        mode="SHADOW_OBSERVATION" if compiled["use"] == "SHADOW" else "CONTRACT_EVALUATION",
    )
