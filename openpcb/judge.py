"""OpenPCB Bench v0.2 Electrical Judge (4-Layer Gate + Immutable Netlist Parity + Geometry-Invariant Physics Proxies).

Remediations in electrical-judge-v0.2.0 (addressing independent audit P0/P1 findings):
  - P0-2: L1 enforces immutable reference netlist/footprint/pad parity (`L1_REF_NETLIST_TAMPERED`);
          L3 fails CLOSED (`E*_NET_MISSING`) whenever any spec-declared net is absent or unrouted.
  - P0-3: Return-path plane-split check merges all collinear/connected net traces via `unary_union`
          before subtracting actual filled reference-plane polygons (100% invariant to segment subdivision).
  - P1-2: Crosstalk proxy (`E5_CROSSTALK_NEXT_PROXY`) models edge-rate-dependent coupled saturation length
          `L_sat = 0.5 * v_p * edge_rate_ns` and microstrip backward coupling `1 / (1 + (D/H)^2)`.
  - P1-3: Honest IPC-2221 naming (`E1_AMPACITY_IPC2221_PROXY`), KCL nodal-conductance IR drop solver,
          pad-to-pad decoupling distance, true closed Edge.Cuts loop verification, and separate reporting
          of `kicad_raw_drc_passed` vs `l1_integrity` vs `l2_fab_rules` vs `l3_electrical_proxy`.
"""
from __future__ import annotations

import math
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

import networkx as nx
import numpy as np
from shapely.geometry import LineString, Point, Polygon, box
from shapely.ops import linemerge, unary_union

from .bom_snapshot import estimate_board_cost_frozen
from .kicad_runner import inspect_board_pcbnew, run_kicad_drc
from .versions import (
    BENCH_VERSION,
    JUDGE_VERSION,
    KICAD_VERSION_PIN,
    MAX_MAIN_LEADERBOARD_LAYERS,
    SCHEMA_VERSION,
    VERIFICATION_STATUS,
)

ROOT = Path(__file__).resolve().parent.parent
COPPER_RHO_OHM_MM = 1.724e-5
OZ_TO_MM = 0.0348
FR4_PROP_VEL_MM_PER_NS = 150.0  # ~c / sqrt(er_eff) for FR4 microstrip


@dataclass
class AttributionFinding:
    layer: str  # L1 | L2_RAW_DRC | L2_FAB | L3 | L4
    rule_id: str
    status: str  # PASS | FAIL | WARN | INDETERMINATE
    net_name: str
    measured: float | str | None
    limit: float | str | None
    unit: str
    message: str
    location_mm: list[float] | None = None


def _rel_path(p: Path) -> str:
    try:
        return str(p.resolve().relative_to(ROOT))
    except Exception:
        return p.name


def extract_reference_manifest(geom_or_path: dict[str, Any] | Path) -> dict[str, Any]:
    """Extract immutable reference footprint, pad, and net-membership manifest from a task's base board."""
    geom = inspect_board_pcbnew(geom_or_path) if isinstance(geom_or_path, Path) else geom_or_path
    if not geom.get("load_ok"):
        raise ValueError(f"Cannot extract reference manifest: {geom.get('error')}")
    fp_pads: dict[str, dict[str, str]] = {}
    for fp in geom["footprints"]:
        fp_pads.setdefault(fp["ref"], {})
    for p in geom["pads"]:
        fp_pads.setdefault(p["ref"], {})[str(p["pad"])] = str(p["net_name"])
    routable_nets = sorted({n["name"] for n in geom["nets"] if n["code"] > 0 and n["pad_count"] >= 2})
    return {
        "copper_layers": geom["copper_layers"],
        "footprint_pad_nets": fp_pads,
        "routable_nets": routable_nets,
    }


def ipc2221_max_current_a(width_mm: float, copper_oz: float = 1.0, delta_t_c: float = 10.0, internal: bool = False) -> float:
    """IPC-2221 trace ampacity proxy (Amps): I = k * dT^0.44 * A^0.725 (k=0.048 external, 0.024 internal)."""
    if width_mm <= 0 or copper_oz <= 0 or delta_t_c <= 0:
        return 0.0
    width_mil = width_mm / 0.0254
    thick_mil = (copper_oz * OZ_TO_MM) / 0.0254
    area_sq_mil = width_mil * thick_mil
    k = 0.024 if internal else 0.048
    return k * (delta_t_c ** 0.44) * (area_sq_mil ** 0.725)


# Backwards-compatible alias
ipc2152_max_current_a = ipc2221_max_current_a


def microstrip_z0_ohm(width_mm: float, h_mm: float, er: float = 4.4, t_mm: float = 0.0348) -> float:
    """IPC-2141 / Hammerstad-Jensen microstrip characteristic impedance approximation (Ohms)."""
    if width_mm <= 0 or h_mm <= 0 or er <= 1.0:
        return 0.0
    w_eff = width_mm + (t_mm / math.pi) * math.log(
        4.0 * math.e / math.sqrt((t_mm / h_mm) ** 2 + (t_mm / (width_mm * math.pi + 1.1 * t_mm * math.pi)) ** 2)
    )
    u = w_eff / h_mm
    er_eff = (er + 1.0) / 2.0 + ((er - 1.0) / 2.0) / math.sqrt(1.0 + 12.0 / max(u, 1e-6))
    if u <= 1.0:
        z0 = (60.0 / math.sqrt(er_eff)) * math.log(8.0 / u + 0.25 * u)
    else:
        z0 = (120.0 * math.pi / math.sqrt(er_eff)) / (u + 1.393 + 0.667 * math.log(u + 1.444))
    return round(z0, 2)


def stripline_z0_ohm(width_mm: float, b_mm: float, er: float = 4.4, t_mm: float = 0.0348) -> float:
    """IPC-2141 centered stripline characteristic impedance approximation (Ohms)."""
    if width_mm <= 0 or b_mm <= 0 or er <= 1.0:
        return 0.0
    denom = max(0.8 * width_mm + t_mm, 1e-6)
    arg = 1.9 * b_mm / denom
    if arg <= 1.0:
        return 10.0
    return round((60.0 / math.sqrt(er)) * math.log(arg), 2)


def ipc2221_min_clearance_mm(peak_voltage_v: float, coated: bool = True) -> float:
    """IPC-2221B Table 6-1 minimum conductor spacing (external coated B4 vs uncoated B2)."""
    v = abs(peak_voltage_v)
    if v <= 30:
        return 0.05 if coated else 0.10
    if v <= 100:
        return 0.13 if coated else 0.60
    if v <= 150:
        return 0.40 if coated else 0.60
    if v <= 300:
        return 0.40 if coated else 1.25
    if v <= 500:
        return 0.80 if coated else 2.50
    return 0.80 + 0.00305 * (v - 500.0)


def _pad_polygon(p: dict[str, Any], margin: float = 0.0) -> Any:
    """Accurate geometric pad representation (rectangle/circle/oval instead of circle-only)."""
    x, y = p["x_mm"], p["y_mm"]
    hw = max(p["w_mm"] / 2.0, 0.05) + margin
    hh = max(p["h_mm"] / 2.0, 0.05) + margin
    if p.get("shape") == "circle":
        return Point(x, y).buffer(max(hw, hh))
    return box(x - hw, y - hh, x + hw, y + hh)


def _zone_geometry(z: dict[str, Any]) -> Any | None:
    """Prefer actual KiCad filled copper polygons (with holes!) over raw zone outline."""
    polys = []
    if z.get("filled_polygons_mm"):
        for fp in z["filled_polygons_mm"]:
            ext = fp.get("exterior", [])
            if len(ext) >= 3:
                holes = [h for h in fp.get("holes", []) if len(h) >= 3]
                poly = Polygon(ext, holes)
                if not poly.is_valid:
                    poly = poly.buffer(0)
                if not poly.is_empty and poly.area > 0:
                    polys.append(poly)
    if not polys and len(z.get("outline_mm", [])) >= 3:
        poly = Polygon(z["outline_mm"])
        if not poly.is_valid:
            poly = poly.buffer(0)
        if not poly.is_empty and poly.area > 0:
            polys.append(poly)
    return unary_union(polys) if polys else None


def _check_closed_outline(geom: dict[str, Any]) -> bool:
    """Verify Edge.Cuts forms a genuinely closed board outline with positive area."""
    if geom.get("area_cm2", 0.0) <= 0.0:
        return False
    prims = geom.get("edge_cuts_primitives", [])
    if not prims:
        return False
    # If any single closed primitive (rect, circle, polygon) exists, outline is closed
    if any(p.get("is_closed") for p in prims):
        return True
    # Otherwise verify open line/arc segments form a closed cycle (every endpoint vertex has degree >= 2)
    G = nx.Graph()
    def snap(x: float, y: float) -> tuple[int, int]:
        return (round(x * 20), round(y * 20))  # 0.05 mm snap tolerance
    seg_count = 0
    for p in prims:
        if "x1" in p and "x2" in p:
            u = snap(p["x1"], p["y1"])
            v = snap(p["x2"], p["y2"])
            if u != v:
                G.add_edge(u, v)
                seg_count += 1
    if seg_count < 3 or G.number_of_nodes() < 3:
        return False
    # Check at least one closed cycle exists and all endpoints in largest component are closed
    largest = max(nx.connected_components(G), key=len)
    sub = G.subgraph(largest)
    return len(largest) >= 3 and all(deg >= 2 for _, deg in sub.degree())


def _check_reference_netlist_parity(geom: dict[str, Any], ref_manifest: dict[str, Any]) -> list[AttributionFinding]:
    """P0-2 FIX: Enforce immutable footprint, pad, and net-membership parity against task ground truth."""
    findings: list[AttributionFinding] = []
    actual_fp_pads: dict[str, dict[str, str]] = {}
    for fp in geom["footprints"]:
        actual_fp_pads.setdefault(fp["ref"], {})
    for p in geom["pads"]:
        actual_fp_pads.setdefault(p["ref"], {})[str(p["pad"])] = str(p["net_name"])

    ref_fp_pads = ref_manifest.get("footprint_pad_nets", {})
    for ref, expected_pads in ref_fp_pads.items():
        if ref not in actual_fp_pads:
            findings.append(AttributionFinding(
                "L1", "L1_REF_NETLIST_TAMPERED", "FAIL", ref, "missing_footprint", ref, "ref",
                f"Required footprint '{ref}' from immutable task manifest was deleted from submission.",
            ))
            continue
        for pad_num, exp_net in expected_pads.items():
            if pad_num not in actual_fp_pads[ref]:
                findings.append(AttributionFinding(
                    "L1", "L1_REF_NETLIST_TAMPERED", "FAIL", exp_net or ref, f"missing_pad_{ref}.{pad_num}", exp_net, "pad",
                    f"Required pad '{ref}.{pad_num}' (net '{exp_net}') was deleted from submission.",
                ))
            elif actual_fp_pads[ref][pad_num] != exp_net:
                findings.append(AttributionFinding(
                    "L1", "L1_REF_NETLIST_TAMPERED", "FAIL", exp_net or ref,
                    actual_fp_pads[ref][pad_num], exp_net, "net_name",
                    f"Pad '{ref}.{pad_num}' net altered from '{exp_net}' to '{actual_fp_pads[ref][pad_num]}'.",
                ))

    actual_nets = {p["net_name"] for p in geom["pads"] if p["net_name"]}
    for rn in ref_manifest.get("routable_nets", []):
        if rn not in actual_nets:
            findings.append(AttributionFinding(
                "L1", "L1_REF_NETLIST_TAMPERED", "FAIL", rn, "missing_net", rn, "net",
                f"Required routable net '{rn}' from immutable task manifest is missing from submission.",
            ))
    return findings


def _check_python_geometry_shorts(tracks: list[dict[str, Any]]) -> list[AttributionFinding]:
    """Independent Python/Shapely geometric cross-net short detector on same copper layer."""
    findings: list[AttributionFinding] = []
    by_layer: dict[str, list[tuple[int, str, Any, tuple[float, float]]]] = {}
    for tr in tracks:
        if tr["length_mm"] <= 0:
            continue
        geom = LineString([(tr["x1"], tr["y1"]), (tr["x2"], tr["y2"])]).buffer(max(tr["width_mm"] / 2.0 - 0.005, 0.001), cap_style=1)
        by_layer.setdefault(tr["layer"], []).append((tr["net_code"], tr["net_name"], geom, ((tr["x1"] + tr["x2"]) / 2, (tr["y1"] + tr["y2"]) / 2)))

    short_count = 0
    for layer, items in by_layer.items():
        n = len(items)
        for i in range(n):
            nc1, nn1, g1, pos1 = items[i]
            b1 = g1.bounds
            for j in range(i + 1, n):
                nc2, nn2, g2, _ = items[j]
                if nc1 == nc2:
                    continue
                b2 = g2.bounds
                if b1[2] < b2[0] or b2[2] < b1[0] or b1[3] < b2[1] or b2[3] < b1[1]:
                    continue
                if g1.intersects(g2):
                    short_count += 1
                    if short_count <= 10:
                        findings.append(AttributionFinding(
                            "L1", "L1_GEOM_CROSS_NET_SHORT", "FAIL", f"{nn1}<->{nn2}", 0.0, ">0.0", "mm",
                            f"Direct copper overlap between net '{nn1}' and '{nn2}' on layer {layer}.",
                            location_mm=[round(pos1[0], 3), round(pos1[1], 3)],
                        ))
    return findings


def _check_python_connectivity(geom: dict[str, Any]) -> list[AttributionFinding]:
    """Independent graph-based connectivity verifier using accurate pad boxes, tracks, vias, and filled zones."""
    findings: list[AttributionFinding] = []
    pads_by_net: dict[int, list[dict[str, Any]]] = {}
    for p in geom["pads"]:
        if p["net_code"] > 0:
            pads_by_net.setdefault(p["net_code"], []).append(p)

    tracks_by_net: dict[int, list[dict[str, Any]]] = {}
    for tr in geom["tracks"]:
        if tr["net_code"] > 0:
            tracks_by_net.setdefault(tr["net_code"], []).append(tr)

    vias_by_net: dict[int, list[dict[str, Any]]] = {}
    for v in geom["vias"]:
        if v["net_code"] > 0:
            vias_by_net.setdefault(v["net_code"], []).append(v)

    zones_by_net: dict[int, list[tuple[set[str], Any]]] = {}
    for z in geom["zones"]:
        if not z["is_keepout"] and z["net_code"] > 0:
            zg = _zone_geometry(z)
            if zg is not None:
                zones_by_net.setdefault(z["net_code"], []).append((set(z["layers"]), zg))

    for nc, net_pads in pads_by_net.items():
        if len(net_pads) < 2:
            continue
        net_name = net_pads[0]["net_name"]
        G = nx.Graph()
        nodes: list[tuple[str, set[str], Any]] = []
        for idx, p in enumerate(net_pads):
            nid = f"pad_{idx}"
            G.add_node(nid)
            nodes.append((nid, set(p["layer_set"]), _pad_polygon(p, margin=0.05)))
        for idx, tr in enumerate(tracks_by_net.get(nc, [])):
            nid = f"tr_{idx}"
            G.add_node(nid)
            g = LineString([(tr["x1"], tr["y1"]), (tr["x2"], tr["y2"])]).buffer(max(tr["width_mm"] / 2.0, 0.05) + 0.03)
            nodes.append((nid, {tr["layer"]}, g))
        for idx, v in enumerate(vias_by_net.get(nc, [])):
            nid = f"via_{idx}"
            G.add_node(nid)
            all_layers = {"F.Cu", "B.Cu", "In1.Cu", "In2.Cu", "In3.Cu", "In4.Cu", "In5.Cu", "In6.Cu"}
            nodes.append((nid, all_layers, Point(v["x_mm"], v["y_mm"]).buffer(max(v["diameter_mm"] / 2.0, 0.15) + 0.05)))
        for idx, (zlayers, zpoly) in enumerate(zones_by_net.get(nc, [])):
            nid = f"zone_{idx}"
            G.add_node(nid)
            nodes.append((nid, zlayers, zpoly))

        for i in range(len(nodes)):
            id1, l1, g1 = nodes[i]
            b1 = g1.bounds
            for j in range(i + 1, len(nodes)):
                id2, l2, g2 = nodes[j]
                if not (l1 & l2):
                    continue
                b2 = g2.bounds
                if b1[2] < b2[0] or b2[2] < b1[0] or b1[3] < b2[1] or b2[3] < b1[1]:
                    continue
                if g1.intersects(g2):
                    G.add_edge(id1, id2)

        pad_nodes = [f"pad_{i}" for i in range(len(net_pads))]
        comps = [c for c in nx.connected_components(G) if any(x in c for x in pad_nodes)]
        if len(comps) > 1:
            findings.append(AttributionFinding(
                "L1", "L1_NET_DISCONNECTED", "FAIL", net_name, len(comps), 1, "connected_components",
                f"Net '{net_name}' pads split into {len(comps)} disconnected islands in independent Python graph check.",
            ))
    return findings


def _compute_kcl_effective_resistance_ohm(
    trs: list[dict[str, Any]],
    vias: list[dict[str, Any]],
    net_pads: list[dict[str, Any]],
    t_mm: float,
    source_ref: str | None = None,
    load_ref: str | None = None,
) -> float:
    """Compute DC effective resistance (Ohms) via KCL nodal conductance (handles parallel branches properly)."""
    if not trs:
        return float("inf")

    def snap(x: float, y: float, layer: str) -> tuple[int, int, str]:
        return (round(x * 10), round(y * 10), layer)  # 0.1 mm merge grid

    # Build conductance graph: nodes are (x_snap, y_snap, layer)
    G = nx.Graph()
    for tr in trs:
        if tr["length_mm"] <= 1e-4 or tr["width_mm"] <= 1e-4:
            continue
        u = snap(tr["x1"], tr["y1"], tr["layer"])
        v = snap(tr["x2"], tr["y2"], tr["layer"])
        if u == v:
            continue
        r = COPPER_RHO_OHM_MM * tr["length_mm"] / (tr["width_mm"] * t_mm)
        g_cond = 1.0 / max(r, 1e-9)
        if G.has_edge(u, v):
            G[u][v]["g"] += g_cond  # Parallel conductance adds!
        else:
            G.add_edge(u, v, g=g_cond)

    # Connect vias across copper layers (~1 mOhm per via barrel)
    layers_present = {tr["layer"] for tr in trs}
    for v in vias:
        vnodes = [snap(v["x_mm"], v["y_mm"], ly) for ly in layers_present]
        for i in range(len(vnodes) - 1):
            G.add_edge(vnodes[i], vnodes[i + 1], g=1000.0)

    if G.number_of_nodes() < 2:
        return 0.0

    # Map pads to nearest graph node on matching layer
    all_nodes = list(G.nodes())
    def nearest_node(p: dict[str, Any]) -> Any:
        best, best_d = None, float("inf")
        pset = set(p["layer_set"])
        for nd in all_nodes:
            if nd[2] not in pset:
                continue
            d = math.hypot(nd[0] / 10.0 - p["x_mm"], nd[1] / 10.0 - p["y_mm"])
            if d < best_d:
                best_d, best = d, nd
        return best

    pad_nodes = [(p["ref"], nearest_node(p)) for p in net_pads]
    pad_nodes = [(r, nd) for r, nd in pad_nodes if nd is not None]
    if len(pad_nodes) < 2:
        return sum(COPPER_RHO_OHM_MM * t["length_mm"] / max(t["width_mm"] * t_mm, 1e-6) for t in trs)

    def r_between(n_src: Any, n_dst: Any) -> float:
        if n_src == n_dst or not nx.has_path(G, n_src, n_dst):
            return 0.0 if n_src == n_dst else float("inf")
        comp = list(nx.node_connected_component(G, n_src))
        idx = {nd: i for i, nd in enumerate(comp)}
        m = len(comp)
        L = np.zeros((m, m), dtype=float)
        for u, v, data in G.subgraph(comp).edges(data=True):
            iu, iv = idx[u], idx[v]
            g = data["g"]
            L[iu, iu] += g
            L[iv, iv] += g
            L[iu, iv] -= g
            L[iv, iu] -= g
        # Ground n_dst (remove row/col of n_dst) and inject 1A at n_src
        dst_i = idx[n_dst]
        keep = [i for i in range(m) if i != dst_i]
        L_red = L[np.ix_(keep, keep)]
        rhs = np.zeros(len(keep), dtype=float)
        src_pos = keep.index(idx[n_src])
        rhs[src_pos] = 1.0
        try:
            v_sol = np.linalg.solve(L_red, rhs)
            return float(max(0.0, v_sol[src_pos]))
        except np.linalg.LinAlgError:
            return float("inf")

    if source_ref and load_ref:
        srcs = [nd for r, nd in pad_nodes if r == source_ref]
        dsts = [nd for r, nd in pad_nodes if r == load_ref]
        if srcs and dsts:
            return r_between(srcs[0], dsts[0])

    # Default: worst-case (maximum) two-terminal effective resistance among pads on the net
    worst_r = 0.0
    for i in range(len(pad_nodes)):
        for j in range(i + 1, len(pad_nodes)):
            r_ij = r_between(pad_nodes[i][1], pad_nodes[j][1])
            if r_ij < float("inf") and r_ij > worst_r:
                worst_r = r_ij
    return worst_r


def _evaluate_layer3_electrical(geom: dict[str, Any], spec: dict[str, Any] | None) -> tuple[str, list[AttributionFinding], dict[str, Any]]:
    """Evaluate Layer 3 Electrical Physics Proxy Checks (Fail-Closed & Geometry-Invariant)."""
    findings: list[AttributionFinding] = []
    if not spec:
        findings.append(AttributionFinding(
            "L3", "L3_SPEC_MISSING", "INDETERMINATE", "*", "no_electrical_spec", "spec_required", "enum",
            "Board lacks electrical specification (current/edge-rate/stackup/voltage); L3 electrical correctness is INDETERMINATE (reported as interval).",
        ))
        return "INDETERMINATE", findings, {"decidable_checks": 0, "failed_checks": 0, "indeterminate_checks": 1}

    stackup = spec.get("stackup", {})
    copper_oz = float(stackup.get("copper_oz", 1.0))
    er = float(stackup.get("er", 4.4))
    h_mm = float(stackup.get("dielectric_h_mm", 0.20))
    ref_layer = stackup.get("ref_plane_layer", "In1.Cu" if geom["copper_layers"] >= 4 else "B.Cu")
    ref_net = stackup.get("ref_plane_net", "GND")
    t_mm = copper_oz * OZ_TO_MM

    tracks_by_net: dict[str, list[dict[str, Any]]] = {}
    for tr in geom["tracks"]:
        tracks_by_net.setdefault(tr["net_name"], []).append(tr)
    vias_by_net: dict[str, list[dict[str, Any]]] = {}
    for v in geom["vias"]:
        vias_by_net.setdefault(v["net_name"], []).append(v)
    pads_by_net: dict[str, list[dict[str, Any]]] = {}
    for p in geom["pads"]:
        if p["net_name"]:
            pads_by_net.setdefault(p["net_name"], []).append(p)

    # Effective reference plane geometry from actual filled copper polygons minus keepouts/slots
    ref_polys: list[Any] = []
    keepout_polys: list[Any] = []
    for z in geom["zones"]:
        zg = _zone_geometry(z)
        if zg is None:
            continue
        if z["is_keepout"] and (ref_layer in z["layers"] or not z["layers"]):
            keepout_polys.append(zg)
        elif (not z["is_keepout"]) and z["net_name"] == ref_net and (ref_layer in z["layers"]):
            ref_polys.append(zg)
    for split_box in stackup.get("plane_split_slots_mm", []):
        x1, y1, x2, y2 = split_box
        keepout_polys.append(box(x1, y1, x2, y2))

    ref_plane_geom = unary_union(ref_polys) if ref_polys else None
    if ref_plane_geom is not None and keepout_polys:
        ref_plane_geom = ref_plane_geom.difference(unary_union(keepout_polys))

    decidable = 0
    failed = 0
    metrics: dict[str, Any] = {"ampacity": [], "impedance": [], "return_path": [], "decoupling": [], "hv_clearance": [], "crosstalk": []}

    # --- E1: IPC-2221 Ampacity Proxy & KCL Nodal IR Drop ---
    for pspec in spec.get("power_nets", []):
        net = pspec["net"]
        i_amps = float(pspec["current_a"])
        max_dt = float(pspec.get("max_delta_t_c", 10.0))
        max_ir_v = float(pspec.get("max_ir_drop_v", 0.15))
        trs = tracks_by_net.get(net, [])
        npads = pads_by_net.get(net, [])
        decidable += 1

        if not npads:
            failed += 1
            findings.append(AttributionFinding("L3", "E1_POWER_NET_MISSING", "FAIL", net, "missing_net", net, "net", f"Declared power net '{net}' is missing from board pads (fail-closed)."))
            continue

        if not trs:
            has_zone = any((not z["is_keepout"]) and z["net_name"] == net for z in geom["zones"])
            if has_zone:
                findings.append(AttributionFinding("L3", "E1_AMPACITY_IPC2221_PROXY", "PASS", net, "copper_pour", i_amps, "A", f"Power net '{net}' carried on copper pour plane."))
                continue
            failed += 1
            findings.append(AttributionFinding("L3", "E1_AMPACITY_IPC2221_PROXY", "FAIL", net, 0.0, i_amps, "A", f"Power net '{net}' ({i_amps}A) has no copper tracks or pour."))
            continue

        min_w = min(t["width_mm"] for t in trs)
        internal = any(t["layer"].startswith("In") for t in trs)
        i_cap = round(ipc2221_max_current_a(min_w, copper_oz=copper_oz, delta_t_c=max_dt, internal=internal), 3)
        r_eff = _compute_kcl_effective_resistance_ohm(
            trs, vias_by_net.get(net, []), npads, t_mm,
            source_ref=pspec.get("source_ref"), load_ref=pspec.get("load_ref"),
        )
        ir_drop = round(i_amps * r_eff, 4) if r_eff < float("inf") else 999.0

        metrics["ampacity"].append({
            "net": net, "required_a": i_amps, "min_width_mm": min_w, "copper_oz": copper_oz,
            "capacity_a_ipc2221_proxy": i_cap, "kcl_r_eff_ohm": round(r_eff, 4), "ir_drop_v": ir_drop,
        })

        if i_cap < i_amps:
            failed += 1
            findings.append(AttributionFinding(
                "L3", "E1_AMPACITY_IPC2221_PROXY", "FAIL", net, i_cap, i_amps, "A",
                f"IPC-2221 ampacity proxy violation on '{net}': min width {min_w} mm ({copper_oz} oz) supports {i_cap} A (ΔT≤{max_dt}°C) < required {i_amps} A.",
                location_mm=[trs[0]["x1"], trs[0]["y1"]],
            ))
        else:
            findings.append(AttributionFinding("L3", "E1_AMPACITY_IPC2221_PROXY", "PASS", net, i_cap, i_amps, "A", f"Net '{net}' IPC-2221 proxy ampacity {i_cap} A >= {i_amps} A."))

        decidable += 1
        if ir_drop > max_ir_v:
            failed += 1
            findings.append(AttributionFinding(
                "L3", "E1_IR_DROP", "FAIL", net, ir_drop, max_ir_v, "V",
                f"KCL nodal DC IR drop violation on '{net}': {ir_drop} V > budget {max_ir_v} V (R_eff={r_eff:.4f} Ω at {i_amps} A).",
            ))
        else:
            findings.append(AttributionFinding("L3", "E1_IR_DROP", "PASS", net, ir_drop, max_ir_v, "V", f"Net '{net}' KCL IR drop {ir_drop} V <= {max_ir_v} V."))

    # --- E2 & E3: Geometry-Invariant Return-Path Continuity + Controlled Impedance ---
    for hspec in spec.get("high_speed_nets", []):
        net = hspec["net"]
        edge_ns = float(hspec.get("edge_rate_ns", 1.0))
        target_z0 = hspec.get("target_z0_ohm")
        z0_tol_pct = float(hspec.get("z0_tolerance_pct", 15.0))
        require_ref = bool(hspec.get("require_solid_ref_plane", edge_ns <= 2.0))
        trs = tracks_by_net.get(net, [])
        npads = pads_by_net.get(net, [])

        if not npads or not trs:
            decidable += 1
            failed += 1
            findings.append(AttributionFinding("L3", "E2_HS_NET_MISSING", "FAIL", net, 0, ">=1", "segments", f"Declared high-speed net '{net}' is missing or unrouted (fail-closed)."))
            continue

        # P0-3 FIX: Geometry-invariant return-path continuity via unary_union / linemerge (zero per-segment threshold!)
        if require_ref:
            decidable += 1
            seg_lines = [LineString([(tr["x1"], tr["y1"]), (tr["x2"], tr["y2"])]) for tr in trs if tr["length_mm"] > 0]
            merged = unary_union(seg_lines)
            total_l = float(merged.length)
            if ref_plane_geom is None or ref_plane_geom.is_empty:
                uncovered_l = total_l
            else:
                uncovered_geom = merged.difference(ref_plane_geom)
                uncovered_l = float(uncovered_geom.length)
            coverage_pct = round(100.0 * max(0.0, total_l - uncovered_l) / max(total_l, 1e-6), 2)
            metrics["return_path"].append({
                "net": net, "edge_rate_ns": edge_ns, "ref_layer": ref_layer,
                "total_merged_length_mm": round(total_l, 3),
                "uncovered_mm": round(uncovered_l, 3),
                "coverage_pct": coverage_pct,
            })
            if uncovered_l > 0.5:
                failed += 1
                findings.append(AttributionFinding(
                    "L3", "E2_RETURN_PATH_SPLIT", "FAIL", net, round(uncovered_l, 3), 0.5, "mm_unreferenced",
                    f"High-speed net '{net}' (edge {edge_ns} ns) has {uncovered_l:.3f} mm (geometry-merged) without solid {ref_net} reference plane on {ref_layer} (coverage {coverage_pct}%).",
                ))
            else:
                findings.append(AttributionFinding("L3", "E2_RETURN_PATH_SPLIT", "PASS", net, coverage_pct, ">=95%", "%", f"Net '{net}' return path coverage {coverage_pct}% over {ref_net} ({ref_layer})."))

        # E3: Characteristic Impedance Z0 from stackup (h_mm, er, trace width)
        if target_z0 is not None:
            decidable += 1
            worst_dev_pct = 0.0
            worst_z0 = 0.0
            worst_w = 0.0
            for tr in trs:
                z0 = stripline_z0_ohm(tr["width_mm"], b_mm=2.0 * h_mm, er=er, t_mm=t_mm) if tr["layer"].startswith("In") else microstrip_z0_ohm(tr["width_mm"], h_mm=h_mm, er=er, t_mm=t_mm)
                dev = abs(z0 - float(target_z0)) / float(target_z0) * 100.0
                if dev >= worst_dev_pct:
                    worst_dev_pct = round(dev, 2)
                    worst_z0 = z0
                    worst_w = tr["width_mm"]
            metrics["impedance"].append({"net": net, "target_z0_ohm": target_z0, "computed_z0_ohm": worst_z0, "width_mm": worst_w, "h_mm": h_mm, "er": er, "deviation_pct": worst_dev_pct})
            if worst_dev_pct > z0_tol_pct:
                failed += 1
                findings.append(AttributionFinding(
                    "L3", "E3_IMPEDANCE_MISMATCH", "FAIL", net, worst_z0, f"{target_z0}±{z0_tol_pct}%", "Ohm",
                    f"Impedance mismatch on '{net}': width {worst_w} mm on H={h_mm} mm (εr={er}) yields Z0={worst_z0} Ω ({worst_dev_pct}% off target {target_z0} Ω).",
                ))
            else:
                findings.append(AttributionFinding("L3", "E3_IMPEDANCE_MISMATCH", "PASS", net, worst_z0, f"{target_z0}±{z0_tol_pct}%", "Ohm", f"Net '{net}' Z0={worst_z0} Ω within {z0_tol_pct}% of {target_z0} Ω."))

    # --- E4: Pad-to-Pad Decoupling Loop Distance ---
    pads_by_ref: dict[str, list[dict[str, Any]]] = {}
    for p in geom["pads"]:
        pads_by_ref.setdefault(p["ref"], []).append(p)

    for dspec in spec.get("decoupling_checks", []):
        ic_ref = dspec["ic_ref"]
        cap_ref = dspec["cap_ref"]
        pwr_net = dspec.get("power_net")
        gnd_net = dspec.get("gnd_net", ref_net)
        max_dist = float(dspec.get("max_distance_mm", 8.0))
        decidable += 1
        ic_pads = pads_by_ref.get(ic_ref, [])
        cap_pads = pads_by_ref.get(cap_ref, [])
        if not ic_pads or not cap_pads:
            failed += 1
            findings.append(AttributionFinding("L3", "E4_DECOUPLING_MISSING", "FAIL", f"{ic_ref}/{cap_ref}", "missing", max_dist, "mm", f"Required decoupling pair ({ic_ref}, {cap_ref}) missing from board (fail-closed)."))
            continue

        # Measure actual power-pad to power-pad distance (plus GND pad loop if both present)
        if pwr_net:
            ic_p = [p for p in ic_pads if p["net_name"] == pwr_net]
            cap_p = [p for p in cap_pads if p["net_name"] == pwr_net]
        else:
            # Find shared non-GND power net between IC and cap
            cap_nets = {p["net_name"] for p in cap_pads if p["net_name"] and p["net_name"] != gnd_net}
            ic_p = [p for p in ic_pads if p["net_name"] in cap_nets]
            cap_p = [p for p in cap_pads if p["net_name"] in cap_nets]

        if not ic_p or not cap_p:
            failed += 1
            findings.append(AttributionFinding("L3", "E4_DECOUPLING_NET_MISSING", "FAIL", f"{ic_ref}/{cap_ref}", "no_shared_power_pad", max_dist, "mm", f"Decoupling cap {cap_ref} shares no power-net pad with {ic_ref} (fail-closed)."))
            continue

        pwr_dist = min(math.hypot(a["x_mm"] - b["x_mm"], a["y_mm"] - b["y_mm"]) for a in ic_p for b in cap_p)
        ic_g = [p for p in ic_pads if p["net_name"] == gnd_net]
        cap_g = [p for p in cap_pads if p["net_name"] == gnd_net]
        gnd_dist = min((math.hypot(a["x_mm"] - b["x_mm"], a["y_mm"] - b["y_mm"]) for a in ic_g for b in cap_g), default=None)
        dist = round(pwr_dist, 3)
        metrics["decoupling"].append({"ic_ref": ic_ref, "cap_ref": cap_ref, "power_pad_distance_mm": dist, "gnd_pad_distance_mm": round(gnd_dist, 3) if gnd_dist is not None else None, "max_distance_mm": max_dist})
        if dist > max_dist:
            failed += 1
            findings.append(AttributionFinding("L3", "E4_DECOUPLING_DISTANCE", "FAIL", f"{ic_ref}/{cap_ref}", dist, max_dist, "mm", f"Decoupling cap {cap_ref} power pad is {dist} mm from {ic_ref} power pad (limit {max_dist} mm)."))
        else:
            findings.append(AttributionFinding("L3", "E4_DECOUPLING_DISTANCE", "PASS", f"{ic_ref}/{cap_ref}", dist, max_dist, "mm", f"Decoupling pad-to-pad distance {dist} mm <= {max_dist} mm."))

    # --- E5a: High-Voltage Clearance (IPC-2221B, Fail-Closed on Missing Nets) ---
    for hv in spec.get("hv_clearance_checks", []):
        net_a = hv["net_a"]
        net_b = hv["net_b"]
        v_peak = float(hv["peak_voltage_v"])
        coated = bool(hv.get("coated", True))
        req_clr = float(hv.get("min_clearance_mm", ipc2221_min_clearance_mm(v_peak, coated=coated)))
        decidable += 1

        pa = pads_by_net.get(net_a, [])
        pb = pads_by_net.get(net_b, [])
        trs_a = tracks_by_net.get(net_a, [])
        trs_b = tracks_by_net.get(net_b, [])
        # P0-2 FIX: Fail CLOSED if either declared net is absent from board!
        if (not pa and not trs_a) or (not pb and not trs_b):
            failed += 1
            findings.append(AttributionFinding("L3", "E5_HV_NET_MISSING", "FAIL", f"{net_a}<->{net_b}", "missing_net", req_clr, "mm", f"Declared HV clearance net pair ({net_a}, {net_b}) missing from board (fail-closed)."))
            continue

        # Build per-layer copper polygons for both nets (tracks + pads)
        layers_a: dict[str, list[Any]] = {}
        layers_b: dict[str, list[Any]] = {}
        for ta in trs_a:
            layers_a.setdefault(ta["layer"], []).append(LineString([(ta["x1"], ta["y1"]), (ta["x2"], ta["y2"])]).buffer(ta["width_mm"] / 2.0))
        for p in pa:
            pg = _pad_polygon(p)
            for ly in p["layer_set"]:
                layers_a.setdefault(ly, []).append(pg)
        for tb in trs_b:
            layers_b.setdefault(tb["layer"], []).append(LineString([(tb["x1"], tb["y1"]), (tb["x2"], tb["y2"])]).buffer(tb["width_mm"] / 2.0))
        for p in pb:
            pg = _pad_polygon(p)
            for ly in p["layer_set"]:
                layers_b.setdefault(ly, []).append(pg)

        min_gap = float("inf")
        for ly in set(layers_a.keys()) & set(layers_b.keys()):
            ga = unary_union(layers_a[ly])
            gb = unary_union(layers_b[ly])
            d = float(ga.distance(gb))
            if d < min_gap:
                min_gap = d
        min_gap_val = round(min_gap, 4) if min_gap < float("inf") else 999.0
        metrics["hv_clearance"].append({"pair": f"{net_a}<->{net_b}", "peak_voltage_v": v_peak, "min_gap_mm": min_gap_val, "required_mm": req_clr})
        if min_gap_val < req_clr:
            failed += 1
            findings.append(AttributionFinding("L3", "E5_HV_CLEARANCE_IPC2221", "FAIL", f"{net_a}<->{net_b}", min_gap_val, req_clr, "mm", f"HV clearance violation ({v_peak}V): min spacing {min_gap_val} mm < IPC-2221B {req_clr} mm."))
        else:
            findings.append(AttributionFinding("L3", "E5_HV_CLEARANCE_IPC2221", "PASS", f"{net_a}<->{net_b}", min_gap_val, req_clr, "mm", f"HV clearance {min_gap_val} mm >= {req_clr} mm."))

    # --- E5b: Edge-Rate-Dependent Crosstalk NEXT Proxy (Fail-Closed & Subdivision-Invariant) ---
    for xt in spec.get("crosstalk_pairs", []):
        agg = xt["aggressor"]
        vic = xt["victim"]
        edge_ns = float(xt.get("edge_rate_ns", 1.0))
        max_next_pct = float(xt.get("max_next_pct", 5.0))
        min_spacing_mm = float(xt.get("min_spacing_mm", 3.0 * h_mm))
        decidable += 1

        trs_a = tracks_by_net.get(agg, [])
        trs_b = tracks_by_net.get(vic, [])
        # P0-2 FIX: Fail CLOSED if aggressor or victim net is missing or unrouted!
        if not pads_by_net.get(agg) or not pads_by_net.get(vic) or not trs_a or not trs_b:
            failed += 1
            findings.append(AttributionFinding("L3", "E5_CROSSTALK_NET_MISSING", "FAIL", f"{agg}<->{vic}", "missing_net", f"<={max_next_pct}%", "%", f"Declared crosstalk net pair ({agg}, {vic}) missing or unrouted (fail-closed)."))
            continue

        # Merge net traces per layer so coupled length & clearance are invariant to segment subdivision!
        l_sat_mm = max(0.5 * FR4_PROP_VEL_MM_PER_NS * edge_ns, 1e-3)
        coupled_len = 0.0
        min_center_d = float("inf")
        min_edge_sep = float("inf")
        avg_w = (sum(t["width_mm"] for t in trs_a) / len(trs_a) + sum(t["width_mm"] for t in trs_b) / len(trs_b)) / 2.0

        layers_shared = {t["layer"] for t in trs_a} & {t["layer"] for t in trs_b}
        for ly in layers_shared:
            la_merged = unary_union([LineString([(t["x1"], t["y1"]), (t["x2"], t["y2"])]) for t in trs_a if t["layer"] == ly and t["length_mm"] > 0])
            lb_merged = unary_union([LineString([(t["x1"], t["y1"]), (t["x2"], t["y2"])]) for t in trs_b if t["layer"] == ly and t["length_mm"] > 0])
            wa = max(t["width_mm"] for t in trs_a if t["layer"] == ly)
            wb = max(t["width_mm"] for t in trs_b if t["layer"] == ly)
            cd = float(la_merged.distance(lb_merged))
            ed = max(0.0, cd - (wa + wb) / 2.0)
            min_center_d = min(min_center_d, cd)
            min_edge_sep = min(min_edge_sep, ed)
            # Coupled length where edge separation < min_spacing_mm (center dist < min_spacing + (wa+wb)/2)
            thresh_center = min_spacing_mm + (wa + wb) / 2.0
            coupled_len += float(la_merged.intersection(lb_merged.buffer(thresh_center)).length)

        coupled_len = round(coupled_len, 3)
        min_edge_val = round(min_edge_sep, 3) if min_edge_sep < float("inf") else 999.0
        d_eff = max(min_center_d, avg_w) if min_center_d < float("inf") else 999.0
        # Standard microstrip backward crosstalk upper-bound proxy: NEXT = (1 / (1 + (D/H)^2)) * min(1, L_coupled / L_sat)
        kb_sat = 1.0 / (1.0 + (d_eff / max(h_mm, 1e-3)) ** 2)
        length_factor = min(1.0, coupled_len / l_sat_mm) if coupled_len > 0 else 0.0
        next_pct = round(100.0 * kb_sat * length_factor, 3)

        metrics["crosstalk"].append({
            "pair": f"{agg}<->{vic}", "edge_rate_ns": edge_ns, "l_sat_mm": round(l_sat_mm, 2),
            "coupled_mm": coupled_len, "min_edge_sep_mm": min_edge_val, "d_over_h": round(d_eff / max(h_mm, 1e-3), 3),
            "next_proxy_pct": next_pct, "max_next_pct": max_next_pct,
        })
        if next_pct > max_next_pct:
            failed += 1
            findings.append(AttributionFinding(
                "L3", "E5_CROSSTALK_NEXT_PROXY", "FAIL", f"{agg}<->{vic}", next_pct, max_next_pct, "%",
                f"Edge-rate crosstalk violation (t_r={edge_ns}ns, L_sat={l_sat_mm:.1f}mm): '{agg}'<->'{vic}' coupled {coupled_len} mm at {min_edge_val} mm gap -> NEXT proxy {next_pct}% > {max_next_pct}%.",
            ))
        else:
            findings.append(AttributionFinding(
                "L3", "E5_CROSSTALK_NEXT_PROXY", "PASS", f"{agg}<->{vic}", next_pct, max_next_pct, "%",
                f"Crosstalk NEXT proxy {next_pct}% <= {max_next_pct}% (t_r={edge_ns}ns, coupled {coupled_len} mm).",
            ))

    if decidable == 0:
        return "INDETERMINATE", findings, {"decidable_checks": 0, "failed_checks": 0, "indeterminate_checks": 1}

    return ("PASS" if failed == 0 else "FAIL"), findings, {
        "decidable_checks": decidable,
        "failed_checks": failed,
        "indeterminate_checks": 0,
        "details": metrics,
    }


def evaluate_board(
    pcb_path: Path,
    task_id: str,
    task_version: str = "task-v0.2.0",
    electrical_spec: dict[str, Any] | None = None,
    reference_manifest: dict[str, Any] | None = None,
    fab_min_track_mm: float = 0.127,
    fab_min_drill_mm: float = 0.25,
) -> dict[str, Any]:
    """Run full 4-layer Electrical Judge v0.2 with separate gate reporting & immutable netlist parity."""
    pcb_path = pcb_path.resolve()
    findings: list[AttributionFinding] = []

    geom = inspect_board_pcbnew(pcb_path)
    if not geom.get("load_ok"):
        findings.append(AttributionFinding("L1", "L1_KICAD_LOAD_FAIL", "FAIL", "*", "error", "load_ok", "bool", str(geom.get("error"))))
        return {
            "bench_version": BENCH_VERSION,
            "schema_version": SCHEMA_VERSION,
            "judge_version": JUDGE_VERSION,
            "kicad_version": KICAD_VERSION_PIN,
            "verification_status": VERIFICATION_STATUS,
            "task_id": task_id,
            "task_version": task_version,
            "board_path": _rel_path(pcb_path),
            "gates": {
                "kicad_raw_drc_passed": False,
                "l1_integrity_passed": False,
                "l2_fab_rules_passed": False,
                "l3_electrical_proxy": "SKIPPED",
                "l4_hardware_spot_check": "NOT_EXECUTED_IN_V0_SIM_ONLY",
            },
            "layers": {"L1_integrity": "FAIL", "L2_factory_drc": "SKIPPED", "L3_electrical_proxy": "SKIPPED", "L4_hardware_spot_check": "NOT_EXECUTED_IN_V0_SIM_ONLY"},
            "drc_passed": False,
            "electrical_passed": False,
            "joint_passed": False,
            "efdp_case": False,
            "findings": [asdict(f) for f in findings],
        }

    # --- L1: Integrity, Closed Outline, Immutable Netlist Parity & Independent Topology ---
    l1_fail = False
    if geom["copper_layers"] > MAX_MAIN_LEADERBOARD_LAYERS:
        l1_fail = True
        findings.append(AttributionFinding("L1", "L1_EXCEEDS_MAX_LAYERS", "FAIL", "*", geom["copper_layers"], MAX_MAIN_LEADERBOARD_LAYERS, "layers", f"Copper layers {geom['copper_layers']} exceeds main leaderboard cap ({MAX_MAIN_LEADERBOARD_LAYERS})."))
    if not _check_closed_outline(geom):
        l1_fail = True
        findings.append(AttributionFinding("L1", "L1_OUTLINE_NOT_CLOSED", "FAIL", "*", geom["edge_cuts_segments"], "closed_loop", "primitives", "Board Edge.Cuts does not form a closed outline with positive area."))
    if reference_manifest is not None:
        parity_findings = _check_reference_netlist_parity(geom, reference_manifest)
        if parity_findings:
            l1_fail = True
            findings.extend(parity_findings)

    short_findings = _check_python_geometry_shorts(geom["tracks"])
    conn_findings = _check_python_connectivity(geom)
    if short_findings or conn_findings:
        l1_fail = True
    findings.extend(short_findings)
    findings.extend(conn_findings)

    min_tr_w = min((t["width_mm"] for t in geom["tracks"]), default=0.2)
    copper_oz = float((electrical_spec or {}).get("stackup", {}).get("copper_oz", 1.0))
    has_imp_spec = bool(electrical_spec and any(h.get("target_z0_ohm") for h in electrical_spec.get("high_speed_nets", [])))
    cost_est = estimate_board_cost_frozen(
        copper_layers=geom["copper_layers"],
        area_cm2=geom["area_cm2"],
        footprints=geom["footprints"],
        min_track_mm=min_tr_w,
        copper_oz=copper_oz,
        impedance_controlled=has_imp_spec,
    )
    l1_status = "FAIL" if l1_fail else "PASS"

    # --- L2a: Raw KiCad 9.0.9 DRC (reported independently!) ---
    drc = run_kicad_drc(pcb_path)
    kicad_raw_ok = bool(drc.get("ok") and drc.get("error_count") == 0 and drc.get("unconnected_count") == 0)
    if not drc.get("ok"):
        findings.append(AttributionFinding("L2_RAW_DRC", "L2_DRC_EXEC_FAIL", "FAIL", "*", "exec_error", "ok", "bool", str(drc.get("stderr", ""))))
    else:
        for err in drc["errors"][:10]:
            findings.append(AttributionFinding("L2_RAW_DRC", f"L2_DRC_{err['type'].upper()}", "FAIL", "*", err["type"], 0, "errors", err["description"]))
        if drc["unconnected_count"] > 0:
            findings.append(AttributionFinding("L2_RAW_DRC", "L2_DRC_UNCONNECTED", "FAIL", "*", drc["unconnected_count"], 0, "unconnected", f"KiCad DRC reported {drc['unconnected_count']} unconnected items."))

    # --- L2b: Fab Capability Envelope (reported independently from Raw KiCad DRC!) ---
    l2_fab_ok = True
    if geom["tracks"] and min_tr_w < fab_min_track_mm - 1e-4:
        l2_fab_ok = False
        findings.append(AttributionFinding("L2_FAB", "L2_FAB_MIN_TRACK", "FAIL", "*", min_tr_w, fab_min_track_mm, "mm", f"Min track width {min_tr_w} mm below fab capability {fab_min_track_mm} mm."))
    if geom["vias"]:
        min_drill = min(v["drill_mm"] for v in geom["vias"])
        if min_drill < fab_min_drill_mm - 1e-4:
            l2_fab_ok = False
            findings.append(AttributionFinding("L2_FAB", "L2_FAB_MIN_DRILL", "FAIL", "*", min_drill, fab_min_drill_mm, "mm", f"Min via drill {min_drill} mm below fab capability {fab_min_drill_mm} mm."))

    l2_status = "PASS" if (kicad_raw_ok and l2_fab_ok) else "FAIL"

    # --- L3: Electrical Physics Proxy Checks ---
    l3_status, l3_findings, l3_metrics = _evaluate_layer3_electrical(geom, electrical_spec)
    findings.extend(l3_findings)

    # --- L4: Hardware Spot-Check Interface ---
    l4_interface = {
        "status": "NOT_EXECUTED_IN_V0_SIM_ONLY",
        "fab_gerber_eligible": (l1_status == "PASS" and l2_status == "PASS"),
        "protocol_version": "hw-spotcheck-v0.2",
        "required_bench_tests": [
            {"test_id": "HW1_CONTINUITY_SHORT", "method": "Flying-probe or DMM continuity & net-to-net isolation > 1 MOhm", "result": None},
            {"test_id": "HW2_THERMAL_LOAD", "method": "Apply rated DC current for 10 min; IR camera max ΔT <= spec", "result": None},
            {"test_id": "HW3_SIGNAL_INTEGRITY", "method": "TDR Z0 sweep & oscilloscope edge overshoot/ringing check", "result": None},
        ],
        "operator_signoff": None,
    }

    hard_gates_passed = (l1_status == "PASS" and kicad_raw_ok and l2_fab_ok)
    electrical_passed: bool | None = True if l3_status == "PASS" else (False if l3_status == "FAIL" else None)

    if not hard_gates_passed or electrical_passed is False:
        joint_passed: bool | None = False
    elif electrical_passed is True:
        joint_passed = True
    else:
        joint_passed = None

    # EFDP: Electrical Failure after hard geometry/DRC gates pass
    efdp_case = bool(hard_gates_passed and electrical_passed is False)

    return {
        "bench_version": BENCH_VERSION,
        "schema_version": SCHEMA_VERSION,
        "judge_version": JUDGE_VERSION,
        "kicad_version": KICAD_VERSION_PIN,
        "verification_status": VERIFICATION_STATUS,
        "task_id": task_id,
        "task_version": task_version,
        "board_path": _rel_path(pcb_path),
        "board_stats": {
            "copper_layers": geom["copper_layers"],
            "width_mm": geom["width_mm"],
            "height_mm": geom["height_mm"],
            "area_cm2": geom["area_cm2"],
            "footprint_count": geom["footprint_count"],
            "pad_count": geom["pad_count"],
            "routable_net_count": geom["routable_net_count"],
            "track_count": geom["track_count"],
            "via_count": geom["via_count"],
            "zone_count": geom["zone_count"],
        },
        "drc_summary": {
            "ok": drc.get("ok"),
            "error_count": drc.get("error_count"),
            "warning_count": drc.get("warning_count"),
            "unconnected_count": drc.get("unconnected_count"),
            "canonical_hash": drc.get("canonical_hash"),
            "elapsed_s": drc.get("elapsed_s"),
        },
        "cost_frozen_bom": cost_est,
        "gates": {
            "kicad_raw_drc_passed": kicad_raw_ok,
            "l1_integrity_passed": (l1_status == "PASS"),
            "l2_fab_rules_passed": l2_fab_ok,
            "l3_electrical_proxy": l3_status,
            "l4_hardware_spot_check": l4_interface["status"],
        },
        "layers": {
            "L1_integrity": l1_status,
            "L2_factory_drc": l2_status,
            "L3_electrical_proxy": l3_status,
            "L4_hardware_spot_check": l4_interface["status"],
        },
        "l3_metrics": l3_metrics,
        "l4_spot_check_interface": l4_interface,
        "kicad_raw_drc_passed": kicad_raw_ok,
        "drc_passed": hard_gates_passed,  # Combined L1+L2 hard gate
        "electrical_passed": electrical_passed,
        "joint_passed": joint_passed,
        "efdp_case": efdp_case,
        "findings": [asdict(f) for f in findings],
    }


def aggregate_meta_metrics(verdicts: list[dict[str, Any]]) -> dict[str, Any]:
    """Compute Main Leaderboard Joint Pass Rate (with interval) & Independent Meta-Audit EFDP."""
    n = len(verdicts)
    if n == 0:
        return {"n": 0}
    raw_drc_pass = sum(1 for v in verdicts if v.get("kicad_raw_drc_passed", v["drc_passed"]))
    drc_pass = [v for v in verdicts if v["drc_passed"]]
    joint_true = sum(1 for v in verdicts if v["joint_passed"] is True)
    joint_indet = sum(1 for v in verdicts if v["joint_passed"] is None)
    joint_false = sum(1 for v in verdicts if v["joint_passed"] is False)

    drc_pass_decidable = [v for v in drc_pass if v["electrical_passed"] is not None]
    efdp_failures = sum(1 for v in drc_pass if v["efdp_case"])
    efdp_indet = len(drc_pass) - len(drc_pass_decidable)

    return {
        "n_tasks": n,
        "kicad_raw_drc_pass_count": raw_drc_pass,
        "kicad_raw_drc_pass_rate": round(raw_drc_pass / n, 4),
        "hard_gate_pass_count": len(drc_pass),
        "drc_pass_count": len(drc_pass),
        "drc_pass_rate": round(len(drc_pass) / n, 4),
        "joint_pass_definite": joint_true,
        "joint_indeterminate": joint_indet,
        "joint_fail_definite": joint_false,
        "joint_pass_rate_interval": [round(joint_true / n, 4), round((joint_true + joint_indet) / n, 4)],
        "meta_audit_efdp": {
            "role": "INDEPENDENT_META_BENCHMARK_AUDIT_LAYER_NOT_LEADERBOARD_SCORE",
            "drc_passed_n": len(drc_pass),
            "efdp_failures_n": efdp_failures,
            "efdp_indeterminate_n": efdp_indet,
            "efdp_rate_interval": (
                [round(efdp_failures / len(drc_pass), 4), round((efdp_failures + efdp_indet) / len(drc_pass), 4)]
                if drc_pass
                else None
            ),
        },
    }
