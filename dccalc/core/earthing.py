"""Earthing (grounding) & bonding design and material take-off.

Methods
-------
* Single rod resistance — Dwight / IEEE 142 / BS 7430:
      R = ρ / (2πL) × (ln(8L/d) − 1)
* Rods in parallel — BS 7430 (8.2.4):  R_n = R1 × (1 + λα) / n,  α = ρ / (2π R1 s)
      λ for rods in a line ≈ 2 × (1/2 + 1/3 + … + 1/n)
* Ring (horizontal loop) electrode — IEEE 142 (Dwight):
      R = ρ / (4π² a) × (ln(8a/d) + ln(4a/s)),  a = ring radius, s = 2 × depth
* Ring + rods as one grid — IEEE 80 (Sverak) eq. 52:
      R = ρ × [1/L_T + 1/√(20A) × (1 + 1/(1 + h√(20/A)))]
* Conductor size — adiabatic IEC 60364-5-54 / IEEE 80:  S = I√t / k
* Bonding network — ANSI/TIA-607-D, TIA-942, IEC 50310 / EN 50310.
"""

from __future__ import annotations

import math

from .report import Result, fmt
from .tables import (IEC_EARTH_SIZES, K_FACTORS, NEC_AREA_MM2, awg_for_area,
                     iec_for_area, nec_gec, nec_label, tia_tbb)


def rod_resistance(rho: float, length: float, dia_m: float) -> float:
    return rho / (2 * math.pi * length) * (math.log(8 * length / dia_m) - 1)


def lambda_line(n: int) -> float:
    return 2 * sum(1 / k for k in range(2, n + 1))


def rods_parallel(rho: float, r1: float, n: int, spacing: float) -> float:
    if n <= 1:
        return r1
    alpha = rho / (2 * math.pi * r1 * spacing)
    return r1 * (1 + lambda_line(n) * alpha) / n


def ring_resistance(rho: float, perimeter: float, cond_dia_m: float, depth: float) -> float:
    """Dwight ring of wire (IEEE 142 Table 4-5): R = ρ/(2π²D) × (ln(8D/d) + ln(4D/s)),
    D = ring diameter, d = wire diameter, s = 2 × burial depth."""
    dia = perimeter / math.pi
    return rho / (2 * math.pi ** 2 * dia) * (math.log(8 * dia / cond_dia_m) + math.log(4 * dia / (2 * depth)))


def sverak(rho: float, total_len: float, area: float, depth: float) -> float:
    return rho * (1 / total_len + 1 / math.sqrt(20 * area)
                  * (1 + 1 / (1 + depth * math.sqrt(20 / area))))


def _size_label(area_mm2: float, std: str) -> str:
    if std == "NEC":
        a = awg_for_area(area_mm2)
        return nec_label(a) if a else f"{fmt(area_mm2)} mm²"
    s = iec_for_area(area_mm2)
    return f"{s:g} mm²" if s else f"{fmt(area_mm2)} mm²"


def earthing_design(soil_rho: float, target_ohm: float, rod_len_m: float, rod_dia_mm: float,
                    rod_spacing_m: float, bldg_len_m: float, bldg_wid_m: float,
                    ring_offset_m: float, depth_m: float, slab_mesh_m: float, fault_ka: float, fault_time_s: float,
                    conductor_type: str, main_cond_len_m: float, service_area_mm2: float,
                    tbb_len_m: float, ws_len_m: float, ws_wid_m: float, mesh_spacing_m: float,
                    mesh_mm2: float, racks: int, tgb_count: int, equipment_items: int,
                    tray_len_m: float, pedestal_every: int, rod_section_m: float,
                    std: str = "IEC") -> Result:
    if soil_rho <= 0 or rod_len_m <= 0 or rod_dia_mm <= 0 or target_ohm <= 0:
        raise ValueError("Soil resistivity, rod size and target resistance must be > 0")
    r = Result("Earthing / Grounding & Bonding Design + Material Take-off", std)
    r.inp("Soil resistivity ρ (Wenner test)", soil_rho, "Ω·m")
    r.inp("Target earth resistance", target_ohm, "Ω")
    r.inp("Rod length / diameter", f"{rod_len_m} m / {rod_dia_mm} mm")
    r.inp("Rod spacing (≥ rod length, ideally 2L)", rod_spacing_m, "m")
    r.inp("Building footprint", f"{bldg_len_m} × {bldg_wid_m} m")
    r.inp("Ring offset from building / burial depth", f"{ring_offset_m} m / {depth_m} m")
    r.inp("Under-slab earth mesh spacing (0 = ring only)", slab_mesh_m, "m")
    r.inp("Earth-fault current / duration", f"{fault_ka} kA / {fault_time_s} s")
    r.inp("Earthing-conductor type", conductor_type)
    r.inp("White space (SRG / MCBN area)", f"{ws_len_m} × {ws_wid_m} m @ {mesh_spacing_m} m mesh")
    r.inp("Racks / TGBs / other bonded equipment", f"{racks} / {tgb_count} / {equipment_items}")

    if ws_len_m * ws_wid_m > bldg_len_m * bldg_wid_m:
        r.warn(f"White space {fmt(ws_len_m)} × {fmt(ws_wid_m)} m is larger than the building "
               f"{fmt(bldg_len_m)} × {fmt(bldg_wid_m)} m — correct the building size.")

    d_rod = rod_dia_mm / 1000
    ring_l = bldg_len_m + 2 * ring_offset_m
    ring_w = bldg_wid_m + 2 * ring_offset_m

    # ------------------------------------------------------------------
    r.section("Conductor sizing (adiabatic: S = I × √t / k)")
    k = K_FACTORS[conductor_type]
    s_ad = r.step("Minimum area for fault withstand", "S = I_f × √t / k",
                  f"S = {fmt(fault_ka)}×1000 × √{fault_time_s} / {k}",
                  fault_ka * 1000 * math.sqrt(fault_time_s) / k, "mm²")
    k_bare = K_FACTORS["Cu, bare, normal conditions 200 °C (k=159)"]
    s_ring_ad = fault_ka * 1000 * math.sqrt(fault_time_s) / k_bare
    ring_mm2 = r.step("Buried ring / electrode conductor (bare Cu, k = 159, min 50 mm²)",
                      "S_ring = max(I√t/159, 50)", f"max({fmt(s_ring_ad)}, 50)",
                      float(iec_for_area(max(s_ring_ad, 50.0)) or max(s_ring_ad, 50.0)), "mm²")
    ring_label = _size_label(ring_mm2, std)
    if std == "NEC":
        gec = nec_gec(service_area_mm2)
        main_mm2 = max(NEC_AREA_MM2[gec], s_ad)
        r.step("Grounding electrode conductor (NEC Table 250.66)",
               "by largest service conductor equivalent area",
               f"{fmt(service_area_mm2)} mm² → {nec_label(gec)} (and ≥ adiabatic {fmt(s_ad)} mm²)",
               main_mm2, "mm²")
    else:
        main_mm2 = max(25.0, s_ad)
        r.step("Main earthing conductor (MET → electrode), IEC 60364-5-54 min 25 mm² buried",
               "S_main = max(I√t/k, 25)", f"max({fmt(s_ad)}, 25)",
               float(iec_for_area(main_mm2) or main_mm2), "mm²")
        main_mm2 = float(iec_for_area(main_mm2) or main_mm2)
    main_label = _size_label(main_mm2, std)
    tbb = tia_tbb(tbb_len_m)
    r.step("Telecom bonding backbone TBB (ANSI/TIA-607 by length)", "table: ≤4 m 6 AWG … >20 m 3/0",
           f"{fmt(tbb_len_m)} m → {nec_label(tbb)}", NEC_AREA_MM2[tbb], "mm²")
    tbb_label = nec_label(tbb) if std == "NEC" else f"{iec_for_area(NEC_AREA_MM2[tbb]):g} mm² (≈{nec_label(tbb)})"
    mesh_label = _size_label(mesh_mm2, std)
    jumper_label = "6 AWG" if std == "NEC" else "16 mm²"

    # ------------------------------------------------------------------
    r.section("Electrode resistance")
    r1 = r.step("Single rod", "R1 = ρ/(2πL) × (ln(8L/d) − 1)",
                f"R1 = {fmt(soil_rho)}/(2π×{rod_len_m}) × (ln(8×{rod_len_m}/{d_rod}) − 1)",
                rod_resistance(soil_rho, rod_len_m, d_rod), "Ω")
    perim = r.step("Ring perimeter", "P = 2 × (L + 2o + W + 2o)",
                   f"P = 2 × ({fmt(ring_l)} + {fmt(ring_w)})", 2 * (ring_l + ring_w), "m")
    area = r.step("Area enclosed by ring", "A = (L + 2o) × (W + 2o)", f"A = {fmt(ring_l)} × {fmt(ring_w)}",
                  ring_l * ring_w, "m²")
    d_ring = math.sqrt(4 * ring_mm2 / math.pi) / 1000
    r_ring = r.step("Ring conductor alone (Dwight, IEEE 142)",
                    "R = ρ/(2π²D) × (ln(8D/d) + ln(4D/s)),  D = P/π",
                    f"D = {fmt(perim / math.pi)} m, d = {fmt(d_ring * 1000)} mm, s = {2 * depth_m} m",
                    ring_resistance(soil_rho, perim, d_ring, depth_m), "Ω")
    max_rods = max(1, int(perim // rod_spacing_m))
    r.step("Max rods around ring at chosen spacing", "n_max = ⌊P / s⌋",
           f"n_max = ⌊{fmt(perim)} / {rod_spacing_m}⌋", max_rods, "rods")

    if slab_mesh_m > 0:
        gx = math.floor(ring_l / slab_mesh_m) + 1
        gy = math.floor(ring_w / slab_mesh_m) + 1
        grid_len = r.step(f"Ring + under-slab mesh conductor ({slab_mesh_m} m mesh)",
                          "L_grid = n_y × L_ring + n_x × W_ring",
                          f"L_grid = {gy} × {fmt(ring_l)} + {gx} × {fmt(ring_w)}",
                          max(gy * ring_l + gx * ring_w, perim), "m")
        grid_joints = gx * gy
    else:
        grid_len, grid_joints = perim, 0
    internal_len = grid_len - perim

    practical = min(max_rods, max(4, math.ceil(perim / 20)))
    chosen_n, r_sys = None, None
    for n in range(min(4, max_rods), max_rods + 1):
        r_try = sverak(soil_rho, grid_len + n * rod_len_m, area, depth_m)
        if r_try <= target_ohm:
            chosen_n, r_sys = n, r_try
            break
    achieved = chosen_n is not None
    if not achieved:
        # More short rods barely change 1/L_T: keep a practical number (corners + ≈ every 20 m)
        chosen_n = practical
        r_sys = sverak(soil_rho, grid_len + chosen_n * rod_len_m, area, depth_m)
    n_rods = chosen_n
    r_rods = r.step(f"{n_rods} rods in parallel, no ring (BS 7430)", "Rn = R1 × (1 + λα) / n,  α = ρ/(2πR1·s)",
                    f"λ = {fmt(lambda_line(n_rods))}, α = {fmt(soil_rho / (2 * math.pi * r1 * rod_spacing_m))}",
                    rods_parallel(soil_rho, r1, n_rods, rod_spacing_m), "Ω")
    lt = grid_len + n_rods * rod_len_m
    r.step("Total buried conductor length", "L_T = L_grid + n × L_rod",
           f"L_T = {fmt(grid_len)} + {n_rods} × {rod_len_m}", lt, "m")
    r.step("Ring + mesh + rods as one grid (IEEE 80 Sverak)",
           "R = ρ[1/L_T + 1/√(20A) × (1 + 1/(1 + h√(20/A)))]",
           f"R = {fmt(soil_rho)} × [1/{fmt(lt)} + 1/√(20×{fmt(area)}) × (1 + 1/(1 + {depth_m}×√(20/{fmt(area)})))]",
           r_sys, "Ω")
    r_floor = soil_rho / math.sqrt(20 * area) * (1 + 1 / (1 + depth_m * math.sqrt(20 / area)))
    r.step("Lower limit for this footprint (L_T → ∞)", "R_min = ρ/√(20A) × (1 + 1/(1 + h√(20/A)))",
           f"R_min = {fmt(soil_rho)} / √(20×{fmt(area)}) × …", r_floor, "Ω")

    r.note("Sverak (IEEE 80) is conservative for a ring without internal mesh: it can read higher "
           "than the IEEE 142 ring formula. The design value used is the conservative Sverak result.")
    if achieved:
        r.ok(f"Estimated system resistance {fmt(r_sys)} Ω ≤ target {target_ohm} Ω with {n_rods} rods.")
    else:
        rho_req = soil_rho * target_ohm / r_sys
        r.warn(f"Target {target_ohm} Ω NOT reached: {fmt(r_sys)} Ω with {n_rods} rods "
               f"(footprint limit {fmt(r_floor)} Ω).")
        r.step("Effective soil resistivity needed (earth-enhancement compound)", "ρ_req = ρ × R_target / R",
               f"ρ_req = {fmt(soil_rho)} × {target_ohm} / {fmt(r_sys)}", rho_req, "Ω·m")
        r.note("Options: a denser under-slab mesh (smaller spacing), deep-driven rods to "
               "lower-resistivity strata, conductive concrete / "
               "bentonite / enhancement compound, extending the grid outside the footprint "
               "(larger A), bonding the building foundation rebar (Ufer / foundation earth "
               "electrode, IEC 62305-3 Type B / DIN 18014).")

    # ------------------------------------------------------------------
    r.section("Signal reference grid / mesh-BN under raised floor (TIA-607 / EN 50310)")
    nx = math.floor(ws_len_m / mesh_spacing_m) + 1
    ny = math.floor(ws_wid_m / mesh_spacing_m) + 1
    mesh_len = r.step("Mesh conductor length", "L_mesh = n_y × L + n_x × W",
                      f"L_mesh = {ny} × {fmt(ws_len_m)} + {nx} × {fmt(ws_wid_m)}",
                      ny * ws_len_m + nx * ws_wid_m, "m")
    crossings = r.step("Mesh crossings (clamps / exothermic joints)", "N_x = n_x × n_y",
                       f"N_x = {nx} × {ny}", nx * ny, "joints")
    ped_bonds = r.step(f"Pedestal bonds (every {pedestal_every} pedestal each way)",
                       "N_p = ⌈n_x / k⌉ × ⌈n_y / k⌉",
                       f"N_p = ⌈{nx}/{pedestal_every}⌉ × ⌈{ny}/{pedestal_every}⌉",
                       math.ceil(nx / pedestal_every) * math.ceil(ny / pedestal_every), "bonds")
    tray_jumpers = r.step("Cable-tray section bonding jumpers (every 3 m section)",
                          "N_t = ⌈L_tray / 3⌉", f"N_t = ⌈{fmt(tray_len_m)} / 3⌉",
                          math.ceil(tray_len_m / 3), "jumpers")

    # ------------------------------------------------------------------
    r.section("Electrode materials")
    sections = math.ceil(rod_len_m / rod_section_m)
    r.step("Rod sections per rod", "⌈L_rod / L_section⌉", f"⌈{rod_len_m} / {rod_section_m}⌉", sections, "")
    ring_len = r.step("Ring conductor incl. 10% for bends/risers", "L = P × 1.10", f"{fmt(perim)} × 1.10",
                      perim * 1.10, "m")
    risers = 4 + max(0, int(perim // 20) - 4)  # ≈ one riser per 20 m, at least the four corners
    r.step("Test / riser connections to building (≈ every 20 m, min 4)", "max(4, P / 20)",
           f"max(4, {fmt(perim)} / 20)", risers, "pcs")

    r.chart("bars", "Earth electrode resistance", unit="Ω",
            items=[("Single rod", r1, "neutral"), ("Ring alone", r_ring, "s1"),
                   (f"{n_rods} rods alone", r_rods, "s2"), ("Ring + rods (design)", r_sys,
                                                          "s3" if achieved else "critical")],
            limits=[(target_ohm, f"target {target_ohm:g} Ω")])
    curve = [(k, sverak(soil_rho, grid_len + k * rod_len_m, area, depth_m))
             for k in range(0, max(max_rods, n_rods) + 1)]
    r.chart("line", "System resistance vs number of rods", series=[("Ring + rods", curve, "s1")],
            x_label="Number of rods", y_label="Ω", x_unit="rods", y_unit="Ω", y_min=0,
            hlines=[(target_ohm, f"target {target_ohm:g} Ω")], marker=(n_rods, r_sys, f"{n_rods} rods"))
    r.out("r_single_rod", "Single rod resistance", r1, "Ω")
    r.out("r_ring", "Ring electrode resistance", r_ring, "Ω")
    r.out("r_rods", "Rods-only resistance", r_rods, "Ω")
    r.out("r_system", "System (ring + rods) resistance", r_sys, "Ω")
    r.out("n_rods", "Earth rods", n_rods, "pcs")
    r.out("ring_conductor", "Ring conductor", ring_label)
    r.out("main_conductor", "Main earthing / GEC conductor", main_label)
    r.out("tbb", "Telecom bonding backbone", tbb_label)

    G = "Earthing"
    r.add_bom("Earth rods, copper-bonded steel", n_rods, "pcs",
              f"Ø{rod_dia_mm} mm × {rod_len_m} m ({sections} × {rod_section_m} m sections)", G)
    if sections > 1:
        r.add_bom("Rod couplers", n_rods * (sections - 1), "pcs", f"Ø{rod_dia_mm} mm threaded", G)
        r.add_bom("Driving heads / spikes", n_rods, "pcs", "one per rod", G)
    r.add_bom("Earth inspection pits with cover", n_rods, "pcs", "concrete/polymer, labelled", G)
    r.add_bom("Bare copper ring conductor", round(ring_len), "m",
              f"{ring_label} stranded, buried {depth_m} m, {ring_offset_m} m from building", G)
    r.add_bom("Exothermic weld — rod to ring", n_rods, "pcs", f"{ring_label} to Ø{rod_dia_mm} rod", G)
    if internal_len > 0:
        r.add_bom("Under-slab mesh conductor (bare Cu)", round(internal_len * 1.05), "m",
                  f"{ring_label}, {slab_mesh_m} m mesh bonded to ring", G)
        r.add_bom("Exothermic weld — mesh crossings / tees", grid_joints, "pcs", f"{ring_label} X/T joints", G)
    r.add_bom("Riser / test-link connections", risers, "pcs", "test clamp + insulated riser", G)
    r.add_bom("Main earthing conductor (MET → ring), 2 routes", round(2 * main_cond_len_m), "m",
              f"{main_label} Cu, green/yellow insulated", G)
    r.add_bom("Main earthing terminal / MGB busbar", 1, "pcs",
              "Cu bar ≥ 600 × 100 × 10 mm (primary bonding busbar PBB, ex-TMGB, TIA-607-E: "
              "≥ 6 × 100 mm), with disconnect link", G)
    r.add_bom("Secondary bonding busbars SBB (ex-TGB)", tgb_count, "pcs",
              "Cu bar ≥ 6 × 50 mm, insulated stand-offs", G)
    r.add_bom("Rack bonding busbars RBB / rack ground bars", racks, "pcs",
              "vertical Cu bar in each rack (TIA-607-E)", G)
    r.add_bom("Irreversible compression taps (TEBC / row conductor to rack)", racks, "pcs",
              "listed irreversible crimp H-taps", G)
    r.add_bom("Telecom bonding backbone TBB", round(tbb_len_m * 1.1), "m", f"{tbb_label} Cu insulated", G)
    r.add_bom("Bonds to structural steel, rebar (foundation electrode) and metallic pipework", 1, "set",
              "exothermic / listed clamps at each column line and service entry", G)
    r.add_bom("Separately derived system bonding (transformers, generators, UPS outputs)", 1, "set",
              "system bonding jumper + GEC to the nearest electrode / PBB", G)
    r.add_bom("Signal reference grid / MCBN conductor", round(mesh_len * 1.05), "m",
              f"{mesh_label} Cu, {mesh_spacing_m} m mesh", G)
    r.add_bom("Mesh crossing clamps / exothermic joints", crossings, "pcs", "SRG crossings", G)
    r.add_bom("Pedestal bonding clamps + jumpers", ped_bonds, "pcs", f"{jumper_label} jumper", G)
    r.add_bom("Rack bonding conductor + kit", racks, "pcs",
              f"{jumper_label} green/yellow, paint-piercing lugs, ~1.5 m each", G)
    r.add_bom("Rack bonding jumper total length", round(racks * 1.5), "m", jumper_label, G)
    r.add_bom("Equipment bonding (UPS, PDU, CRAH, panels, pipes)", equipment_items, "pcs",
              f"{jumper_label} min., two-hole lugs", G)
    r.add_bom("Cable-tray bonding jumpers", tray_jumpers, "pcs", f"{jumper_label} flexible", G)
    r.add_bom("Earth-enhancement compound / bentonite", n_rods * 2 if not achieved else n_rods, "bags",
              "25 kg — around rods" + (" and along ring (required)" if not achieved else " (optional)"), G)
    r.add_bom("Labels 'Safety electrical connection — do not remove'", n_rods + risers + tgb_count + 1,
              "pcs", "", G)
    r.add_bom("Earth-resistance test (fall-of-potential, IEEE 81)", 1, "test", "before & after backfill", G)

    r.general_note("Targets: ANSI/TIA-607-E ≤ 5 Ω for critical data centres (≤ 25 Ω ordinary); "
                   "BICSI 002 is reported as ≤ 5 Ω general, ≤ 1 Ω for Class F4; ≤ 10 Ω lightning "
                   "(IEC 62305-3). NEC 250.53 needs a supplementary rod if one rod exceeds 25 Ω. "
                   "≤ 1 Ω is common owner practice — confirm the project requirement.")
    r.general_note("TBB size follows the TIA-607 table (≈ 2 kcmil per linear foot, capped at 3/0 "
                   "beyond 20 m here) — recent editions may require larger conductors on long runs; "
                   "check the current TIA-607 table.")
    r.general_note("Bond all earth systems (power, telecom, lightning, structural steel) into one "
                   "common bonding network (IEC 60364-4-44, TIA-607). Separate 'clean earths' are not "
                   "permitted.")
    r.general_note("Soil resistivity changes with moisture and season. Design on the worst-case "
                   "(dry) value and measure with the Wenner 4-pin method (IEEE 81).")
    return r
