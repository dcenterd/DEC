"""LV cable sizing: ampacity with derating, voltage drop, short-circuit withstand,
protective-device coordination and protective (earth) conductor size."""

from __future__ import annotations

import math

from .report import Result, fmt
from .tables import (ALPHA_CU, CABLE_X_MOHM_PER_M, IEC_AMPACITY_CU_XLPE, IEC_BREAKERS,
                     IEC_GROUP_BUNCHED, IEC_GROUP_TRAY, IEC_SIZES_MM2, IEC_TABLE_REF,
                     NEC_AMPACITY_CU_60, NEC_AMPACITY_CU_75, NEC_AREA_MM2, NEC_BREAKERS,
                     NEC_RACEWAYS, NEC_SIZES, NEC_TABLE9,
                     NEC_SMALL_COND_MAX_OCPD, NEC_TABLE_REF, RHO_CU_20, SQRT3,
                     ambient_factor, iec_cpc_table_54_7, lookup_group, nec_egc,
                     nec_grouping_factor, nec_label, next_size)

K_XLPE_CU = 143  # IEC 60364-4-43 Table 43A, Cu XLPE/EPR 90 -> 250 °C


def _vd(i: float, length: float, area: float, pf: float, phase: str, t_cond: float,
        nec_size: str | None = None, raceway: str = NEC_RACEWAYS[0]):
    if nec_size and phase != "DC":
        # NEC Chapter 9 Table 9: AC resistance at 75 °C and reactance by raceway, Ω/1000 ft
        xl_pvc, xl_st, r_pvc, r_al, r_st = NEC_TABLE9[nec_size]
        steel = raceway.startswith("Steel")
        r_kft = r_st if steel else (r_al if raceway.startswith("Alu") else r_pvc)
        r_ohm_m, x_ohm_m = r_kft / 304.8, (xl_st if steel else xl_pvc) / 304.8
    else:
        rho = RHO_CU_20 * (1 + ALPHA_CU * (t_cond - 20))
        r_ohm_m = rho / area
        x_ohm_m = CABLE_X_MOHM_PER_M / 1000 if phase != "DC" else 0.0
    sin = math.sqrt(max(1 - pf**2, 0))
    k = SQRT3 if phase == "3-phase" else 2.0
    return k * i * length * (r_ohm_m * pf + x_ohm_m * sin), r_ohm_m, x_ohm_m


MAX_FEEDERS = 12  # most separate feeders tried in automatic mode


def cable_sizing(load_kw: float, pf: float, voltage: float, phase: str, length_m: float,
                 method: str, ambient_c: float, grouped: int, max_vd_pct: float,
                 parallel_runs: int, fault_ka: float, clear_time_s: float,
                 continuous: bool = True, raceway: str = NEC_RACEWAYS[0],
                 neutral_loaded: bool = False, terminal_c: str = "Auto (NEC 110.14(C))",
                 feeders: int = 1, systems: int = 1, std: str = "IEC") -> Result:
    """Size one feeder. feeders = equal circuits sharing load_kw (0 = the fewest that work);
    systems = identical UPS systems fed this way (multiplies the material list only)."""
    if load_kw <= 0 or voltage <= 0 or length_m <= 0:
        raise ValueError("Load, voltage and length must be > 0")
    if feeders < 0 or systems < 1:
        raise ValueError("Feeders must be ≥ 0 (0 = auto) and systems ≥ 1")
    if feeders == 0:
        last: ValueError | None = None
        for k in range(1, MAX_FEEDERS + 1):
            try:
                return cable_sizing(load_kw, pf, voltage, phase, length_m, method, ambient_c, grouped,
                                    max_vd_pct, parallel_runs, fault_ka, clear_time_s, continuous,
                                    raceway, neutral_loaded, terminal_c, k, systems, std)
            except ValueError as exc:
                last = exc
        raise last  # type: ignore[misc]
    total_kw, load_kw = load_kw, load_kw / feeders
    if phase == "DC":
        pf = 1.0
    r = Result("Cable & Protective Device Sizing", std)
    r.inp("Load", total_kw, "kW")
    if feeders > 1:
        r.inp("Separate feeders sharing the load", feeders)
    if systems > 1:
        r.inp("Identical systems (2N = 2)", systems)
    r.inp("Power factor", pf)
    r.inp("Voltage (L-L for 3-phase)", voltage, "V")
    r.inp("System", phase)
    r.inp("Route length (one way)", length_m, "m")
    if std == "IEC":
        r.inp("Installation method (IEC 60364-5-52)", method)
    r.inp("Ambient temperature", ambient_c, "°C")
    r.inp("Circuits grouped together (incl. this one)", grouped)
    r.inp("Max voltage drop", max_vd_pct, "%")
    r.inp("Parallel runs per phase (0 = auto)", parallel_runs)
    r.inp("Prospective fault current at origin", fault_ka, "kA")
    r.inp("Protective device clearing time", clear_time_s, "s")
    if std == "NEC":
        r.inp("Continuous load (NEC 125% rule)", "yes" if continuous else "no")
        r.inp("Raceway (for Table 9 R and X)", raceway)
        r.inp("Neutral carries harmonic current (counted as CCC)", "yes" if neutral_loaded else "no")
        r.inp("Termination temperature rating", terminal_c)

    r.section("Design current")
    if feeders > 1:
        r.step("Load per feeder", "P_f = P / feeders", f"{fmt(total_kw)} / {feeders}", load_kw, "kW")
        r.warn(f"Load split over {feeders} separate feeders, each with its own breaker and route: "
               "the UPS / switchboard must have that many inputs. Busway is the usual alternative.")
    if phase == "3-phase":
        ib = r.step("Design current", "Ib = P×1000 / (√3 × V × PF)",
                    f"Ib = {fmt(load_kw)}×1000 / (1.732 × {fmt(voltage)} × {pf})",
                    load_kw * 1000 / (SQRT3 * voltage * pf), "A")
    else:
        ib = r.step("Design current", "Ib = P×1000 / (V × PF)",
                    f"Ib = {fmt(load_kw)}×1000 / ({fmt(voltage)} × {pf})",
                    load_kw * 1000 / (voltage * pf), "A")

    r.section("Protective device")
    if std == "NEC":
        t_cond = 75.0
        i_req = ib * 1.25 if continuous else ib
        r.step("Minimum OCPD / conductor rating", "I_min = 1.25 × Ib (continuous, NEC 210.20/215.3)"
               if continuous else "I_min = Ib", f"I_min = {'1.25 × ' if continuous else ''}{fmt(ib)}",
               i_req, "A")
        In = next_size(i_req, NEC_BREAKERS)
        table_ref = NEC_TABLE_REF
    else:
        t_cond = 90.0
        i_req = ib
        In = next_size(ib, IEC_BREAKERS)
        table_ref = IEC_TABLE_REF
    if In is None:
        raise ValueError("Design current exceeds the largest standard breaker — split the load.")
    r.step("Breaker rating selected", "In ≥ I_min (next standard rating)", f"{fmt(i_req)} A → {In} A",
           In, "A")

    ka = ambient_factor(ambient_c, t_cond)
    if ka <= 0:
        raise ValueError("Ambient temperature is at or above the conductor rating.")
    grouped = max(int(grouped), 1)
    # NEC 310.15(E)(3): the neutral of a 4-wire wye circuit feeding nonlinear loads is a
    # current-carrying conductor.
    ccc_per_circuit = (3 + bool(neutral_loaded)) if phase == "3-phase" else 2
    use_60c = std == "NEC" and (terminal_c.startswith("60") or
                                (terminal_c.startswith("Auto") and In <= 100))
    tbl = IEC_GROUP_TRAY if method == "E" else IEC_GROUP_BUNCHED

    def group_count(n: int) -> int:
        """Circuits in the group once this feeder is split into n parallel cables.

        IEC: each parallel cable heats its neighbours like a separate circuit, so the
        group is the other circuits plus n.  NEC: each parallel set runs in its own
        raceway (310.10(G)), so the bundle per raceway does not grow with n."""
        return grouped if std == "NEC" else grouped - 1 + n

    def group_factor(n: int) -> float:
        if std == "NEC":
            return nec_grouping_factor(grouped * ccc_per_circuit)
        return lookup_group(tbl, group_count(n))

    if std == "NEC":
        sizes = NEC_SIZES
        amps = NEC_AMPACITY_CU_75
        areas = [NEC_AREA_MM2[s] for s in sizes]
        labels = [nec_label(s) for s in sizes]
    else:
        sizes = IEC_SIZES_MM2
        amps = IEC_AMPACITY_CU_XLPE["E" if method == "E" else "C"]
        areas = list(sizes)
        labels = [f"{s:g} mm²" for s in sizes]
    s_sc = fault_ka * 1000 * math.sqrt(clear_time_s) / K_XLPE_CU

    r.section("Short-circuit thermal withstand (adiabatic, IEC 60364-4-43 / IEEE)")
    r.step("Minimum area of EACH conductor (parallel runs: full fault in one conductor)",
           "S ≥ I_sc × √t / k   (k = 143, Cu XLPE)",
           f"S ≥ {fmt(fault_ka)}k × √{clear_time_s} / 143", s_sc, "mm²")

    # ---- search --------------------------------------------------------
    chosen = None
    runs_range = [parallel_runs] if parallel_runs > 0 else list(range(1, 9))
    evaluated: list[str] = []
    first_amp_ok: dict[int, int] = {}  # smallest size meeting ampacity, per run count
    for n in runs_range:
        for idx, (lab, area, it) in enumerate(zip(labels, areas, amps)):
            if std == "NEC" and n > 1 and NEC_SIZES.index(sizes[idx]) < NEC_SIZES.index("1/0"):
                continue  # NEC 310.10(G): parallel conductors ≥ 1/0
            k_tot = ka * group_factor(n)
            iz = it * k_tot * n
            vd, r_m, x_m = _vd(ib / n, length_m, area, pf, phase, t_cond,
                               sizes[idx] if std == "NEC" else None, raceway)
            vd_pct = vd / voltage * 100
            ok_amp = iz >= In
            if std == "NEC":
                ok_amp = ok_amp and it * n >= i_req
                lim = NEC_SMALL_COND_MAX_OCPD.get(sizes[idx])
                if lim and In > lim:
                    ok_amp = False
                if use_60c:  # 110.14(C)(1)(a): 60 °C terminations; 60 °C column ≥ required
                    a60 = NEC_AMPACITY_CU_60.get(sizes[idx])
                    ok_amp = ok_amp and (a60 is None or a60 * n >= i_req)
            if ok_amp:
                first_amp_ok.setdefault(n, idx)
            ok_vd = vd_pct <= max_vd_pct
            # A fault on one parallel conductor near the load is fed from both ends, so each
            # conductor must withstand the full prospective fault (IEC 60364-4-43 434.4).
            ok_sc = area >= s_sc
            if ok_amp or len(evaluated) < 40:
                evaluated.append(f"{n}×{lab:<12} Iz={fmt(iz):>7} A  VD={vd_pct:5.2f}%  "
                                 f"{'OK' if ok_amp else 'ampacity✗'} {'OK' if ok_vd else 'VD✗'} "
                                 f"{'OK' if ok_sc else 'Isc✗'}")
            if ok_amp and ok_vd and ok_sc:
                chosen = (n, idx, iz, vd, vd_pct, r_m, x_m)
                break
        if chosen:
            break
    if not chosen:
        raise ValueError("No size up to 8 parallel runs satisfies all criteria — "
                         "check voltage drop limit / length or split the circuit.")
    n, idx, iz, vd, vd_pct, r_m, x_m = chosen
    area = areas[idx]
    lab = labels[idx]

    r.section("Derating factors")
    r.step("Ambient temperature factor", "ka = √((Tc − Ta)/(Tc − 30))",
           f"ka = √(({t_cond:g} − {ambient_c:g}) / ({t_cond:g} − 30))", ka, "")
    if std == "NEC":
        ccc = grouped * (3 if phase == "3-phase" else 2)
        kg = r.step("Bundling factor NEC 310.15(C)(1)", "by current-carrying conductors in raceway",
                    f"{ccc} conductors", group_factor(n), "")
        if n > 1:
            r.note("Each parallel set is assumed to run in its own raceway (NEC 310.10(G)); if "
                   "sets share a raceway or tray, enter the total circuits in 'grouped'.")
    else:
        g_n = group_count(n)
        kg = r.step("Grouping factor IEC Table B.52.17",
                    ("row 4 (perforated tray)" if method == "E" else "row 1 (bunched)")
                    + ", parallel cables count as circuits",
                    f"{grouped} − 1 + {n} parallel = {g_n} circuits", group_factor(n), "")
    k_tot = r.step("Total derating", "k = ka × kg", f"k = {fmt(ka)} × {fmt(kg)}", ka * kg, "")
    r.step("Required tabulated ampacity (total)", "It ≥ In / k",
           f"It ≥ {In} / {fmt(k_tot)}", In / k_tot, "A")

    r.section(f"Conductor selection — {table_ref}")
    r.step("Selected phase conductor", "smallest size meeting ampacity, VD and Isc",
           f"{n} run(s) × {lab}", area * n, "mm² total per phase")
    r.step("Tabulated ampacity per conductor", "It (table)", f"{lab}", amps[idx], "A")
    r.step("Derated ampacity (all runs)", "Iz = It × k × n",
           f"Iz = {amps[idx]} × {fmt(k_tot)} × {n}", iz, "A")
    if std == "NEC" and phase != "DC":
        r.step("Conductor AC resistance (NEC Ch. 9 Table 9, 75 °C)", f"R, {raceway}", lab,
               r_m * 1000, "mΩ/m")
        r.step("Reactance (NEC Ch. 9 Table 9)", f"X_L, {raceway}", lab, x_m * 1000, "mΩ/m")
    else:
        r.step("Conductor resistance at operating temp.",
               f"R = ρ20 × (1 + α(T − 20)) / S,  T = {t_cond:g} °C",
               f"R = 0.017241 × (1 + 0.00393×({t_cond:g}−20)) / {fmt(area)}", r_m * 1000, "mΩ/m")
        r.step("Reactance (typical multicore)", "X", "assumed", x_m * 1000, "mΩ/m")
    k_label = "√3" if phase == "3-phase" else "2"
    r.step("Voltage drop", f"ΔV = {k_label} × (Ib/n) × L × (R cosφ + X sinφ)",
           f"ΔV = {k_label} × ({fmt(ib)}/{n}) × {fmt(length_m)} × ({fmt(r_m)}×{pf} + "
           f"{fmt(x_m)}×{math.sqrt(max(1 - pf ** 2, 0)):.3f})", vd, "V")
    r.step("Voltage drop %", "ΔV% = ΔV / V × 100", f"ΔV% = {fmt(vd)} / {fmt(voltage)} × 100",
           vd_pct, "%")
    for line in evaluated[-12:]:
        r.note(line)

    r.section("Protective / earth conductor")
    if std == "NEC":
        egc = nec_egc(In)
        r.step("Equipment grounding conductor", "NEC Table 250.122 by OCPD rating",
               f"OCPD {In} A → {nec_label(egc)}", NEC_AREA_MM2[egc], "mm²")
        min_idx = first_amp_ok.get(n, idx)
        if idx > min_idx:  # NEC 250.122(B): phase conductors increased (e.g. for voltage drop)
            ratio = areas[idx] / areas[min_idx]
            need = NEC_AREA_MM2[egc] * ratio
            egc_up = next((s_ for s_ in NEC_SIZES if NEC_AREA_MM2[s_] >= need - 1e-9), sizes[idx])
            if NEC_SIZES.index(egc_up) > NEC_SIZES.index(sizes[idx]):
                egc_up = sizes[idx]  # never larger than the phase conductor
            r.step("EGC increased in proportion to phase conductors (NEC 250.122(B))",
                   "A_EGC = A_table × A_phase / A_phase,min",
                   f"{fmt(NEC_AREA_MM2[egc])} × {fmt(areas[idx])} / {fmt(areas[min_idx])}",
                   NEC_AREA_MM2[egc_up], "mm²")
            egc = egc_up
        if n > 1:
            r.note("NEC 250.122(F): an EGC of this size is required in each parallel raceway.")
        egc_lab = nec_label(egc)
        cable_desc = (f"{n} set(s) × 3 × {lab} + N + {egc_lab} EGC, Cu XHHW-2/THWN"
                      if phase == "3-phase" else f"{n} set(s) × 2 × {lab} + {egc_lab} EGC")
    else:
        cpc_tab = iec_cpc_table_54_7(area)
        r.step("CPC per cable by IEC 60364-5-54 Table 54.7", "S≤16: S;  16<S≤35: 16;  S>35: S/2",
               f"S = {fmt(area)} mm²", cpc_tab, "mm²")
        s_pe_ad = fault_ka * 1000 * math.sqrt(clear_time_s) / 143
        r.step("CPC by adiabatic equation (earth fault ≈ phase fault), total", "S_PE ≥ I_f × √t / k",
               f"S_PE ≥ {fmt(fault_ka)}k × √{clear_time_s} / 143", s_pe_ad, "mm²")
        cpc_ad = next_size(s_pe_ad / n, IEC_SIZES_MM2) or IEC_SIZES_MM2[-1]
        cpc = r.step("Selected CPC per cable", "S_PE = max(Table 54.7, adiabatic / n)",
                     f"max({cpc_tab:g}, {fmt(s_pe_ad)}/{n} → {cpc_ad:g})", max(cpc_tab, cpc_ad), "mm²")
        cores = "4C" if phase == "3-phase" else "2C"
        cable_desc = (f"{n} × {cores} {lab} Cu/XLPE/SWA/PVC 0.6/1 kV + {cpc:g} mm² CPC"
                      if n == 1 else f"{n} × {cores} {lab} Cu/XLPE/SWA/PVC 0.6/1 kV in parallel, "
                      f"each with {cpc:g} mm² CPC")

    r.chart("bars", "Current check  Ib ≤ In ≤ Iz", unit="A",
            items=[("Design current Ib", ib, "s1"), ("Breaker In", In, "s2"),
                   ("Cable ampacity Iz", iz, "s3")])
    sel = sizes[idx] if std == "NEC" else None
    lmax = max(length_m * 2, 50)
    vd_curve = [(L, _vd(ib / n, L, area, pf, phase, t_cond, sel, raceway)[0] / voltage * 100)
                for L in [lmax * k / 40 for k in range(41)]]
    r.chart("line", f"Voltage drop vs length ({n} × {lab})", series=[("Voltage drop", vd_curve, "s1")],
            x_label="Cable length, m", y_label="%", x_unit="m", y_unit="%", y_min=0,
            hlines=[(max_vd_pct, f"limit {max_vd_pct:g} %")],
            marker=(length_m, vd_pct, f"{fmt(vd_pct)} % at {fmt(length_m)} m"))
    qty = feeders * systems
    total_len = length_m * n * 1.05 * qty
    if qty > 1:
        r.out("feeders", "Feeders in total", qty)
    r.out("ib", "Design current Ib", ib, "A")
    r.out("breaker", "Breaker / OCPD rating In", In, "A")
    r.out("conductor", "Phase conductor", f"{n} × {lab}")
    r.out("iz", "Derated ampacity Iz", iz, "A")
    r.out("vd_pct", "Voltage drop", vd_pct, "%")
    r.out("cable_desc", "Cable", cable_desc)
    r.add_bom("Feeder cable (circuit calculated in Cable tab)", round(total_len, 0), "m",
              cable_desc + " (+5% allowance)", "Cabling")
    lugs = n * (5 if phase == "3-phase" else 3) * 2 * qty
    r.add_bom("Compression lugs", lugs, "pcs", f"for {lab}, both ends", "Cabling")
    r.add_bom("Cable glands", n * 2 * qty, "pcs", f"to suit {lab} cable", "Cabling")
    r.add_bom("Feeder circuit breaker", qty, "pcs", f"{In} A, Icu ≥ {fmt(fault_ka)} kA", "Cabling")
    r.general_note("Cabling BOM lines cover only the feeder circuit(s) calculated here — repeat the "
                   "Cable tab for each feeder.")
    r.ok(f"Ib {fmt(ib)} A ≤ In {In} A ≤ Iz {fmt(iz)} A")
    if vd_pct <= max_vd_pct:
        r.ok(f"Voltage drop {fmt(vd_pct)}% ≤ {max_vd_pct}%")
    r.ok(f"Each conductor {fmt(area)} mm² ≥ short-circuit minimum {fmt(s_sc)} mm²")
    if std == "IEC" and method == "C":
        r.general_note("Method C ampacities: the tabulated row is pending a check against IEC "
                       "60364-5-52 Table B.52.5 (it may read ≈ 3 % high at 240-300 mm²) — confirm "
                       "the selected size in a licensed copy or the cable maker's data.")
    if std == "IEC":
        r.general_note("Not checked here: earth-fault loop impedance Zs and disconnection time "
                       "(IEC 60364-4-41), I2 ≤ 1.45 Iz for fuses (IEC 60364-4-43), stacked "
                       "trays (Table B.52.20) and harmonic derating (Annex E) — verify separately.")
    else:
        r.general_note("Not checked here: ground-fault protection of equipment for 1000 A+ "
                       "services/feeders at 480Y/277 V (NEC 230.95 / 215.10) and selective "
                       "coordination (NEC 645 / 700 / 708 where applicable).")
    r.general_note("Ampacity tables are for preliminary design only — verify against the current "
                   "edition of the standard / local code and the cable manufacturer's data.")
    r.general_note("Typical limits: IEC 60364-5-52 Table G.52.1 — Type A (public LV supply) 3% "
                   "lighting / 5% other; Type B (own MV/LV transformer, usual for data centres) "
                   "6% lighting / 8% other, Type A still recommended for final circuits. NEC "
                   "informational note — 3% branch, 5% feeder + branch.")
    return r
