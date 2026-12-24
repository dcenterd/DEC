"""Which input fields solve a warning or an input error. The Result tab colours them when the line is clicked.

A rule is (part of the message, "tab.field tab.field …"). The first field is the one to look at first; its tab is
opened, which can be another tab than the one that gives the warning.  tests/test_hints.py checks that every
warning of a design tab has a rule.
"""

from __future__ import annotations

import re

from .calculators import BY_ID, CALCS

REDUNDANCY = "ups.redundancy transformer.redundancy generator.redundancy cooling.redundancy"

RULES: dict[str, list[tuple[str, str]]] = {
    "load": [
        ("No containment|containment \\(CAC", "load.containment"),
        ("Average floor load", "load.rack_weight_kg load.cold_aisle_mm load.hot_aisle_mm"),
        ("Aisles narrower", "load.cold_aisle_mm load.hot_aisle_mm load.end_aisle_mm"),
        ("exceeds the largest common", "load.pdu_voltage load.pdu_phase load.kw_per_rack"),
        ("is high density", "liquid.use liquid.capture_pct load.kw_per_rack"),
        ("PUE", "load.pue"),
        ("Racks and kW/rack|^Rack type", "load.racks load.kw_per_rack"),
        ("Number of rack rows", "load.rows load.racks"),
    ],
    "ups": [
        ("not known yet", "ups.cooling_kw"),
        ("compressors run on the battery", "ups.scope"),
        ("OVERLOAD|exceeds design limit", "ups.module_kva ups.max_loading_pct ups.redundancy"),
        ("Loading < 25", "ups.module_kva"),
    ],
    "battery": [
        ("End-of-life autonomy", "battery.strings battery.block_ah battery.autonomy_min"),
        ("not a whole number", "battery.block_v battery.chemistry"),
        ("capacity-availability factor", "battery.rate_availability_pct"),
        ("Float voltage", "battery.dc_max_v battery.dc_bus_v"),
        ("Autonomy < 5 min", "battery.autonomy_min"),
        ("DC window", "battery.dc_min_v battery.dc_max_v"),
    ],
    "liquid": [
        ("Dry coolers cannot make", "liquid.fws_c liquid.ambient_c liquid.dry_approach_k"),
        ("CDU pumps must run", "ups.scope"),
        ("still left for air cooling", "liquid.capture_pct liquid.it_share_pct"),
    ],
    "cooling": [
        ("Raised floor cannot deliver|perforated tiles needed", "load.cold_aisle_mm load.containment cooling.supply_dt_c cooling.unit_type"),
        ("on UPS power", "ups.scope"),
        ("no cooling reserve", "cooling.unit_type ups.scope"),
        ("No chilled-water buffer", "cooling.buffer_min"),
        ("Non-IT heat", "cooling.envelope_kw cooling.lighting_w_m2 ups.efficiency_pct"),
        ("Heat taken by liquid", "liquid.capture_pct liquid.it_share_pct"),
    ],
    "generator": [
        ("wet-stacking", "generator.unit_kva generator.units_redundant"),
        ("Day tank", "generator.day_tank_h"),
        ("ratings are limited|Prime \\(PRP\\) rating", "generator.rating_type"),
        ("Combined PF", "generator.mech_pf generator.other_pf generator.ups_input_pf"),
        ("UPS input lost", "generator.side_lost_kva"),
    ],
    "transformer": [
        ("largest standard rating", "transformer.lv_bus transformer.z_pct transformer.unit_kva"),
        ("one transformer per LV bus", "transformer.lv_bus"),
    ],
    "cable": [
        ("Load split over", "cable.feeders"),
        ("largest standard breaker", "cable.feeders cable.load_kw"),
        ("Ambient temperature", "cable.ambient_c"),
        ("No size up to", "cable.length_m cable.max_vd_pct cable.feeders"),
    ],
    "earthing": [
        ("larger than the building", "earthing.bldg_len_m earthing.bldg_wid_m"),
        ("NOT reached", "earthing.soil_rho earthing.target_ohm earthing.rod_len_m earthing.slab_mesh_m"),
    ],
    "fire": [
        ("Design concentration", "fire.design_conc fire.agent"),
        ("bans new fire-protection", "fire.agent"),
    ],
    "genstep": [
        ("Voltage dip", "genstep.ups_steps genstep.mech_steps genstep.mech_start genstep.xd_pct"),
        ("of the engine rating", "genstep.ups_steps genstep.mech_steps genstep.max_step_pct"),
        ("All steps together", "generator.unit_kva generator.units_min"),
    ],
    "energy": [
        ("above the target PUE", "load.pue"),
        ("Free cooling never works", "energy.supply_c energy.system energy.location"),
        ("hottest month", "energy.hot_month_c energy.cold_month_c"),
        ("Heat taken by liquid", "liquid.capture_pct liquid.it_share_pct"),
    ],
    "uptime": [
        ("Expected availability", "uptime.tier uptime.target_pct uptime.planned_h " + REDUNDANCY),
        ("One power path", "uptime.planned_h ups.redundancy"),
        ("Uptime must be", "uptime.target_pct"),
    ],
}

# "Missing: …" of a Tier → where to add it
TIER_FIELDS = {"UPS modules": "ups.redundancy", "power path": "ups.redundancy transformer.redundancy",
               "generators": "generator.redundancy generator.units_redundant",
               "cooling units": "cooling.redundancy cooling.redundant_units", "chillers": "cooling.redundancy cooling.redundant_units"}
PRICES = {"UPS": "ups", "Batteries": "battery", "Generators": "gen", "Transformers": "tx", "Cooling units": "cool", "Chillers": "chiller",
          "Liquid cooling": "liquid", "Racks with PDUs": "rack", "Building": "building", "Other, lump sum": "other"}


def _split(text: str) -> list[tuple[str, str]]:
    return [tuple(t.split(".", 1)) for t in dict.fromkeys(text.split())]  # type: ignore[misc]


def _number(raw) -> float | None:
    try:
        return float(str(raw).replace(",", "").strip().rstrip("%"))
    except ValueError:
        return None


def rule(calc: str, message: str) -> str:
    """What stays the same in a message while its numbers change; used to see whether it is solved."""
    if calc == "uptime" and "Missing:" in message:
        return "Missing:"
    if calc == "cost" and message.startswith("No price"):
        return "No price"
    return next((pattern for pattern, _ in RULES.get(calc, ()) if re.search(pattern, message)), re.escape(message))


def fields(calc: str, message: str, raw: dict | None = None) -> list[tuple[str, str]]:
    """[(tab, field)] to change for this message. ``raw`` holds the entries of the tab, to find blank or impossible values."""
    spec = BY_ID[calc].fields
    named = [(calc, f.key) for f in spec if f"'{f.label}'" in message]  # "'Number of racks' is blank"
    if named:
        return named
    if calc == "uptime" and "Missing:" in message:
        missing = message.split("Missing:", 1)[1]
        return _split(" ".join(v for k, v in TIER_FIELDS.items() if k in missing) + " uptime.tier")
    if calc == "cost" and message.startswith("No price"):
        return [("cost", f"price_{key}") for name, key in PRICES.items() if re.search(rf"[:,] {re.escape(name)}(,|\.)", message)]
    pattern = rule(calc, message)
    known = next((_split(f) for p, f in RULES.get(calc, ()) if p == pattern), [])
    if known:
        return known
    wrong = []  # "… must be > 0": the entries that are blank, zero or negative although the usual value is not
    for f in spec if raw else ():
        if f.kind in ("float", "int") and isinstance(f.default, (int, float)):
            n = _number(raw.get(f.key))
            if n is None or n <= 0 < f.default or n < 0 <= f.default:
                wrong.append((calc, f.key))
    return wrong


ALL_FIELDS = {(c.id, f.key) for c in CALCS for f in c.fields}
