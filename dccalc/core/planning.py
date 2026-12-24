"""Liquid cooling, generator load steps, yearly energy and water, uptime and cost over the years."""

from __future__ import annotations

import math

from .climate import CLIMATE
from .cooling import FAN_SHARE, PUMP_SHARE, dx_cop, plant_cop, wet_bulb
from .electrical import MOTOR_START
from .report import Result, fmt
from .tables import LS_TO_GPM, WATER_CP

HOURS = 8760


def _positive(**vals: float) -> None:
    for name, v in vals.items():
        if v <= 0:
            raise ValueError(f"{name.replace('_', ' ')} must be > 0")


def _percent(**vals: float) -> None:
    for name, v in vals.items():
        if not 0 <= v <= 100:
            raise ValueError(f"{name.replace('_', ' ')} must be between 0 and 100 %")


# ===========================================================================
# Liquid cooling (CDU)
# ===========================================================================
# coolant: (density kg/m³, specific heat kJ/kg·K) at about 40 °C. PG25 = 25 % propylene glycol:
# 1,015 kg/m³ at 40 °C; 3.91 kJ/kg·K at 20 °C and 4.01 at 60 °C in published data, 3.95 between them.
COOLANTS = {"PG25 (25 % propylene glycol)": (1015.0, 3.95), "Treated water": (992.0, WATER_CP)}
W_CLASSES = (17, 27, 32, 40, 45)  # ASHRAE TC 9.9 facility-water classes, highest supply temperature in °C
DRY_FAN_SHARE = 0.02              # dry-cooler fans, kW per kW of heat (estimate)
SCHEMES = ["N", "N+1", "2N"]


def _installed(n: int, scheme: str) -> int:
    return {"N": n, "N+1": n + 1, "2N": 2 * n}[scheme]


def _free_share(supply_c: float, dt_k: float, reachable_c: float) -> float:
    """Share of the heat removed without chillers when free cooling can cool the return water to ``reachable_c``."""
    return min(max((supply_c + dt_k - reachable_c) / dt_k, 0.0), 1.0)


def liquid_cooling(it_kw: float, racks: int, it_share_pct: float, capture_pct: float, use: bool,
                   coolant: str, dt_k: float, fws_c: float, approach_k: float, cdu_kw: float,
                   redundancy: str, head_kpa: float, pump_eff_pct: float, ambient_c: float,
                   dry_approach_k: float, std: str = "IEC") -> Result:
    _positive(IT_load=it_kw, Racks=racks, Coolant_temperature_rise=dt_k, CDU_rating=cdu_kw,
              Pump_efficiency=pump_eff_pct, IT_share=it_share_pct, Heat_captured=capture_pct)
    _percent(IT_share=it_share_pct, Heat_captured=capture_pct, Pump_efficiency=pump_eff_pct)
    rho, cp = COOLANTS[coolant]
    r = Result("Liquid Cooling: Direct-to-Chip with CDU", std)
    r.inp("Design IT load", it_kw, "kW")
    r.inp("Racks", racks)
    r.inp("IT load in liquid-cooled racks", it_share_pct, "%")
    r.inp("Heat of those racks taken by the liquid", capture_pct, "%")
    r.inp("Used in the design", "yes" if use else "no (what-if only)")
    r.inp("Coolant in the rack loop", coolant)
    r.inp("Coolant temperature rise", dt_k, "K")
    r.inp("Facility water supply temperature", fws_c, "°C")
    r.inp("CDU approach (rack loop − facility water)", approach_k, "K")
    r.inp("CDU rating at that approach", cdu_kw, "kW")
    r.inp("CDU redundancy", redundancy)
    r.inp("Rack-loop pressure drop", head_kpa, "kPa")
    r.inp("Pump efficiency", pump_eff_pct, "%")
    r.inp("Maximum outdoor temperature", ambient_c, "°C")
    r.inp("Dry-cooler approach to outdoor air", dry_approach_k, "K")

    r.section("Heat split")
    q = r.step("Heat taken by the liquid", "Q_L = P_IT × share × captured",
               f"{fmt(it_kw)} × {it_share_pct}/100 × {capture_pct}/100", it_kw * it_share_pct * capture_pct / 1e4, "kW")
    air = r.step("IT heat left for the air cooling", "Q_air = P_IT − Q_L", f"{fmt(it_kw)} − {fmt(q)}", it_kw - q, "kW")

    r.section("Rack loop (secondary)")
    n_racks = max(1, math.ceil(racks * it_share_pct / 100 - 1e-9))
    lpm = r.step("Total coolant flow", "V = Q_L / (ρ × cp × ΔT)",
                 f"{fmt(q)} / ({rho:g} × {cp:g} × {dt_k:g}) × 60,000", q / (rho * cp * dt_k) * 60000, "L/min")
    per_kw = r.step("Flow per kW", "V / Q_L", f"{fmt(lpm)} / {fmt(q)}", lpm / q, "L/min per kW")
    r.note("1.5 L/min per kW is a common design figure; use the server maker's value.")
    r.step("Flow per liquid-cooled rack", "V / racks", f"{fmt(lpm)} / {n_racks}", lpm / n_racks, "L/min")
    supply = r.step("Coolant supply temperature", "T_s = T_FWS + approach", f"{fws_c:g} + {approach_k:g}",
                    fws_c + approach_k, "°C")
    r.step("Coolant return temperature", "T_r = T_s + ΔT", f"{fmt(supply)} + {dt_k:g}", supply + dt_k, "°C")
    d = math.sqrt(4 * lpm / 60000 / (math.pi * 1.5)) * 1000
    r.step("Main pipe inside diameter at 1.5 m/s", "d = √(4 V / (π v))", f"V = {fmt(lpm / 60)} L/s", d, "mm")

    r.section("Coolant distribution units (CDU)")
    n = r.step("CDUs for the heat (N)", "N = ⌈Q_L / Q_CDU⌉", f"⌈{fmt(q)} / {fmt(cdu_kw)}⌉",
               math.ceil(q / cdu_kw - 1e-9), "units")
    total = r.step("CDUs installed", redundancy, "", _installed(n, redundancy), "units")
    pump = r.step("Pump power", "P = V × Δp / η", f"{fmt(lpm / 60000)} m³/s × {fmt(head_kpa)} kPa / {pump_eff_pct / 100:g}",
                  lpm / 60000 * head_kpa / (pump_eff_pct / 100), "kW")

    r.section("Facility water and heat rejection")
    ls = r.step("Facility water flow (same temperature rise)", "ṁ = Q_L / (cp × ΔT)", f"{fmt(q)} / ({WATER_CP} × {dt_k:g})",
                q / (WATER_CP * dt_k), "L/s")
    r.step("Facility water flow", "gpm = L/s × 15.85", f"{fmt(ls)} × 15.85", ls * LS_TO_GPM, "gpm")
    w = next((f"W{c}" for c in W_CLASSES if fws_c <= c), "W+")
    r.step("ASHRAE water class the servers must accept", "first class ≥ supply temperature", f"{fws_c:g} °C", w)
    limit = r.step("Coldest water a dry cooler can make on the hottest day", "T = T_outdoor + approach",
                   f"{ambient_c:g} + {dry_approach_k:g}", ambient_c + dry_approach_k, "°C")
    free = _free_share(fws_c, dt_k, limit)
    dry = free >= 1
    if dry:
        rej = r.step("Heat rejection with dry coolers only", "P = 0.02 × Q_L", f"0.02 × {fmt(q)}", DRY_FAN_SHARE * q, "kW")
        r.ok(f"{fws_c:g} °C facility water needs no chiller: dry coolers reach {fmt(limit)} °C on the hottest day.")
    else:
        cop = plant_cop(ambient_c)
        r.step("Heat the dry coolers still take on the hottest day", "(T_return − T) / ΔT", f"({fws_c + dt_k:g} − {limit:g}) / {dt_k:g}",
               free * 100, "%")
        rej = r.step("Heat rejection on the hottest day, chillers take the rest", "P = 0.02 × Q_dry + Q_chiller / COP",
                     f"0.02 × {fmt(q * free)} + {fmt(q * (1 - free))} / {cop}", DRY_FAN_SHARE * q * free + q * (1 - free) / cop, "kW")
        (r.warn if use else r.note)(f"Dry coolers cannot make {fws_c:g} °C water at {ambient_c:g} °C outdoor (they reach {fmt(limit)} °C): "
               "chillers must help on hot days. Warmer facility water avoids this if the servers accept it.")
    elec = r.step("Electrical load of the liquid cooling", "P = pumps + heat rejection", f"{fmt(pump)} + {fmt(rej)}",
                  pump + rej, "kW")
    if use:
        r.warn("CDU pumps must run without a break: feed them from the UPS and include them in its load. Chips overheat "
               "within seconds when the flow stops.")
    if use and air / racks > 30:
        r.warn(f"{fmt(air / racks)} kW per rack is still left for air cooling: increase the heat captured by the liquid.")
    if not use:
        r.general_note('What-if only: the cooling, generator and yearly-energy tabs ignore this result until '
                       '"Liquid cooling is used" is ticked.')
    r.general_note("The CDU rating depends on the approach, the flow and the coolant: use the maker's selection. "
                   "Check water quality, leak detection and filtration (typically 50 µm or finer).")
    r.out("liquid_heat_kw", "Heat taken by the liquid", q, "kW")
    r.out("liquid_air_kw", "IT heat left for air cooling", air, "kW")
    r.out("cdu_units", "CDUs installed", total, "units")
    r.out("liquid_lpm", "Coolant flow", lpm, "L/min")
    r.out("coolant_supply_c", "Coolant supply temperature", supply, "°C")
    r.out("liquid_power_kw", "Electrical load", elec, "kW")
    r.links |= {"liquid_kw": q if use else 0.0, "liquid_elec_kw": elec if use else 0.0, "liquid_dry": float(dry),
                "liquid_pump_kw": pump if use else 0.0, "fws_c": fws_c, "dt_k": dt_k, "dry_approach_k": dry_approach_k}
    if use:
        r.add_bom("Coolant distribution units (CDU)", total, "pcs", f"≥ {fmt(q / n, 0)} kW each at {approach_k:g} K approach, "
                  f"{redundancy}", "Liquid cooling")
        r.add_bom("Rack manifolds with quick couplings", n_racks, "sets", f"{fmt(lpm / n_racks)} L/min each", "Liquid cooling")
        r.add_bom("Dry coolers" if dry else "Heat rejection for facility water (chillers or hybrid coolers)", 1, "set",
                  f"{fmt(q, 0)} kW at {fws_c:g} °C supply, {fmt(ls)} L/s", "Liquid cooling")
        r.add_bom("Leak detection for liquid-cooled racks", n_racks, "sets", "rope sensor and alarm", "Liquid cooling")
    r.chart("bars", "IT heat", unit="kW", items=[("To liquid", q, "s1"), ("To air", air, "s2")])
    r.chart("bars", "CDU capacity", unit="kW", items=[("Heat", q, "s1"), (f"N = {n}", n * cdu_kw, "s2"),
                                                      (f"Installed {total}", total * cdu_kw, "s3")])
    return r


# ===========================================================================
# Generator load steps
# ===========================================================================
# class: (voltage dip %, voltage recovery s, frequency dip %, frequency recovery s) on a sudden load increase
ISO_8528_5 = {"G1": (25, 10, 15, 10), "G2": (20, 6, 10, 5), "G3": (15, 4, 7, 3)}


def voltage_dip(step_kva: float, set_kva: float, xd: float) -> float:
    """Voltage dip in % when ``step_kva`` is switched on (WEG: ΔU = X'd·s / (1 + X'd·s), at PF near 0)."""
    s = step_kva / set_kva
    return 100 * xd * s / (1 + xd * s)


def generator_steps(unit_kva: float, sets: int, xd_pct: float, max_step_pct: float, iso_class: str,
                    ups_kva: float, ups_pf: float, ups_steps: int, mech_kw: float, mech_pf: float,
                    mech_steps: int, mech_start: str, other_kw: float, other_pf: float,
                    std: str = "IEC") -> Result:
    _positive(Genset_rating=unit_kva, Sets=sets, Transient_reactance=xd_pct, Largest_engine_step=max_step_pct,
              UPS_power_factor=ups_pf, Mechanical_power_factor=mech_pf, Other_power_factor=other_pf)
    if min(ups_steps, mech_steps) < 1:
        raise ValueError("Give at least one load step for the UPS and for the cooling")
    if min(ups_kva, mech_kw, other_kw) < 0 or ups_kva + mech_kw + other_kw <= 0:
        raise ValueError("Loads cannot be negative and one must be above 0")
    limit, t_v, f_dip, t_f = ISO_8528_5[iso_class]
    r = Result("Generator Load Steps and Voltage Dip", std)
    r.inp("Genset rating", unit_kva, "kVA")
    r.inp("Sets running in parallel when the load is connected", sets)
    r.inp("Transient reactance X'd", xd_pct, "%")
    r.inp("Largest load step the engine accepts", max_step_pct, "% of rated kW")
    r.inp("Performance class (ISO 8528-5)", iso_class)
    r.inp("UPS input", f"{fmt(ups_kva)} kVA, PF {ups_pf}, {ups_steps} step(s)")
    r.inp("Cooling plant", f"{fmt(mech_kw)} kW, PF {mech_pf}, {mech_steps} step(s), {mech_start}")
    r.inp("Other loads", f"{fmt(other_kw)} kW, PF {other_pf}")

    r.section("Generators on the bus")
    s_set = r.step("Capacity on the bus", "S = sets × S_unit", f"{sets} × {fmt(unit_kva)}", sets * unit_kva, "kVA")
    p_set = r.step("Engine power", "P = S × 0.8", f"{fmt(s_set)} × 0.8", s_set * 0.8, "kW")
    r.step("Largest load step the engines accept", "ΔP_max", f"{max_step_pct:g} % × {fmt(p_set)}",
           p_set * max_step_pct / 100, "kW")

    mult = MOTOR_START[mech_start]
    steps: list[tuple[str, float, float]] = []  # name, kW, kVA while starting
    if other_kw:
        steps.append(("Lighting and other loads", other_kw, other_kw / other_pf))
    steps += [(f"UPS {i + 1} of {ups_steps}", ups_kva * ups_pf / ups_steps, ups_kva / ups_steps)
              for i in range(ups_steps) if ups_kva]
    steps += [(f"Cooling {i + 1} of {mech_steps}", mech_kw / mech_steps, mech_kw / mech_steps / mech_pf * mult)
              for i in range(mech_steps) if mech_kw]

    r.section("Load steps, in the order they are connected")
    total, worst_dip, worst_step = 0.0, 0.0, 0.0
    dips, curve = [], [(0.0, 0.0)]
    for i, (name, kw, kva) in enumerate(steps, 1):
        dip, pct = voltage_dip(kva, s_set, xd_pct / 100), kw / p_set * 100
        total += kw
        worst_dip, worst_step = max(worst_dip, dip), max(worst_step, pct)
        dips.append((name, dip, "critical" if dip > limit else "s1"))
        curve += [(i, curve[-1][1]), (i, total / p_set * 100)]
        r.step(f"Step {i}: {name}", "ΔU = X'd × s / (1 + X'd × s),  s = ΔS / S",
               f"{fmt(kw)} kW ({pct:.0f} % step), {fmt(kva)} kVA; load on the engines {total / p_set * 100:.0f} %", dip, "% dip")
    r.section(f"Check against ISO 8528-5 class {iso_class}")
    r.step("Largest voltage dip", "≤ class limit", f"limit {limit} %, back within {t_v} s", worst_dip, "%")
    r.step("Largest kW step", "≤ engine limit", f"limit {max_step_pct:g} %", worst_step, "% of rated kW")
    r.note(f"Frequency dip in class {iso_class}: at most {f_dip} %, back within {t_f} s. It depends on engine, turbocharger and "
           "governor and is not calculated here.")
    if worst_dip > limit:
        r.warn(f"Voltage dip {fmt(worst_dip)} % is above the {limit} % of class {iso_class}: use more or smaller steps, soft "
               "starters or drives, or a larger alternator.")
    if worst_step > max_step_pct:
        r.warn(f"A step of {worst_step:.0f} % of the engine rating is above the {max_step_pct:g} % limit: use more steps.")
    if total > p_set:
        r.warn(f"All steps together need {fmt(total)} kW, more than the {fmt(p_set)} kW of the running sets.")
    if not r.warnings:
        r.ok(f"All steps are within class {iso_class}: dip {fmt(worst_dip)} %, largest step {worst_step:.0f} %.")
    r.general_note("First check only: X'd (typically 15-25 %) and the engine step limit are estimates until you enter the "
                   "maker's values. Confirm with the maker's sizing software or a load-bank test.")
    r.general_note("The formula assumes a load at power factor near 0, so it overstates the dip for UPS and lighting steps. "
                   "Set the UPS walk-in and the restart delays of the chillers to give these steps.")
    r.out("dip_pct", "Largest voltage dip", worst_dip, "%")
    r.out("step_pct", "Largest load step", worst_step, "% of kW")
    r.out("steps", "Load steps", len(steps))
    r.out("final_load_pct", "Load on the running sets", total / p_set * 100, "%")
    r.chart("bars", "Voltage dip per step", unit="%", items=dips, limits=[(limit, f"{iso_class} {limit} %")])
    r.chart("line", "Load on the running sets", x_label="Step", y_label="% of kW",
            series=[("Load", curve, "s1")], hlines=[(100, "100 %")])
    return r


# ===========================================================================
# Yearly energy, free cooling and water
# ===========================================================================
AIR, AIR_FREE, TOWER, TOWER_FREE, DX = SYSTEMS = [
    "Air-cooled chiller", "Air-cooled chiller + free cooling", "Water-cooled chiller + tower",
    "Water-cooled chiller + tower + free cooling", "DX (CRAC), air-cooled"]
OWN_CLIMATE = "My own values (below)"
LOCATIONS = [*CLIMATE, OWN_CLIMATE]
MIN_COND_C = 15.0       # no further COP gain below this outdoor temperature (condensing-pressure control)
TOWER_APPROACH = 4.0    # K, tower water above wet bulb
HX_APPROACH = 2.0       # K, heat exchanger between tower water and chilled water
TOWER_SHARE = 0.03      # tower fans and condenser pumps, kW per kW of heat (estimate)
WATER_L_PER_KWH = 3600 / 2430  # evaporating 1 kg of water takes about 2,430 kJ


def _cop_ratio(t: float, t_design: float) -> float:
    """Chiller COP at outdoor temperature t relative to t_design.

    Same line as in cooling.plant_cop (4.14 at 35 °C, 3.17 at 45 °C), extended down to MIN_COND_C (estimate)."""
    line = lambda x: max(4.14 - 0.097 * (max(x, MIN_COND_C) - 35), 1.0)
    return line(t) / line(t_design)


def own_climate(mean_hot: float, mean_cold: float, rh_pct: float) -> list[tuple[float, float, float]]:
    """Hours by temperature from the mean of the hottest and coldest month: a yearly and a ±5 K daily wave."""
    out = []
    for m in range(12):
        for h in range(0, 24, 2):
            t = (mean_hot + mean_cold) / 2 + (mean_hot - mean_cold) / 2 * math.cos(2 * math.pi * m / 12) \
                + 5 * math.cos(2 * math.pi * (h - 14) / 24)
            e = 0.61094 * math.exp(17.625 * t / (t + 243.04)) * rh_pct / 100
            out.append((t, HOURS / 144, min(t, wet_bulb(t, 0.622 * e / (101.325 - e), 101.325))))
    return out


def _bands(location: str, hot: float, cold: float, rh: float) -> list[tuple[float, float, float]]:
    if location == OWN_CLIMATE:
        return own_climate(hot, cold, rh)
    lo, hours, wb = CLIMATE[location]
    k = HOURS / sum(hours)
    return [(lo + 2 * i + 1, h * k, w) for i, (h, w) in enumerate(zip(hours, wb)) if h]


def _cooling_year(system: str, q: float, bands, supply_c: float, dt_k: float, approach_k: float,
                  cop: float, ambient_c: float, cop_wc: float, coc: float) -> dict[str, float]:
    """Yearly electricity (kWh), water (m³) and hours of free cooling for a constant heat load q (kW)."""
    air_side = PUMP_SHARE + FAN_SHARE
    chiller_design = 1 / max(1 / cop - air_side, 1e-6)  # the plant COP without fans and pumps
    kwh = water = full = part = 0.0
    for t, h, wb in bands:
        if system == DX:
            kwh += h * q / (dx_cop(35.0) * _cop_ratio(t, 35.0))
            continue
        cold = {AIR_FREE: t + approach_k, TOWER_FREE: wb + TOWER_APPROACH + HX_APPROACH}.get(system)
        free = 0.0 if cold is None else _free_share(supply_c, dt_k, cold)
        full, part = full + h * (free >= 1), part + h * (0 < free < 1)
        q_ch = q * (1 + FAN_SHARE)
        if system in (AIR, AIR_FREE):
            p = q_ch * (1 - free) / (chiller_design * _cop_ratio(t, ambient_c)) + q_ch * free * DRY_FAN_SHARE
        else:
            tw = max(wb + TOWER_APPROACH, MIN_COND_C)
            comp = q_ch * (1 - free) / (cop_wc * min(max(1 + 0.025 * (30 - tw), 0.5), 1.375))
            heat = q_ch + comp
            p = comp + heat * TOWER_SHARE
            water += h * heat * WATER_L_PER_KWH * coc / (coc - 1) / 1000
        kwh += h * (p + air_side * q)
    return {"kwh": kwh, "water": water, "full": full, "part": part}


def annual_energy(it_kw: float, avg_util_pct: float, ups_eff_pct: float, dist_loss_pct: float,
                  tx_loss_pct: float, other_kw: float, location: str, hot_month_c: float,
                  cold_month_c: float, rh_pct: float, system: str, supply_c: float, chw_dt_c: float,
                  approach_k: float, cop: float, ambient_c: float, cop_wc: float, coc: float,
                  liquid_kw: float, liquid_pump_kw: float, fws_c: float, liquid_dt_k: float,
                  dry_approach_k: float, tariff: float, co2_factor: float,
                  water_price: float, target_pue: float, ups_extra_kw: float = 0.0, std: str = "IEC") -> Result:
    _positive(IT_load=it_kw, Average_IT_load=avg_util_pct, UPS_efficiency=ups_eff_pct,
              Chilled_water_temperature_rise=chw_dt_c, Liquid_temperature_rise=liquid_dt_k, Plant_COP=cop, Water_cooled_chiller_COP=cop_wc)
    _percent(Average_IT_load=avg_util_pct, UPS_efficiency=ups_eff_pct, Relative_humidity=rh_pct)
    if coc <= 1:
        raise ValueError("Cycles of concentration must be above 1")
    if not 0 <= liquid_kw <= it_kw:
        raise ValueError("Heat taken by liquid cooling must be between 0 and the IT load")
    if min(dist_loss_pct, tx_loss_pct, other_kw, liquid_pump_kw, ups_extra_kw) < 0:
        raise ValueError("Losses and other loads cannot be negative")
    if location == OWN_CLIMATE and hot_month_c < cold_month_c:
        raise ValueError("The hottest month must be warmer than the coldest month")
    bands = _bands(location, hot_month_c, cold_month_c, rh_pct)
    u = avg_util_pct / 100
    r = Result("Yearly Energy: PUE, Free Cooling and Water", std)
    r.inp("Design IT load", it_kw, "kW")
    r.inp("Average IT load over the year", avg_util_pct, "% of design")
    r.inp("UPS efficiency at that load", ups_eff_pct, "%")
    r.inp("Distribution losses", dist_loss_pct, "% of IT")
    r.inp("Transformer and switchgear losses", tx_loss_pct, "% of the total load")
    r.inp("Lighting and other loads, all year", other_kw, "kW")
    r.inp("Climate", location)
    if location == OWN_CLIMATE:
        r.inp("Mean temperature of the hottest / coldest month", f"{hot_month_c:g} / {cold_month_c:g}", "°C")
        r.inp("Mean relative humidity", rh_pct, "%")
    r.inp("Cooling system", system)
    r.inp("Chilled-water supply temperature / rise", f"{supply_c:g} °C / {chw_dt_c:g} K")
    r.inp("Free-cooling approach (supply water − outdoor air)", approach_k, "K")
    r.inp("Plant COP at the design temperature", f"{cop:g} at {ambient_c:g} °C")
    r.inp("Water-cooled chiller COP at 30 °C condenser water", cop_wc)
    r.inp("Cooling-tower cycles of concentration", coc)
    if liquid_kw:
        r.inp("Heat taken by liquid cooling / its pumps", f"{fmt(liquid_kw)} / {fmt(liquid_pump_kw)}", "kW")
        r.inp("Facility water supply / rise / dry-cooler approach", f"{fws_c:g} °C / {liquid_dt_k:g} K / {dry_approach_k:g} K")
    r.inp("Electricity price", tariff, "per kWh")
    r.inp("Grid CO₂ factor", co2_factor, "kg/kWh")
    r.inp("Water price", water_price, "per m³")

    r.section("Average loads")
    p_it = r.step("Average IT load", "P = P_IT × u", f"{fmt(it_kw)} × {avg_util_pct}/100", it_kw * u, "kW")
    p_on = p_it
    if ups_extra_kw:
        r.inp("Cooling and other loads on the UPS (design)", ups_extra_kw, "kW")
        p_on = r.step("Average load on the UPS (cooling and other scaled like the IT load)", "P + P_extra × u",
                      f"{fmt(p_it)} + {fmt(ups_extra_kw)} × {avg_util_pct}/100", p_it + ups_extra_kw * u, "kW")
    p_ups = r.step("UPS losses", "P × (1/η − 1)", f"{fmt(p_on)} × (1/{ups_eff_pct / 100:g} − 1)",
                   p_on * (100 / ups_eff_pct - 1), "kW")
    p_dist = r.step("Distribution losses", "P × d", f"{fmt(p_it)} × {dist_loss_pct}/100", p_it * dist_loss_pct / 100, "kW")
    q = r.step("Heat for the room cooling", "Q = P + losses + other − liquid",
               f"{fmt(p_it)} + {fmt(p_ups)} + {fmt(p_dist)} + {fmt(other_kw)} − {fmt(liquid_kw * u)}",
               max(p_it + p_ups + p_dist + other_kw - liquid_kw * u, 0.0), "kW")

    e_liquid = dry_h = 0.0
    if liquid_kw:  # pumps at constant flow; heat to dry coolers, chillers only in the hours that need them
        ql = liquid_kw * u
        for t, h, _wb in bands:
            free = _free_share(fws_c, liquid_dt_k, t + dry_approach_k)
            dry_h += h * (free >= 1)
            e_liquid += h * (liquid_pump_kw + ql * free * DRY_FAN_SHARE + ql * (1 - free) / (cop * _cop_ratio(t, ambient_c)))

    def year(name: str) -> dict[str, float]:
        c = _cooling_year(name, q, bands, supply_c, chw_dt_c, approach_k, cop, ambient_c, cop_wc, coc)
        before = (p_it + p_ups + p_dist + other_kw) * HOURS + e_liquid + c["kwh"]
        c["total"] = before / (1 - tx_loss_pct / 100)
        c["tx"] = c["total"] - before
        return c
    all_systems = {name: year(name) for name in SYSTEMS}
    c = all_systems[system]
    e_it = p_it * HOURS

    r.section("Cooling over the year")
    where = "" if location == OWN_CLIMATE else " (hourly weather 2021-2025)"
    r.step(f"Hours with free cooling only{where}", "outdoor air or tower cold enough for the full load", "", c["full"], "h")
    r.step("Hours with partial free cooling", "free cooling pre-cools, chillers do the rest", "", c["part"], "h")
    r.step("Hours with mechanical cooling only", "8760 − full − partial", "", HOURS - c["full"] - c["part"], "h")
    e_cool = r.step("Cooling electricity", "Σ hours × Q / COP(T) + fans and pumps", f"{len(bands)} temperature bands", c["kwh"], "kWh")

    if liquid_kw:
        r.step("Liquid cooling: hours with dry coolers only", "outdoor air + approach ≤ facility water", "", dry_h, "h")

    r.section("Yearly energy")
    for name, v in (("IT equipment", e_it), ("UPS losses", p_ups * HOURS), ("Distribution losses", p_dist * HOURS),
                    ("Lighting and other", other_kw * HOURS), ("Liquid cooling", e_liquid),
                    ("Room cooling", e_cool), ("Transformer losses", c["tx"])):
        if v:
            r.step(name, "", "", v, "kWh")
    total = r.step("Total energy", "E = ΣE", "", c["total"], "kWh")
    pue = r.step("PUE over the year", "PUE = E / E_IT", f"{fmt(total)} / {fmt(e_it)}", total / e_it)
    cost_e = r.step("Electricity cost", "E × price", f"{fmt(total)} × {tariff}", total * tariff, "currency")
    co2 = r.step("CO₂", "E × factor / 1000", f"{fmt(total)} × {co2_factor} / 1000", total * co2_factor / 1000, "t")
    r.section("Water")
    water = r.step("Cooling-tower water (evaporation + blow-down)", "1.48 L per kWh of heat × CoC / (CoC − 1)",
                   f"CoC = {coc:g}" if c["water"] else "no cooling tower", c["water"], "m³")
    wue = r.step("WUE (site)", "water / E_IT", f"{fmt(water)} × 1000 / {fmt(e_it)}", water * 1000 / e_it, "L/kWh")
    cost = cost_e + r.step("Water cost", "V × price", f"{fmt(water)} × {water_price}", water * water_price, "currency")

    r.section("Same site with other cooling systems")
    for name, s in all_systems.items():
        r.step(name + ("  [selected]" if name == system else ""), "", f"{fmt(s['full'], 0)} h full free cooling, "
               f"{fmt(s['water'], 0)} m³ water", s["total"] / e_it, "PUE")
    if target_pue and pue > target_pue + 0.005:
        r.warn(f"The calculated PUE {pue:.2f} is above the target PUE {target_pue:g} of the IT Load tab: the yearly energy, "
               "cost and CO₂ on that tab are too low.")
    elif target_pue:
        r.ok(f"The calculated PUE {pue:.2f} meets the target PUE {target_pue:g}.")
    if system in (AIR_FREE, TOWER_FREE) and not c["full"] + c["part"]:
        r.warn("Free cooling never works in this climate at this chilled-water temperature.")
    best = min((n for n in SYSTEMS if n != DX), key=lambda n: all_systems[n]["total"])
    if all_systems[best]["total"] < 0.98 * total:
        r.note(f"Lowest energy here: {best}, {fmt((total - all_systems[best]['total']) * tariff, 0)} less per year.")
    r.general_note("Estimate: constant IT load, UPS efficiency and fan share. The COP below 35 °C, the tower and dry-cooler fans "
                   "(3 % and 2 % of the heat) are typical values. Humidifiers and generator tests are not included.")
    if location != OWN_CLIMATE:
        r.general_note("Weather: Open-Meteo.com (CC BY 4.0), hourly, 2021-2025. It gives average years; size the plant with the "
                       "local extreme temperature.")
    r.out("pue_annual", "PUE over the year", pue)
    r.out("energy_kwh", "Total energy per year", total, "kWh")
    r.out("energy_cost", "Electricity and water cost per year", cost)
    r.out("energy_co2_t", "CO₂ per year", co2, "t")
    r.out("free_h", "Full free cooling", c["full"], "h/year")
    r.out("part_h", "Partial free cooling", c["part"], "h/year")
    r.out("water_m3", "Water per year", water, "m³")
    r.out("wue", "WUE", wue, "L/kWh")
    r.chart("bars", "PUE by cooling system",
            items=[(n, s["total"] / e_it, "s1" if n == system else "s3") for n, s in all_systems.items()])
    r.chart("bars", "Hours per year", unit="h", items=[("Free cooling", c["full"], "s2"), ("Partly free", c["part"], "s1"),
                                                       ("Mechanical", HOURS - c["full"] - c["part"], "s3")])
    return r


# ===========================================================================
# Uptime
# ===========================================================================
# MTBF and MTTR in hours from TM 5-698-5 (US Army, 22 July 2006, public domain), item number in brackets.
# UPS: the survey gives no repair time, so it is taken from its inherent availability (0.999998349).
RELIABILITY = {
    "gen": (70932.0, 18.28),         # diesel, packaged, 250 kW-1.5 MW, standby [E18-122]
    "tx": (1679476.0, 82.74),        # liquid-filled transformer [E38-200]
    "ats": (171197.6, 4.10),         # automatic transfer switch [E34-100]
    "dp": (1079291.0, 27.56),        # switchgear [E36-000]
    "ups": (9499764.0, 15.7),        # [E39-000]
    "cool": (796075.0, 2.36),        # air handling unit [H5-000]
    "chiller": (74110.0, 12.62),     # [H10-000]
}
PUMP = (1387387.0, 7.09)             # [H26-000]
DX_RELIABILITY = (83216.7, 7.17)     # condensers [H12-000], used for a complete DX unit
UTILITY = (4478.5, 1.32)             # single-circuit utility supply, IEEE 493 figures as quoted in an IEEE IAS paper
TIERS = [("Tier I", 99.671), ("Tier II", 99.741), ("Tier III", 99.982), ("Tier IV", 99.995)]
OWN_TARGET = "Own value"
TIER_CHOICES = dict(TIERS)  # choice shown in the tab → availability
TIER_NEEDS = {"Tier I": "one path, no spare units", "Tier II": "one path, spare units",
              "Tier III": "spare units and a second power path, so that everything can be serviced without a shutdown",
              "Tier IV": "separate A and B systems, both active, so that any single failure is tolerated"}


def tier_gaps(c: dict) -> dict[str, list[str]]:
    """For each Tier, what the installed equipment lacks (arrangement only, not a certification)."""
    groups = (("UPS modules", c["systems"], c["ups_n"], c["ups_total"]),
              ("generators", c["gen_sides"], c["gen_n"], c["gen_total"] // c["gen_sides"]),
              ("cooling units", c["cool_systems"], c["cool_n"], c["cool_total"] // c["cool_systems"]),
              ("chillers", c["cool_systems"], c["ch_n"], c["ch_total"] // c["cool_systems"]))
    spare = [f"spare {name}" for name, sides, n, tot in groups if n and sides == 1 and tot <= n]
    path = ["a second power path (A and B)"] if c["systems"] == 1 else []
    separate = [f"separate A and B {name}" for name, sides, n, _ in groups[1:] if n and sides == 1]
    return {"Tier I": [], "Tier II": spare, "Tier III": spare + path, "Tier IV": path + separate}


def k_of_n(need: int, total: int, u: float) -> float:
    """Probability that fewer than ``need`` of ``total`` units work, each unavailable with probability u."""
    return sum(math.comb(total, i) * u ** i * (1 - u) ** (total - i) for i in range(total - need + 1, total + 1))


def _group(need: int, total: int, u: float, beta: float) -> float:
    """k_of_n plus the share of failures that takes the spare units down as well."""
    return min(k_of_n(need, total, u) + (beta * u if total > need else 0.0), 1.0)


def _unavailability(c: dict, u: dict, beta: float, start_fail: float, batt_fail: float, util_per_year: float,
                    recovery_h: float) -> dict[str, float]:
    """Unavailability of one arrangement ``c`` by cause."""
    two = c["systems"] == 2
    u_gen = 1 - (1 - u["gen"]) * (1 - start_fail)
    gens = _group(c["gen_n"], c["gen_total"] // c["gen_sides"], u_gen, beta)
    tx = _group(c["tx_n"], c["tx_total"] // c["tx_sides"], u["tx"], beta)

    # Common cause counts once per kind of equipment, with the failure rate of one unit, for N+1 and 2N alike.
    def split(p: float, sides: int, unit: float) -> tuple[float, float]:
        """(failure common to all UPS systems, failure of one side only)."""
        if sides == 2 and two:
            return 0.0, p
        return (p * p + beta * unit if sides == 2 else p), 0.0  # two groups feeding one path: either is enough
    (gen_all, gen_side), (tx_all, tx_side) = split(gens, c["gen_sides"], u_gen), split(tx, c["tx_sides"], u["tx"])
    path = 1 - (1 - u["ats"]) * (1 - u["dp"]) ** 3 * (1 - _group(c["ups_n"], c["ups_total"], u["ups"], beta))

    def both(side: float) -> float:
        return side ** c["systems"]
    supply = equipment = 0.0
    p_normal = (1 - u["utility"]) * (1 - tx_all)  # normal supply available to all sides / to none
    for p_n, normal in ((p_normal, tx_side), (1 - p_normal, 1.0)):
        for p_g, reserve in ((1 - gen_all, gen_side), (gen_all, 1.0)):
            no_source = normal * reserve
            supply += p_n * p_g * both(no_source)
            equipment += p_n * p_g * (both(1 - (1 - no_source) * (1 - path)) - both(no_source))
    if two:
        equipment += beta * (u["ats"] + 3 * u["dp"] + u["ups"])
        supply += beta * u["utility"] * u_gen if c["gen_sides"] == 2 else 0.0
    battery = util_per_year * (batt_fail ** 2 + beta * batt_fail if two else batt_fail) * recovery_h / HOURS
    cs = c["cool_systems"]
    units = 1 - ((1 - _group(c["cool_n"], c["cool_total"] // cs, u["cool"], beta))
                 * (1 - (_group(c["ch_n"], c["ch_total"] // cs, u["chiller"], beta) if c["ch_n"] else 0.0))
                 * (1 - (_group(1, 2, u["pump"], beta) if c["ch_n"] else 0.0)))
    one_each = u["cool"] + (u["chiller"] + u["pump"] if c["ch_n"] else 0.0)
    cooling = units ** cs + (beta * one_each if cs == 2 else 0.0)
    return {"Power supply (utility, transformers, generators)": supply, "Power path (ATS, DPs, UPS)": equipment,
            "Battery fails when needed": battery, "Cooling": cooling}


def _total(parts: dict[str, float]) -> float:
    return 1 - math.prod(1 - v for v in parts.values())


def nines(a: float) -> str:
    """Availability in % with enough digits to see the difference."""
    u = max(1 - a, 1e-12)
    return f"{a * 100:.{min(max(3, math.ceil(-math.log10(u))), 9)}f}"


def uptime(tier: str, target_pct: float, ups_systems: int, ups_n: int, ups_total: int, gen_n: int, gen_total: int,
           gen_sides: int, tx_n: int, tx_total: int, tx_sides: int, cool_n: int, cool_total: int, cool_systems: int,
           ch_n: int, ch_total: int, planned_h: float, utility_mtbf: float, utility_mttr: float, gen_mtbf: float,
           gen_mttr: float, start_fail_pct: float, tx_mtbf: float, tx_mttr: float, ats_mtbf: float,
           ats_mttr: float, dp_mtbf: float, dp_mttr: float, ups_mtbf: float, ups_mttr: float,
           cool_mtbf: float, cool_mttr: float, chiller_mtbf: float, chiller_mttr: float, beta_pct: float,
           batt_fail_pct: float, recovery_h: float, std: str = "IEC") -> Result:
    if tier not in (*TIER_CHOICES, OWN_TARGET):
        raise ValueError(f"Unknown Tier: {tier}")
    tier_name = tier if tier in TIER_CHOICES else ""
    target_pct = TIER_CHOICES.get(tier, target_pct)
    if not 0 < target_pct < 100:
        raise ValueError("Uptime must be more than 0 and less than 100 %, for example 99.99")
    _percent(Start_failures=start_fail_pct, Common_cause_share=beta_pct, Battery_failure=batt_fail_pct)
    if not {ups_systems, cool_systems, gen_sides, tx_sides} <= {1, 2}:
        raise ValueError("UPS systems, generator sides, transformer sides and cooling systems must be 1 or 2")
    for name, n, tot in (("UPS modules", ups_n, ups_total), ("generators", gen_n, gen_total // gen_sides),
                         ("transformers", tx_n, tx_total // tx_sides),
                         ("cooling units", cool_n, cool_total // cool_systems), ("chillers", ch_n, ch_total // cool_systems)):
        if tot < n or n < (0 if name == "chillers" else 1):
            raise ValueError(f"Installed {name} (per side) must be at least the number needed")
    data = {"utility": (utility_mtbf, utility_mttr), "gen": (gen_mtbf, gen_mttr), "tx": (tx_mtbf, tx_mttr),
            "ats": (ats_mtbf, ats_mttr), "dp": (dp_mtbf, dp_mttr), "ups": (ups_mtbf, ups_mttr),
            "cool": (cool_mtbf, cool_mttr), "chiller": (chiller_mtbf, chiller_mttr), "pump": PUMP}
    if any(m <= 0 or t < 0 for m, t in data.values()) or min(planned_h, recovery_h) < 0:
        raise ValueError("MTBF must be > 0; repair, recovery and planned times cannot be negative")
    u = {k: t / (m + t) for k, (m, t) in data.items()}
    beta, sf, bf = beta_pct / 100, start_fail_pct / 100, batt_fail_pct / 100
    per_year = HOURS / (utility_mtbf + utility_mttr)
    now = dict(systems=ups_systems, ups_n=ups_n, ups_total=ups_total, gen_n=gen_n, gen_total=gen_total, gen_sides=gen_sides,
               tx_n=tx_n, tx_total=tx_total, tx_sides=tx_sides, cool_n=cool_n, cool_total=cool_total, cool_systems=cool_systems,
               ch_n=ch_n, ch_total=ch_total)

    def result(c: dict) -> dict[str, float]:
        return _unavailability(c, u, beta, sf, bf, per_year, recovery_h)

    r = Result("Uptime: Expected Availability and Downtime", std)
    target = f"{target_pct:.10g}"  # as typed: 99.99999 must not become 100
    r.inp("Tier", tier_name or OWN_TARGET)
    r.inp("Uptime you need", target, "%")
    r.inp("UPS", f"{ups_systems} system(s), {ups_n} needed + {ups_total - ups_n} spare modules each")
    r.inp("Generators", f"{gen_total} installed, {gen_n} needed" + (" per side" if gen_sides == 2 else ""))
    r.inp("Transformers", f"{tx_total} installed, {tx_n} needed" + (" per side" if tx_sides == 2 else ""))
    r.inp("Cooling units", f"{cool_total} installed, {cool_n} needed" + (" per system" if cool_systems == 2 else ""))
    r.inp("Chillers", f"{ch_total} installed, {ch_n} needed" if ch_n else "none (DX)")
    r.inp("Planned shutdown per year", planned_h, "h")
    r.inp("Generator start failures", start_fail_pct, "% per start")
    r.inp("Common-cause share of failures", beta_pct, "%")
    r.inp("Battery fails when needed", batt_fail_pct, "% per outage")
    r.inp("Time to restart the IT load after a drop", recovery_h, "h")

    r.section(f"Downtime allowed by {target} % uptime")
    down = (100 - target_pct) / 100
    allowed = r.step("Per year", "(1 − A) × 8760 × 60", f"(1 − {target} / 100) × 8760 × 60", down * HOURS * 60, "min")
    month = r.step("Per month (1/12 year)", "(1 − A) × 730 × 60", "", down * HOURS / 12 * 60, "min")
    week = r.step("Per week", "(1 − A) × 168 × 60", "", down * 168 * 60, "min")
    day = r.step("Per day", "(1 − A) × 86,400", "", down * 86400, "s")

    r.section("Equipment: unavailability U = MTTR / (MTBF + MTTR)")
    names = {"utility": "Utility supply", "gen": "Diesel generator", "tx": "Transformer", "ats": "Transfer switch (ATS)",
             "dp": "Distribution panel (DP)", "ups": "UPS module", "cool": "Cooling unit", "chiller": "Chiller",
             "pump": "Chilled-water pump"}
    for k, (m, t) in data.items():
        if ch_n or k not in ("chiller", "pump"):
            r.step(names[k], "U = MTTR / (MTBF + MTTR)", f"{fmt(t)} / ({fmt(m)} + {fmt(t)})", u[k])

    r.section("Expected downtime by cause")
    parts = result(now)
    for name, v in parts.items():
        r.step(name, "U × 8760 × 60", f"U = {v:.2e}", v * HOURS * 60, "min/year")
    r.note(f"Spare units: k-of-n probability plus {beta_pct:g} % of failures that take the spare down too (common cause). "
           "Power path of one side: ATS, main DP, UPS, UPS output DP and rack DP in series.")
    un = _total(parts)
    a = r.step("Availability without planned shutdowns", "A = Π(1 − U)", nines(1 - un) + " %", (1 - un) * 100, "%")
    minutes = r.step("Expected downtime", "(1 − A) × 8760 × 60", "", un * HOURS * 60, "min/year")
    with_planned = (1 - un) * (1 - min(planned_h / HOURS, 1))
    if planned_h:
        r.step("Availability with planned shutdowns", "A × (1 − t / 8760)", nines(with_planned) + " %", with_planned * 100, "%")

    r.section("Downtime other uptime values allow")
    for t in (99.9, 99.99, 99.999):
        if t != target_pct:
            r.step(f"{t:g} %", "(1 − A) × 8760 × 60", "", (100 - t) / 100 * HOURS * 60, "min/year")

    r.section("Same equipment sizes with N, N+1 and 2N")
    compare, reached = {}, []
    for m in SCHEMES:
        s, x = (2, 0) if m == "2N" else (1, 1 if m == "N+1" else 0)
        c = dict(systems=s, ups_n=ups_n, ups_total=ups_n + x, gen_n=gen_n, gen_total=s * (gen_n + x), gen_sides=s, tx_n=tx_n,
                 tx_total=s * (tx_n + x), tx_sides=s, cool_n=cool_n, cool_total=s * (cool_n + x), cool_systems=s, ch_n=ch_n,
                 ch_total=s * (ch_n + x) if ch_n else 0)
        um = _total(result(c))
        compare[m] = um * HOURS * 60
        if (1 - um) * (1 - min(planned_h / HOURS, 1)) * 100 >= target_pct:
            reached.append(m)
        r.step(m, "", nines(1 - um) + " % available", um * HOURS * 60, "min/year")
    r.section("Tiers: often-quoted availability and arrangement")
    gaps = tier_gaps(now)
    fits = [name for name, _ in TIERS if not gaps[name]][-1]
    for name, t in TIERS:
        r.step(name, TIER_NEEDS[name], f"{t} %", (100 - t) / 100 * HOURS * 60, "min/year")
        r.note(f"{name}: " + ("your equipment has this arrangement." if not gaps[name] else "missing " + ", ".join(gaps[name]) + "."))
    r.note("The Uptime Institute certifies the topology (concurrent maintenance, fault tolerance), not a percentage. "
           "This result does not give a site a Tier.")
    if with_planned * 100 >= target_pct:
        r.ok(f"Expected availability {nines(with_planned)} % meets the {target} % you need.")
    else:
        r.warn(f"Expected availability {nines(with_planned)} % is below the {target} % you need "
               f"({fmt(minutes + planned_h * 60, 0)} min/year against {fmt(allowed, 0 if allowed >= 10 else 2)}).")
    if tier_name and gaps[tier_name]:
        r.warn(f"{tier_name} needs {TIER_NEEDS[tier_name]}. Missing: {', '.join(gaps[tier_name])}.")
    elif tier_name:
        r.ok(f"The equipment has the arrangement of {tier_name} (not a certification).")
    if ups_systems == 1 and not planned_h and tier_name not in ("Tier III", "Tier IV"):  # said above for those
        r.warn("One power path: the DPs cannot be serviced without a shutdown. Enter the planned hours per year to see their effect.")
    r.general_note("Failure and repair times: TM 5-698-5 (US Army, 2006); the utility supply is from an IEEE IAS paper that uses IEEE 493-2007. Start failures, "
                   "common cause, battery failure and restart time are assumptions: replace them with your own data.")
    r.general_note("Liquid cooling (CDUs, dry coolers) is not included: check its redundancy separately.")
    r.general_note("Use this to compare designs, not as a promise in a contract. Human error, fire, flood and IT failures "
                   "are not included, and they cause many real outages.")
    for key, label, t in (("allowed_year", f"Downtime per year at {target} %", allowed), ("allowed_month", "Per month", month),
                          ("allowed_week", "Per week", week), ("allowed_day", "Per day", day / 60)):
        r.out(key, label, *((t, "min") if t >= 1 else (float(f"{t * 60:.3f}"), "s")))
    fit = [m for m in reached if SCHEMES.index(m) >= {"Tier II": 1, "Tier III": 1, "Tier IV": 2}.get(tier_name, 0)]
    need = fit[0] if fit else "None of N, N+1, 2N"
    if tier_name == "Tier III" and need == "N+1":
        need = "N+1 with 2 paths"
    r.out("method_needed", "Design that reaches it", need)
    r.out("tier_fit", "Your design: arrangement of", fits)
    r.out("availability_pct", "Your design: expected uptime", nines(1 - un), "%")
    r.out("downtime_min", "Your design: downtime", minutes, "min/year")
    if planned_h:
        r.out("availability_planned", "With planned shutdowns", nines(with_planned), "%")
    r.out("worst_part", "Largest cause", max(parts, key=parts.get).split(" (")[0])
    r.chart("bars", "Downtime by cause", unit="min/year", items=[(k.split(" (")[0], v * HOURS * 60, "s1") for k, v in parts.items()])
    r.chart("bars", "N, N+1 and 2N", unit="min/year", items=[(m, v, "s2") for m, v in compare.items()],
            limits=[(allowed, "target")] if allowed < 5 * max(compare.values()) else [])
    return r


# ===========================================================================
# Cost over the years
# ===========================================================================
def lifetime_cost(years: int, discount_pct: float, escalation_pct: float, energy_cost: float, maint_pct: float,
                  battery_life: int, install_pct: float, ups_systems: int,
                  ups_n: int, ups_total: int, ups_kva: float, battery_kwh: float, gen_n: int, gen_total: int, gen_kva: float,
                  tx_n: int, tx_total: int, tx_kva: float, cool_n: int, cool_total: int, cool_kw: float, ch_n: int,
                  ch_total: int, ch_kw: float, liquid_kw: float, racks: int, building_m2: float,
                  price_ups: float, price_battery: float, price_gen: float, price_tx: float, price_cool: float,
                  price_chiller: float, price_liquid: float, price_rack: float, price_building: float,
                  price_other: float, std: str = "IEC") -> Result:
    if years < 1 or battery_life < 1:
        raise ValueError("Years and battery life must be at least 1")
    if discount_pct <= -100 or escalation_pct <= -100:
        raise ValueError("Rates must be above -100 %")
    prices = dict(ups=price_ups, battery=price_battery, gen=price_gen, tx=price_tx, cool=price_cool, chiller=price_chiller,
                  liquid=price_liquid, rack=price_rack, building=price_building, other=price_other)
    if min(*prices.values(), energy_cost, maint_pct, install_pct) < 0:
        raise ValueError("Prices and costs cannot be negative")
    names = {"ups": ("UPS", "kVA"), "battery": ("Batteries", "kWh"), "gen": ("Generators", "kVA"), "tx": ("Transformers", "kVA"),
             "cool": ("Cooling units", "kW"), "chiller": ("Chillers", "kW"), "liquid": ("Liquid cooling", "kW"),
             "rack": ("Racks with PDUs", "racks"), "building": ("Building", "m²"), "other": ("Other, lump sum", "sum")}

    if min(ups_systems, ups_n, ups_total, gen_n, gen_total, tx_n, tx_total, cool_n, cool_total) < 1 or min(ch_n, ch_total) < 0:
        raise ValueError("Equipment numbers must be at least 1 (chillers: 0 for DX)")

    def quantities(scheme: str | None) -> dict[str, float]:
        """kVA, kWh or kW to buy: the design as installed, or its units arranged as N, N+1 or 2N."""
        ups, gen, tx, cool, ch = (ups_total * ups_systems, gen_total, tx_total, cool_total, ch_total) if scheme is None else (
            _installed(n, scheme) if n else 0 for n in (ups_n, gen_n, tx_n, cool_n, ch_n))
        systems = ups_systems if scheme is None else 2 if scheme == "2N" else 1
        return {"ups": ups * ups_kva, "battery": battery_kwh * systems, "gen": gen * gen_kva, "tx": tx * tx_kva,
                "cool": cool * cool_kw, "chiller": ch * ch_kw, "liquid": liquid_kw, "rack": racks, "building": building_m2, "other": 1}
    disc, esc = 1 + discount_pct / 100, 1 + escalation_pct / 100
    pv = sum(esc ** (y - 1) / disc ** y for y in range(1, years + 1))
    changes = list(range(battery_life, years, battery_life))

    def cost(scheme: str | None) -> dict[str, float]:
        qty = quantities(scheme)
        items = {k: qty[k] * prices[k] for k in prices}
        equipment = sum(v for k, v in items.items() if k not in ("building", "other"))
        capex = sum(items.values()) + equipment * install_pct / 100
        return {"capex": capex, "energy": energy_cost * pv, "maint": equipment * maint_pct / 100 * pv,
                "battery": sum(items["battery"] / disc ** y for y in changes), "equipment": equipment}

    def total(c: dict[str, float]) -> float:
        return c["capex"] + c["energy"] + c["maint"] + c["battery"]
    r = Result(f"Cost over {years} Years (present value)", std)
    r.inp("Period", years, "years")
    r.inp("Discount rate", discount_pct, "%")
    r.inp("Yearly rise of energy and maintenance cost", escalation_pct, "%")
    r.inp("Electricity and water cost, first year", energy_cost, "currency")
    r.inp("Maintenance", maint_pct, "% of equipment price per year")
    r.inp("Battery life", battery_life, "years")
    r.inp("Installation and engineering", install_pct, "% of equipment price")
    r.inp("Installed", f"{ups_total * ups_systems} UPS modules, {gen_total} generators, {tx_total} transformers, {cool_total} cooling "
          f"units, {ch_total} chillers")
    sel, qty = cost(None), quantities(None)
    r.section("Purchase cost of the selected design")
    missing = []
    for k, (name, unit) in names.items():
        if not qty[k] or (k == "other" and not prices[k]):
            continue
        if not prices[k]:
            missing.append(name)
        r.step(name, "quantity × unit price", f"{fmt(float(qty[k]))} {unit} × {fmt(prices[k])}"
               + ("" if prices[k] else "  (no price entered)"), qty[k] * prices[k], "currency")
    if install_pct:
        r.step("Installation and engineering", "% of equipment", f"{install_pct:g} % × {fmt(sel['equipment'])}",
               sel["equipment"] * install_pct / 100, "currency")
    r.step("Purchase cost (CAPEX)", "Σ", "", sel["capex"], "currency")
    r.section("Running cost, present value")
    r.step("Present-value factor", "Σ (1+e)^(y−1) / (1+d)^y", f"{years} years", pv)
    r.step("Electricity and water", "C × factor", f"{fmt(energy_cost)} × {fmt(pv)}", sel["energy"], "currency")
    r.step("Maintenance", "equipment × % × factor", f"{fmt(sel['equipment'])} × {maint_pct:g}/100 × {fmt(pv)}", sel["maint"], "currency")
    r.step("Battery replacement", "price / (1+d)^y", "after " + ", ".join(map(str, changes)) + " years" if changes
           else "none in this period", sel["battery"], "currency")
    tco = r.step(f"Total over {years} years", "CAPEX + running cost", "", total(sel), "currency")
    r.section("N, N+1 and 2N with the same unit sizes")
    methods = {m: cost(m) for m in SCHEMES}
    for m, c in methods.items():
        r.step(m, "", f"purchase {fmt(c['capex'], 0)}, running {fmt(total(c) - c['capex'], 0)}", total(c), "currency")
    r.note("The energy cost is taken as equal for the three methods. 2N runs the UPSs at lower load, which usually costs a little more.")
    if missing:
        r.warn(f"No price entered for: {', '.join(missing)}. They count as 0, so the total and the comparison are too low.")
    else:
        r.ok("Every item of the design has a price.")
    r.general_note("DEC has no price list: enter unit prices from your own quotations, all in one currency.")
    r.out("tco", f"Total over {years} years" + (" (prices missing)" if missing else ""), round(tco))
    r.out("capex", "Purchase cost", round(sel["capex"]))
    r.out("opex_pv", "Running cost, present value", round(tco - sel["capex"]))
    r.out("energy_pv", "Of which electricity and water", round(sel["energy"]))
    r.chart("bars", "Selected design", unit="", items=[("Purchase", sel["capex"], "s1"), ("Energy", sel["energy"], "s2"),
                                                       ("Maintenance", sel["maint"], "s3"), ("Batteries", sel["battery"], "s3")])
    r.chart("bars", f"Total over {years} years", unit="", items=[(m, total(c), "s1") for m, c in methods.items()])
    return r
