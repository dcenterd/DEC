"""Datacenter capacity planner: installed equipment → IT and non-IT capacity.

The other calculators size equipment *from* a load.  This one works the other
way: given the racks, rack PDUs, UPS, cooling, generators and transformers that
are (or will be) installed, it finds

* the largest IT load each component can support (after redundancy and
  loading limits),
* the component that limits the facility,
* the non-IT load (UPS and distribution losses, cooling plant, lighting,
  other) that goes with that IT load, and the PUE,
* each component's loading and headroom at the design IT load.

Non-IT model (all linear in the IT load P, so every limit has a closed form):

    UPS output          P_ups  = P × (1 + d)            d = distribution loss
    UPS input           P_in   = P × (1 + d) / η        η = UPS efficiency
    Heat to remove      Q      = h × P + L              h = (1 + d) / η, L = lighting
    Cooling electrical  P_cool = Q / COP
    Total load          P_tot  = a × P + b
                        a = h × (1 + 1/COP)
                        b = L × (1 + 1/COP) + other
"""

from __future__ import annotations

import math

from .report import Result, fmt
from .tables import SQRT3

UPS_TYPES = ["Modular", "Standalone"]
UPS_REDUNDANCY = ["N", "N+1", "N+2", "2N", "2(N+1)"]
TR_REDUNDANCY = ["N", "N+1", "2N"]
PDU_PHASES = ["1-phase", "3-phase"]


def _active_units(units: int, redundancy: str) -> tuple[float, str]:
    """Units that may carry load after the redundancy allowance."""
    if redundancy == "N":
        return units, f"{units}"
    if redundancy == "N+1":
        return units - 1, f"{units} − 1"
    if redundancy == "N+2":
        return units - 2, f"{units} − 2"
    if redundancy == "2N":
        if units % 2:
            raise ValueError("2N needs an even number of units (two equal systems).")
        return units / 2, f"{units} / 2"
    if redundancy == "2(N+1)":
        if units % 2:
            raise ValueError("2(N+1) needs an even number of units (two equal systems).")
        return units / 2 - 1, f"{units} / 2 − 1"
    raise ValueError(f"Unknown redundancy '{redundancy}'")


def pdu_kw(phase: str, voltage: float, amps: float, pf: float, max_loading_pct: float) -> float:
    """Usable kW of one rack PDU."""
    k = SQRT3 if phase == "3-phase" else 1.0
    return k * voltage * amps / 1000 * pf * max_loading_pct / 100


def capacity_plan(
        # racks
        racks: int, kw_per_rack: float, diversity: float,
        # rack PDU
        pdu_phase: str, pdu_voltage: float, pdu_amps: float, pdus_per_rack: int,
        pdu_ab_feed: bool, pdu_max_loading_pct: float, it_pf: float,
        # UPS
        ups_type: str, ups_unit_kva: float, ups_units: int, ups_modules_per_frame: int,
        ups_frame_kva: float, ups_redundancy: str, ups_pf: float,
        ups_max_loading_pct: float, ups_eff_pct: float, dist_loss_pct: float,
        # cooling
        cool_unit_kw: float, cool_units: int, cool_redundant: int, cop: float,
        # generator
        gen_unit_kva: float, gen_units: int, gen_redundant: int, gen_pf: float,
        gen_derate_pct: float, gen_max_loading_pct: float,
        # transformer
        tr_unit_kva: float, tr_units: int, tr_redundancy: str, tr_max_loading_pct: float,
        facility_pf: float,
        # other non-IT
        lighting_kw: float, other_kw: float,
        # PDU from a datasheet (0 / "" = use V × I only)
        pdu_rated_kva: float = 0.0, pdu_part: str = "",
        # part numbers of datasheet equipment (shown in inputs and BOM)
        ups_part: str = "", cool_part: str = "", gen_part: str = "",
        std: str = "IEC") -> Result:
    # ---------------------------------------------------------------- checks
    for name, v in (("Racks", racks), ("kW per rack", kw_per_rack), ("PDU voltage", pdu_voltage),
                    ("PDU current", pdu_amps), ("PDUs per rack", pdus_per_rack),
                    ("UPS rating", ups_unit_kva), ("UPS units/frames", ups_units),
                    ("Cooling unit capacity", cool_unit_kw), ("Cooling units", cool_units),
                    ("COP", cop), ("Generator rating", gen_unit_kva), ("Generators", gen_units),
                    ("Transformer rating", tr_unit_kva), ("Transformers", tr_units)):
        if v <= 0:
            raise ValueError(f"{name} must be > 0")
    for name, v in (("Diversity", diversity), ("IT PF", it_pf), ("UPS PF", ups_pf),
                    ("Generator PF", gen_pf), ("Total load PF", facility_pf)):
        if not 0 < v <= 1:
            raise ValueError(f"{name} must be between 0 and 1")
    if ups_type == "Modular" and ups_modules_per_frame <= 0:
        raise ValueError("Modules per frame must be > 0")
    if pdu_ab_feed and pdus_per_rack % 2:
        raise ValueError("A+B feed needs an even number of PDUs per rack.")
    if lighting_kw < 0 or other_kw < 0 or dist_loss_pct < 0:
        raise ValueError("Lighting, other loads and distribution losses cannot be negative")

    r = Result("Datacenter Capacity — IT and non-IT load from installed equipment", std)
    r.inp("Racks", racks)
    r.inp("Design load per rack", kw_per_rack, "kW")
    r.inp("Diversity factor", diversity)
    if pdu_part:
        r.inp("Rack PDU part number", pdu_part)
    r.inp("Rack PDU", f"{pdu_phase} {fmt(pdu_voltage)} V {fmt(pdu_amps)} A × {pdus_per_rack}"
          f"{' (A+B feed)' if pdu_ab_feed else ''}")
    if ups_type == "Modular":
        r.inp("UPS", f"Modular: {ups_units} frame(s) × {ups_modules_per_frame} × "
              f"{fmt(ups_unit_kva)} kVA modules, {ups_redundancy}")
    else:
        r.inp("UPS", f"Standalone: {ups_units} × {fmt(ups_unit_kva)} kVA, {ups_redundancy}")
    for lbl, pn in (("UPS part number", ups_part), ("Cooling unit part number", cool_part),
                    ("Generator part number", gen_part)):
        if pn:
            r.inp(lbl, pn)
    r.inp("UPS efficiency / max loading", f"{fmt(ups_eff_pct)} % / {fmt(ups_max_loading_pct)} %")
    r.inp("Cooling", f"{cool_units} × {fmt(cool_unit_kw)} kW (N+{cool_redundant}), COP {fmt(cop)}")
    r.inp("Generator", f"{gen_units} × {fmt(gen_unit_kva)} kVA (N+{gen_redundant}), PF {gen_pf}")
    r.inp("Transformer", f"{tr_units} × {fmt(tr_unit_kva)} kVA ({tr_redundancy})")
    r.inp("Lighting / other non-IT", f"{fmt(lighting_kw)} kW / {fmt(other_kw)} kW")

    eta = ups_eff_pct / 100
    d = dist_loss_pct / 100

    # ---------------------------------------------------------------- racks & PDU
    r.section("Racks and rack PDUs")
    k_txt = "1.732" if pdu_phase == "3-phase" else "1"
    s_vi = r.step("PDU apparent power from V × I", "S_VI = k × V × I / 1000   (k = √3 for 3φ, 1 for 1φ)",
                  f"S_VI = {k_txt} × {fmt(pdu_voltage)} × {fmt(pdu_amps)} / 1000",
                  (SQRT3 if pdu_phase == "3-phase" else 1.0) * pdu_voltage * pdu_amps / 1000, "kVA")
    s_pdu = s_vi
    if pdu_rated_kva > 0:
        s_pdu = r.step("PDU rating (datasheet load capacity, capped by V × I)",
                       "S_pdu = min(S_rated, S_VI)", f"S_pdu = min({fmt(pdu_rated_kva)}, {fmt(s_vi)})",
                       min(pdu_rated_kva, s_vi), "kVA")
    p_pdu = r.step("Usable power of one rack PDU", "P_pdu = S_pdu × PF × loading",
                   f"P_pdu = {fmt(s_pdu)} × {it_pf} × {fmt(pdu_max_loading_pct)}/100",
                   s_pdu * it_pf * pdu_max_loading_pct / 100, "kW")
    carrying = pdus_per_rack / 2 if pdu_ab_feed else pdus_per_rack
    p_rack_pdu = r.step("Rack power the PDUs can deliver",
                        "P_rack,PDU = PDUs carrying load × P_pdu" +
                        ("   (A+B: one feed must carry the whole rack)" if pdu_ab_feed else ""),
                        f"P_rack,PDU = {fmt(carrying)} × {fmt(p_pdu)}", carrying * p_pdu, "kW")
    p_rack = r.step("Usable power per rack", "P_rack = min(design kW/rack, P_rack,PDU)",
                    f"P_rack = min({fmt(kw_per_rack)}, {fmt(p_rack_pdu)})",
                    min(kw_per_rack, p_rack_pdu), "kW")
    lim_rack = r.step("IT capacity the rack PDUs can deliver", "P_max,rack = racks × P_rack,PDU × diversity",
                      f"P_max,rack = {racks} × {fmt(p_rack_pdu)} × {diversity}",
                      racks * p_rack_pdu * diversity, "kW")
    p_design = r.step("Design IT load", "P_IT = racks × kW/rack × diversity",
                      f"P_IT = {racks} × {fmt(kw_per_rack)} × {diversity}",
                      racks * kw_per_rack * diversity, "kW")
    if p_rack_pdu < kw_per_rack:
        r.warn(f"Rack PDUs deliver only {fmt(p_rack_pdu)} kW per rack, below the "
               f"{fmt(kw_per_rack)} kW design. Choose a larger PDU or add PDUs.")
    else:
        r.ok(f"Rack PDUs ({fmt(p_rack_pdu)} kW per rack) cover the {fmt(kw_per_rack)} kW design.")

    # ---------------------------------------------------------------- UPS
    r.section(f"UPS — {ups_type.lower()}, {ups_redundancy}")
    if ups_type == "Modular":
        units = r.step("Power modules installed", "M = frames × modules per frame",
                       f"M = {ups_units} × {ups_modules_per_frame}",
                       ups_units * ups_modules_per_frame, "modules")
        unit_word = "modules"
    else:
        units = ups_units
        unit_word = "units"
    active, active_s = _active_units(int(units), ups_redundancy)
    if active <= 0:
        raise ValueError(f"{ups_redundancy} leaves no UPS {unit_word} to carry load; add {unit_word}.")
    r.step(f"UPS {unit_word} carrying load", f"n = installed − redundant ({ups_redundancy})",
           f"n = {active_s}", active, unit_word)
    s_ups = r.step("Usable UPS kVA", "S_ups = n × S_unit", f"S_ups = {fmt(active)} × {fmt(ups_unit_kva)}",
                   active * ups_unit_kva, "kVA")
    if ups_type == "Modular" and ups_frame_kva > 0:
        frames_active = ups_units / 2 if ups_redundancy.startswith("2") else ups_units
        cap = frames_active * ups_frame_kva
        if s_ups > cap:
            s_ups = r.step("Limited by frame rating", "S_ups = frames carrying load × S_frame",
                           f"S_ups = {fmt(frames_active)} × {fmt(ups_frame_kva)}", cap, "kVA")
            r.warn(f"The UPS frames ({fmt(ups_frame_kva)} kVA) cap capacity below the installed modules.")
    pf_u = min(ups_pf, it_pf)
    u_kw = r.step("Usable UPS kW", "P_ups = S_ups × min(PF_ups, PF_load) × loading",
                  f"P_ups = {fmt(s_ups)} × {pf_u} × {fmt(ups_max_loading_pct)}/100",
                  s_ups * pf_u * ups_max_loading_pct / 100, "kW")
    lim_ups = r.step("IT capacity of the UPS", "P_max,UPS = P_ups / (1 + d)   (d = distribution loss)",
                     f"P_max,UPS = {fmt(u_kw)} / (1 + {d})", u_kw / (1 + d), "kW")

    # ---------------------------------------------------------------- non-IT model
    r.section("Non-IT load model")
    h = r.step("Heat per kW of IT (UPS input)", "h = (1 + d) / η", f"h = (1 + {d}) / {eta}",
               (1 + d) / eta, "kW/kW")
    a = r.step("Total load kW per kW of IT (incl. ≈1.5 % transformer, switchgear and cable losses)",
               "a = h × (1 + 1/COP) × 1.015", f"a = {fmt(h)} × (1 + 1/{fmt(cop)}) × 1.015",
               h * (1 + 1 / cop) * 1.015, "kW/kW")
    b = r.step("Fixed non-IT load", "b = (L × (1 + 1/COP) + other) × 1.015",
               f"b = ({fmt(lighting_kw)} × (1 + 1/{fmt(cop)}) + {fmt(other_kw)}) × 1.015",
               (lighting_kw * (1 + 1 / cop) + other_kw) * 1.015, "kW")
    r.note("P_total = a × P_IT + b. Heat Q = h × P_IT + lighting; cooling electrical = Q / COP.")
    r.note("'Other' loads (BMS, security, offices, generator block heaters, humidifiers) are "
           "counted in the total load but not in white-space heat.")

    # ---------------------------------------------------------------- cooling
    r.section(f"Cooling — N+{cool_redundant}")
    n_cool = cool_units - cool_redundant
    if n_cool <= 0:
        raise ValueError("Redundant cooling units must be fewer than installed units.")
    q_cool = r.step("Usable cooling capacity", "Q_cool = (units − redundant) × Q_unit",
                    f"Q_cool = ({cool_units} − {cool_redundant}) × {fmt(cool_unit_kw)}",
                    n_cool * cool_unit_kw, "kW")
    lim_cool = r.step("IT capacity of the cooling", "P_max,cool = (Q_cool − L) / h",
                      f"P_max,cool = ({fmt(q_cool)} − {fmt(lighting_kw)}) / {fmt(h)}",
                      max(0.0, (q_cool - lighting_kw) / h), "kW")

    # ---------------------------------------------------------------- generator
    r.section(f"Generator — N+{gen_redundant}")
    n_gen = gen_units - gen_redundant
    if n_gen <= 0:
        raise ValueError("Redundant generators must be fewer than installed generators.")
    g_kw = r.step("Usable generator kW",
                  "P_gen = (units − redundant) × S_unit × PF × derate × loading",
                  f"P_gen = ({gen_units} − {gen_redundant}) × {fmt(gen_unit_kva)} × {gen_pf} × "
                  f"{fmt(gen_derate_pct)}/100 × {fmt(gen_max_loading_pct)}/100",
                  n_gen * gen_unit_kva * gen_pf * gen_derate_pct / 100 * gen_max_loading_pct / 100, "kW")
    lim_gen = r.step("IT capacity of the generators", "P_max,gen = (P_gen − b) / a",
                     f"P_max,gen = ({fmt(g_kw)} − {fmt(b)}) / {fmt(a)}", max(0.0, (g_kw - b) / a), "kW")
    r.note("UPS rectifier oversizing and motor starting are not checked here: see the Generator tab.")

    # ---------------------------------------------------------------- transformer
    r.section(f"Transformer — {tr_redundancy}")
    n_tr, n_tr_s = _active_units(tr_units, tr_redundancy)
    if n_tr <= 0:
        raise ValueError(f"{tr_redundancy} leaves no transformer to carry load; add transformers.")
    t_kva = r.step("Usable transformer kVA", "S_tr = (transformers carrying load) × S_unit × loading",
                   f"S_tr = ({n_tr_s}) × {fmt(tr_unit_kva)} × {fmt(tr_max_loading_pct)}/100",
                   n_tr * tr_unit_kva * tr_max_loading_pct / 100, "kVA")
    t_kw = r.step("Usable transformer kW", "P_tr = S_tr × PF_total",
                  f"P_tr = {fmt(t_kva)} × {facility_pf}", t_kva * facility_pf, "kW")
    lim_tr = r.step("IT capacity of the transformers", "P_max,tr = (P_tr − b) / a",
                    f"P_max,tr = ({fmt(t_kw)} − {fmt(b)}) / {fmt(a)}", max(0.0, (t_kw - b) / a), "kW")

    # ---------------------------------------------------------------- summary
    limits = {"Racks / PDU": lim_rack, "UPS": lim_ups, "Cooling": lim_cool,
              "Generator": lim_gen, "Transformer": lim_tr}
    limiting = min(limits, key=limits.get)
    p_max = limits[limiting]
    r.section("Site capacity")
    r.step("Maximum IT load", "P_IT,max = min(all component limits)",
           "min(" + ", ".join(f"{k} {fmt(v)}" for k, v in limits.items()) + ")", p_max, "kW")
    r.note(f"Limiting component: {limiting}.")
    nonit_max = r.step("Non-IT load at maximum IT", "P_nonIT = (a − 1) × P_IT,max + b",
                       f"P_nonIT = ({fmt(a)} − 1) × {fmt(p_max)} + {fmt(b)}", (a - 1) * p_max + b, "kW")
    tot_max = p_max + nonit_max
    r.step("Total load at maximum IT", "P_total = P_IT,max + P_nonIT",
           f"P_total = {fmt(p_max)} + {fmt(nonit_max)}", tot_max, "kW")

    r.section("Loading and headroom at design IT load")
    ups_out = p_design * (1 + d)
    ups_loss = ups_out * (1 / eta - 1)
    dist_loss = p_design * d
    heat = p_design * h + lighting_kw
    cool_el = heat / cop
    upstream = (p_design + ups_loss + dist_loss + cool_el + lighting_kw + other_kw) * 0.015
    total = p_design + ups_loss + dist_loss + cool_el + lighting_kw + other_kw + upstream
    nonit = total - p_design
    r.step("UPS losses", "P_UPS,loss = P_IT × (1 + d) × (1/η − 1)",
           f"{fmt(p_design)} × (1 + {d}) × (1/{eta} − 1)", ups_loss, "kW")
    r.step("Distribution losses", "P_dist = P_IT × d", f"{fmt(p_design)} × {d}", dist_loss, "kW")
    r.step("Heat to remove", "Q = h × P_IT + L", f"{fmt(h)} × {fmt(p_design)} + {fmt(lighting_kw)}",
           heat, "kW")
    r.step("Cooling plant electrical", "P_cool = Q / COP", f"{fmt(heat)} / {fmt(cop)}", cool_el, "kW")
    r.step("Transformer / switchgear / cable losses (≈ 1.5 %)", "P_up = 0.015 × ΣP", "", upstream, "kW")
    r.step("Non-IT load", "P_nonIT = UPS + dist + cooling + lighting + other + upstream losses",
           f"{fmt(ups_loss)} + {fmt(dist_loss)} + {fmt(cool_el)} + {fmt(lighting_kw)} + "
           f"{fmt(other_kw)} + {fmt(upstream)}", nonit, "kW")
    r.step("Total load", "P_total = P_IT + P_nonIT", f"{fmt(p_design)} + {fmt(nonit)}", total, "kW")
    pue = r.step("Design-point PUE (power ratio; annual PUE uses energy, ISO/IEC 30134-2)",
                 "PUE = P_total / P_IT", f"{fmt(total)} / {fmt(p_design)}",
                 total / p_design, "")
    loads = {  # component: (required, usable, unit)
        "Racks / PDU": (p_design, lim_rack, "kW IT"),
        "UPS": (ups_out, u_kw, "kW"),
        "Cooling": (heat, q_cool, "kW heat"),
        "Generator": (total, g_kw, "kW"),
        "Transformer": (total / facility_pf, t_kva, "kVA"),
    }
    keys = {"Racks / PDU": "rack", "UPS": "ups", "Cooling": "cooling",
            "Generator": "generator", "Transformer": "transformer"}
    for comp, (req, usable, unit) in loads.items():
        pct = req / usable * 100 if usable > 0 else float("inf")
        r.step(f"{comp}: required vs usable", "Loading = required / usable × 100",
               f"{fmt(req)} / {fmt(usable)} {unit} × 100", pct, "%")
        r.links[f"load_{keys[comp]}"] = pct
        if pct > 100:
            r.warn(f"{comp} is overloaded at design load: {fmt(req)} of {fmt(usable)} {unit} "
                   f"({fmt(pct)} %).")
        else:
            r.ok(f"{comp}: {fmt(pct)} % loaded, headroom {fmt(usable - req)} {unit}.")

    # ---------------------------------------------------------------- outputs
    r.out("it_design_kw", "Design IT load", p_design, "kW")
    r.out("it_max_kw", "Maximum IT capacity", p_max, "kW")
    r.out("limiting", "Limiting component", limiting)
    r.out("it_headroom_kw", "IT headroom (max − design)", p_max - p_design, "kW")
    r.out("nonit_kw", "Non-IT load at design", nonit, "kW")
    r.out("total_kw", "Total load at design", total, "kW")
    r.out("pue", "PUE at design", pue)
    r.out("nonit_max_kw", "Non-IT load at maximum IT", nonit_max, "kW")
    r.out("total_max_kw", "Total load at maximum IT", tot_max, "kW")
    for comp, v in limits.items():
        r.out(f"lim_{keys[comp]}", f"IT limit — {comp}", v, "kW")
    r.chart("bars", "IT capacity each component allows", unit="kW IT",
            items=[(comp, v, "critical" if comp == limiting else "s1") for comp, v in limits.items()],
            limits=[(p_design, "design IT")])
    r.chart("bars", "Total load at design", unit="kW",
            items=[(lbl, v, role) for lbl, v, role in (
                ("IT", p_design, "s1"), ("Cooling plant", cool_el, "s2"), ("UPS losses", ups_loss, "s2"),
                ("Distribution losses", dist_loss, "s2"), ("Lighting + other", lighting_kw + other_kw, "s2"),
                ("Upstream losses", upstream, "s2"), ("Total load", total, "s3")) if v > 0])
    if p_design > p_max:
        r.warn(f"Design IT load {fmt(p_design)} kW exceeds the site capacity "
               f"{fmt(p_max)} kW (limited by {limiting}).")

    # ---------------------------------------------------------------- BOM
    g = "Capacity"
    r.add_bom("Racks", racks, "pcs", f"{fmt(kw_per_rack)} kW design", g)
    r.add_bom("Rack PDUs", racks * pdus_per_rack, "pcs",
              (f"{pdu_part}, " if pdu_part else "") + f"{pdu_phase} {fmt(pdu_voltage)} V {fmt(pdu_amps)} A", g)
    if ups_type == "Modular":
        r.add_bom("UPS frames", ups_units, "pcs",
                  f"modular, {fmt(ups_frame_kva) + ' kVA frame' if ups_frame_kva else 'frame'}", g)
        r.add_bom("UPS power modules", ups_units * ups_modules_per_frame, "pcs",
                  (f"{ups_part}, " if ups_part else "") + f"{fmt(ups_unit_kva)} kVA, {ups_redundancy}", g)
    else:
        r.add_bom("UPS units", ups_units, "pcs", (f"{ups_part}, " if ups_part else "") +
                  f"standalone {fmt(ups_unit_kva)} kVA, {ups_redundancy}", g)
    r.add_bom("Cooling units", cool_units, "pcs", (f"{cool_part}, " if cool_part else "") +
              f"{fmt(cool_unit_kw)} kW, N+{cool_redundant}", g)
    r.add_bom("Generators", gen_units, "pcs", (f"{gen_part}, " if gen_part else "") +
              f"{fmt(gen_unit_kva)} kVA, N+{gen_redundant}", g)
    r.add_bom("Transformers", tr_units, "pcs", f"{fmt(tr_unit_kva)} kVA, {tr_redundancy}", g)
    r.general_note("Assumed: rack PDU loading limit (80 % continuous by default), UPS in cooled space "
                   "(all UPS losses become heat), distribution losses downstream of the UPS.")
    r.general_note("Preliminary capacity check. Verify against manufacturer data before construction.")
    return r


def defaults(std: str = "IEC") -> dict:
    """Worked-example values (also used by the GUI)."""
    nec = std == "NEC"
    return dict(
        racks=100, kw_per_rack=10.0, diversity=0.9,
        pdu_phase="3-phase", pdu_voltage=208.0 if nec else 400.0, pdu_amps=50.0 if nec else 32.0,
        pdus_per_rack=2, pdu_ab_feed=True, pdu_max_loading_pct=80.0, it_pf=0.95,
        ups_type="Modular", ups_unit_kva=100.0, ups_units=2, ups_modules_per_frame=12,
        ups_frame_kva=1200.0, ups_redundancy="2N", ups_pf=1.0, ups_max_loading_pct=90.0,
        ups_eff_pct=96.0, dist_loss_pct=2.0,
        cool_unit_kw=150.0, cool_units=9, cool_redundant=1, cop=4.0,
        gen_unit_kva=2000.0, gen_units=2, gen_redundant=1, gen_pf=0.8,
        gen_derate_pct=100.0, gen_max_loading_pct=90.0,
        tr_unit_kva=2000.0, tr_units=2, tr_redundancy="2N",
        tr_max_loading_pct=80.0, facility_pf=0.95,
        lighting_kw=3.0, other_kw=20.0, pdu_rated_kva=0.0, pdu_part="",
        ups_part="", cool_part="", gen_part="",
    )
