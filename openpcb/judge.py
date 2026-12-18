"""OpenPCB v0 Electrical Judge (4-Layer Gate + Meta-Benchmark EFDP + Interval Reporting).

Four-layer gate:
  L1: Integrity & Topology Hard Check (KiCad 9 load, <=8L scope, outline, Python connectivity/short check, Frozen BOM cost)
  L2: Factory DRC Gate (containerized KiCad 9.0.9 canonicalized DRC + fab capability envelope)
  L3: Electrical Physics Proxy Checks (IPC-2152 ampacity/IR drop, return-path plane-split crossing,
      microstrip/stripline Z0 stackup impedance, decoupling loop distance, IPC-2221B HV clearance,
      3W crosstalk parallel-run proxy). Explicitly distinguishes PASS / FAIL / INDETERMINATE!
  L4: Hardware Spot-Check Interface (standardized physical test protocol & fab-readiness hook)

Includes task_version & judge_version tagging on every verdict for RSI v0 compatibility.
"""
from __future__ import annotations

import math
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

import networkx as nx
from shapely.geometry import LineString, Point, Polygon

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

# Copper resistivity at 25C (ohm * mm^2 / mm) -> 1.72e-5 ohm*mm
COPPER_RHO_OHM_MM = 1.724e-5
# Default 1 oz copper thickness in mm
OZ_TO_MM = 0.0348


@dataclass
class AttributionFinding:
    layer: str  # L1 | L2 | L3 | L4
    rule_id: str
    status: str  # PASS | FAIL | WARN | INDETERMINATE
    net_name: str
    measured: float | str | None
    limit: float | str | None
    unit: str
    message: str
    location_mm: list[float] | None = None


def ipc2152_max_current_a(width_mm: float, copper_oz: float = 1.0, delta_t_c: float = 10.0, internal: bool = False) -> float:
    """IPC-2221 / IPC-2152 conservative trace ampacity formula (Amps).

    Uses standard IPC-2221 cross-section scaling (k=0.048 external, k=0.024 internal),
    which is conservative for thin FR4 boards without heavy thermal planes (matches IPC-2152 worst-case).
    """
    if width_mm <= 0 or copper_oz <= 0 or delta_t_c <= 0:
        return 0.0
    width_mil = width_mm / 0.0254
    thick_mil = (copper_oz * OZ_TO_MM) / 0.0254
    area_sq_mil = width_mil * thick_mil
    k = 0.024 if internal else 0.048
    return k * (delta_t_c ** 0.44) * (area_sq_mil ** 0.725)


def microstrip_z0_ohm(width_mm: float, h_mm: float, er: float = 4.4, t_mm: float = 0.0348) -> float:
    """IPC-2141 / Hammerstad-Jensen microstrip characteristic impedance approximation (Ohms)."""
    if width_mm <= 0 or h_mm <= 0 or er <= 1.0:
        return 0.0
    w_eff = width_mm + (t_mm / math.pi) * math.log(4.0 * math.e / math.sqrt((t_mm / h_mm) ** 2 + (t_mm / (width_mm * math.pi + 1.1 * t_mm * math.pi)) ** 2))
    u = w_eff / h_mm
    # Effective dielectric constant (Schneider / Hammerstad)
    er_eff = (er + 1.0) / 2.0 + ((er - 1.0) / 2.0) / math.sqrt(1.0 + 12.0 / max(u, 1e-6))
    if u <= 1.0:
        z0 = (60.0 / math.sqrt(er_eff)) * math.log(8.0 / u + 0.25 * u)
    else:
        z0 = (120.0 * math.pi / math.sqrt(er_eff)) / (u + 1.393 + 0.667 * math.log(u + 1.444))
    return round(z0, 2)


def stripline_z0_ohm(width_mm: float, b_mm: float, er: float = 4.4, t_mm: float = 0.0348) -> float:
    """IPC-2141 centered stripline characteristic impedance approximation (Ohms). b_mm = plane-to-plane spacing."""
    if width_mm <= 0 or b_mm <= 0 or er <= 1.0:
        return 0.0
    denom = max(0.8 * width_mm + t_mm, 1e-6)
    arg = 1.9 * b_mm / denom
    if arg <= 1.0:
        return 10.0
    z0 = (60.0 / math.sqrt(er)) * math.log(arg)
    return round(z0, 2)


def ipc2221_min_clearance_mm(peak_voltage_v: float, coated: bool = True) -> float:
    """IPC-2221B Table 6-1 minimum conductor spacing (external coated B4 vs uncoated B2)."""
    v = abs(peak_voltage_v)
    if v <= 15:
        return 0.05 if coated else 0.10
    if v <= 30:
        return 0.05 if coated else 0.10
    if v <= 50:
        return 0.13 if coated else 0.60
    if v <= 100:
        return 0.13 if coated else 0.60
    if v <= 150:
        return 0.40 if coated else 0.60
    if v <= 300:
        return 0.40 if coated else 1.25
    if v <= 500:
        return 0.80 if coated else 2.50
    return 0.80 + 0.00305 * (v - 500.0)


def _check_python_geometry_shorts(tracks: list[dict[str, Any]], pads: list[dict[str, Any]]) -> list[AttributionFinding]:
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
                            layer="L1",
                            rule_id="L1_GEOM_CROSS_NET_SHORT",
                            status="FAIL",
                            net_name=f"{nn1}<->{nn2}",
                            measured=0.0,
                            limit=">0.0",
                            unit="mm",
                            message=f"Direct copper overlap between net '{nn1}' and '{nn2}' on layer {layer}.",
                            location_mm=[round(pos1[0], 3), round(pos1[1], 3)],
                        ))
    return findings


def _check_python_connectivity(geom: dict[str, Any]) -> list[AttributionFinding]:
    """Independent graph-based connectivity verifier using pads, tracks, vias, and copper zones."""
    findings: list[AttributionFinding] = []
    # Build per-net spatial graph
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

    zones_by_net: dict[int, list[tuple[set[str], Polygon]]] = {}
    for z in geom["zones"]:
        if not z["is_keepout"] and z["net_code"] > 0 and len(z["outline_mm"]) >= 3:
            poly = Polygon(z["outline_mm"])
            if poly.is_valid and poly.area > 0:
                zones_by_net.setdefault(z["net_code"], []).append((set(z["layers"]), poly))

    for nc, net_pads in pads_by_net.items():
        if len(net_pads) < 2:
            continue
        net_name = net_pads[0]["net_name"]
        G = nx.Graph()
        nodes: list[tuple[str, set[str], Any]] = []
        for idx, p in enumerate(net_pads):
            nid = f"pad_{idx}"
            G.add_node(nid, is_pad=True)
            rad = max(p["w_mm"], p["h_mm"], 0.2) / 2.0 + 0.05
            nodes.append((nid, set(p["layer_set"]), Point(p["x_mm"], p["y_mm"]).buffer(rad)))
        for idx, tr in enumerate(tracks_by_net.get(nc, [])):
            nid = f"tr_{idx}"
            G.add_node(nid, is_pad=False)
            g = LineString([(tr["x1"], tr["y1"]), (tr["x2"], tr["y2"])]).buffer(max(tr["width_mm"] / 2.0, 0.05) + 0.03)
            nodes.append((nid, {tr["layer"]}, g))
        for idx, v in enumerate(vias_by_net.get(nc, [])):
            nid = f"via_{idx}"
            G.add_node(nid, is_pad=False)
            # Through-hole via connects all copper layers
            all_layers = {"F.Cu", "B.Cu", "In1.Cu", "In2.Cu", "In3.Cu", "In4.Cu", "In5.Cu", "In6.Cu"}
            nodes.append((nid, all_layers, Point(v["x_mm"], v["y_mm"]).buffer(max(v["diameter_mm"] / 2.0, 0.15) + 0.05)))
        for idx, (zlayers, zpoly) in enumerate(zones_by_net.get(nc, [])):
            nid = f"zone_{idx}"
            G.add_node(nid, is_pad=False)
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
                layer="L1",
                rule_id="L1_NET_DISCONNECTED",
                status="FAIL",
                net_name=net_name,
                measured=len(comps),
                limit=1,
                unit="connected_components",
                message=f"Net '{net_name}' pads split into {len(comps)} disconnected islands in independent Python graph check.",
            ))
    return findings


def _evaluate_layer3_electrical(geom: dict[str, Any], spec: dict[str, Any] | None) -> tuple[str, list[AttributionFinding], dict[str, Any]]:
    """Evaluate Layer 3 Electrical Physics Proxy Checks.

    Returns (status: 'PASS' | 'FAIL' | 'INDETERMINATE', findings, metrics).
    """
    findings: list[AttributionFinding] = []
    if not spec:
        findings.append(AttributionFinding(
            layer="L3",
            rule_id="L3_SPEC_MISSING",
            status="INDETERMINATE",
            net_name="*",
            measured="no_electrical_spec",
            limit="spec_required",
            unit="enum",
            message="Board lacks electrical specification (current/edge-rate/stackup/voltage); L3 electrical correctness is INDETERMINATE (reported as interval).",
        ))
        return "INDETERMINATE", findings, {"decidable_checks": 0, "failed_checks": 0, "indeterminate_checks": 1}

    stackup = spec.get("stackup", {})
    copper_oz = float(stackup.get("copper_oz", 1.0))
    er = float(stackup.get("er", 4.4))
    h_mm = float(stackup.get("dielectric_h_mm", 0.20))  # Signal-to-ref-plane height
    ref_layer = stackup.get("ref_plane_layer", "In1.Cu" if geom["copper_layers"] >= 4 else "B.Cu")
    ref_net = stackup.get("ref_plane_net", "GND")
    t_mm = copper_oz * OZ_TO_MM

    # Build tracks-by-net lookup
    tracks_by_net: dict[str, list[dict[str, Any]]] = {}
    for tr in geom["tracks"]:
        tracks_by_net.setdefault(tr["net_name"], []).append(tr)

    # Build reference plane coverage polygon (union of ref_net zones on ref_layer minus keepouts on ref_layer)
    ref_polys: list[Polygon] = []
    keepout_polys: list[Polygon] = []
    for z in geom["zones"]:
        if len(z["outline_mm"]) < 3:
            continue
        poly = Polygon(z["outline_mm"])
        if not poly.is_valid or poly.area <= 0:
            poly = poly.buffer(0)
        if z["is_keepout"] and (ref_layer in z["layers"] or not z["layers"]):
            keepout_polys.append(poly)
        elif (not z["is_keepout"]) and z["net_name"] == ref_net and (ref_layer in z["layers"]):
            ref_polys.append(poly)

    # Also allow explicit plane splits declared in spec (for clean counterfactual testing or slots in board)
    for split_box in stackup.get("plane_split_slots_mm", []):
        # [x1, y1, x2, y2]
        x1, y1, x2, y2 = split_box
        keepout_polys.append(Polygon([(x1, y1), (x2, y1), (x2, y2), (x1, y2)]))

    # Compute effective solid reference plane polygon
    from shapely.ops import unary_union
    ref_plane_geom = unary_union(ref_polys) if ref_polys else None
    if ref_plane_geom is not None and keepout_polys:
        ref_plane_geom = ref_plane_geom.difference(unary_union(keepout_polys))

    decidable = 0
    failed = 0
    metrics: dict[str, Any] = {"ampacity": [], "impedance": [], "return_path": [], "decoupling": [], "hv_clearance": [], "crosstalk": []}

    # --- E1: IPC-2152 Ampacity & IR Drop ---
    for pspec in spec.get("power_nets", []):
        net = pspec["net"]
        i_amps = float(pspec["current_a"])
        max_dt = float(pspec.get("max_delta_t_c", 10.0))
        max_ir_v = float(pspec.get("max_ir_drop_v", 0.15))
        trs = tracks_by_net.get(net, [])
        decidable += 1
        if not trs:
            # Check if connected purely via copper pour zone
            has_zone = any((not z["is_keepout"]) and z["net_name"] == net for z in geom["zones"])
            if has_zone:
                findings.append(AttributionFinding("L3", "E1_AMPACITY_IPC2152", "PASS", net, "copper_pour", i_amps, "A", f"Power net '{net}' carried on copper pour plane."))
                continue
            failed += 1
            findings.append(AttributionFinding("L3", "E1_AMPACITY_IPC2152", "FAIL", net, 0.0, i_amps, "A", f"Power net '{net}' ({i_amps}A) has no copper tracks or pour."))
            continue

        min_w = min(t["width_mm"] for t in trs)
        internal = any(t["layer"].startswith("In") for t in trs)
        i_cap = round(ipc2152_max_current_a(min_w, copper_oz=copper_oz, delta_t_c=max_dt, internal=internal), 3)
        total_len = sum(t["length_mm"] for t in trs)
        r_ohm = sum(COPPER_RHO_OHM_MM * t["length_mm"] / max(t["width_mm"] * t_mm, 1e-6) for t in trs)
        ir_drop = round(i_amps * r_ohm, 4)

        metrics["ampacity"].append({"net": net, "required_a": i_amps, "min_width_mm": min_w, "capacity_a": i_cap, "ir_drop_v": ir_drop, "total_length_mm": round(total_len, 2)})

        if i_cap < i_amps:
            failed += 1
            findings.append(AttributionFinding(
                "L3", "E1_AMPACITY_IPC2152", "FAIL", net, i_cap, i_amps, "A",
                f"Trace ampacity violation on '{net}': min width {min_w} mm ({copper_oz} oz) supports only {i_cap} A (ΔT≤{max_dt}°C), below required {i_amps} A.",
                location_mm=[trs[0]["x1"], trs[0]["y1"]],
            ))
        else:
            findings.append(AttributionFinding("L3", "E1_AMPACITY_IPC2152", "PASS", net, i_cap, i_amps, "A", f"Net '{net}' ampacity {i_cap} A >= {i_amps} A."))

        decidable += 1
        if ir_drop > max_ir_v:
            failed += 1
            findings.append(AttributionFinding(
                "L3", "E1_IR_DROP", "FAIL", net, ir_drop, max_ir_v, "V",
                f"DC IR drop violation on '{net}': {ir_drop} V exceeds budget {max_ir_v} V (R={r_ohm:.3f} Ω at {i_amps} A).",
            ))
        else:
            findings.append(AttributionFinding("L3", "E1_IR_DROP", "PASS", net, ir_drop, max_ir_v, "V", f"Net '{net}' IR drop {ir_drop} V <= {max_ir_v} V."))

    # --- E2 & E3: High-Speed Return Path Continuity + Controlled Impedance ---
    for hspec in spec.get("high_speed_nets", []):
        net = hspec["net"]
        edge_ns = float(hspec.get("edge_rate_ns", 1.0))
        target_z0 = hspec.get("target_z0_ohm")
        z0_tol_pct = float(hspec.get("z0_tolerance_pct", 15.0))
        require_ref = bool(hspec.get("require_solid_ref_plane", edge_ns <= 2.0))
        trs = tracks_by_net.get(net, [])

        if not trs:
            decidable += 1
            failed += 1
            findings.append(AttributionFinding("L3", "E2_HS_UNROUTED", "FAIL", net, 0, ">=1", "segments", f"High-speed net '{net}' has no routed tracks."))
            continue

        # E2: Return path continuity over reference plane
        if require_ref:
            decidable += 1
            total_l = 0.0
            uncovered_l = 0.0
            worst_pt = None
            for tr in trs:
                seg = LineString([(tr["x1"], tr["y1"]), (tr["x2"], tr["y2"])])
                seglen = seg.length
                total_l += seglen
                if ref_plane_geom is None or ref_plane_geom.is_empty:
                    uncovered_l += seglen
                    worst_pt = [(tr["x1"] + tr["x2"]) / 2, (tr["y1"] + tr["y2"]) / 2]
                else:
                    covered = seg.intersection(ref_plane_geom).length
                    gap = max(0.0, seglen - covered)
                    if gap > 0.25:  # >0.25mm outside ref plane = plane split or missing plane
                        uncovered_l += gap
                        worst_pt = [(tr["x1"] + tr["x2"]) / 2, (tr["y1"] + tr["y2"]) / 2]
            coverage_pct = round(100.0 * max(0.0, total_l - uncovered_l) / max(total_l, 1e-6), 2)
            metrics["return_path"].append({"net": net, "edge_rate_ns": edge_ns, "ref_layer": ref_layer, "coverage_pct": coverage_pct, "uncovered_mm": round(uncovered_l, 3)})
            if uncovered_l > 0.5:
                failed += 1
                findings.append(AttributionFinding(
                    "L3", "E2_RETURN_PATH_SPLIT", "FAIL", net, round(uncovered_l, 3), 0.5, "mm_unreferenced",
                    f"High-speed net '{net}' (edge {edge_ns} ns) has {uncovered_l:.2f} mm without solid {ref_net} reference plane on {ref_layer} (coverage {coverage_pct}%).",
                    location_mm=[round(worst_pt[0], 2), round(worst_pt[1], 2)] if worst_pt else None,
                ))
            else:
                findings.append(AttributionFinding("L3", "E2_RETURN_PATH_SPLIT", "PASS", net, coverage_pct, ">=95%", "%", f"Net '{net}' return path coverage {coverage_pct}% over {ref_net} ({ref_layer})."))

        # E3: Characteristic Impedance Z0 from stackup (h_mm, er, trace width)
        if target_z0 is not None:
            decidable += 1
            # Length-weighted average width & worst segment deviation
            worst_dev_pct = 0.0
            worst_z0 = 0.0
            worst_w = 0.0
            for tr in trs:
                if tr["layer"].startswith("In"):
                    z0 = stripline_z0_ohm(tr["width_mm"], b_mm=2.0 * h_mm, er=er, t_mm=t_mm)
                else:
                    z0 = microstrip_z0_ohm(tr["width_mm"], h_mm=h_mm, er=er, t_mm=t_mm)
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

    # --- E4: Decoupling Capacitor Placement Loop Distance ---
    fp_pos = {fp["ref"]: (fp["x_mm"], fp["y_mm"]) for fp in geom["footprints"]}
    for dspec in spec.get("decoupling_checks", []):
        ic_ref = dspec["ic_ref"]
        cap_ref = dspec["cap_ref"]
        max_dist = float(dspec.get("max_distance_mm", 8.0))
        decidable += 1
        if ic_ref not in fp_pos or cap_ref not in fp_pos:
            failed += 1
            findings.append(AttributionFinding("L3", "E4_DECOUPLING_MISSING", "FAIL", f"{ic_ref}/{cap_ref}", "missing", max_dist, "mm", f"Required decoupling pair ({ic_ref}, {cap_ref}) missing from board."))
            continue
        x1, y1 = fp_pos[ic_ref]
        x2, y2 = fp_pos[cap_ref]
        dist = round(math.hypot(x2 - x1, y2 - y1), 3)
        metrics["decoupling"].append({"ic_ref": ic_ref, "cap_ref": cap_ref, "distance_mm": dist, "max_distance_mm": max_dist})
        if dist > max_dist:
            failed += 1
            findings.append(AttributionFinding("L3", "E4_DECOUPLING_DISTANCE", "FAIL", f"{ic_ref}/{cap_ref}", dist, max_dist, "mm", f"Decoupling cap {cap_ref} is {dist} mm from {ic_ref} (limit {max_dist} mm)."))
        else:
            findings.append(AttributionFinding("L3", "E4_DECOUPLING_DISTANCE", "PASS", f"{ic_ref}/{cap_ref}", dist, max_dist, "mm", f"Decoupling cap {cap_ref} distance {dist} mm <= {max_dist} mm."))

    # --- E5a: High-Voltage Clearance (IPC-2221B) ---
    for hv in spec.get("hv_clearance_checks", []):
        net_a = hv["net_a"]
        net_b = hv["net_b"]
        v_peak = float(hv["peak_voltage_v"])
        coated = bool(hv.get("coated", True))
        req_clr = float(hv.get("min_clearance_mm", ipc2221_min_clearance_mm(v_peak, coated=coated)))
        decidable += 1

        # Compute minimum edge-to-edge copper spacing between net_a and net_b on shared layers
        min_gap = float("inf")
        trs_a = tracks_by_net.get(net_a, [])
        trs_b = tracks_by_net.get(net_b, [])
        for ta in trs_a:
            ga = LineString([(ta["x1"], ta["y1"]), (ta["x2"], ta["y2"])]).buffer(ta["width_mm"] / 2.0)
            for tb in trs_b:
                if ta["layer"] != tb["layer"]:
                    continue
                gb = LineString([(tb["x1"], tb["y1"]), (tb["x2"], tb["y2"])]).buffer(tb["width_mm"] / 2.0)
                d = ga.distance(gb)
                if d < min_gap:
                    min_gap = d
        if min_gap == float("inf"):
            # Fallback to pads
            pa = [p for p in geom["pads"] if p["net_name"] == net_a]
            pb = [p for p in geom["pads"] if p["net_name"] == net_b]
            for a in pa:
                for b in pb:
                    if set(a["layer_set"]) & set(b["layer_set"]):
                        d = max(0.0, math.hypot(a["x_mm"] - b["x_mm"], a["y_mm"] - b["y_mm"]) - (a["w_mm"] + b["w_mm"]) / 2.0)
                        min_gap = min(min_gap, d)
        min_gap_val = round(min_gap, 4) if min_gap < float("inf") else 999.0
        metrics["hv_clearance"].append({"pair": f"{net_a}<->{net_b}", "peak_voltage_v": v_peak, "min_gap_mm": min_gap_val, "required_mm": req_clr})
        if min_gap_val < req_clr:
            failed += 1
            findings.append(AttributionFinding("L3", "E5_HV_CLEARANCE_IPC2221", "FAIL", f"{net_a}<->{net_b}", min_gap_val, req_clr, "mm", f"HV clearance violation ({v_peak}V): min spacing {min_gap_val} mm < IPC-2221B {req_clr} mm."))
        else:
            findings.append(AttributionFinding("L3", "E5_HV_CLEARANCE_IPC2221", "PASS", f"{net_a}<->{net_b}", min_gap_val, req_clr, "mm", f"HV clearance {min_gap_val} mm >= {req_clr} mm."))

    # --- E5b: Crosstalk Parallel-Run Proxy (3W rule / coupled length) ---
    for xt in spec.get("crosstalk_pairs", []):
        agg = xt["aggressor"]
        vic = xt["victim"]
        max_coupled_mm = float(xt.get("max_parallel_mm", 10.0))
        min_spacing_mm = float(xt.get("min_spacing_mm", 3.0 * h_mm))
        decidable += 1
        coupled_len = 0.0
        min_sep = float("inf")
        for ta in tracks_by_net.get(agg, []):
            la = LineString([(ta["x1"], ta["y1"]), (ta["x2"], ta["y2"])])
            for tb in tracks_by_net.get(vic, []):
                if ta["layer"] != tb["layer"]:
                    continue
                lb = LineString([(tb["x1"], tb["y1"]), (tb["x2"], tb["y2"])])
                center_dist = la.distance(lb)
                edge_dist = max(0.0, center_dist - (ta["width_mm"] + tb["width_mm"]) / 2.0)
                if edge_dist < min_sep:
                    min_sep = edge_dist
                if edge_dist < min_spacing_mm:
                    # Approximate overlapping parallel projection
                    coupled_len += la.intersection(lb.buffer(min_spacing_mm + (ta["width_mm"] + tb["width_mm"]) / 2.0)).length
        coupled_len = round(coupled_len, 3)
        min_sep_val = round(min_sep, 3) if min_sep < float("inf") else 999.0
        metrics["crosstalk"].append({"pair": f"{agg}<->{vic}", "coupled_mm": coupled_len, "max_parallel_mm": max_coupled_mm, "min_edge_sep_mm": min_sep_val, "spacing_threshold_mm": round(min_spacing_mm, 3)})
        if coupled_len > max_coupled_mm:
            failed += 1
            findings.append(AttributionFinding(
                "L3", "E5_CROSSTALK_3W_PARALLEL", "FAIL", f"{agg}<->{vic}", coupled_len, max_coupled_mm, "mm",
                f"Crosstalk coupling violation: '{agg}' and '{vic}' run within {min_spacing_mm:.2f} mm for {coupled_len} mm (limit {max_coupled_mm} mm; min sep {min_sep_val} mm).",
            ))
        else:
            findings.append(AttributionFinding("L3", "E5_CROSSTALK_3W_PARALLEL", "PASS", f"{agg}<->{vic}", coupled_len, max_coupled_mm, "mm", f"Crosstalk coupled length {coupled_len} mm <= {max_coupled_mm} mm."))

    if decidable == 0:
        return "INDETERMINATE", findings, {"decidable_checks": 0, "failed_checks": 0, "indeterminate_checks": 1}

    status = "PASS" if failed == 0 else "FAIL"
    return status, findings, {
        "decidable_checks": decidable,
        "failed_checks": failed,
        "indeterminate_checks": 0,
        "details": metrics,
    }


def evaluate_board(
    pcb_path: Path,
    task_id: str,
    task_version: str = "task-v0.1.0",
    electrical_spec: dict[str, Any] | None = None,
    fab_min_track_mm: float = 0.127,
    fab_min_drill_mm: float = 0.25,
) -> dict[str, Any]:
    """Run full 4-layer Electrical Judge v0 on a .kicad_pcb file."""
    pcb_path = pcb_path.resolve()
    findings: list[AttributionFinding] = []

    # --- L1: Integrity & Topology Hard Check ---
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
            "board_path": str(pcb_path),
            "layers": {"L1_integrity": "FAIL", "L2_factory_drc": "SKIPPED", "L3_electrical_proxy": "SKIPPED", "L4_hardware_spot_check": "NOT_EXECUTED"},
            "drc_passed": False,
            "electrical_passed": False,
            "joint_passed": False,
            "efdp_case": False,
            "findings": [asdict(f) for f in findings],
        }

    l1_fail = False
    if geom["copper_layers"] > MAX_MAIN_LEADERBOARD_LAYERS:
        l1_fail = True
        findings.append(AttributionFinding("L1", "L1_EXCEEDS_MAX_LAYERS", "FAIL", "*", geom["copper_layers"], MAX_MAIN_LEADERBOARD_LAYERS, "layers", f"Copper layers {geom['copper_layers']} exceeds main leaderboard cap ({MAX_MAIN_LEADERBOARD_LAYERS})."))
    if geom["edge_cuts_segments"] < 1 or geom["area_cm2"] <= 0:
        l1_fail = True
        findings.append(AttributionFinding("L1", "L1_MISSING_OUTLINE", "FAIL", "*", geom["edge_cuts_segments"], ">=1", "edge_cuts_primitives", "Board missing closed Edge.Cuts outline (area=0 or no Edge.Cuts drawings)."))

    short_findings = _check_python_geometry_shorts(geom["tracks"], geom["pads"])
    conn_findings = _check_python_connectivity(geom)
    if short_findings or conn_findings:
        l1_fail = True
    findings.extend(short_findings)
    findings.extend(conn_findings)

    # Frozen BOM cost estimate
    min_tr_w = min((t["width_mm"] for t in geom["tracks"]), default=0.2)
    has_imp_spec = bool(electrical_spec and any(h.get("target_z0_ohm") for h in electrical_spec.get("high_speed_nets", [])))
    cost_est = estimate_board_cost_frozen(
        copper_layers=geom["copper_layers"],
        area_cm2=geom["area_cm2"],
        footprints=geom["footprints"],
        min_track_mm=min_tr_w,
        impedance_controlled=has_imp_spec,
    )
    l1_status = "FAIL" if l1_fail else "PASS"

    # --- L2: Factory DRC Gate ---
    drc = run_kicad_drc(pcb_path)
    l2_fail = False
    if not drc.get("ok"):
        l2_fail = True
        findings.append(AttributionFinding("L2", "L2_DRC_EXEC_FAIL", "FAIL", "*", "exec_error", "ok", "bool", str(drc.get("stderr", ""))))
    else:
        if drc["error_count"] > 0:
            l2_fail = True
            for err in drc["errors"][:10]:
                findings.append(AttributionFinding("L2", f"L2_DRC_{err['type'].upper()}", "FAIL", "*", err["type"], 0, "errors", err["description"]))
        if drc["unconnected_count"] > 0:
            l2_fail = True
            findings.append(AttributionFinding("L2", "L2_DRC_UNCONNECTED", "FAIL", "*", drc["unconnected_count"], 0, "unconnected", f"KiCad DRC reported {drc['unconnected_count']} unconnected items."))

    # Fab capability envelope checks
    if geom["tracks"] and min_tr_w < fab_min_track_mm - 1e-4:
        l2_fail = True
        findings.append(AttributionFinding("L2", "L2_FAB_MIN_TRACK", "FAIL", "*", min_tr_w, fab_min_track_mm, "mm", f"Min track width {min_tr_w} mm below fab capability {fab_min_track_mm} mm."))
    if geom["vias"]:
        min_drill = min(v["drill_mm"] for v in geom["vias"])
        if min_drill < fab_min_drill_mm - 1e-4:
            l2_fail = True
            findings.append(AttributionFinding("L2", "L2_FAB_MIN_DRILL", "FAIL", "*", min_drill, fab_min_drill_mm, "mm", f"Min via drill {min_drill} mm below fab capability {fab_min_drill_mm} mm."))

    l2_status = "FAIL" if l2_fail else "PASS"

    # --- L3: Electrical Physics Proxy Checks ---
    l3_status, l3_findings, l3_metrics = _evaluate_layer3_electrical(geom, electrical_spec)
    findings.extend(l3_findings)

    # --- L4: Hardware Spot-Check Interface ---
    l4_interface = {
        "status": "NOT_EXECUTED_IN_V0_SIM_ONLY",
        "fab_gerber_eligible": (l1_status == "PASS" and l2_status == "PASS"),
        "protocol_version": "hw-spotcheck-v0.1",
        "required_bench_tests": [
            {"test_id": "HW1_CONTINUITY_SHORT", "method": "Flying-probe or DMM continuity & net-to-net isolation > 1 MOhm", "result": None},
            {"test_id": "HW2_THERMAL_LOAD", "method": "Apply rated DC current for 10 min; IR camera max ΔT <= spec", "result": None},
            {"test_id": "HW3_SIGNAL_INTEGRITY", "method": "TDR Z0 sweep & oscilloscope edge overshoot/ringing check", "result": None},
        ],
        "operator_signoff": None,
    }

    drc_passed = (l1_status == "PASS" and l2_status == "PASS")
    electrical_passed: bool | None = True if l3_status == "PASS" else (False if l3_status == "FAIL" else None)

    # Joint verdict: True / False / None (indeterminate -> reported as interval on leaderboard)
    if not drc_passed or electrical_passed is False:
        joint_passed: bool | None = False
    elif electrical_passed is True:
        joint_passed = True
    else:
        joint_passed = None  # DRC passed, L3 indeterminate -> interval

    # EFDP: Electrical Failure after DRC Pass (Meta-Benchmark Audit Layer)
    efdp_case = bool(drc_passed and electrical_passed is False)

    return {
        "bench_version": BENCH_VERSION,
        "schema_version": SCHEMA_VERSION,
        "judge_version": JUDGE_VERSION,
        "kicad_version": KICAD_VERSION_PIN,
        "verification_status": VERIFICATION_STATUS,
        "task_id": task_id,
        "task_version": task_version,
        "board_path": str(pcb_path),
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
            "error_count": drc.get("error_count"),
            "warning_count": drc.get("warning_count"),
            "unconnected_count": drc.get("unconnected_count"),
            "canonical_hash": drc.get("canonical_hash"),
            "elapsed_s": drc.get("elapsed_s"),
        },
        "cost_frozen_bom": cost_est,
        "layers": {
            "L1_integrity": l1_status,
            "L2_factory_drc": l2_status,
            "L3_electrical_proxy": l3_status,
            "L4_hardware_spot_check": l4_interface["status"],
        },
        "l3_metrics": l3_metrics,
        "l4_spot_check_interface": l4_interface,
        "drc_passed": drc_passed,
        "electrical_passed": electrical_passed,
        "joint_passed": joint_passed,
        "efdp_case": efdp_case,
        "findings": [asdict(f) for f in findings],
    }


def aggregate_meta_metrics(verdicts: list[dict[str, Any]]) -> dict[str, Any]:
    """Compute Main Leaderboard Joint Pass Rate (with interval if indeterminate) & Meta-Audit EFDP."""
    n = len(verdicts)
    if n == 0:
        return {"n": 0}
    drc_pass = [v for v in verdicts if v["drc_passed"]]
    joint_true = sum(1 for v in verdicts if v["joint_passed"] is True)
    joint_indet = sum(1 for v in verdicts if v["joint_passed"] is None)
    joint_false = sum(1 for v in verdicts if v["joint_passed"] is False)

    # EFDP = P(Electrical Fail | DRC Pass)
    drc_pass_decidable = [v for v in drc_pass if v["electrical_passed"] is not None]
    efdp_failures = sum(1 for v in drc_pass if v["efdp_case"])
    efdp_indet = len(drc_pass) - len(drc_pass_decidable)

    return {
        "n_tasks": n,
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
