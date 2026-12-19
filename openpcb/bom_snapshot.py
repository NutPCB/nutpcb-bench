"""Frozen BOM Snapshot cost estimator (strictly offline; no live distributor API calls)."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

DEFAULT_SNAPSHOT_PATH = Path(__file__).resolve().parent.parent / "data" / "frozen_bom_snapshot_v0.json"


def load_frozen_bom_snapshot(path: Path = DEFAULT_SNAPSHOT_PATH) -> dict[str, Any]:
    with open(path, "r", encoding="utf-8") as f:
        data = json.load(f)
    if data.get("live_api_pricing_allowed", True):
        raise ValueError("Frozen BOM snapshot MUST set live_api_pricing_allowed=false")
    return data


def resolve_fab_tier(
    fab_tier: str | None = None,
    snapshot_path: Path = DEFAULT_SNAPSHOT_PATH,
) -> dict[str, Any]:
    """Look up parameterized fab capability tier ('economy' 0.30mm vs 'fine' 0.25mm) from frozen BOM snapshot."""
    snap = load_frozen_bom_snapshot(snapshot_path)
    tiers = snap.get("fab_tiers") or {}
    tier_key = (fab_tier or snap.get("default_fab_tier") or "economy").strip().lower()
    if tier_key not in tiers:
        raise ValueError(f"Unknown fab_tier {tier_key!r}; expected one of {sorted(tiers.keys())}")
    return {"tier": tier_key, **tiers[tier_key]}


def _classify_ref(ref: str, value: str = "", footprint: str = "") -> str:
    r = (ref or "").upper()
    v = (value or "").upper()
    fp = (footprint or "").upper()
    if r.startswith("R"):
        return "resistor_0402_0603_0805"
    if r.startswith("C"):
        if any(k in fp for k in ("1206", "1210", "CP_", "ELEC", "TANT")):
            return "capacitor_bulk_tantalum_or_elec"
        return "capacitor_mlcc_0402_0603"
    if r.startswith("L") or r.startswith("FB"):
        return "inductor_power_smd"
    if r.startswith("D") or r.startswith("LED"):
        return "diode_led_smd"
    if r.startswith("Q"):
        if any(k in fp for k in ("SO-8", "SOIC-8", "DPAK", "TO-252", "POWER")):
            return "mosfet_power_so8_dpak"
        return "transistor_mosfet_sot23"
    if r.startswith("U") or r.startswith("IC"):
        if any(k in v for k in ("LDO", "AMS1117", "AP2112", "LM1117")):
            return "ldo_regulator_sot223_sot23"
        if any(k in v for k in ("BUCK", "TPS54", "MP1584", "LM2596")):
            return "buck_converter_ic"
        if any(k in fp for k in ("QFP", "QFN", "LQFP", "TQFP")):
            return "mcu_generic_qfp_qfn"
        return "generic_ic_soic_tssop"
    if r.startswith("J") or r.startswith("P") or r.startswith("CN"):
        if "USB" in v or "USB" in fp:
            return "usb_connector_type_c"
        return "pin_header_per_pin"
    if r.startswith("Y") or r.startswith("X"):
        return "crystal_oscillator"
    if r.startswith(("TP", "H", "MH", "FID", "G")):
        return "zero_cost_mechanical"
    return "generic_passive_unknown"


def estimate_board_cost_frozen(
    copper_layers: int,
    area_cm2: float,
    footprints: list[dict[str, Any]],
    min_track_mm: float = 0.2,
    copper_oz: float = 1.0,
    impedance_controlled: bool = False,
    fab_tier: str = "economy",
    snapshot_path: Path = DEFAULT_SNAPSHOT_PATH,
) -> dict[str, Any]:
    snap = load_frozen_bom_snapshot(snapshot_path)
    tier_cfg = resolve_fab_tier(fab_tier, snapshot_path=snapshot_path)
    fab = snap["pcb_fab_cost_model"]
    cat = snap["component_catalog_usd"]

    if copper_layers <= 2:
        fab_cost = fab["2_layer_base_usd"] + fab["2_layer_per_cm2_usd"] * area_cm2
    elif copper_layers <= 4:
        fab_cost = fab["4_layer_base_usd"] + fab["4_layer_per_cm2_usd"] * area_cm2
    elif copper_layers <= 6:
        fab_cost = fab["6_layer_base_usd"] + fab["6_layer_per_cm2_usd"] * area_cm2
    elif copper_layers <= 8:
        fab_cost = fab["8_layer_base_usd"] + fab["8_layer_per_cm2_usd"] * area_cm2
    else:
        fab_cost = None  # Out-of-scope (>8 layers excluded from main leaderboard)

    surcharges = float(tier_cfg.get("tier_surcharge_usd", 0.0))
    if copper_oz >= 2.0:
        surcharges += fab.get("copper_2oz_surcharge_usd", 18.0)
    if min_track_mm < 0.127 and float(tier_cfg.get("tier_surcharge_usd", 0.0)) == 0.0:
        surcharges += fab["fine_pitch_surcharge_lt_0_127mm_usd"]
    if impedance_controlled:
        surcharges += fab["impedance_control_surcharge_usd"]

    bom_cost = 0.0
    class_counts: dict[str, int] = {}
    for fp in footprints:
        cls = _classify_ref(fp.get("ref", ""), fp.get("value", ""), fp.get("footprint", ""))
        class_counts[cls] = class_counts.get(cls, 0) + 1
        if cls == "zero_cost_mechanical":
            continue
        if cls == "pin_header_per_pin":
            pins = max(1, int(fp.get("pad_count", 2)))
            bom_cost += pins * cat[cls]
        else:
            bom_cost += cat.get(cls, cat["generic_passive_unknown"])

    total = None if fab_cost is None else round(fab_cost + surcharges + bom_cost, 4)
    return {
        "snapshot_version": snap["snapshot_version"],
        "pricing_mode": snap["pricing_mode"],
        "currency": snap["currency"],
        "fab_tier": tier_cfg["tier"],
        "fab_tier_label": tier_cfg["label"],
        "fab_min_drill_mm": tier_cfg["min_drill_mm"],
        "copper_layers": copper_layers,
        "area_cm2": round(area_cm2, 3),
        "pcb_fab_usd": None if fab_cost is None else round(fab_cost + surcharges, 4),
        "bom_components_usd": round(bom_cost, 4),
        "total_estimated_usd": total,
        "footprint_count": len(footprints),
        "component_breakdown": class_counts,
    }
