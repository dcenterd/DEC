"""Electrical calculations: power triangle, IT load, UPS, battery, generator,
transformer / fault level."""

from __future__ import annotations

import math
import re

from .report import Result, fmt
from .tables import (GENSET_KVA, IEC_BREAKER_KA, IEC_TRANSFORMERS_KVA, UL_BREAKER_KA, NEC_TRANSFORMERS_KVA, SQRT3,
                     W_TO_BTUH, interp, next_size)

PHASES = ["3-phase", "1-phase", "DC"]


def _current(kva: float, v: float, phase: str) -> tuple[float, str, str]:
    """Return (I, formula, substitution) for apparent power kVA at voltage v."""
    if phase == "3-phase":
        i = kva * 1000 / (SQRT3 * v)
        return i, "I = S×1000 / (√3 × V_LL)", f"I = {fmt(kva)}×1000 / (1.732 × {fmt(v)})"
    i = kva * 1000 / v
    return i, "I = S×1000 / V", f"I = {fmt(kva)}×1000 / {fmt(v)}"


# ===========================================================================
# 1. Power basics — kW / kVA / kVAR / A / PF and PF correction
# ===========================================================================
def power_basics(known: str, value: float, phase: str, voltage: float, pf: float,
                 target_pf: float = 0.95, frequency: float = 50.0,
                 motor_eff: float = 0.93, std: str = "IEC") -> Result:
    if voltage <= 0:
        raise ValueError("Voltage must be > 0")
    if phase == "DC":
        pf = 1.0
    if not 0 < pf <= 1:
        raise ValueError("Power factor must be between 0 and 1")
    r = Result("Power Basics — kW / kVA / kVAR / Current / PF", std)
    r.inp("Known quantity", f"{fmt(value)} {known}")
    r.inp("System", phase)
    r.inp("Voltage (L-L for 3-phase, L-N for 1-phase)", voltage, "V")
    r.inp("Power factor (cos φ)", pf)
    r.inp("Frequency", frequency, "Hz")

    r.section("Power triangle")
    if known == "kW":
        kw = value
        kva = r.step("Apparent power", "S (kVA) = P (kW) / PF", f"S = {fmt(kw)} / {pf}",
                     kw / pf, "kVA")
        amps, f, s = _current(kva, voltage, phase)
        r.step("Line current", f, s, amps, "A")
    elif known == "kVA":
        kva = value
        kw = r.step("Real power", "P (kW) = S (kVA) × PF", f"P = {fmt(kva)} × {pf}",
                    kva * pf, "kW")
        amps, f, s = _current(kva, voltage, phase)
        r.step("Line current", f, s, amps, "A")
    elif known == "A":
        amps = value
        if phase == "3-phase":
            kva = r.step("Apparent power", "S = √3 × V_LL × I / 1000",
                         f"S = 1.732 × {fmt(voltage)} × {fmt(amps)} / 1000",
                         SQRT3 * voltage * amps / 1000, "kVA")
        else:
            kva = r.step("Apparent power", "S = V × I / 1000",
                         f"S = {fmt(voltage)} × {fmt(amps)} / 1000",
                         voltage * amps / 1000, "kVA")
        kw = r.step("Real power", "P = S × PF", f"P = {fmt(kva)} × {pf}", kva * pf, "kW")
    elif known == "HP":
        if not 0 < motor_eff <= 1:
            raise ValueError("Motor efficiency must be between 0 and 1")
        shaft = r.step("Shaft (output) power", "P_shaft = HP × 0.7457",
                       f"P_shaft = {fmt(value)} × 0.7457", value * 0.7457, "kW")
        kw = r.step("Electrical input power", "P = P_shaft / η_motor",
                    f"P = {fmt(shaft)} / {motor_eff}", shaft / motor_eff, "kW")
        kva = r.step("Apparent power", "S = P / PF", f"S = {fmt(kw)} / {pf}", kw / pf, "kVA")
        amps, f, s = _current(kva, voltage, phase)
        r.step("Line current at full load", f, s, amps, "A")
        if std == "NEC":
            r.note("NEC 430.6(A)(1): size motor conductors and protection from the full-load "
                   "current in NEC Tables 430.248 / 430.250, not the nameplate or this calculation.")
    else:
        raise ValueError(f"Unknown quantity {known}")

    if phase == "1-phase" and voltage > 300:
        r.warn(f"{fmt(voltage)} V is unusual for 1-phase — check the voltage (230 V L-N, or "
               "120/208/240/277 V in North America).")
    phi = math.acos(pf)
    kvar = r.step("Reactive power", "Q (kVAR) = √(S² − P²) = S × sin φ",
                  f"Q = √({fmt(kva)}² − {fmt(kw)}²)", math.sqrt(max(kva**2 - kw**2, 0)),
                  "kVAR")
    r.step("Phase angle", "φ = arccos(PF)", f"φ = arccos({pf})", math.degrees(phi), "°")
    if phase == "3-phase":
        r.step("Phase (line-to-neutral) voltage", "V_LN = V_LL / √3",
               f"V_LN = {fmt(voltage)} / 1.732", voltage / SQRT3, "V")
        r.step("Power per phase", "P_ph = P / 3", f"P_ph = {fmt(kw)} / 3", kw / 3, "kW")
    r.step("Heat equivalent of the real power", "BTU/h = kW × 3412.14",
           f"BTU/h = {fmt(kw)} × 3412.14", kw * 1000 * W_TO_BTUH, "BTU/h")

    r.out("kw", "Real power P", kw, "kW")
    r.out("kva", "Apparent power S", kva, "kVA")
    r.out("kvar", "Reactive power Q", kvar, "kVAR")
    r.out("amps", "Line current I", amps, "A")
    r.out("pf", "Power factor", pf)

    if phase != "DC" and target_pf > pf and target_pf <= 1:
        r.section(f"Power-factor correction to PF = {target_pf}")
        phi2 = math.acos(target_pf)
        qc = r.step("Capacitor bank rating", "Qc = P × (tan φ1 − tan φ2)",
                    f"Qc = {fmt(kw)} × (tan {fmt(math.degrees(phi))}° − tan "
                    f"{fmt(math.degrees(phi2))}°) = {fmt(kw)} × ({math.tan(phi):.4f} − "
                    f"{math.tan(phi2):.4f})", kw * (math.tan(phi) - math.tan(phi2)), "kVAR")
        kva2 = r.step("New apparent power", "S2 = P / PF2", f"S2 = {fmt(kw)} / {target_pf}",
                      kw / target_pf, "kVA")
        i2, f, s = _current(kva2, voltage, phase)
        r.step("New line current", f, s, i2, "A")
        r.step("Current reduction", "ΔI% = (I1 − I2)/I1 × 100",
               f"ΔI% = ({fmt(amps)} − {fmt(i2)}) / {fmt(amps)} × 100",
               (amps - i2) / amps * 100, "%")
        if phase == "3-phase":
            c_uf = qc * 1000 / (2 * math.pi * frequency * voltage**2) * 1e6 / 3
            r.step("Capacitance per phase (delta connected)",
                   "C = Qc / (3 × 2πf × V_LL²)",
                   f"C = {fmt(qc)}k / (3 × 2π × {fmt(frequency)} × {fmt(voltage)}²)",
                   c_uf, "µF")
        r.out("qc", "PF correction capacitor bank", qc, "kVAR")
        r.note("Modern IT loads (active-PFC PSUs) run at PF ≈ 0.95–0.99; correction is "
               "mainly relevant for mechanical (motor) loads. Use detuned (7%) reactors "
               "where harmonics are present.")
    if phase != "DC":
        corr = phase != "DC" and target_pf > pf and target_pf <= 1
        r.chart("triangle", "Power triangle", kw=kw, kvar=kvar, kva=kva, pf=pf,
                kvar_after=kw * math.tan(math.acos(target_pf)) if corr else None, pf_after=target_pf)
        pts = []
        for i in range(31):
            p_f = 0.70 + i * 0.01
            pts.append((p_f, _current(kw / p_f, voltage, phase)[0]))
        r.chart("line", f"Current for {fmt(kw)} kW vs power factor", series=[("Line current", pts, "s1")],
                x_label="Power factor", y_label="A", x_unit="PF", y_unit="A",
                marker=(pf, amps, f"{fmt(amps)} A"), y_min=0)
    if pf < 0.9 and phase != "DC":
        r.warn(f"PF {pf} is low — utilities typically penalise PF < 0.9–0.95.")
    return r


# ===========================================================================
# 2. IT load, PUE and energy
# ===========================================================================
AREA_METHODS = ["From rack layout", "Fixed area per rack"]
CONTAINMENT = ["Cold aisle (CAC)", "Hot aisle (HAC)", "Chimney cabinets", "None"]


def _containment_notes(r: Result, containment: str, kw_per_rack: float) -> None:
    """Design notes that depend on the containment type (both area methods)."""
    if containment == CONTAINMENT[0]:
        r.general_note("Cold-aisle containment: the open room runs at return (hot) temperature, so "
                       "equipment outside the containment (UPS, PDUs, lighting, people) sits in warm "
                       "air, and a cooling failure leaves only the small cold-aisle volume as buffer. "
                       "Cheap to retrofit on a raised floor.")
    elif containment == CONTAINMENT[1]:
        r.general_note("Hot-aisle containment: the open room stays at supply temperature (more "
                       "thermal ride-through, comfortable for staff) and return air goes to the "
                       "CRAH/CRAC through a ceiling plenum or in-row coolers. Hot aisles can reach "
                       "40-45 °C: plan maintenance access and check sprinkler / detection coverage "
                       "inside the enclosure (NFPA 75/76, local fire code).")
    elif containment == CONTAINMENT[2]:
        r.general_note("Chimney cabinets: each rack's exhaust is ducted to a ceiling return "
                       "plenum, so the whole room is at supply temperature. Needs a ceiling "
                       "plenum, rear doors sealed, and fan-assisted chimneys above about 10-15 kW/rack.")
    else:
        msg = ("No containment: hot and cold air mix, raising server inlet temperatures and "
               "lowering the cooling return ΔT, which costs cooling capacity and PUE.")
        if kw_per_rack > 5:
            r.warn(msg + f" At {fmt(kw_per_rack)} kW/rack, containment (CAC, HAC or chimneys) "
                   "is strongly recommended.")
        else:
            r.general_note(msg)


def _rack_layout(r: Result, racks: int, w_mm: float, d_mm: float, per_row: int, cold_mm: float,
                 hot_mm: float, end_mm: float, perim_mm: float, support_pct: float,
                 weight_kg: float, containment: str = CONTAINMENT[0], rows: int | None = None) -> float:
    """Hot/cold-aisle hall layout: rows face each other across cold aisles, backs share hot
    aisles. Returns the white-space area in m²."""
    w, d, wc, wh, we, wp = (x / 1000 for x in (w_mm, d_mm, cold_mm, hot_mm, end_mm, perim_mm))
    r.section("Rack footprint")
    foot = r.step("Rack footprint", "A_rack = W × D", f"{fmt(w)} × {fmt(d)}", w * d, "m²")
    r.step("Rack + half of each adjoining aisle (one rack's share of a row pair)",
           "A_share = W × (D + (W_cold + W_hot) / 2)", f"{fmt(w)} × ({fmt(d)} + ({fmt(wc)} + {fmt(wh)}) / 2)",
           w * (d + (wc + wh) / 2), "m²")

    r.section("Row layout (hot aisle / cold aisle)")
    if rows:  # the user gives the rows: spread the racks evenly over them
        n_rows = r.step("Rows", "entered", "", rows, "rows")
        per_row = r.step("Racks in the longest row", "n = ⌈racks / rows⌉", f"⌈{racks} / {rows}⌉", math.ceil(racks / rows), "racks")
        counts = [racks // rows + (i < racks % rows) for i in range(rows)]
    else:
        per_row = min(per_row, racks)
        n_rows = r.step("Rows", "N = ⌈racks / racks per row⌉", f"⌈{racks} / {per_row}⌉",
                        math.ceil(racks / per_row), "rows")
        counts = [min(per_row, racks - i * per_row) for i in range(n_rows)]
    n_cold = r.step("Cold aisles (fronts face each other; a lone row still needs one)",
                    "n_cold = ⌈N / 2⌉", f"⌈{n_rows} / 2⌉", math.ceil(n_rows / 2), "")
    n_hot = r.step("Hot aisles (backs face each other)", "n_hot = ⌊(N − 1) / 2⌋",
                   f"⌊({n_rows} − 1) / 2⌋", (n_rows - 1) // 2, "")
    row_len = r.step("Row length", "L_row = racks per row × W", f"{per_row} × {fmt(w)}", per_row * w, "m")
    hall_l = r.step("Hall length (along the rows)", "L = L_row + 2 × end aisle",
                    f"{fmt(row_len)} + 2 × {fmt(we)}", row_len + 2 * we, "m")
    hall_w = r.step("Hall width (across the rows)",
                    "B = N × D + n_cold × W_cold + n_hot × W_hot + 2 × wall clearance",
                    f"{n_rows} × {fmt(d)} + {n_cold} × {fmt(wc)} + {n_hot} × {fmt(wh)} + 2 × {fmt(wp)}",
                    n_rows * d + n_cold * wc + n_hot * wh + 2 * wp, "m")
    rack_area = r.step("Rack-and-aisle area", "A_rows = L × B", f"{fmt(hall_l)} × {fmt(hall_w)}",
                       hall_l * hall_w, "m²")
    area = r.step("White-space area incl. support equipment", "A = A_rows × (1 + support %)",
                  f"{fmt(rack_area)} × (1 + {support_pct:g}/100)", rack_area * (1 + support_pct / 100), "m²")
    r.step("Area per rack", "A / racks", f"{fmt(area)} / {racks}", area / racks, "m²")
    r.step("Area in ft²", "ft² = m² × 10.764", f"{fmt(area)} × 10.764", area * 10.764, "ft²")
    r.step("Racks' share of the floor", "A_racks / A × 100", f"{racks} × {fmt(foot)} / {fmt(area)} × 100",
           racks * foot / area * 100, "%")
    empty = n_rows * per_row - racks
    if empty:
        r.note(f"{empty} rack position(s) at the end of the {"shorter rows" if rows else "last row"} are free for growth.")

    r.section("Floor loading")
    kpa_foot = r.step("Under the rack (static)", "q = m × g / A_rack", f"{fmt(weight_kg)} × 9.81 / {fmt(foot)} / 1000",
                      weight_kg * 9.81 / foot / 1000, "kPa")
    r.step("Same in kg/m²", "m / A_rack", f"{fmt(weight_kg)} / {fmt(foot)}", weight_kg / foot, "kg/m²")
    kpa_avg = r.step("Averaged over the rack-and-aisle area", "q_avg = racks × m × g / A_rows",
                     f"{racks} × {fmt(weight_kg)} × 9.81 / {fmt(rack_area)} / 1000",
                     racks * weight_kg * 9.81 / rack_area / 1000, "kPa")
    r.step("Load per rack leveling foot / caster (4)", "F = m × g / 4", f"{fmt(weight_kg)} × 9.81 / 4",
           weight_kg * 9.81 / 4 / 1000, "kN")
    if kpa_avg > 12:
        r.warn(f"Average floor load {fmt(kpa_avg)} kPa exceeds 12 kPa (250 lbf/ft²), the TIA-942 "
               "recommended floor rating — check the slab / raised floor with the structural engineer.")
    elif kpa_avg > 7.2:
        r.note(f"Average floor load {fmt(kpa_avg)} kPa is above the TIA-942 minimum of 7.2 kPa "
               "(150 lbf/ft²); design the floor for the recommended 12 kPa (250 lbf/ft²).")
    r.general_note(f"Point load under a rack ({fmt(kpa_foot)} kPa on its footprint) and caster loads "
                   "govern raised-floor tile and pedestal selection — compare with the tile's "
                   "concentrated and rolling-load ratings.")
    if cold_mm < 1200:
        r.note("Cold aisles narrower than 1.2 m (4 ft, two floor tiles) limit perforated-tile "
               "airflow and equipment moves; 1.2 m is the usual minimum.")
    if end_mm < 1000 or min(cold_mm, hot_mm) < 900:
        r.warn("Aisles narrower than about 0.9-1.0 m may not meet working-space / egress rules "
               "(e.g. NEC 110.26 0.9-1.2 m in front of equipment, local fire code exit widths).")

    # rows whose backs face a wall have no shared hot aisle: row 1 always, the last row when N is even
    edge_rows = [0] + ([n_rows - 1] if n_rows % 2 == 0 and n_rows > 1 else [])
    edge_racks = sum(counts[i] for i in edge_rows)
    r.section(f"Containment: {containment}")
    if containment == CONTAINMENT[0]:
        r.step("Contained cold aisles (a lone/last row against the wall gets a one-sided enclosure)",
               "n = n_cold", f"{n_cold}", n_cold, "aisles")
        r.step("Containment length", "L_c = n_cold × L_row", f"{n_cold} × {fmt(row_len)}",
               n_cold * row_len, "m")
    elif containment == CONTAINMENT[1]:
        r.step("Contained hot aisles (backs facing each other)", "n = n_hot", f"{n_hot}", n_hot, "aisles")
        r.step("Containment length", "L_c = n_hot × L_row", f"{n_hot} × {fmt(row_len)}",
               n_hot * row_len, "m")
        r.step("Rows with their backs to a wall (no shared hot aisle)",
               "row 1, plus row N if N is even", f"N = {n_rows}", len(edge_rows), "rows")
        r.note(f"{edge_racks} rack(s) in {len(edge_rows)} wall-side row(s) exhaust towards the wall: "
               "fit chimney ducts on those racks, or enclose the space between rack backs and the "
               "wall as a one-sided hot aisle (then size the wall clearance as a hot aisle, "
               f"≥ {fmt(hot_mm)} mm).")
    elif containment == CONTAINMENT[2]:
        r.step("Chimney ducts (one per rack)", "n = racks", f"{racks}", racks, "pcs")

    r.chart("layout", "Hall layout (plan)", hall_l=hall_l, hall_w=hall_w, rows=n_rows,
            per_row=per_row, racks=racks, counts=counts, w=w, d=d, wc=wc, wh=wh, we=we, wp=wp,
            containment=containment)
    parts = [("Racks", racks * foot, "s1"),
             ("Cold aisles", n_cold * wc * row_len, "s3"),
             ("Hot aisles", n_hot * wh * row_len, "s2"),
             ("Free rack positions", empty * foot, "neutral"),
             ("End aisles & wall clearance", rack_area - n_rows * per_row * foot
              - (n_cold * wc + n_hot * wh) * row_len, "neutral"),
             ("Support equipment", area - rack_area, "neutral")]
    r.chart("bars", "White-space area by use", unit="m²", items=[p for p in parts if p[1] > 0.005])
    r.out("hall_size", "Hall size (L × W)", f"{fmt(hall_l)} × {fmt(hall_w)} m")
    r.out("rows", "Rack rows", n_rows)
    r.links["hall_l_m"], r.links["hall_w_m"] = hall_l, hall_w
    r.links["cold_aisle_m2"] = n_cold * wc * row_len
    r.out("floor_kpa", "Average floor load", kpa_avg, "kPa")
    if containment == CONTAINMENT[0]:
        r.add_bom("Cold-aisle containment (roof panels + doors both ends)", n_cold, "aisles",
                  f"{fmt(row_len)} m × {fmt(cold_mm)} mm each", "IT")
    elif containment == CONTAINMENT[1]:
        if n_hot:
            r.add_bom("Hot-aisle containment (roof panels + doors both ends)", n_hot, "aisles",
                      f"{fmt(row_len)} m × {fmt(hot_mm)} mm each, ducted to ceiling return plenum", "IT")
        r.add_bom("Rack chimney ducts for wall-side rows (or wall-side hot-aisle enclosure)",
                  edge_racks, "pcs", f"{len(edge_rows)} row(s) with backs to the wall", "IT")
    elif containment == CONTAINMENT[2]:
        r.add_bom("Rack chimney ducts (vertical exhaust)", racks, "pcs",
                  f"{fmt(w_mm)} mm racks, sealed rear doors, to ceiling return plenum", "IT")
    r.add_bom("Blanking panels (1U)", racks * 10, "pcs", "≈ 10 per rack, fill every empty U", "IT")
    return area


def parse_rack_types(text: str) -> list[tuple[int, float]]:
    """"48 x 7; 12 x 6" → [(48, 7.0), (12, 6.0)]: number of racks and kW per rack of each type. Empty text → []."""
    out = []
    for i, part in enumerate((p for p in re.split(r"[;\n]", text or "") if p.strip()), 1):
        m = re.fullmatch(r"\s*(\d+)\s*[x×*]\s*(\d+\.?\d*|\.\d+)\s*(?:kW)?\s*", part, re.IGNORECASE)
        if not m or int(m[1]) <= 0 or float(m[2]) <= 0:
            raise ValueError(f"Rack type {i}: enter a whole number of racks and the kW per rack, for example 48 and 7.5.")
        out.append((int(m[1]), float(m[2])))
    return out


def rack_totals(types: list[tuple[int, float]]) -> tuple[int, float]:
    """(number of racks, connected kW)."""
    return sum(n for n, _ in types), sum(n * kw for n, kw in types)


def rack_text(types: list[tuple[int, float]]) -> str:
    """"48 × 7 kW + 12 × 6 kW", shortened when there are many types."""
    if len(types) <= 3:
        return " + ".join(f"{n} × {fmt(kw)} kW" for n, kw in types)
    loads = [kw for _, kw in types]
    return f"{rack_totals(types)[0]} racks of {fmt(min(loads))}-{fmt(max(loads))} kW"


def it_load(racks: int, kw_per_rack: float, diversity: float, growth_pct: float,
            pue: float, area_per_rack: float, tariff: float, co2_factor: float,
            pdu_phase: str, pdu_voltage: float, pf: float, avg_util_pct: float = 60.0,
            pdu_util_pct: float = 80.0, area_method: str = AREA_METHODS[0],
            rack_w_mm: float = 600.0, rack_d_mm: float = 1200.0, racks_per_row: int = 10,
            cold_aisle_mm: float = 1200.0, hot_aisle_mm: float = 1000.0,
            end_aisle_mm: float = 1200.0, perimeter_mm: float = 1000.0,
            support_pct: float = 20.0, rack_weight_kg: float = 1000.0,
            containment: str = CONTAINMENT[0], whitespace_pct: float = 50.0, rack_types: str = "", rows: float | None = None,
            std: str = "IEC") -> Result:
    mixed = parse_rack_types(rack_types)
    if mixed:
        racks, total_kw = rack_totals(mixed)
        kw_per_rack = total_kw / racks
    types = mixed or [(racks, kw_per_rack)]
    max_kw = max(kw for _, kw in types)
    if racks <= 0 or kw_per_rack <= 0:
        raise ValueError("Racks and kW/rack must be > 0")
    layout = area_method == AREA_METHODS[0]
    if rows is not None and layout:
        if rows != int(rows) or not 1 <= rows <= racks:
            raise ValueError(f"Number of rack rows: enter a whole number from 1 to {racks} (the number of racks), or leave it blank.")
        rows = int(rows)
    if layout and (min(rack_w_mm, rack_d_mm, racks_per_row) <= 0
                   or min(cold_aisle_mm, hot_aisle_mm, end_aisle_mm, perimeter_mm, support_pct) < 0):
        raise ValueError("Rack size and racks per row must be > 0; aisles, clearances and "
                         "support space cannot be negative")
    if not layout and area_per_rack <= 0:
        raise ValueError("Area per rack must be > 0")
    if pue < 1:
        raise ValueError("PUE cannot be below 1.0")
    if containment not in CONTAINMENT:
        raise ValueError(f"Containment must be one of: {', '.join(CONTAINMENT)}")
    if not 0 < whitespace_pct <= 100:
        raise ValueError("White-space share of the building must be between 0 and 100 %")
    r = Result("IT Load, Rack Power, PUE & Energy", std)
    r.inp("Number of racks", racks)
    for i, (n, kw) in enumerate(mixed, 1):
        r.inp(f"Rack type {i}", f"{n} × {fmt(kw)} kW")
    r.inp("Average design load per rack", kw_per_rack, "kW")
    r.inp("Diversity / simultaneity factor", diversity)
    r.inp("Growth / future margin", growth_pct, "%")
    r.inp("Target PUE", pue)
    r.inp("Area method", area_method)
    r.inp("Aisle containment", containment)
    if layout:
        r.inp("Rack width × depth", f"{fmt(rack_w_mm)} × {fmt(rack_d_mm)}", "mm")
        r.inp(*(("Rack rows", rows) if rows else ("Racks per row (max.)", racks_per_row)))
        r.inp("Cold aisle / hot aisle width", f"{fmt(cold_aisle_mm)} / {fmt(hot_aisle_mm)}", "mm")
        r.inp("End-of-row aisle / wall clearance", f"{fmt(end_aisle_mm)} / {fmt(perimeter_mm)}", "mm")
        r.inp("Support space in the hall (CRAH, PDU/RPP)", support_pct, "%")
        r.inp("Loaded rack weight", rack_weight_kg, "kg")
    else:
        r.inp("White-space area per rack (incl. aisles)", area_per_rack, "m²")
    r.inp("Energy tariff", tariff, "per kWh")
    r.inp("Grid CO₂ emission factor (site-specific)", co2_factor, "kg/kWh")
    r.inp("Average IT load over the year", avg_util_pct, "% of design")
    r.inp("Rack PDU maximum loading", pdu_util_pct, "% of rating")

    r.section("IT load")
    connected = r.step("Connected IT load", "P_conn = Σ(racks × kW/rack)" if mixed else "P_conn = racks × kW/rack",
                       "P_conn = " + " + ".join(f"{n} × {fmt(kw)}" for n, kw in types), rack_totals(types)[1], "kW")
    running = r.step("Diversified IT load", "P_div = P_conn × DF",
                     f"P_div = {fmt(connected)} × {diversity}", connected * diversity, "kW")
    design = r.step("Design IT load (incl. growth)", "P_IT = P_div × (1 + g/100)",
                    f"P_IT = {fmt(running)} × (1 + {growth_pct}/100)",
                    running * (1 + growth_pct / 100), "kW")

    r.section("Total load & efficiency")
    fac = r.step("Total load: IT, cooling, losses, lighting (estimate from the target PUE)",
                 "P_total = P_IT × PUE", f"P_total = {fmt(design)} × {pue}", design * pue, "kW")
    r.note("PUE is defined on annual energy (ISO/IEC 30134-2); at design-point it is an estimate. "
           "Peak total load (hot day, full load) can be higher — size utility supply from "
           "the Generator / Capacity tabs.")
    r.step("Non-IT overhead (cooling, losses, lighting)", "P_oh = P_total − P_IT",
           f"P_oh = {fmt(fac)} − {fmt(design)}", fac - design, "kW")
    r.step("DCiE", "DCiE = 1 / PUE × 100", f"DCiE = 1 / {pue} × 100", 100 / pue, "%")

    if layout:
        area = _rack_layout(r, racks, rack_w_mm, rack_d_mm, racks_per_row, cold_aisle_mm,
                            hot_aisle_mm, end_aisle_mm, perimeter_mm, support_pct, rack_weight_kg,
                            containment, rows)
        r.section("Power density")
    else:
        r.section("Space & density")
        area = r.step("White-space area", "A = racks × area/rack",
                      f"A = {racks} × {fmt(area_per_rack)}", racks * area_per_rack, "m²")
    r.step("Power density", "D = P_IT × 1000 / A", f"D = {fmt(design)}×1000 / {fmt(area)}",
           design * 1000 / area, "W/m²")
    r.step("Power density (imperial)", "D = W/m² / 10.764",
           f"D = {fmt(design * 1000 / area)} / 10.764", design * 1000 / area / 10.764, "W/ft²")

    r.section("Rack PDU sizing (2N A+B feed, each PDU carries the full rack)")
    util = (80.0 if std == "NEC" else pdu_util_pct) / 100
    if std == "NEC":
        ratings = [20, 30, 50, 60] if pdu_phase == "3-phase" else [20, 30]
    else:  # IEC 60309 inlets common on rack PDUs
        ratings = [16, 32, 63] if pdu_phase == "3-phase" else [16, 32]
    pdus = []  # per rack type: (racks, kW per rack, PDUs per feed, rating)
    for n, kw in types:
        tag = f", {fmt(kw)} kW rack" if mixed else ""
        rack_kva = r.step("Rack apparent power" + tag, "S_rack = kW/rack / PF", f"S_rack = {fmt(kw)} / {pf}", kw / pf, "kVA")
        ipdu, f, s = _current(rack_kva, pdu_voltage, pdu_phase)
        r.step("Rack PDU current per feed" + tag, f, s, ipdu, "A")
        need = r.step("Required PDU rating" + (" (NEC 80 % continuous rule)" if std == "NEC"
                                               else " (maximum loading)") + tag,
                      "I_PDU ≥ I / loading", f"I_PDU ≥ {fmt(ipdu)} / {util}", ipdu / util, "A")
        pdus_per_feed = 1
        pdu_rating = next_size(need, ratings)
        if pdu_rating is None:
            pdu_rating = ratings[-1]
            pdus_per_feed = math.ceil(need / pdu_rating)
            r.warn(f"Rack load{f' of {fmt(kw)} kW' if mixed else ''} exceeds the largest common {pdu_phase} PDU ({pdu_rating} A) — "
                   f"{pdus_per_feed} PDUs per feed, or use a higher voltage / busway.")
        r.step("Selected rack PDU rating" + tag, "next standard size ≥ requirement",
               f"{fmt(need)} A → {pdus_per_feed} × {pdu_rating} A per feed", pdu_rating, "A")
        pdus.append((n, kw, pdus_per_feed, pdu_rating))

    r.section("Annual energy, cost & carbon")
    e_it = r.step("Annual IT energy (average load)", "E_IT = P_IT × u × 8760",
                  f"E_IT = {fmt(design)} × {avg_util_pct}/100 × 8760",
                  design * avg_util_pct / 100 * 8760, "kWh/yr")
    kwh = r.step("Annual total energy", "E = E_IT × PUE", f"E = {fmt(e_it)} × {pue}",
                 e_it * pue, "kWh/yr")
    cost = r.step("Annual energy cost", "C = E × tariff", f"C = {fmt(kwh)} × {tariff}",
                  kwh * tariff, "currency/yr")
    co2 = r.step("Annual CO₂ emissions", "CO₂ = E × EF / 1000", f"CO₂ = {fmt(kwh)} × {co2_factor} / 1000",
                 kwh * co2_factor / 1000, "t/yr")

    r.out("it_kw", "Design IT load", design, "kW")
    r.out("facility_kw", "Total load (IT × PUE)", fac, "kW")
    r.out("area_m2", "White-space area", area, "m²")
    r.out("area_per_rack_m2", "Area per rack (incl. aisles)", area / racks, "m²")
    # White-space plan size for the Fire and Earthing tabs: the hall length with the width that
    # gives the full white-space area (incl. support space); 3:2 when there is no rack layout.
    ws_l = r.links.get("hall_l_m") or math.sqrt(1.5 * area)
    r.links["ws_len_m"], r.links["ws_wid_m"] = ws_l, area / ws_l
    r.links.setdefault("cold_aisle_m2", 0.0)  # unknown without a rack layout
    r.out("racks", "Racks", racks)
    gross = r.step("Gross building area (white space + plant, offices, corridors)", "A_gross = A / share",
                   f"{fmt(area)} / {fmt(whitespace_pct)} %", area / (whitespace_pct / 100), "m²")
    r.out("building_m2", "Gross building area (estimate)", gross, "m²")
    r.links |= {"avg_util_pct": avg_util_pct, "tariff": tariff, "co2_factor": co2_factor, "pue": pue}
    r.out("annual_kwh", "Annual energy", kwh, "kWh")
    r.out("annual_cost", "Annual energy cost", cost, "currency")
    r.out("co2_t", "Annual CO₂", co2, "t")
    for n, kw, per_feed, rating in pdus:
        tag = f", {fmt(kw)} kW racks" if mixed else ""
        r.add_bom("IT racks (42–48U)" + tag, n, "pcs", f"{fmt(kw)} kW design each", "IT")
        r.add_bom("Rack PDUs (A+B feed)" + tag, n * 2 * per_feed, "pcs",
                  f"{rating} A {pdu_phase} {fmt(pdu_voltage)} V, metered/switched", "IT")
    if not layout and containment == CONTAINMENT[2]:
        r.add_bom("Rack chimney ducts (vertical exhaust)", racks, "pcs", "to ceiling return plenum", "IT")
    elif not layout and containment != CONTAINMENT[3]:
        r.add_bom(f"{containment.split(' (')[0]} containment", area, "m²",
                  "white-space area served (use 'From rack layout' for aisle counts)", "IT")
    _containment_notes(r, containment, max_kw)
    rpp = math.ceil(racks / 20)
    largest = sorted((kw for n, kw in types for _ in range(min(n, 20))), reverse=True)[:20]  # a panel of the highest loads
    r.add_bom("Remote power panels / floor PDUs (A+B)", 2 * rpp, "pcs",
              f"≈ 20 racks each, {fmt(sum(largest) / 0.9 / pf, 0)} kVA at 90 % loading "
              "(or overhead busway with tap-off units)", "IT")
    r.add_bom("Static transfer switches (single-corded loads)", rpp, "pcs",
              "optional — only where single-corded equipment exists", "IT")

    r.chart("bars", "IT load and total load", unit="kW",
            items=[("Connected IT", connected, "s1"), ("Diversified IT", running, "s1"),
                   ("Design IT (+growth)", design, "s1"), ("Total load (× PUE)", fac, "s2")])
    r.chart("bars", "Annual energy", unit="MWh/yr",
            items=[("IT", e_it / 1000, "s1"), ("Cooling, losses, lighting", (kwh - e_it) / 1000, "s2"),
                   ("Total", kwh / 1000, "s3")])
    if mixed:
        r.chart("bars", "Load by rack type", unit="kW", items=[(f"{n} × {fmt(kw)} kW", n * kw, "s1") for n, kw in mixed])
    if max_kw > 20:
        r.warn(f"{fmt(max_kw)} kW/rack is high density — consider rear-door / in-row "
               "or direct-to-chip liquid cooling.")
    if pue > 1.8:
        r.warn("PUE > 1.8 is poor for a new build; 1.2–1.5 is typical for new builds "
               "(Uptime 2025 industry average ≈ 1.54).")
    else:
        r.ok(f"PUE {pue} is within the typical range (new builds 1.2–1.5, industry average ≈ 1.54).")
    return r


# ===========================================================================
# 3. UPS sizing
# ===========================================================================
REDUNDANCY = ["N", "N+1", "N+2", "2N", "2(N+1)"]


SCOPE_IT, SCOPE_LIGHT, SCOPE_FANS, SCOPE_ALL = "IT load only", "IT load + lighting", "IT + cooling fans & pumps", "All loads (IT, cooling, lighting, other)"
UPS_SCOPES = [SCOPE_IT, SCOPE_LIGHT, SCOPE_FANS, SCOPE_ALL]  # loads on the UPS, and so on its battery


def ups_sizing(load_kw: float, load_pf: float, ups_pf: float, max_loading_pct: float,
               redundancy: str, module_kva: float, efficiency_pct: float,
               input_voltage: float, input_pf: float, recharge_pct: float,
               output_voltage: float | None = None, input_tol_pct: float = 10.0,
               battery_basis: str = "UPS rating (N modules)", mech_ups_pct: float = 5.3,
               scope: str = SCOPE_IT, cooling_kw: float = 0.0, other_kw: float = 0.0, liquid_kw: float = 0.0,
               lighting_kw: float = 0.0,
               std: str = "IEC") -> Result:
    output_voltage = output_voltage or input_voltage
    if load_kw <= 0 or module_kva <= 0:
        raise ValueError("Load and module size must be > 0")
    if min(mech_ups_pct, cooling_kw, other_kw, liquid_kw, lighting_kw) < 0:
        raise ValueError("Cooling and other loads on the UPS cannot be negative")
    if scope not in UPS_SCOPES:
        raise ValueError(f"Unknown choice of loads on the UPS '{scope}'")
    r = Result("UPS Sizing", std)
    r.inp("Critical (IT) load", load_kw, "kW")
    r.inp("Loads on UPS and battery", scope)
    if scope == SCOPE_FANS:
        r.inp("Cooling fans and pumps on UPS", mech_ups_pct, "% of IT")
    elif scope == SCOPE_LIGHT:
        r.inp("Lighting", lighting_kw, "kW")
    elif scope == SCOPE_ALL:
        r.inp("Complete cooling plant", cooling_kw, "kW")
        r.inp("Liquid cooling (pumps, heat rejection)", liquid_kw, "kW")
        r.inp("Lighting and other loads", other_kw, "kW")
    r.inp("Load power factor", load_pf)
    r.inp("UPS rated output PF (kW/kVA)", ups_pf)
    r.inp("Max design loading", max_loading_pct, "%")
    r.inp("Redundancy", redundancy)
    r.inp("UPS module/unit rating", module_kva, "kVA")
    r.inp("UPS efficiency (double conversion)", efficiency_pct, "%")
    r.inp("UPS input voltage", input_voltage, "V")
    r.inp("Minimum input voltage tolerance", input_tol_pct, "%")
    r.inp("UPS output voltage", output_voltage, "V")
    r.inp("Battery charger power (at full charge rate)", recharge_pct, "% of rated output")
    r.inp("Battery sized for", battery_basis)

    eta = efficiency_pct / 100
    lf = max_loading_pct / 100
    r.section("Required capacity")
    mech_kw = load_kw * mech_ups_pct / 100 if scope == SCOPE_FANS else cooling_kw if scope == SCOPE_ALL else 0.0
    rest_kw = other_kw + liquid_kw if scope == SCOPE_ALL else lighting_kw if scope == SCOPE_LIGHT else 0.0
    if scope == SCOPE_ALL:
        load_kw = r.step("UPS load, all loads", "P = P_IT + P_cooling + P_liquid + P_other",
                         f"P = {fmt(load_kw)} + {fmt(cooling_kw)} + {fmt(liquid_kw)} + {fmt(other_kw)}",
                         load_kw + mech_kw + rest_kw, "kW")
        if not cooling_kw:
            r.warn("The load of the cooling plant is not known yet: press Run full design, or enter it.")
        r.warn("The compressors run on the battery: the UPS and battery get much larger, and the UPS must accept their starting "
               "current. The usual choice is the IT load plus cooling fans and pumps, with a chilled-water buffer.")
    elif scope == SCOPE_LIGHT:
        load_kw = r.step("UPS load, IT and lighting", "P = P_IT + P_lighting", f"P = {fmt(load_kw)} + {fmt(lighting_kw)}",
                         load_kw + lighting_kw, "kW")
        r.note("The cooling is not on the UPS: it stops at a mains failure until the generators run.")
    elif mech_kw:
        load_kw = r.step("UPS load incl. cooling fans and pumps", "P = P_IT × (1 + mech%)",
                         f"P = {fmt(load_kw)} × (1 + {mech_ups_pct}/100)", load_kw + mech_kw, "kW")
    load_kva = r.step("Load apparent power", "S_load = P / PF_load",
                      f"S_load = {fmt(load_kw)} / {load_pf}", load_kw / load_pf, "kVA")
    req_by_kw = r.step("UPS kVA required by kW limit", "S_kW = P / (PF_ups × loading)",
                       f"S_kW = {fmt(load_kw)} / ({ups_pf} × {lf})", load_kw / (ups_pf * lf), "kVA")
    req_by_kva = r.step("UPS kVA required by kVA limit", "S_kVA = S_load / loading",
                        f"S_kVA = {fmt(load_kva)} / {lf}", load_kva / lf, "kVA")
    req = r.step("Required UPS capacity (N)", "S_req = max(S_kW, S_kVA)",
                 f"S_req = max({fmt(req_by_kw)}, {fmt(req_by_kva)})", max(req_by_kw, req_by_kva), "kVA")

    r.section(f"Module count and redundancy ({redundancy})")
    n = r.step("Modules for capacity (N)", "N = ⌈S_req / S_module⌉",
               f"N = ⌈{fmt(req)} / {fmt(module_kva)}⌉", math.ceil(req / module_kva), "modules")
    systems = 1
    if redundancy == "N":
        per_sys = n
    elif redundancy == "N+1":
        per_sys = n + 1
    elif redundancy == "N+2":
        per_sys = n + 2
    elif redundancy == "2N":
        per_sys, systems = n, 2
    else:  # 2(N+1)
        per_sys, systems = n + 1, 2
    total = r.step("Total modules installed", f"{redundancy}",
                   f"{systems} system(s) × {per_sys} modules", systems * per_sys, "modules")
    installed = r.step("Installed capacity per system", "S_sys = modules × S_module",
                       f"S_sys = {per_sys} × {fmt(module_kva)}", per_sys * module_kva, "kVA")
    share = load_kw / systems if systems == 2 else load_kw
    # Loading is the larger of the kW loading and the kVA loading (load PF below UPS PF).
    pf_eff = min(ups_pf, load_pf)
    normal_load = r.step("Normal-operation loading per system",
                         "L = max(P/(S·PF_ups), P/(PF_load·S)) = (P / systems) / (S_sys × min(PF_ups, PF_load))",
                         f"L = ({fmt(load_kw)} / {systems}) / ({fmt(installed)} × {pf_eff}) × 100",
                         share / (installed * pf_eff) * 100, "%")
    fail_load = r.step("Loading after redundant loss (worst case)",
                       "L_fail = P / (N × S_module × min(PF_ups, PF_load)) × 100",
                       f"L_fail = {fmt(load_kw)} / ({n} × {fmt(module_kva)} × {pf_eff}) × 100",
                       load_kw / (n * module_kva * pf_eff) * 100, "%")

    r.section("Losses, heat and input power (per active system)")
    losses = r.step("UPS losses at design load", "P_loss = P × (1/η − 1)",
                    f"P_loss = {fmt(load_kw)} × (1/{eta} − 1)", load_kw * (1 / eta - 1), "kW")
    r.step("UPS heat rejection", "Q = P_loss × 3412", f"Q = {fmt(losses)} × 3412",
           losses * 1000 * W_TO_BTUH, "BTU/h")
    rated_kw = installed * ups_pf
    recharge = r.step("Battery charger power (per system)", "P_rch = S_sys × PF_ups × charger%",
                      f"P_rch = {fmt(installed)} × {ups_pf} × {recharge_pct}/100",
                      rated_kw * recharge_pct / 100, "kW")
    in_kw = r.step("UPS input power at design load (all systems)", "P_in = P/η + P_rch × systems",
                   f"P_in = {fmt(load_kw)}/{eta} + {fmt(recharge)} × {systems}",
                   load_kw / eta + recharge * systems, "kW")
    in_kva = r.step("UPS input apparent power at design load", "S_in = P_in / PF_in",
                    f"S_in = {fmt(in_kw)} / {input_pf}", in_kw / input_pf, "kVA")
    i_in, f, s = _current(in_kva / systems, input_voltage, "3-phase")
    r.step("UPS input current at design load (per system)", f, s, i_in, "A")

    r.section("Rated maximum currents (size feeders and breakers on these)")
    in_max_kw = r.step("Maximum rectifier input power (per system)",
                       "P_in,max = S_sys × PF_ups / η + P_rch",
                       f"P_in,max = {fmt(installed)} × {ups_pf} / {eta} + {fmt(recharge)}",
                       rated_kw / eta + recharge, "kW")
    v_min = input_voltage * (1 - input_tol_pct / 100)
    i_in_max = r.step("Maximum input current (full rated output, charging, minimum voltage)",
                      "I_in,max = P_in,max × 1000 / (√3 × V_in × (1 − tol) × PF_in)",
                      f"I = {fmt(in_max_kw)}×1000 / (1.732 × {fmt(v_min)} × {input_pf})",
                      in_max_kw * 1000 / (SQRT3 * v_min * input_pf), "A")
    feeder_kw = r.step("Equivalent feeder load at nominal voltage (to Cable tab)",
                       "P_feed = √3 × V_in × I_in,max × PF_in / 1000",
                       f"P_feed = 1.732 × {fmt(input_voltage)} × {fmt(i_in_max)} × {input_pf} / 1000",
                       SQRT3 * input_voltage * i_in_max * input_pf / 1000, "kW")
    i_out, f, s = _current(installed, output_voltage, "3-phase")
    r.step("UPS rated output current (per system)", f, s, i_out, "A")
    i_byp = r.step("Static bypass input current (rated output via bypass)",
                   "I_byp = S_sys × 1000 / (√3 × V_out)",
                   f"I_byp = {fmt(installed)}×1000 / (1.732 × {fmt(output_voltage)})", i_out, "A")
    # 2N: either system must carry the whole load for the full runtime if the other one is lost.
    batt_kw = n * module_kva * ups_pf if battery_basis.startswith("UPS") else load_kw
    r.step("Battery-backed load per system", "P_batt = N × S_module × PF_ups (rating) or the full design load",
           f"{battery_basis}", batt_kw, "kW")

    r.out("ups_required_kva", "Required UPS capacity (N)", req, "kVA")
    r.out("ups_installed_kva", "Installed capacity per system", installed, "kVA")
    r.out("ups_modules", "Total UPS modules", total, "pcs")
    r.out("ups_loading_pct", "Normal loading per system", normal_load, "%")
    r.out("ups_losses_kw", "UPS losses (heat, all systems)", losses, "kW")
    r.out("ups_input_kw", "UPS input power (all systems at load)", in_kw, "kW")
    r.out("ups_input_kva", "UPS input kVA (for generator / transformer)", in_kva, "kVA")
    r.out("ups_input_a", "UPS input current at design load (per system)", i_in, "A")
    r.out("ups_input_max_a", "UPS maximum input current (per system)", i_in_max, "A")
    r.out("ups_feeder_kw", "UPS feeder load for cable sizing (per system)", feeder_kw, "kW")
    r.out("ups_bypass_a", "Bypass input current (per system)", i_byp, "A")
    r.out("battery_load_kw", "Battery-backed load per system", batt_kw, "kW")
    r.out("ups_systems", "Independent UPS systems", systems)
    r.links |= {"ups_mech_kw": mech_kw, "ups_other_kw": rest_kw, "ups_extra_kw": mech_kw + rest_kw}
    r.links |= {"n": n, "per_system": total // systems, "module_kva": module_kva, "eff_pct": efficiency_pct}
    # a lost 2N side takes its battery charger with it; the IT load moves to the other side
    r.links["ups_side_lost_kva"] = recharge / input_pf if systems == 2 else 0.0
    r.add_bom("UPS modules / units", total, "pcs",
              f"{fmt(module_kva)} kVA, PF {ups_pf}, η {efficiency_pct}%, {redundancy}", "UPS")
    r.add_bom("UPS systems (frames)", systems, "sets", f"{fmt(installed)} kVA each", "UPS")
    r.add_bom("Maintenance bypass panel", systems, "pcs", "external wrap-around bypass", "UPS")
    r.add_bom("UPS input switchboard", systems, "pcs",
              f"rectifier incomer ≥ {fmt(i_in_max, 0)} A, bypass ≥ {fmt(i_byp, 0)} A", "UPS")
    r.add_bom("UPS output / critical distribution switchboard", systems, "pcs",
              f"≥ {fmt(i_out, 0)} A, feeds RPPs / busway", "UPS")

    r.chart("bars", "UPS loading per system", unit="%",
            items=[("Normal operation", normal_load, "critical" if normal_load > max_loading_pct else "s1"),
                   ("One module lost", fail_load, "critical" if fail_load > 100 else "s2")],
            limits=[(max_loading_pct, f"design {max_loading_pct:g} %"), (100, "100 %")])
    r.chart("bars", "UPS currents per system", unit="A",
            items=[("Input at design load", i_in, "s1"), ("Maximum input", i_in_max, "s2"),
                   ("Rated output / bypass", i_out, "s3")])
    if fail_load > 100:
        r.warn(f"After loss of a redundant module the load is {fmt(fail_load)}% — OVERLOAD.")
    elif normal_load > max_loading_pct:
        r.warn(f"Normal loading {fmt(normal_load)}% exceeds design limit {max_loading_pct}%.")
    else:
        r.ok(f"Normal loading {fmt(normal_load)}% ≤ {max_loading_pct}% design limit.")
    if normal_load < 25:
        r.warn("Loading < 25%: UPS efficiency drops at light load — consider smaller modules.")
    r.general_note("2N loading is per system (each system carries half the load normally and "
                   "100% on failure of the other).")
    return r


# ===========================================================================
# 4. Battery sizing
# ===========================================================================
CHEMISTRY = {
    # name: (nominal V/cell, end-of-discharge V/cell, cells per block, usable DoD,
    #        default capacity availability at short (≈10-15 min) rate, % of nominal)
    # The availability factors are typical estimates — use the datasheet constant-power table.
    "VRLA (lead-acid)": (2.0, 1.75, 6, 1.00, 55.0),
    "Li-ion LFP": (3.2, 2.8, 1, 0.90, 95.0),
    "Li-ion NMC": (3.7, 3.0, 1, 0.90, 95.0),
    "NiCd": (1.2, 1.0, 1, 1.00, 70.0),
}
FLOAT_V = {"VRLA (lead-acid)": 2.27, "Li-ion LFP": 3.40, "Li-ion NMC": 4.10, "NiCd": 1.40}
# Gas-producing current I_gas, mA per Ah (C10), float / boost — IEC 62485-2 Table 1 values as
# reproduced by suppliers (VRLA 1 / 8 confirmed; NiCd 5 / 50 to be checked in the standard).
GAS_MA_PER_AH = {"VRLA (lead-acid)": (1.0, 8.0), "NiCd": (5.0, 50.0)}


def _battery_curve(r: Result, load_kw: float, autonomy_min: float | None, eta: float,
                   e_new: float, e_eol: float) -> None:
    """Back-up time against UPS load for the new and end-of-life battery."""
    loads = [load_kw * (0.2 + 0.05 * i) for i in range(27)]  # 20 % … 150 % of the load
    curve = lambda e: [(p, e * eta / p * 60) for p in loads]
    r.chart("line", "Back-up time vs UPS load",
            series=[("New battery", curve(e_new), "s1"), ("End of life", curve(e_eol), "s2")],
            x_label="UPS load, kW", y_label="min", x_unit="kW", y_unit="min", y_min=0,
            hlines=[(autonomy_min, f"required {autonomy_min:g} min")] if autonomy_min else [],
            vlines=[(load_kw, "design load")],
            marker=(load_kw, e_eol * eta / load_kw * 60, f"{fmt(e_eol * eta / load_kw * 60)} min EOL"))


BATTERY_MODES = ["Size battery → number of batteries needed",
                 "Installed battery → autonomy (runtime)"]


def is_runtime_mode(mode: str) -> bool:
    """True for the installed-battery mode (also accepts the older "Check …" label)."""
    return mode.startswith(("Installed", "Check"))


def battery_check(load_kw: float, autonomy_min: float, inverter_eff_pct: float, chemistry: str,
                  aging: float, temp_factor: float, rate_availability_pct: float | None,
                  block_ah: float, block_v: float, blocks_per_string: int, strings: int,
                  eodv_cell: float | None = None, std: str = "IEC",
                  systems: int = 1) -> Result:
    """Installed battery (blocks × V × Ah × strings) → back-up time at a load. If a required
    autonomy is given, also the maximum load it can carry for that time."""
    if min(block_ah, block_v, blocks_per_string, strings) <= 0:
        raise ValueError("Batteries per string, battery voltage, Ah and strings must be > 0")
    if load_kw <= 0 or inverter_eff_pct <= 0:
        raise ValueError("Load and inverter efficiency must be > 0")
    if autonomy_min is not None and autonomy_min <= 0:
        autonomy_min = None  # optional target in this mode
    v_cell, eodv, _cpb, dod, avail_default = CHEMISTRY[chemistry]
    eodv = eodv_cell or eodv
    avail = rate_availability_pct if rate_availability_pct else avail_default
    eta = inverter_eff_pct / 100
    r = Result("Battery Autonomy (installed battery → runtime)", std)
    r.inp("Batteries (blocks / modules) per string", blocks_per_string)
    r.inp("Voltage per battery", block_v, "V")
    r.inp("Capacity per battery", block_ah, "Ah")
    r.inp("Parallel strings", strings)
    r.inp("Chemistry", chemistry)
    r.inp("Load on UPS", load_kw, "kW")
    if autonomy_min:
        r.inp("Required autonomy (target)", autonomy_min, "min")
    r.inp("Inverter (DC→AC) efficiency", inverter_eff_pct, "%")
    r.inp("Aging factor (end of life)", aging)
    r.inp("Temperature correction factor", temp_factor)
    r.inp("Capacity available at this discharge rate", avail, "% of nominal")

    r.section("Installed battery")
    v_bus = r.step("Nominal string (DC bus) voltage", "V_bus = n_blk × V_blk",
                   f"V_bus = {blocks_per_string} × {fmt(block_v)}", blocks_per_string * block_v, "V")
    cells_blk = max(1, round(block_v / v_cell))
    cells = r.step("Cells in series per string", "n = n_blk × V_blk / V_cell",
                   f"n = {blocks_per_string} × {fmt(block_v)} / {v_cell}",
                   blocks_per_string * cells_blk, "cells")
    v_min = r.step("End-of-discharge voltage", "V_min = n × EODV", f"V_min = {cells} × {eodv}",
                   cells * eodv, "V")
    ah_tot = r.step("Total capacity", "Ah_tot = strings × Ah_blk", f"Ah_tot = {strings} × {fmt(block_ah)}",
                    strings * block_ah, "Ah")
    e_nom = r.step("Installed nominal energy", "E_nom = V_bus × Ah_tot / 1000",
                   f"E_nom = {fmt(v_bus)} × {fmt(ah_tot)} / 1000", v_bus * ah_tot / 1000, "kWh")

    r.section("Usable energy at the UPS discharge rate")
    e_new = r.step("Usable energy, new battery", "E_new = E_nom × availability × DoD / K_temp",
                   f"E_new = {fmt(e_nom)} × {avail / 100} × {dod} / {temp_factor}",
                   e_nom * avail / 100 * dod / temp_factor, "kWh")
    e_eol = r.step("Usable energy, end of life", "E_eol = E_new / K_age",
                   f"E_eol = {fmt(e_new)} / {aging}", e_new / aging, "kWh")

    r.section("Autonomy at the entered load")
    p_b = r.step("Battery discharge power", "P_b = P_load / η_inv", f"P_b = {fmt(load_kw)} / {eta}",
                 load_kw / eta, "kW")
    t_new = r.step("Autonomy, new battery", "t = E_new / P_b × 60", f"t = {fmt(e_new)} / {fmt(p_b)} × 60",
                   e_new / p_b * 60, "min")
    t_eol = r.step("Autonomy, end of life", "t = E_eol / P_b × 60", f"t = {fmt(e_eol)} / {fmt(p_b)} × 60",
                   e_eol / p_b * 60, "min")
    w_blk = r.step("Power per battery (compare with datasheet constant-power table)",
                   "W/blk = P_b × 1000 / (n_blk × strings)",
                   f"W/blk = {fmt(p_b)}×1000 / ({blocks_per_string} × {strings})",
                   p_b * 1000 / (blocks_per_string * strings), "W/block")
    i_max = r.step("Max discharge current per string (at end voltage)",
                   "I = P_b × 1000 / (V_min × strings)", f"I = {fmt(p_b)}×1000 / ({fmt(v_min)} × {strings})",
                   p_b * 1000 / (v_min * strings), "A")

    if autonomy_min:
        r.section("Maximum load for the required autonomy")
        t_h = autonomy_min / 60
        kw_new = r.step("Max UPS load, new battery", "P_max = E_new × η_inv / t",
                        f"P_max = {fmt(e_new)} × {eta} / {fmt(t_h)} h", e_new * eta / t_h, "kW")
        kw_eol = r.step("Max UPS load, end of life", "P_max = E_eol × η_inv / t",
                        f"P_max = {fmt(e_eol)} × {eta} / {fmt(t_h)} h", e_eol * eta / t_h, "kW")

    r.out("battery_v_bus", "String voltage", v_bus, "V")
    r.out("battery_kwh_installed", "Installed nominal energy", e_nom, "kWh")
    r.out("battery_kwh_usable", "Usable energy (new / end of life)", f"{fmt(e_new)} / {fmt(e_eol)}", "kWh")
    r.out("battery_autonomy_new", "Autonomy at load, new battery", t_new, "min")
    r.out("battery_autonomy_eol", "Autonomy at load, end of life", t_eol, "min")
    if autonomy_min:
        r.out("battery_max_kw_new", f"Max load for {autonomy_min:g} min, new battery", kw_new, "kW")
        r.out("battery_max_kw_eol", f"Max load for {autonomy_min:g} min, end of life", kw_eol, "kW")
    r.out("battery_w_per_block", "Power per battery", w_blk, "W/block")
    r.out("battery_i_max", "Max DC current per string", i_max, "A")

    r.add_bom(f"Battery {fmt(block_v)} V {fmt(block_ah)} Ah", blocks_per_string * strings * systems, "pcs",
              f"{chemistry}, " + (f"{systems} systems × " if systems > 1 else "")
              + f"{strings} string(s) × {blocks_per_string}", "Battery")
    r.add_bom("DC string breaker / fused isolator", strings * systems, "pcs",
              f"≥ {fmt(i_max * 1.25, 0)} A DC, {fmt(v_bus * 1.2, 0)} V DC", "Battery")

    _battery_curve(r, load_kw, autonomy_min, eta, e_new, e_eol)
    if not autonomy_min:
        r.ok(f"Autonomy at {fmt(load_kw)} kW: {fmt(t_new)} min new, {fmt(t_eol)} min at end of life.")
    elif t_eol < autonomy_min:
        r.warn(f"End-of-life autonomy {fmt(t_eol)} min is below the required {autonomy_min:g} min "
               f"— the battery supports {fmt(kw_eol)} kW for that time.")
    else:
        r.ok(f"End-of-life autonomy {fmt(t_eol)} min ≥ required {autonomy_min:g} min.")
    if abs(block_v / v_cell - cells_blk) > 0.05:
        r.warn(f"{fmt(block_v)} V is not a whole number of {v_cell} V {chemistry} cells — check "
               "the chemistry or battery voltage.")
    if not 5 <= t_new <= 30:
        r.warn("The capacity-availability factor is for a 10-30 min discharge. At "
               f"{fmt(t_new)} min, enter the datasheet value (blank = auto) or read the time from "
               "the manufacturer's constant-power table using the W/block above.")
    r.general_note("Estimate from nominal energy. The exact back-up time comes from the "
                   f"manufacturer's constant-power (W/block) table to {eodv} V/cell at the "
                   "battery temperature (IEEE 485 / IEEE 1184 method).")
    return r


# Share of the C10 capacity a VRLA battery gives to 1.75 V/cell at 25 °C, by discharge time
# (minutes, %).  5-15 min: low end of published constant-power tables for ~100 Ah 12 V blocks
# (CSB HRL / GPL, EnerSys 12HX, Yuasa SWL; W/cell × h / (1.75 V × C10)); longer times are typical.
VRLA_AVAIL = [(5, 28.0), (10, 42.0), (15, 52.0), (30, 65.0), (60, 75.0), (180, 85.0), (600, 100.0)]


def vrla_availability(minutes: float) -> float:
    return round(interp(minutes, VRLA_AVAIL), 1)


def battery_sizing(load_kw: float, autonomy_min: float, inverter_eff_pct: float,
                   chemistry: str, dc_bus_v: float, aging: float, temp_factor: float,
                   design_margin: float, rate_availability_pct: float | None,
                   block_ah: float, mode: str = BATTERY_MODES[0], block_v: float = 12.0,
                   blocks_per_string: int = 40, strings: int = 1, eodv_cell: float | None = None,
                   dc_min_v: float | None = None, dc_max_v: float | None = None,
                   boost_charge: bool = True, systems: int = 1,
                   max_c_rate: float | None = None, std: str = "IEC") -> Result:
    if systems < 1:
        raise ValueError("Number of UPS systems must be at least 1")
    if is_runtime_mode(mode):
        return battery_check(load_kw, autonomy_min, inverter_eff_pct, chemistry, aging,
                             temp_factor, rate_availability_pct, block_ah, block_v,
                             blocks_per_string, strings, eodv_cell, std, systems)
    if load_kw <= 0 or not autonomy_min or autonomy_min <= 0 or dc_bus_v <= 0:
        raise ValueError("Load, required autonomy and DC bus voltage must be > 0")
    if block_v <= 0:
        raise ValueError("Voltage per battery must be > 0")
    v_cell, eodv, _cpb, dod, avail_default = CHEMISTRY[chemistry]
    cells_per_block = max(1, round(block_v / v_cell))  # cells in one battery (12 V VRLA = 6)
    eodv = eodv_cell or eodv
    v_float = FLOAT_V[chemistry]
    if rate_availability_pct:
        avail = rate_availability_pct
    else:
        avail = vrla_availability(autonomy_min) if chemistry.startswith("VRLA") else avail_default
    r = Result("Battery Sizing (UPS)", std)
    r.inp("Load on UPS (per system)", load_kw, "kW")
    r.inp("Required autonomy (back-up time)", autonomy_min, "min")
    r.inp("Inverter (DC→AC) efficiency", inverter_eff_pct, "%")
    r.inp("Chemistry", chemistry)
    r.inp("Nominal DC bus voltage", dc_bus_v, "V")
    r.inp("Aging factor (IEEE 485 / 1188: 1.25 lead-acid)", aging)
    r.inp("Temperature correction factor", temp_factor)
    r.inp("Design margin", design_margin)
    r.inp("Capacity available at this discharge rate", avail, "% of nominal")
    r.inp("End-of-discharge voltage", eodv, "V/cell")
    r.inp("UPS systems, each with its own battery (2N = 2)", systems)
    if max_c_rate:
        r.inp("Maximum discharge rate of the battery", max_c_rate, "C")
    if dc_min_v or dc_max_v:
        r.inp("UPS DC voltage window", f"{fmt(dc_min_v or 0)} – {fmt(dc_max_v or 0)}", "V")

    eta = inverter_eff_pct / 100
    t_h = autonomy_min / 60
    r.section("Power & energy")
    p_b = r.step("Battery discharge power", "P_b = P_load / η_inv",
                 f"P_b = {fmt(load_kw)} / {eta}", load_kw / eta, "kW")
    e = r.step("Energy delivered during autonomy", "E = P_b × t",
               f"E = {fmt(p_b)} × {autonomy_min}/60", p_b * t_h, "kWh")

    r.section("String configuration")
    n_nom = math.ceil(dc_bus_v / v_cell)
    if dc_min_v or dc_max_v:
        lo = math.ceil((dc_min_v or 0) / eodv)              # EOD voltage must stay ≥ DC minimum
        hi = math.floor(dc_max_v / v_float) if dc_max_v else 10 ** 6  # float ≤ DC maximum
        if lo > hi:
            raise ValueError(f"No cell count fits the DC window: needs ≥ {lo} cells for the "
                             f"minimum but ≤ {hi} for the float voltage.")
        cells = r.step("Cells in series per string (within UPS DC window)",
                       "⌈V_dc,min / EODV⌉ ≤ n ≤ ⌊V_dc,max / V_float⌋, nearest to V_bus / V_cell",
                       f"{lo} ≤ n ≤ {hi}, nominal {n_nom}", min(max(n_nom, lo), hi), "cells")
    else:
        cells = r.step("Cells in series per string", "n = V_bus / V_cell",
                       f"n = {fmt(dc_bus_v)} / {v_cell}", n_nom, "cells")
    if cells_per_block > 1 and cells % cells_per_block:
        cells = math.ceil(cells / cells_per_block) * cells_per_block
    blocks = math.ceil(cells / cells_per_block)
    v_fl = r.step("Float voltage of the string", "V_float = n × V_float/cell",
                  f"V_float = {cells} × {v_float}", cells * v_float, "V")
    r.step(f"{fmt(block_v)} V batteries per string ({cells_per_block} cells each)",
           "n_blk = n / cells per battery", f"n_blk = {cells} / {cells_per_block}", blocks,
           "batteries")
    v_min = r.step("End-of-discharge DC voltage", "V_min = n × EODV",
                   f"V_min = {cells} × {eodv}", cells * eodv, "V")
    i_max = r.step("Max discharge current (end of discharge, constant power)",
                   "I_max = P_b × 1000 / V_min", f"I_max = {fmt(p_b)}×1000 / {fmt(v_min)}",
                   p_b * 1000 / v_min, "A")
    wpc = r.step("Required power per series cell position (all strings combined)",
                 "W/cell = P_b × 1000 × K_age × K_temp × K_margin / n",
                 f"W/cell = {fmt(p_b)}×1000 × {aging} × {temp_factor} × {design_margin} / {cells}",
                 p_b * 1000 * aging * temp_factor * design_margin / cells, "W/cell")

    r.section("Capacity (Ah)")
    if chemistry.startswith("Li"):
        # Li-ion holds ≈ nominal voltage for most of the discharge: size on energy at the
        # nominal string voltage (same basis as the installed-battery autonomy mode).
        v_nom = cells * v_cell
        ah_rate = r.step("Ah needed at the discharge rate (energy method, Li-ion)",
                         "Ah_t = E × 1000 / (n × V_cell)",
                         f"Ah_t = {fmt(e)}×1000 / ({cells} × {v_cell})", e * 1000 / v_nom, "Ah")
    else:
        # Lead-acid / NiCd: current at end-of-discharge voltage (conservative, IEEE 485)
        ah_rate = r.step("Ah needed at the discharge rate", "Ah_t = I_max × t",
                         f"Ah_t = {fmt(i_max)} × {fmt(t_h)} h", i_max * t_h, "Ah")
    ah_corr = r.step("Corrected for aging, temperature, margin and DoD",
                     "Ah_c = Ah_t × K_age × K_temp × K_margin / DoD",
                     f"Ah_c = {fmt(ah_rate)} × {aging} × {temp_factor} × {design_margin} / {dod}",
                     ah_rate * aging * temp_factor * design_margin / dod, "Ah")
    ah_nom = r.step("Nominal (C10-rated) capacity needed",
                    "Ah_nom = Ah_c / (availability at rate)",
                    f"Ah_nom = {fmt(ah_corr)} / {avail / 100}", ah_corr / (avail / 100), "Ah")
    strings = r.step("Parallel strings", "strings = ⌈Ah_nom / Ah_block⌉",
                     f"strings = ⌈{fmt(ah_nom)} / {fmt(block_ah)}⌉",
                     max(1, math.ceil(ah_nom / block_ah)), "strings")
    if max_c_rate:
        e_str = block_ah * cells * v_cell / 1000
        strings = r.step("Parallel strings incl. discharge-rate limit",
                         "strings = max(strings, ⌈P_b / (C_max × E_string)⌉)",
                         f"max({strings}, ⌈{fmt(p_b)} / ({max_c_rate:g} × {fmt(e_str)})⌉)",
                         max(strings, math.ceil(p_b / (max_c_rate * e_str))), "strings")
    total_units = r.step("Total batteries, all UPS systems", "n = systems × strings × batteries per string",
                         f"{systems} × {strings} × {blocks}", systems * strings * blocks, "pcs")
    wpc_s = r.step("Required power per cell in each string (compare with datasheet)",
                   "W/cell/string = W/cell / strings", f"{fmt(wpc)} / {strings}", wpc / strings, "W/cell")
    kwh_inst = r.step("Installed nominal energy", "E_inst = strings × Ah_block × V_bus / 1000",
                      f"E_inst = {strings} × {fmt(block_ah)} × {fmt(dc_bus_v)} / 1000",
                      strings * block_ah * dc_bus_v / 1000, "kWh")

    r.out("battery_kwh_needed", "Energy required", e, "kWh")
    r.out("battery_cells", "Cells per string", cells, "cells")
    r.out("battery_blocks_per_string", "Batteries per string", blocks, "pcs")
    r.out("battery_w_per_cell", "Required W/cell per string", wpc_s, "W/cell")
    r.out("battery_ah_nominal", "Nominal capacity required", ah_nom, "Ah")
    r.out("battery_strings", "Parallel strings per system", strings)
    r.out("battery_units", "Total batteries (all systems)", total_units, "pcs")
    r.out("battery_kwh_installed", "Installed nominal energy per system", kwh_inst, "kWh")
    r.out("battery_i_max", "Max DC discharge current", i_max, "A")

    sys_txt = f"{systems} systems × " if systems > 1 else ""
    unit_desc = f"{fmt(block_v)} V {fmt(block_ah)} Ah battery / module"
    r.add_bom(f"Battery {unit_desc}", total_units, "pcs",
              f"{chemistry}, {sys_txt}{strings} string(s) × {blocks}", "Battery")
    r.add_bom("Battery cabinets / racks", strings * systems, "sets", "one per string (typical)", "Battery")
    r.add_bom("DC string breaker / fused isolator", strings * systems, "pcs",
              f"≥ {fmt(i_max / strings * 1.25, 0)} A DC, {fmt(dc_bus_v * 1.2, 0)} V DC", "Battery")
    r.add_bom("Battery monitoring system", systems, "set", "cell/block voltage, temp, impedance", "Battery")

    if chemistry in GAS_MA_PER_AH:
        r.section("Battery room ventilation (IEC 62485-2)" + (", per UPS system" if systems > 1 else ""))
        n_cells_total = cells * strings
        g_fl, g_bo = GAS_MA_PER_AH[chemistry]
        q_fl = r.step("Fresh-air flow on float charge", "Q = 0.05 × n × I_gas × C_rt × 10⁻³",
                      f"Q = 0.05 × {n_cells_total} × {g_fl:g} × {fmt(block_ah)} × 10⁻³",
                      0.05 * n_cells_total * g_fl * block_ah * 1e-3, "m³/h")
        q_bo = r.step("Fresh-air flow on boost charge", "Q = 0.05 × n × I_gas,boost × C_rt × 10⁻³",
                      f"Q = 0.05 × {n_cells_total} × {g_bo:g} × {fmt(block_ah)} × 10⁻³",
                      0.05 * n_cells_total * g_bo * block_ah * 1e-3, "m³/h")
        q = q_bo if boost_charge else q_fl
        r.step("Design ventilation", "boost if the charger can boost, else float",
               "boost" if boost_charge else "float (charger cannot boost)", q, "m³/h")
        r.step("Natural-ventilation opening (inlet and outlet each)", "A = 28 × Q",
               f"A = 28 × {fmt(q)}", 28 * q, "cm²")
        r.out("battery_vent_m3h", "Battery-room ventilation", q, "m³/h")
        if chemistry == "NiCd":
            r.note("NiCd I_gas values (5 / 50 mA/Ah) are for vented cells — confirm in IEC 62485-2 "
                   "Table 1 and with the supplier.")
        if chemistry.startswith("VRLA"):
            r.general_note("VRLA design life is 10-12 years at 20-25 °C; every +8-10 °C "
                           "roughly halves life. Keep the battery room at 20-25 °C.")
    else:
        r.general_note("Li-ion: the hydrogen-ventilation formula does not apply. Follow NFPA 855, "
                       "UL 9540A test data and IEC 62485-5 (fire separation, detection, "
                       "off-gas / deflagration venting) and the supplier's BMS requirements.")
    if chemistry.startswith("Li") and aging == 1.25:
        r.note("Aging factor 1.25 is the lead-acid value (80 % end of life). Li-ion end of life "
               "is defined by the supplier — use their end-of-life capacity.")
    if abs(block_v / v_cell - cells_per_block) > 0.05:
        r.warn(f"{fmt(block_v)} V is not a whole number of {v_cell} V {chemistry} cells — check "
               "the chemistry or voltage per battery.")
    if dc_max_v and v_fl > dc_max_v:
        r.warn(f"Float voltage {fmt(v_fl)} V exceeds the UPS DC maximum {fmt(dc_max_v)} V.")
    e_use = kwh_inst * avail / 100 * dod / temp_factor
    _battery_curve(r, load_kw, autonomy_min, eta, e_use, e_use / aging)
    r.general_note("Final cell selection: compare the required W/cell (or A/cell) at the "
                   f"required time to the manufacturer's constant-power table to {eodv} V/cell. "
                   "That is the IEEE 485 / IEEE 1184 method; the Ah route here is an estimate.")
    if autonomy_min < 5:
        r.warn("Autonomy < 5 min: verify generator start + transfer + stabilisation time "
               "(typically 10-30 s) plus at least one retry.")
    else:
        r.ok(f"{autonomy_min} min autonomy covers generator start and transfer with margin.")
    return r


# ===========================================================================
# 5. Generator sizing
# ===========================================================================
MOTOR_START = {"DOL (7× FLC)": 7.0, "Star-delta (2.5×)": 2.5, "Soft starter (3×)": 3.0,
               "VFD (1.2×)": 1.2}


def generator_sizing(ups_input_kva: float, ups_input_pf: float, rectifier_factor: float,
                     mech_kw: float, mech_pf: float, other_kw: float, other_pf: float,
                     largest_motor_kw: float, motor_start: str, transient_capability: float,
                     margin_pct: float, altitude_m: float, ambient_c: float,
                     alt_derate_pct_per_100m: float, temp_derate_pct_per_c: float,
                     units_redundant: int, unit_kva: float, voltage: float,
                     sfc_l_per_kwh: float, runtime_h: float,
                     rating_type: str = "DCP / DCC (data centre)", bulk_tanks: int = 2,
                     day_tank_h: float = 8.0, redundancy: str = "N+x",
                     side_lost_kva: float = 0.0, units_min: int = 0, liquid_kw: float = 0.0,
                     ups_other_kw: float = 0.0, std: str = "IEC") -> Result:
    r = Result("Standby Generator Sizing", std)
    if ups_other_kw < 0:
        raise ValueError("Other loads already on the UPS cannot be negative")
    r.links["other_in_kw"] = other_kw
    if liquid_kw < 0:
        raise ValueError("Liquid-cooling load cannot be negative")
    r.inp("UPS input kVA (from UPS tab)", ups_input_kva, "kVA")
    r.inp("UPS input PF", ups_input_pf)
    r.inp("UPS/rectifier oversizing factor (harmonics, walk-in)", rectifier_factor)
    r.inp("Mechanical / cooling electrical load", mech_kw, "kW")
    r.inp("Mechanical load PF", mech_pf)
    if liquid_kw:
        r.inp("Liquid cooling (pumps, heat rejection)", liquid_kw, "kW")
        mech_kw += liquid_kw
    r.inp("Other loads (lighting, BMS, fire, security, aux.)", other_kw, "kW")
    r.inp("Other loads PF", other_pf)
    if ups_other_kw:  # part of the UPS input already: do not count it twice
        r.inp("Of the other and liquid-cooling loads, already in the UPS input", ups_other_kw, "kW")
        off = min(ups_other_kw, other_kw)
        other_kw -= off
        mech_kw -= min(ups_other_kw - off, liquid_kw)
    r.inp("Largest motor (started last, on full load)", largest_motor_kw, "kW")
    r.inp("Motor starting method", motor_start)
    r.inp("Genset transient kVA capability (× rating)", transient_capability)
    r.inp("Design margin", margin_pct, "%")
    r.inp("Site altitude", altitude_m, "m")
    r.inp("Max ambient (at radiator intake)", ambient_c, "°C")
    spare_scheme = "2N" if redundancy == "2N" else f"N+{units_redundant}" if units_redundant else "N"
    r.inp("Genset redundancy", spare_scheme)
    two_n = redundancy == "2N"
    if not 0 <= side_lost_kva < max(ups_input_kva, 1e-9):
        raise ValueError("UPS input lost with one side must be ≥ 0 and below the UPS input kVA")
    if two_n:
        r.inp("UPS input that drops off with a lost side (its charger)", side_lost_kva, "kVA")
    r.inp("Genset voltage", voltage, "V")
    r.inp("Genset rating type (ISO 8528-1)", rating_type)
    r.inp("Specific fuel consumption at full load", sfc_l_per_kwh, "L/kWh")
    r.inp("Fuel autonomy / NFPA 110 class", runtime_h, "h")
    r.inp("Bulk tanks (for one-out-of-service check)", bulk_tanks)

    r.section("Running load (vector sum)")
    ups_kw = ups_input_kva * ups_input_pf
    ups_kvar = math.sqrt(max(ups_input_kva**2 - ups_kw**2, 0))
    r.step("UPS input real / reactive power", "P = S × PF ; Q = √(S² − P²)",
           f"P = {fmt(ups_input_kva)} × {ups_input_pf}", ups_kw, "kW")
    mech_kvar = mech_kw * math.tan(math.acos(mech_pf))
    r.step("Mechanical reactive power", "Q = P × tan(arccos PF)",
           f"Q = {fmt(mech_kw)} × tan(arccos {mech_pf})", mech_kvar, "kVAR")
    oth_kvar = other_kw * math.tan(math.acos(other_pf))
    r.step("Other loads reactive power", "Q = P × tan(arccos PF)",
           f"Q = {fmt(other_kw)} × tan(arccos {other_pf})", oth_kvar, "kVAR")
    tot_kw = r.step("Total real power", "ΣP", f"{fmt(ups_kw)} + {fmt(mech_kw)} + {fmt(other_kw)}",
                    ups_kw + mech_kw + other_kw, "kW")
    tot_kvar = r.step("Total reactive power", "ΣQ",
                      f"{fmt(ups_kvar)} + {fmt(mech_kvar)} + {fmt(oth_kvar)}",
                      ups_kvar + mech_kvar + oth_kvar, "kVAR")
    run_kva = r.step("Running apparent power", "S = √(ΣP² + ΣQ²)",
                     f"S = √({fmt(tot_kw)}² + {fmt(tot_kvar)}²)", math.hypot(tot_kw, tot_kvar), "kVA")
    pf_tot = r.step("Combined power factor", "PF = ΣP / S", f"PF = {fmt(tot_kw)} / {fmt(run_kva)}",
                    tot_kw / run_kva if run_kva else 1.0, "")

    # Worst load the N sets must carry: all of it, or in 2N the whole site on one isolated side.
    n_kw, n_kva, n_ups = tot_kw, run_kva, ups_input_kva
    if two_n and side_lost_kva:
        r.section("One side lost (2N, isolated sides)")
        n_ups = ups_input_kva - side_lost_kva
        n_kw = r.step("Real power on the surviving side", "P_side = ΣP − S_lost × PF",
                      f"P_side = {fmt(tot_kw)} − {fmt(side_lost_kva)} × {ups_input_pf}",
                      tot_kw - side_lost_kva * ups_input_pf, "kW")
        side_kvar = tot_kvar - side_lost_kva * math.sqrt(max(1 - ups_input_pf ** 2, 0))
        n_kva = r.step("Apparent power on the surviving side", "S_side = √(P_side² + Q_side²)",
                       f"S_side = √({fmt(n_kw)}² + {fmt(side_kvar)}²)", math.hypot(n_kw, side_kvar), "kVA")
        r.note("Valid only if no tie or transfer switch lets the surviving side feed the lost side's charger.")

    r.section("Sizing criteria")
    ups_extra = n_ups * (rectifier_factor - 1)
    crit_ups = r.step("Load on the N sets with UPS rectifier oversizing",
                      "S1 = S + S_UPS × (k_rect − 1)",
                      f"S1 = {fmt(n_kva)} + {fmt(n_ups)} × ({rectifier_factor} − 1)",
                      n_kva + ups_extra, "kVA")
    crit1 = r.step("Criterion 1 — steady state with margin", "S_req1 = S1 × (1 + m)",
                   f"S_req1 = {fmt(crit_ups)} × (1 + {margin_pct}/100)",
                   crit_ups * (1 + margin_pct / 100), "kVA")
    mult = MOTOR_START[motor_start]
    m_run_kva = largest_motor_kw / (0.92 * 0.85) if largest_motor_kw > 0 else 0.0
    m_start = r.step("Largest motor starting kVA", "S_start = P_m / (η × PF) × k_start",
                     f"S_start = {fmt(largest_motor_kw)} / (0.92 × 0.85) × {mult}",
                     m_run_kva * mult, "kVA")
    crit2 = r.step("Criterion 2 — motor start on top of base load",
                   "S_req2 = (S1 − S_motor,run + S_start) / k_transient",
                   f"S_req2 = ({fmt(crit_ups)} − {fmt(m_run_kva)} + {fmt(m_start)}) / {transient_capability}",
                   (crit_ups - m_run_kva + m_start) / transient_capability, "kVA")
    crit3 = r.step("Criterion 3 — engine power (kW) with margin, at the genset's rated PF 0.8",
                   "S_req3 = P × (1 + m) / 0.8", f"S_req3 = {fmt(n_kw)} × (1 + {margin_pct}/100) / 0.8",
                   n_kw * (1 + margin_pct / 100) / 0.8, "kVA")
    base = max(crit1, crit2, crit3)
    if crit3 >= max(crit1, crit2):
        r.note("The engine's kW governs: the load PF is above the genset's rated 0.8, so real power "
               "runs out before kVA.")
    alt_d = max(0.0, (altitude_m - 1000) / 100 * alt_derate_pct_per_100m)
    tmp_d = max(0.0, (ambient_c - 40) * temp_derate_pct_per_c)
    derate = r.step("Site derating factor (altitude > 1000 m, ambient > 40 °C)",
                    "k_d = (1 − alt% /100) × (1 − temp% /100)",
                    f"k_d = (1 − {fmt(alt_d)}/100) × (1 − {fmt(tmp_d)}/100)",
                    (1 - alt_d / 100) * (1 - tmp_d / 100), "")
    req = r.step("Required genset capacity (N)", "S_req = max(S_req1, S_req2, S_req3) / k_d",
                 f"S_req = max({fmt(crit1)}, {fmt(crit2)}, {fmt(crit3)}) / {fmt(derate)}", base / derate, "kVA")

    r.section("Genset selection")
    if unit_kva <= 0:
        unit = next_size(req, GENSET_KVA)
        if unit is None:
            unit = GENSET_KVA[-1]
        n = math.ceil(req / unit)
        r.step("Unit size (auto)", "smallest standard size ≥ S_req (else largest, paralleled)",
               f"{fmt(req)} kVA → {unit} kVA", unit, "kVA")
    else:
        unit = unit_kva
        n = max(math.ceil(req / unit), units_min)
        if units_min:
            r.inp("Working gensets, at least", units_min)
    held = unit_kva > 0 and units_min > math.ceil(req / unit)
    r.step("Units for capacity (N)", "N = ⌈S_req / S_unit⌉" + (", but at least the number entered" if held else ""),
           f"N = ⌈{fmt(req)} / {fmt(unit)}⌉" + (f", at least {units_min}" if held else ""), n, "units")
    if redundancy == "2N":
        units_redundant = n
    total_units = r.step("Total units installed", "2 × N" if redundancy == "2N" else "N + redundancy",
                         f"{n} + {units_redundant}", n + units_redundant, "units")
    unit_kw = unit * 0.8
    r.step("Unit real-power rating (gensets rated at PF 0.8)", "P_unit = S_unit × 0.8",
           f"P_unit = {fmt(unit)} × 0.8", unit_kw, "kWe")
    load_n = r.step("Loading with only N units (redundant units out)",
                    "L_N = max(S / (N × S_unit), P / (N × P_unit)) × 100",
                    f"L_N = max({fmt(n_kva)} / ({n} × {fmt(unit)}), {fmt(n_kw)} / ({n} × {fmt(unit_kw)})) × 100",
                    max(n_kva / (n * unit), n_kw / (n * unit_kw)) * 100, "%")
    if two_n and n > 1:
        l_1 = r.step("One side lost and one more set out", "L = P / ((N − 1) × P_unit) × 100",
                     f"L = {fmt(n_kw)} / ({n - 1} × {fmt(unit_kw)}) × 100", n_kw / ((n - 1) * unit_kw) * 100, "%")
        if l_1 > 100:
            r.note(f"No spare set inside a side: with one side lost, a further set failure gives {fmt(l_1)} %.")
    load_pct = r.step("Loading per unit, all installed units paralleled (normal operation)",
                      "L = S_running / (N_installed × S_unit) × 100",
                      f"L = {fmt(run_kva)} / ({total_units} × {fmt(unit)}) × 100",
                      run_kva / (total_units * unit) * 100, "%")
    i_unit, f, s = _current(unit, voltage, "3-phase")
    r.step("Rated current per genset", f, s, i_unit, "A")

    r.section("Fuel")
    # Part-load SFC rises at light load (Cummins C2000 D5: 0.242 / 0.240 / 0.253 / 0.299 L/kWh
    # at 100 / 75 / 50 / 25 % load).
    frac = min(max(tot_kw / (total_units * unit_kw), 0.0), 1.0)
    sfc_pl = sfc_l_per_kwh * interp(frac, [(0.25, 1.236), (0.5, 1.045), (0.75, 0.99), (1.0, 1.0)])
    sfc_run = r.step("SFC at the running per-unit load", "SFC(L) from part-load curve",
                     f"{fmt(frac * 100)} % load → × {fmt(sfc_pl / sfc_l_per_kwh)}", sfc_pl, "L/kWh")
    fuel_lph = r.step("Fuel consumption at running load", "F = P_running × SFC(L)",
                      f"F = {fmt(tot_kw)} × {fmt(sfc_run)}", tot_kw * sfc_run, "L/h")
    v_run = r.step(f"Storage for {runtime_h:g} h at running load (+10 % unusable)",
                   "V_run = F × t × 1.10", f"V_run = {fmt(fuel_lph)} × {runtime_h:g} × 1.10",
                   fuel_lph * runtime_h * 1.10, "L")
    f_rated = n * unit_kw * sfc_l_per_kwh
    if two_n:
        # every quantity below is for one side: it must run the site alone for the full time
        frac_n = min(max(n_kw / (n * unit_kw), 0.0), 1.0)
        sfc_n = sfc_l_per_kwh * interp(frac_n, [(0.25, 1.236), (0.5, 1.045), (0.75, 0.99), (1.0, 1.0)])
        v_run = r.step(f"Storage per side: {runtime_h:g} h carrying the site alone (+10 % unusable)",
                       "V_run = P_side × SFC × t × 1.10",
                       f"V_run = {fmt(n_kw)} × {fmt(sfc_n)} × {runtime_h:g} × 1.10",
                       n_kw * sfc_n * runtime_h * 1.10, "L")
    v_nfpa = r.step("NFPA 110 basis: 133 % of class duration at full rated load (N units)",
                    "V_110 = N × P_unit × SFC × t × 1.33",
                    f"V_110 = {n} × {fmt(unit_kw)} × {sfc_l_per_kwh} × {runtime_h:g} × 1.33",
                    f_rated * runtime_h * 1.33, "L")
    tanks = max(int(bulk_tanks), 1)
    v_up = 0.0
    if two_n:
        tanks = max(2, tanks + tanks % 2)  # the same number of tanks on each side
    elif tanks > 1:
        v_up = r.step("Uptime Tier III/IV: 12 h at N with one bulk tank out of service",
                      "V_up = F_rated × 12 × tanks / (tanks − 1)",
                      f"V_up = {fmt(f_rated)} × 12 × {tanks} / {tanks - 1}",
                      f_rated * 12 * tanks / (tanks - 1), "L")
    tank = r.step("Bulk fuel storage required", "V = max(V_run, V_110, V_up)",
                  f"max({fmt(v_run)}, {fmt(v_nfpa)}, {fmt(v_up)})", max(v_run, v_nfpa, v_up), "L")
    need_l = tank
    if two_n:
        tank = r.step("Bulk fuel storage, both sides", "V = 2 × V_side", f"2 × {fmt(tank)}", 2 * tank, "L")
    r.step("Bulk fuel storage (US gallons)", "gal = L / 3.785", f"gal = {fmt(tank)} / 3.785",
           tank / 3.785, "gal")
    day_tank = r.step(f"Day tank per genset ({day_tank_h:g} h at its full rated load)",
                      "V_day = P_unit × SFC × t_day", f"V_day = {fmt(unit_kw)} × {sfc_l_per_kwh} × {day_tank_h:g}",
                      unit_kw * sfc_l_per_kwh * day_tank_h, "L")

    r.out("gen_running_kva", "Running load", run_kva, "kVA")
    r.out("gen_running_kw", "Running load", tot_kw, "kW")
    r.out("gen_required_kva", "Required genset capacity (N)", req, "kVA")
    r.out("gen_unit_kva", "Selected genset rating", unit, "kVA")
    r.out("gen_units", "Gensets installed", total_units, "units")
    r.out("gen_fuel_lph", "Fuel consumption", fuel_lph, "L/h")
    r.out("gen_tank_l", "Bulk fuel storage", tank, "L")
    r.out("gen_loading_n_pct", "Loading with N sets only", load_n, "%")
    r.out("facility_kva", "Total load at peak (for transformer)", run_kva, "kVA")
    r.links |= {"n": n, "sides": 2 if two_n else 1, "n_ups_kva": n_ups, "all_mech_kw": mech_kw, "all_other_kw": other_kw}
    r.add_bom("Diesel generator set", total_units, "pcs",
              f"{fmt(unit)} kVA / {fmt(unit_kw)} kWe, {fmt(voltage)} V, {rating_type} rating, {spare_scheme}",
              "Generator")
    r.add_bom("Bulk fuel tanks", tanks, "pcs", f"{fmt(tank / tanks, 0)} L each, {fmt(tank, 0)} L total "
              f"({runtime_h:g} h, NFPA 110 / Uptime basis)", "Generator")
    r.add_bom("Day tanks", total_units, "pcs", f"≈{fmt(day_tank, 0)} L each", "Generator")
    line_ups, sets_each = (2, n) if two_n else (1, total_units)
    r.add_bom("ATS / paralleling switchgear", line_ups, "set",
              f"{fmt(unit * sets_each, 0)} kVA each, sync & load-share" if sets_each > 1
              else f"ATS ≥ {fmt(i_unit, 0)} A", "Generator")
    r.chart("bars", "Generator capacity", unit="kVA",
            items=[("Running load", run_kva, "s1"), ("Required (margin, derating)", req, "s2"),
                   (f"N = {n} unit{'s' if n != 1 else ''}", n * unit, "s3"), (f"Installed {total_units} units", total_units * unit, "s3")])
    r.chart("bars", "Bulk fuel storage criteria" + (" (per side)" if two_n else ""), unit="L",
            items=[(f"{runtime_h:g} h at running load", v_run, "s1"), ("NFPA 110 (133 %)", v_nfpa, "s2")]
            + ([("Uptime 12 h, tank out", v_up, "s3")] if v_up else []),
            limits=[(need_l, "required")])
    if load_pct < 30:
        r.warn(f"Each paralleled unit runs at {fmt(load_pct)}% (< 30 %) — risk of wet-stacking; "
               "provide a load bank or load-dependent start/stop.")
    else:
        r.ok(f"Each paralleled unit runs at {fmt(load_pct)}%; {fmt(load_n)}% with N units.")
    if day_tank > 2500:
        r.warn(f"Day tank {fmt(day_tank, 0)} L exceeds 2,500 L (660 gal), the NFPA 37 limit for a "
               "tank not in a separate fire-rated room — check NFPA 37 / local code.")
    if rating_type.startswith("ESP"):
        r.warn("Emergency standby (ESP) ratings are limited to about 200 h/yr — not acceptable "
               "for Uptime Tier III/IV, which needs unlimited run hours at N demand.")
    elif rating_type.startswith("PRP") and frac > 0.70:
        r.warn(f"Prime (PRP) rating: average load {fmt(frac * 100)}% exceeds the 70 % 24-h "
               "average allowed by ISO 8528-1.")
    if pf_tot < 0.8:
        r.warn("Combined PF below 0.8 — alternator kVA limits, check alternator capability.")
    if ups_input_pf > 0.97:
        r.general_note("Lightly loaded UPS with leading PF can drive generators unstable — "
                       "check the alternator capability curve for leading PF.")
    r.general_note("Uptime Tier III/IV: engine generators must have no limit on consecutive run "
                   "hours at N demand. Ask for the manufacturer's letter stating unlimited hours at the site "
                   "load, altitude and temperature: a DCP / DCC or prime label alone is not proof, and "
                   "plain ESP standby does not qualify.")
    r.general_note("Motor starting: confirm with the genset's published motor-starting kVA at the "
                   "allowed voltage dip (and the ISO 8528-5 load-step class) — the transient "
                   "capability factor here is a placeholder.")
    r.general_note("UPS oversizing factor applies to alternator kVA (harmonics); modern IGBT "
                   "rectifiers need about 1.0-1.1 — the UPS input already includes recharge.")
    r.general_note("Derating rules vary by manufacturer; replace the % per 100 m / % per °C "
                   "values with the engine datasheet curves.")
    return r


# ===========================================================================
# 6. Transformer & fault level
# ===========================================================================
LV_BUS = ["Paralleled", "Split (ties open)"]


def transformer_sizing(load_kva: float, growth_pct: float, max_loading_pct: float,
                       primary_kv: float, secondary_v: float, z_pct: float,
                       source_mva: float, k_factor: float, x_r: float = 8.0,
                       z_tol_pct: float | None = None, redundancy: str = "N", unit_kva: float = 0.0,
                       lv_bus: str = "Paralleled", std: str = "IEC") -> Result:
    if load_kva <= 0:
        raise ValueError("Load must be > 0")
    if z_pct <= 0 or x_r <= 0:
        raise ValueError("Impedance and X/R must be > 0")
    if z_tol_pct is None:
        z_tol_pct = 7.5 if std == "NEC" else 0.0
    r = Result("Transformer Sizing & Short-Circuit Level", std)
    r.inp("Total load", load_kva, "kVA")
    r.inp("Growth margin", growth_pct, "%")
    r.inp("Max loading", max_loading_pct, "%")
    r.inp("Redundancy", redundancy)
    r.inp("Primary voltage", primary_kv, "kV")
    r.inp("Secondary voltage (L-L)", secondary_v, "V")
    r.inp("Transformer impedance Uk / Z", z_pct, "%")
    r.inp("Upstream source fault level (0 = infinite bus)", source_mva, "MVA")
    r.inp("K-factor (harmonic) rating", k_factor)
    r.inp("X/R ratio at LV terminals", x_r)
    if std == "NEC":
        r.inp("Impedance tolerance (ANSI C57.12.00)", z_tol_pct, "%")
    sizes = NEC_TRANSFORMERS_KVA if std == "NEC" else IEC_TRANSFORMERS_KVA

    r.section("Rating")
    req = r.step("Required rating", "S_req = S_load × (1 + g) / loading",
                 f"S_req = {fmt(load_kva)} × (1 + {growth_pct}/100) / {max_loading_pct / 100}",
                 load_kva * (1 + growth_pct / 100) / (max_loading_pct / 100), "kVA")
    st = unit_kva if unit_kva > 0 else next_size(req, sizes)
    n_tx = math.ceil(req / st) if st else 1
    if st is None:
        st = sizes[-1]
        n_tx = math.ceil(req / st)
    st = int(st) if float(st).is_integer() else st
    r.step("Unit size selected", "entered unit size, N = ⌈S_req / S_unit⌉" if unit_kva > 0
           else "next standard rating ≥ S_req", f"{fmt(req)} → {n_tx} × {st} kVA", st, "kVA")
    installed = r.step("Transformers installed", redundancy,
                       {"N+1": f"{n_tx} + 1", "2N": f"2 × {n_tx}"}.get(redundancy, f"{n_tx}"),
                       {"N+1": n_tx + 1, "2N": 2 * n_tx}.get(redundancy, n_tx), "units")
    # Units feeding one LV bus: all of them (one side of a 2N pair) unless the bus is split
    n_par = 1 if lv_bus.startswith("Split") else installed // 2 if redundancy == "2N" else installed
    if installed > 1:
        r.step("Transformers feeding one LV bus", lv_bus, f"{n_par}", n_par, "units")
    i_sec, f, s = _current(st, secondary_v, "3-phase")
    r.step("Secondary full-load current", f, s, i_sec, "A")
    i_pri, f, s = _current(st, primary_kv * 1000, "3-phase")
    r.step("Primary full-load current", f, s, i_pri, "A")

    r.section("Maximum short-circuit at LV terminals (three-phase bolted fault)")
    isc_inf = r.step("Infinite-bus fault current (nominal Z)", "Isc = n × I_FL / (Z%/100)",
                     f"Isc = {n_par} × {fmt(i_sec)} / ({z_pct}/100)", n_par * i_sec / (z_pct / 100) / 1000, "kA")
    z_t = z_pct / 100
    if std == "NEC":
        # ANSI practice for maximum duty: minimum impedance within tolerance, no voltage factor.
        c_max, c_q = 1.0, 1.0
        z_eff = r.step("Minimum transformer impedance", "z_t,min = Z% × (1 − tol)",
                       f"z_t,min = {z_pct}/100 × (1 − {z_tol_pct}/100)", z_t * (1 - z_tol_pct / 100),
                       "pu")
    else:
        # IEC 60909-0: voltage factor c_max and transformer correction factor K_T.
        c_max, c_q = 1.05, 1.1
        x_t = z_t * x_r / math.sqrt(1 + x_r ** 2)
        k_t = r.step("Transformer correction factor (IEC 60909-0)",
                     "K_T = 0.95 × c_max / (1 + 0.6 × x_T),  c_max = 1.05 (LV, ±6 %)",
                     f"K_T = 0.95 × 1.05 / (1 + 0.6 × {x_t:.4f})", 0.95 * c_max / (1 + 0.6 * x_t), "")
        z_eff = r.step("Corrected transformer impedance", "z_t,K = K_T × Z%",
                       f"z_t,K = {fmt(k_t)} × {z_pct}/100", k_t * z_t, "pu")
    if source_mva > 0:
        z_s = r.step("Source impedance in transformer base",
                     "z_s = c_Q × S_tx / S_sc,source" + ("  (c_Q = 1.1, MV)" if c_q != 1 else ""),
                     f"z_s = {c_q:g} × {st}/1000 / {fmt(source_mva)}", c_q * (st / 1000) / source_mva,
                     "pu")
    else:
        z_s = 0.0
    isc_unit = c_max * i_sec / (z_eff + z_s) / 1000
    if n_par > 1:
        r.step("Maximum fault current of one transformer alone", "Isc,1 = c_max × I_FL / (z_t + z_s)",
               f"Isc,1 = {c_max:g} × {fmt(i_sec)} / ({fmt(z_eff)} + {fmt(z_s)})", isc_unit, "kA")
    # Paralleled units share the source impedance, so the bus sees slightly less than n × Isc,1.
    isc = r.step("Maximum fault current on the LV bus", "Isc = c_max × n × I_FL / (z_t + n × z_s)",
                 f"Isc = {c_max:g} × {n_par} × {fmt(i_sec)} / ({fmt(z_eff)} + {n_par} × {fmt(z_s)})",
                 c_max * n_par * i_sec / (z_eff + n_par * z_s) / 1000, "kA")
    kappa = r.step("Peak factor (IEC 60909-0)", "κ = 1.02 + 0.98 × e^(−3 / (X/R))",
                   f"κ = 1.02 + 0.98 × e^(−3/{x_r:g})", 1.02 + 0.98 * math.exp(-3 / x_r), "")
    peak = r.step("Peak (asymmetric) fault current", "ip = κ × √2 × Isc",
                  f"ip = {fmt(kappa)} × 1.414 × {fmt(isc)}", kappa * math.sqrt(2) * isc, "kA")
    r.step("Fault level", "S_sc = √3 × V × Isc", f"S_sc = 1.732 × {fmt(secondary_v)} × {fmt(isc)}k",
           SQRT3 * secondary_v * isc / 1000, "MVA")

    r.section("Switchgear short-circuit rating")
    if std == "NEC":
        # UL 489 MCCB test power factor 20 % (X/R 4.9); derate for higher X/R (IEEE C37.13 method).
        xr_test = 4.9
        mf = (1 + math.exp(-math.pi / x_r)) / (1 + math.exp(-math.pi / xr_test))
        mf = r.step("X/R multiplying factor", "MF = (1 + e^(−π/(X/R))) / (1 + e^(−π/4.9)), ≥ 1",
                    f"MF = (1 + e^(−π/{x_r:g})) / (1 + e^(−π/4.9))", max(mf, 1.0), "")
        duty = r.step("Required interrupting rating", "I_duty = MF × Isc",
                      f"I_duty = {fmt(mf)} × {fmt(isc)}", mf * isc, "kA")
        breaker_ka = next_size(duty, UL_BREAKER_KA) or UL_BREAKER_KA[-1]
        r.step("Breaker interrupting rating selected", "next UL 489 / C37.13 rating ≥ I_duty",
               f"{fmt(duty)} → {breaker_ka}", breaker_ka, "kA")
        r.ok(f"Downstream switchgear interrupting rating ≥ {breaker_ka} kA "
             f"(Isc {fmt(isc)} kA, X/R {x_r:g}).")
        too_high = duty > UL_BREAKER_KA[-1]
        if too_high:
            r.warn("Fault duty exceeds the largest standard rating — use current-limiting "
                   "devices, higher-impedance or split transformers.")
    else:
        def making_n(icu):  # IEC 60947-2 Table 2: minimum ratio Icm / Icu
            return 2.2 if icu > 50 else 2.1 if icu > 20 else 2.0 if icu > 10 else 1.7
        breaker_ka = next((k for k in IEC_BREAKER_KA if k >= isc and making_n(k) * k >= peak),
                          IEC_BREAKER_KA[-1])
        r.step("Breaking capacity Icu selected", "Icu ≥ Isc and Icm = n × Icu ≥ ip (IEC 60947-2)",
               f"Isc {fmt(isc)} kA, ip {fmt(peak)} kA → Icu {breaker_ka} kA",
               breaker_ka, "kA")
        r.step("Making capacity", "Icm = n × Icu", f"Icm = {making_n(breaker_ka)} × {breaker_ka}",
               making_n(breaker_ka) * breaker_ka, "kA peak")
        r.ok(f"Downstream switchgear Icu ≥ {breaker_ka} kA and Icm ≥ {fmt(peak)} kA peak "
             f"(Isc {fmt(isc)} kA).")
        too_high = isc > IEC_BREAKER_KA[-1] or peak > making_n(IEC_BREAKER_KA[-1]) * IEC_BREAKER_KA[-1]
        if too_high:
            r.warn("Fault level exceeds the largest standard rating — use current-limiting "
                   "devices, higher-impedance or split transformers.")
    sym = [("Nominal Z, infinite bus", isc_inf, "neutral"), ("Maximum fault Isc", isc, "s1")]
    if std == "NEC":
        sym.append(("Duty incl. X/R factor", duty, "s2"))
    r.chart("bars", "Symmetrical fault current vs breaker rating", unit="kA", items=sym,
            limits=[(breaker_ka, f"rating {breaker_ka} kA")])
    pk = [("Peak ip", peak, "s2")]
    if std != "NEC":
        pk.append(("Making capacity Icm", making_n(breaker_ka) * breaker_ka, "s3"))
    r.chart("bars", "Peak (asymmetric) current", unit="kA peak", items=pk)
    if n_par > 1:
        r.note(f"{n_par} transformers in parallel on one LV bus: the fault current above is their total.")
    elif installed > 1:
        r.warn("Fault level is for one transformer per LV bus: interlock the bus ties so that two "
               "transformers can never feed the same bus.")
    r.section("Losses")
    losses = st * 0.012 * n_tx
    r.step("Approx. transformer losses at full load (≈ 1.2 %, rough — use the EU Ecodesign "
           "Tier 2 / US DOE 10 CFR 431 values or the maker's data)", "P_loss ≈ 0.012 × S",
           f"P_loss ≈ 0.012 × {st} × {n_tx}", losses, "kW")

    r.out("tx_kva", "Transformer rating", st, "kVA")
    r.out("tx_count", "Number of transformers (N)", n_tx)
    r.out("tx_installed", "Transformers installed", installed)
    r.out("tx_i_secondary", "Secondary full-load current", i_sec, "A")
    r.out("isc_ka", "LV short-circuit current", isc, "kA")
    r.out("isc_unit_ka", "Fault current of one transformer", isc_unit, "kA")
    r.links["fault_too_high"] = float(too_high)
    r.links["sides"] = 2 if redundancy == "2N" else 1
    r.out("ip_ka", "Peak short-circuit current", peak, "kA")
    r.out("breaker_ka", "Switchgear short-circuit rating", breaker_ka, "kA")
    r.add_bom("Distribution transformer", installed, "pcs",
              f"{st} kVA, {primary_kv} kV/{fmt(secondary_v)} V, "
              + ("delta–grounded wye" if std == "NEC" else "Dyn11") + f", Z {z_pct}%"
              + (f", K-{k_factor:g}" if k_factor > 1 else ""),
              "MV/LV")
    r.add_bom("LV main switchboard incomer ACB", installed, "pcs",
              f"{next_size(i_sec, [630, 800, 1000, 1250, 1600, 2000, 2500, 3200, 4000, 5000, 6300]) or 6300} A, "
              + (f"interrupting rating ≥ {breaker_ka} kA" if std == "NEC"
                 else f"Icu ≥ {breaker_ka} kA, Icm ≥ {fmt(peak)} kA pk"), "MV/LV")
    r.add_bom("MV ring-main unit / switchgear panel", installed, "pcs",
              f"{primary_kv} kV, fused/VCB protection", "MV/LV")
    r.general_note("K-factor ratings (UL 1561) apply to dry-type LV transformers such as PDU "
                   "transformers feeding IT loads (K-4 to K-13). For the MV/LV service "
                   "transformer feeding IGBT UPS, check harmonic derating per IEEE C57.110 / "
                   "IEC 60076-1 instead.")
    r.general_note("2N: two independent transformer groups, each sized for the full load, on separate "
                   "LV boards (keep the tie open).")
    return r
