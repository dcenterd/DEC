"""Fire suppression agent quantity, lighting and unit conversion."""

from __future__ import annotations

import math

from .report import Result, fmt
from .tables import (ALTITUDE_CORRECTION_FT, IEC_SIZES_MM2, KW_PER_TR, LS_TO_GPM, M3S_TO_CFM,
                     NEC_AREA_MM2, NEC_SIZES, SQRT3, W_TO_BTUH, interp, nec_label)

# agent: (k1, k2) specific-vapour constants S = k1 + k2·T [m³/kg],
#        minimum Class A design % (NFPA 2001 / UL practice), minimum Class A design % (ISO 14520),
#        NOAEL %
# ISO values: HFC-227ea 7.9 % (ISO 14520-9:2019 Table 4), IG-541 39.9 % (ISO 14520-15:2015
# Table 4); FK-5-1-12 5.3 % (ISO 14520-5) and IG-55 40.3 % (ISO 14520-14) — check the latter two
# against the current part of ISO 14520.
AGENTS = {
    "HFC-227ea (FM-200)": (0.1269, 0.0005131, 7.0, 7.9, 9.0),
    "FK-5-1-12 (ex-Novec 1230)": (0.0664, 0.0002741, 4.5, 5.3, 10.0),
    "IG-541 (Inergen)": (0.65799, 0.00239, 38.5, 39.9, 43.0),
    "IG-55 (Argonite)": (0.6598, 0.00242, 40.3, 40.3, 43.0),
}
# Default contents of one cylinder when the field is left blank: halocarbon kg, inert gas m³
# (80 L cylinder at 200 bar ≈ 16 m³; 300 bar ≈ 24 m³ — use the supplier's figure).
CYLINDER_DEFAULT = {"halocarbon": 100.0, "inert": 16.0}


def fire_suppression(agent: str, room_l: float, room_w: float, room_h: float,
                     floor_void_h: float, ceiling_void_h: float, design_conc: float | None,
                     min_temp_c: float, altitude_m: float, per_cylinder: float | None,
                     nozzle_area_m2: float = 50.0, std: str = "IEC") -> Result:
    k1, k2, conc_nfpa, conc_iso, noael = AGENTS[agent]
    conc_default = conc_iso if std == "IEC" else conc_nfpa
    c = design_conc if design_conc else conc_default
    inert = agent.startswith("IG")
    if not per_cylinder:
        per_cylinder = CYLINDER_DEFAULT["inert" if inert else "halocarbon"]
    if nozzle_area_m2 <= 0 or per_cylinder <= 0:
        raise ValueError("Agent per cylinder and nozzle coverage must be > 0")
    r = Result("Gaseous Fire Suppression — Agent Quantity (NFPA 2001 / ISO 14520)", std)
    r.inp("Agent", agent)
    r.inp("Room L × W × H", f"{room_l} × {room_w} × {room_h} m")
    r.inp("Raised-floor void height", floor_void_h, "m")
    r.inp("Ceiling void height", ceiling_void_h, "m")
    r.inp("Design concentration", c, "%" + ("" if design_conc else
          f" (minimum Class A, {'ISO 14520' if std == 'IEC' else 'NFPA 2001'})"))
    r.inp("Minimum protected-space temperature", min_temp_c, "°C")
    r.inp("Altitude", altitude_m, "m")
    r.inp("Agent per cylinder", per_cylinder, "m³" if inert else "kg")

    r.section("Protected volume")
    a = room_l * room_w
    v_room = r.step("Room volume", "V1 = L × W × H", f"{room_l} × {room_w} × {room_h}", a * room_h, "m³")
    v_fv = r.step("Floor void volume", "V2 = L × W × h_floor", f"{room_l} × {room_w} × {floor_void_h}",
                  a * floor_void_h, "m³")
    v_cv = r.step("Ceiling void volume", "V3 = L × W × h_ceiling", f"{room_l} × {room_w} × {ceiling_void_h}",
                  a * ceiling_void_h, "m³")
    v = r.step("Total protected volume", "V = V1 + V2 + V3", f"{fmt(v_room)} + {fmt(v_fv)} + {fmt(v_cv)}",
               v_room + v_fv + v_cv, "m³")

    r.section("Agent quantity")
    s = r.step("Specific vapour volume at min. temperature", "S = k1 + k2 × T",
               f"S = {k1} + {k2} × {min_temp_c}", k1 + k2 * min_temp_c, "m³/kg")
    acf = r.step("Altitude correction factor (NFPA 2001 Table)", "interpolated by altitude",
                 f"{altitude_m} m = {fmt(altitude_m * 3.281)} ft",
                 interp(altitude_m * 3.281, ALTITUDE_CORRECTION_FT), "")
    if inert:
        vs = k1 + k2 * 21
        x = r.step("Agent volume (inert gas)", "X = 2.303 × (Vs/S) × log10(100/(100 − C)) × V",
                   f"X = 2.303 × ({fmt(vs)}/{fmt(s)}) × log10(100/(100 − {c})) × {fmt(v)}",
                   2.303 * (vs / s) * math.log10(100 / (100 - c)) * v, "m³")
        q = r.step("Altitude-corrected agent volume", "X_c = X × ACF", f"{fmt(x)} × {fmt(acf)}", x * acf, "m³")
        unit = "m³"
    else:
        w = r.step("Agent mass (halocarbon flooding)", "W = (V / S) × C / (100 − C)",
                   f"W = ({fmt(v)} / {fmt(s)}) × {c} / (100 − {c})", v / s * c / (100 - c), "kg")
        q = r.step("Altitude-corrected agent mass", "W_c = W × ACF", f"{fmt(w)} × {fmt(acf)}", w * acf, "kg")
        unit = "kg"
    cyl = r.step("Cylinders", "n = ⌈Q / per-cylinder⌉", f"n = ⌈{fmt(q)} / {fmt(per_cylinder)}⌉",
                 math.ceil(q / per_cylinder), "cylinders")
    levels = 1 + (floor_void_h > 0) + (ceiling_void_h > 0)
    nozzles = r.step("Discharge nozzles (listed coverage per nozzle, each level)",
                     "n_noz = ⌈A / A_nozzle⌉ × levels",
                     f"⌈{fmt(a)}/{fmt(nozzle_area_m2)}⌉ × {levels}",
                     math.ceil(a / nozzle_area_m2) * levels, "pcs")
    r.note("Discharge time: halocarbons ≤ 10 s; inert gases 60 s to 95 % of design concentration "
           "(ISO 14520, NFPA Class B) — NFPA 2001 allows up to 120 s for Class A and C hazards.")

    r.chart("bars", "Design concentration vs safety limit", unit="%",
            items=[("Design concentration", c, "critical" if c > noael else "s1")],
            limits=[(noael, f"NOAEL {noael:g} %"), (conc_default, f"min. {conc_default:g} %")])
    r.chart("bars", f"Agent quantity ({unit})", unit=unit,
            items=[("Required", q, "s1"), (f"{cyl} cylinders", cyl * per_cylinder, "s2")])
    r.out("agent_qty", "Agent quantity", q, unit)
    r.out("cylinders", "Cylinders", cyl)
    r.out("protected_volume", "Protected volume", v, "m³")
    r.add_bom(f"{agent} agent", round(q, 1), unit, f"{c}% design concentration", "Fire")
    r.add_bom("Agent cylinders with valves & actuators", cyl, "pcs", f"{fmt(per_cylinder)} {unit} each", "Fire")
    r.add_bom("Discharge nozzles", nozzles, "pcs", "room, floor void, ceiling void", "Fire")
    r.add_bom("Pressure-relief vent", 1, "pcs", "free area per supplier's pressure-relief calculation", "Fire")
    r.add_bom("Detection: VESDA / aspirating + 2 × point detectors (double knock)", 1, "set", "", "Fire")
    r.add_bom("Room integrity (door-fan) test", 1, "test", "ISO 14520 Annex E, 10-min hold time", "Fire")
    if design_conc and design_conc < conc_default:
        r.warn(f"Design concentration {design_conc}% is below the minimum Class A value "
               f"{conc_default}% ({'ISO 14520' if std == 'IEC' else 'NFPA 2001'}).")
    r.general_note("Class C (energised electrical) hazards: NFPA 2001 requires at least the Class C "
                   "minimum (cup-burner × 1.35 for halocarbons); check the supplier's listing, "
                   "especially above 480 V.")
    if agent.startswith("HFC"):
        r.warn("HFC-227ea: EU F-gas Regulation 2024/573 bans new fire-protection equipment with "
               "this F-gas from 1 Jan 2025 unless required for site safety; check local HFC "
               "phase-down rules (Kigali / US AIM Act) before specifying.")
    if agent.startswith("FK"):
        r.note("FK-5-1-12: 3M stopped making Novec 1230 at the end of 2025; the agent remains "
               "listed but confirm supply and PFAS regulation with the supplier.")
    if c > noael:
        r.warn(f"Design concentration {c}% exceeds NOAEL {noael}% — occupied spaces need "
               "pre-discharge delay/egress analysis (NFPA 2001 1.5).")
    else:
        r.ok(f"Design concentration {c}% ≤ NOAEL {noael}%: acceptable for normally occupied spaces.")
    r.general_note("Final design must use the supplier's listed flow-calculation software; this "
                   "is a preliminary quantity only.")
    return r


def lighting(area_m2: float, lux: float, lumens_per_fixture: float, uf: float, mf: float,
             watts_per_fixture: float, std: str = "IEC") -> Result:
    r = Result("Lighting — Lumen Method (EN 12464-1 / IES)", std)
    r.inp("Area", area_m2, "m²")
    r.inp("Required maintained illuminance", lux, "lux")
    r.inp("Luminaire output", lumens_per_fixture, "lm")
    r.inp("Utilisation factor (UF)", uf)
    r.inp("Maintenance factor (MF)", mf)
    r.inp("Luminaire power", watts_per_fixture, "W")
    r.section("Lumen method")
    phi = r.step("Total luminous flux required", "Φ = E × A / (UF × MF)",
                 f"Φ = {fmt(lux)} × {fmt(area_m2)} / ({uf} × {mf})", lux * area_m2 / (uf * mf), "lm")
    n = r.step("Luminaires", "N = ⌈Φ / Φ_lum⌉", f"N = ⌈{fmt(phi)} / {fmt(lumens_per_fixture)}⌉",
               math.ceil(phi / lumens_per_fixture), "pcs")
    p = r.step("Lighting load", "P = N × W", f"P = {n} × {fmt(watts_per_fixture)}", n * watts_per_fixture / 1000, "kW")
    r.step("Lighting power density", "LPD = P / A", f"{fmt(p * 1000)} / {fmt(area_m2)}", p * 1000 / area_m2, "W/m²")
    r.chart("bars", "Luminous flux", unit="klm",
            items=[("Required Φ", phi / 1000, "s1"), (f"{n} luminaires", n * lumens_per_fixture / 1000, "s2")])
    r.out("luminaires", "Luminaires", n, "pcs")
    r.out("lighting_kw", "Lighting load", p, "kW")
    r.add_bom("LED luminaires", n, "pcs", f"{fmt(lumens_per_fixture)} lm, {fmt(watts_per_fixture)} W", "Lighting")
    r.add_bom("Emergency luminaires (estimate ≈ 10 % — lay out per EN 1838 / NFPA 101)",
              math.ceil(n * 0.1), "pcs", "self-test, 1 h (EN 1838) / 90 min (NFPA 101) minimum", "Lighting")
    r.general_note("Data hall: 500 lux horizontal at 1 m in aisles and 200 lux vertical on rack "
                   "faces at 1 m (TIA-942 / EN 50600-2-1) — racks shade the floor, so check "
                   "vertical illuminance with a lighting software layout.")
    r.general_note("UF depends on the room index K = L·W / (Hm·(L + W)) and surface reflectances; "
                   "0.6 is optimistic for tall racks in narrow aisles — use the luminaire's UF table.")
    return r


# Grouped so the drop-down reads by topic.
UNIT_GROUPS = {
    "Electrical power": ["kW", "kVA", "kVAR", "A (current)", "W", "MW", "HP (mechanical)",
                         "HP (metric)"],
    "Heat / cooling": ["BTU/h", "TR (tons refrig.)", "kcal/h", "MBH (1000 BTU/h)"],
    "Energy": ["kWh", "MWh", "GJ", "MJ", "BTU", "therm", "L diesel", "US gal diesel"],
    "Air flow": ["m³/h", "m³/s", "CFM", "L/s"],
    "Water flow": ["L/s (water)", "m³/h (water)", "gpm (US)"],
    "Temperature": ["°C", "°F", "K", "Δ°C (difference)", "Δ°F (difference)"],
    "Length / rack": ["m", "mm", "ft", "in", "U (rack unit)"],
    "Area / density": ["m²", "ft²", "W/m²", "W/ft²", "kg/m² (floor load)", "lb/ft² (floor load)",
                       "kN/m² (floor load)"],
    "Cable size": ["mm²", "kcmil", "AWG"],
    "Pressure": ["bar", "psi", "kPa", "Pa", "inH₂O (in WC)", "mmH₂O"],
    "Volume / mass": ["L", "US gal", "UK gal", "m³", "kg", "lb", "tonne"],
    "Data": ["GB", "GiB", "TB", "TiB", "Gbit/s", "MB/s"],
    "Efficiency": ["PUE", "DCiE (%)"],
}
UNITS = [u for us in UNIT_GROUPS.values() for u in us]

DIESEL_MJ_PER_L = 38.6        # higher heating value ≈ 138,500 BTU/US gal (ENERGY STAR ≈ 0.138 MBtu/gal)
DIESEL_KWHE_PER_L = 4.0       # typical genset output ≈ 0.25 L/kWh at 75-100 % load
US_GAL_L, UK_GAL_L = 3.785412, 4.54609
INH2O_PA = 249.089            # inch of water column at 4 °C
U_MM = 44.45                  # 1 rack unit = 1.75 in (EIA-310 / IEC 60297)
FT2_PER_M2 = 10.7639
LBFT2_KGM2 = 4.88243


def _awg_mm2(awg: float) -> float:
    d_mm = 0.127 * 92 ** ((36 - awg) / 39)
    return math.pi / 4 * d_mm ** 2


def convert(value: float, unit: str, voltage: float = 400.0, pf: float = 0.9,
            phase: str = "3-phase", dt_k: float = 12.0, std: str = "IEC") -> Result:
    r = Result("Unit Converter", std)
    r.inp("Value", value, unit)
    v = value
    elec = unit in UNIT_GROUPS["Electrical power"]
    if elec:
        r.inp("Voltage (L-L for 3-phase)", voltage, "V")
        r.inp("Power factor", pf)
        r.inp("System", phase)
    if unit in UNIT_GROUPS["Air flow"] + UNIT_GROUPS["Water flow"]:
        r.inp("Temperature difference ΔT (for capacity)", dt_k, "K")
    r.section("Conversions")

    if elec:
        if not 0 < pf <= 1 or voltage <= 0:
            raise ValueError("PF must be 0-1 and voltage > 0")
        if phase == "DC":
            pf = 1.0
        k = SQRT3 if phase == "3-phase" else 1.0
        sin = math.sqrt(1 - pf ** 2)
        if unit in ("kW", "W", "MW", "HP (mechanical)", "HP (metric)"):
            kw = {"kW": v, "W": v / 1000, "MW": v * 1000, "HP (mechanical)": v * 0.745700,
                  "HP (metric)": v * 0.735499}[unit]
            kva = kw / pf
        elif unit == "kVA":
            kva, kw = v, v * pf
        elif unit == "kVAR":
            if sin == 0:
                raise ValueError("kVAR is zero at PF 1 — enter a PF below 1")
            kva = v / sin
            kw = kva * pf
        else:  # current
            kva = k * voltage * v / 1000
            kw = kva * pf
        r.step("Real power", "P = S × PF", f"{fmt(kva)} × {pf}", kw, "kW")
        r.step("Apparent power", "S = P / PF", f"{fmt(kw)} / {pf}", kva, "kVA")
        r.step("Reactive power", "Q = S × sin φ", f"{fmt(kva)} × {sin:.3f}", kva * sin, "kVAR")
        cf = ("I = S×1000 / (√3 × V)" if phase == "3-phase" else "I = S×1000 / V")
        r.step(f"Current ({phase}, {fmt(voltage)} V)", cf, f"{fmt(kva)}k / ({'1.732 × ' if k > 1 else ''}"
               f"{fmt(voltage)})", kva * 1000 / (k * voltage), "A")
        for vv in ((208, 400, 415, 480) if phase == "3-phase" else (120, 230, 240, 277)):
            if vv != voltage:
                r.step(f"Current at {vv} V {phase}", cf, "", kva * 1000 / (k * vv), "A")
        r.step("Watts", "W = kW × 1000", "", kw * 1000, "W")
        r.step("Horsepower (mechanical)", "HP = kW / 0.7457", "", kw / 0.745700, "HP")
        r.step("Horsepower (metric, PS/CV)", "hp = kW / 0.7355", "", kw / 0.735499, "hp")
        r.step("Heat output if all becomes heat", "BTU/h = kW × 3412.14", "", kw * 1000 * W_TO_BTUH, "BTU/h")
        r.step("Cooling needed", "TR = kW / 3.5169", "", kw / KW_PER_TR, "TR")
        r.step("Energy per hour", "kWh = kW × 1 h", "", kw, "kWh/h")
        r.step("Energy per year at constant load", "MWh = kW × 8760 / 1000", "", kw * 8.76, "MWh/yr")
        if phase != "DC":
            r.chart("triangle", "Power triangle", kw=kw, kvar=kva * sin, kva=kva, pf=pf)
        vs = (208, 400, 415, 480) if phase == "3-phase" else (120, 230, 240, 277)
        vs = sorted(set(vs) | {voltage})
        r.chart("bars", f"Current for {fmt(kva)} kVA by voltage ({phase})", unit="A",
                items=[(f"{fmt(vv)} V", kva * 1000 / (k * vv), "s2" if vv == voltage else "s1")
                       for vv in vs])
    elif unit in UNIT_GROUPS["Heat / cooling"]:
        kw = {"BTU/h": v / 1000 / W_TO_BTUH, "TR (tons refrig.)": v * KW_PER_TR,
              "kcal/h": v / 859.845, "MBH (1000 BTU/h)": v / W_TO_BTUH}[unit]
        r.step("kW", "", "", kw, "kW")
        r.step("BTU/h", "BTU/h = kW × 3412.14", f"{fmt(kw)} × 3412.14", kw * 1000 * W_TO_BTUH, "BTU/h")
        r.step("MBH", "MBH = BTU/h / 1000", "", kw * W_TO_BTUH, "MBH")
        r.step("Tons of refrigeration", "TR = kW / 3.5169 (12,000 BTU/h)", f"{fmt(kw)} / 3.5169",
               kw / KW_PER_TR, "TR")
        r.step("kcal/h", "kcal/h = kW × 859.85", f"{fmt(kw)} × 859.85", kw * 859.845, "kcal/h")
        r.step("Air flow to remove it at 12 K (ρ 1.2, cp 1.005)", "Q = P / (ρ cp ΔT)", "",
               kw / (1.2 * 1.005 * 12) * 3600, "m³/h")
        r.step("Chilled-water flow at 6 K", "Q = P / (cp ΔT)", "", kw / (4.186 * 6), "L/s")
        dts = [4 + 0.5 * i for i in range(33)]  # 4 … 20 K
        r.chart("line", f"Airflow to remove {fmt(kw)} kW vs air ΔT",
                series=[("Airflow", [(d, kw / (1.2 * 1.005 * d) * 3600) for d in dts], "s1")],
                x_label="Air ΔT, K", y_label="m³/h", x_unit="K", y_unit="m³/h", y_min=0,
                marker=(12, kw / (1.2 * 1.005 * 12) * 3600, "12 K"))
        r.chart("line", f"Chilled-water flow for {fmt(kw)} kW vs water ΔT",
                series=[("Water flow", [(d, kw / (4.186 * d)) for d in dts[:25]], "s1")],
                x_label="Water ΔT, K", y_label="L/s", x_unit="K", y_unit="L/s", y_min=0,
                marker=(6, kw / (4.186 * 6), "6 K"))
    elif unit in UNIT_GROUPS["Energy"]:
        kwh = {"kWh": v, "MWh": v * 1000, "GJ": v / 0.0036, "MJ": v / 3.6,
               "BTU": v / 3412.142, "therm": v * 29.3071,
               "L diesel": v * DIESEL_MJ_PER_L / 3.6,
               "US gal diesel": v * US_GAL_L * DIESEL_MJ_PER_L / 3.6}[unit]
        r.step("kWh", "", "", kwh, "kWh")
        r.step("MWh", "MWh = kWh / 1000", "", kwh / 1000, "MWh")
        r.step("MJ", "MJ = kWh × 3.6", "", kwh * 3.6, "MJ")
        r.step("GJ", "GJ = kWh × 0.0036", "", kwh * 0.0036, "GJ")
        r.step("BTU", "BTU = kWh × 3412.14", "", kwh * 3412.142, "BTU")
        r.step("Therms", "therm = kWh / 29.307", "", kwh / 29.3071, "therm")
        r.step("Diesel with this heat content (HHV 38.6 MJ/L)", "L = MJ / 38.6", "",
               kwh * 3.6 / DIESEL_MJ_PER_L, "L")
        if unit in ("L diesel", "US gal diesel"):
            litres = v if unit == "L diesel" else v * US_GAL_L
            r.step("Genset electrical output from this fuel (≈ 4 kWh per L)", "kWh_e = L × 4",
                   f"{fmt(litres)} × 4", litres * DIESEL_KWHE_PER_L, "kWh(e)")
        else:
            r.step("Diesel a genset burns to generate this (≈ 0.25 L/kWh)", "L = kWh × 0.25", "",
                   kwh / DIESEL_KWHE_PER_L, "L")
    elif unit in UNIT_GROUPS["Air flow"]:
        m3s = {"m³/h": v / 3600, "m³/s": v, "CFM": v / M3S_TO_CFM, "L/s": v / 1000}[unit]
        r.step("m³/s", "", "", m3s, "m³/s")
        r.step("m³/h", "× 3600", "", m3s * 3600, "m³/h")
        r.step("CFM", "× 2118.88", "", m3s * M3S_TO_CFM, "CFM")
        r.step("L/s", "× 1000", "", m3s * 1000, "L/s")
        if dt_k > 0:
            r.step(f"Sensible cooling this air carries at ΔT {dt_k:g} K", "P = ρ × cp × Q × ΔT (1.2, 1.005)",
                   f"1.2 × 1.005 × {fmt(m3s)} × {dt_k:g}", 1.2 * 1.005 * m3s * dt_k, "kW")
            r.step(f"Airflow needed per kW at ΔT {dt_k:g} K", "CFM/kW = 2118.88 / (1.206 × ΔT)", "",
                   M3S_TO_CFM / (1.2 * 1.005 * dt_k), "CFM/kW")
            r.chart("line", "Cooling this airflow carries vs ΔT",
                    series=[("Sensible cooling", [(d, 1.2 * 1.005 * m3s * d) for d in range(4, 21)], "s1")],
                    x_label="Air ΔT, K", y_label="kW", x_unit="K", y_unit="kW", y_min=0,
                    marker=(dt_k, 1.2 * 1.005 * m3s * dt_k, f"{fmt(1.2 * 1.005 * m3s * dt_k)} kW"))
    elif unit in UNIT_GROUPS["Water flow"]:
        ls = {"L/s (water)": v, "m³/h (water)": v / 3.6, "gpm (US)": v / LS_TO_GPM}[unit]
        r.step("L/s", "", "", ls, "L/s")
        r.step("m³/h", "× 3.6", "", ls * 3.6, "m³/h")
        r.step("US gpm", "L/s × 15.85", "", ls * LS_TO_GPM, "gpm")
        if dt_k > 0:
            kw = 4.186 * ls * dt_k
            r.step(f"Cooling this water carries at ΔT {dt_k:g} K", "P = cp × Q × ΔT (4.186 kJ/kg·K)",
                   f"4.186 × {fmt(ls)} × {dt_k:g}", kw, "kW")
            r.step("Same in tons of refrigeration", "TR = kW / 3.5169", "", kw / KW_PER_TR, "TR")
            r.chart("line", "Cooling this water flow carries vs ΔT",
                    series=[("Cooling", [(d, 4.186 * ls * d) for d in range(2, 17)], "s1")],
                    x_label="Water ΔT, K", y_label="kW", x_unit="K", y_unit="kW", y_min=0,
                    marker=(dt_k, kw, f"{fmt(kw)} kW"))
    elif unit in ("°C", "°F", "K"):
        c = {"°C": v, "°F": (v - 32) / 1.8, "K": v - 273.15}[unit]
        r.step("Celsius", "°C = (°F − 32) / 1.8", "", c, "°C")
        r.step("Fahrenheit", "°F = °C × 1.8 + 32", f"{fmt(c)} × 1.8 + 32", c * 1.8 + 32, "°F")
        r.step("Kelvin", "K = °C + 273.15", f"{fmt(c)} + 273.15", c + 273.15, "K")
    elif unit.startswith("Δ"):
        dc = v if unit.startswith("Δ°C") else v / 1.8
        r.step("Difference in K / °C", "ΔK = Δ°C = Δ°F / 1.8", "", dc, "K")
        r.step("Difference in °F", "Δ°F = Δ°C × 1.8", "", dc * 1.8, "Δ°F")
    elif unit in UNIT_GROUPS["Length / rack"]:
        m = {"m": v, "mm": v / 1000, "ft": v * 0.3048, "in": v * 0.0254,
             "U (rack unit)": v * U_MM / 1000}[unit]
        r.step("metres", "", "", m, "m")
        r.step("millimetres", "", "", m * 1000, "mm")
        r.step("feet", "ft = m / 0.3048", "", m / 0.3048, "ft")
        r.step("inches", "in = m / 0.0254", "", m / 0.0254, "in")
        r.step("Rack units (1 U = 44.45 mm = 1.75 in, EIA-310)", "U = mm / 44.45", "",
               m * 1000 / U_MM, "U")
    elif unit in UNIT_GROUPS["Area / density"]:
        if unit in ("m²", "ft²"):
            m2 = v if unit == "m²" else v / FT2_PER_M2
            r.step("m²", "", "", m2, "m²")
            r.step("ft²", "ft² = m² × 10.764", "", m2 * FT2_PER_M2, "ft²")
            r.step("Floor tiles 600 × 600 mm", "n = m² / 0.36", "", m2 / 0.36, "tiles")
        elif unit in ("W/m²", "W/ft²"):
            wm2 = v if unit == "W/m²" else v * FT2_PER_M2
            r.step("W/m²", "", "", wm2, "W/m²")
            r.step("W/ft²", "W/ft² = W/m² / 10.764", "", wm2 / FT2_PER_M2, "W/ft²")
            r.step("kW per 1000 m²", "", "", wm2, "kW/1000 m²")
        else:
            kgm2 = {"kg/m² (floor load)": v, "lb/ft² (floor load)": v * LBFT2_KGM2,
                    "kN/m² (floor load)": v * 1000 / 9.80665}[unit]
            r.step("kg/m²", "", "", kgm2, "kg/m²")
            r.step("lb/ft² (psf)", "psf = kg/m² / 4.8824", "", kgm2 / LBFT2_KGM2, "lb/ft²")
            r.step("kN/m² (kPa)", "kN/m² = kg/m² × 9.80665 / 1000", "", kgm2 * 9.80665 / 1000, "kN/m²")
    elif unit in UNIT_GROUPS["Cable size"]:
        if unit == "AWG":
            if not -3 <= v <= 40:
                raise ValueError("AWG must be between 4/0 (enter −3) and 40")
            mm2 = _awg_mm2(v)
            r.note("Enter 1/0 as 0, 2/0 as −1, 3/0 as −2, 4/0 as −3.")
        else:
            mm2 = v if unit == "mm²" else v * 0.5067075
        r.step("mm²", "mm² = kcmil × 0.5067", "", mm2, "mm²")
        r.step("kcmil", "kcmil = mm² / 0.5067", "", mm2 / 0.5067075, "kcmil")
        r.step("Circular mils", "cmil = kcmil × 1000", "", mm2 / 0.5067075 * 1000, "cmil")
        up = next((s_ for s_ in NEC_SIZES if NEC_AREA_MM2[s_] >= mm2 * 0.995), NEC_SIZES[-1])
        r.step("Next NEC size up (never smaller)", "", "", nec_label(up), f"({fmt(NEC_AREA_MM2[up])} mm²)")
        iec_up = next((s_ for s_ in IEC_SIZES_MM2 if s_ >= mm2 * 0.995), IEC_SIZES_MM2[-1])
        r.step("Next IEC size up (never smaller)", "", "", iec_up, "mm²")
    elif unit in UNIT_GROUPS["Pressure"]:
        kpa = {"bar": v * 100, "psi": v * 6.894757, "kPa": v, "Pa": v / 1000,
               "inH₂O (in WC)": v * INH2O_PA / 1000, "mmH₂O": v * 0.00980665}[unit]
        r.step("kPa", "", "", kpa, "kPa")
        r.step("Pa", "", "", kpa * 1000, "Pa")
        r.step("bar", "bar = kPa / 100", "", kpa / 100, "bar")
        r.step("psi", "psi = kPa / 6.8948", "", kpa / 6.894757, "psi")
        r.step("inches water column (fan / filter static pressure)", "in WC = Pa / 249.09", "",
               kpa * 1000 / INH2O_PA, "in WC")
        r.step("mm water column", "mmH₂O = Pa / 9.80665", "", kpa * 1000 / 9.80665, "mmH₂O")
        r.step("m water column (pump head)", "mH₂O = kPa / 9.80665", "", kpa / 9.80665, "mH₂O")
        r.step("ft water column (pump head)", "ftH₂O = kPa / 2.989", "", kpa / 2.98907, "ftH₂O")
    elif unit in ("L", "US gal", "UK gal", "m³"):
        lit = {"L": v, "US gal": v * US_GAL_L, "UK gal": v * UK_GAL_L, "m³": v * 1000}[unit]
        r.step("litres", "", "", lit, "L")
        r.step("US gallons", "gal = L / 3.7854", "", lit / US_GAL_L, "US gal")
        r.step("UK (imperial) gallons", "gal = L / 4.5461", "", lit / UK_GAL_L, "UK gal")
        r.step("m³", "m³ = L / 1000", "", lit / 1000, "m³")
        r.step("Diesel mass (≈ 0.84 kg/L)", "kg = L × 0.84", "", lit * 0.84, "kg")
    elif unit in ("kg", "lb", "tonne"):
        kg = {"kg": v, "lb": v * 0.45359237, "tonne": v * 1000}[unit]
        r.step("kg", "", "", kg, "kg")
        r.step("lb", "lb = kg / 0.4536", "", kg / 0.45359237, "lb")
        r.step("tonne", "t = kg / 1000", "", kg / 1000, "t")
        r.step("US short ton", "ton = lb / 2000", "", kg / 0.45359237 / 2000, "short ton")
    elif unit in UNIT_GROUPS["Data"]:
        if unit in ("Gbit/s", "MB/s"):
            mbs = v * 125 if unit == "Gbit/s" else v
            r.step("MB/s", "MB/s = Gbit/s × 125", "", mbs, "MB/s")
            r.step("Gbit/s", "Gbit/s = MB/s / 125", "", mbs / 125, "Gbit/s")
            r.step("TB per day", "TB/day = MB/s × 86400 / 10⁶", "", mbs * 86400 / 1e6, "TB/day")
        else:
            b = {"GB": v * 1e9, "GiB": v * 2 ** 30, "TB": v * 1e12, "TiB": v * 2 ** 40}[unit]
            r.step("GB (10⁹ bytes)", "", "", b / 1e9, "GB")
            r.step("GiB (2³⁰ bytes)", "", "", b / 2 ** 30, "GiB")
            r.step("TB (10¹² bytes)", "", "", b / 1e12, "TB")
            r.step("TiB (2⁴⁰ bytes)", "", "", b / 2 ** 40, "TiB")
            r.step("Transfer time at 10 Gbit/s", "t = bytes × 8 / 10¹⁰", "", b * 8 / 1e10 / 60, "min")
    elif unit in UNIT_GROUPS["Efficiency"]:
        if v <= 0:
            raise ValueError("Value must be > 0")
        pue = v if unit == "PUE" else 100 / v
        r.step("PUE", "PUE = total energy / IT energy", "", pue, "")
        r.step("DCiE", "DCiE = 100 / PUE", "", 100 / pue, "%")
        r.step("Overhead per kW of IT", "non-IT = PUE − 1", "", (pue - 1) * 1000, "W per kW IT")
    return r
