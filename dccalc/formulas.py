"""Formula reference sheet shown in the 'Formulas' tab and in exports."""

REFERENCE = r"""
DATACENTER ENGINEERING — FORMULA REFERENCE
============================================================================
Every calculator tab shows its own calculation base (formula → numbers →
result). The tabs open with worked example values, so each one is a complete
worked example. Below is the condensed formula sheet.

1. POWER TRIANGLE  (kW, kVA, kVAR, A, PF)
----------------------------------------------------------------------------
  Real power         P  [kW]   = S × PF
  Apparent power     S  [kVA]  = P / PF  = √(P² + Q²)
  Reactive power     Q  [kVAR] = √(S² − P²) = S × sin φ ,  φ = arccos(PF)
  3-phase current    I = S × 1000 / (√3 × V_LL)      = P×1000 / (√3 × V × PF)
  1-phase current    I = S × 1000 / V
  DC current         I = P × 1000 / V
  Phase voltage      V_LN = V_LL / √3   (400 V → 230 V ; 480 V → 277 V ; 208 V → 120 V)
  PF correction      Qc = P × (tan φ1 − tan φ2)
  Capacitance (Δ)    C = Qc / (3 × 2πf × V_LL²)
  Example: 100 kW, 400 V, 3φ, PF 0.9 → S = 111.1 kVA, I = 111.1k/(1.732×400) = 160.4 A
                                        Q = √(111.1² − 100²) = 48.4 kVAR
  Quick rules: 400 V 3φ → 1.44 A/kVA ; 480 V → 1.2 A/kVA ; 208 V → 2.78 A/kVA

2. IT LOAD, PUE & ENERGY
----------------------------------------------------------------------------
  Connected IT       P_conn = racks × kW/rack
  Design IT          P_IT = P_conn × diversity × (1 + growth)
  Total load         P_tot = P_IT × PUE         DCiE = 1/PUE × 100 %
  Energy / cost      E = P × 8760 h ;  Cost = E × tariff ;  CO₂ = E × EF
  Density            W/m² = P_IT × 1000 / area ; W/ft² = W/m² / 10.764

2a. LIQUID COOLING, YEARLY PUE, UPTIME, LOAD STEPS, COST
----------------------------------------------------------------------------
  Coolant flow       V = Q / (ρ × cp × ΔT)      PG25, 10 K → 1.5 L/min per kW
  Free cooling       share = (T_return − T_reachable) / ΔT , between 0 and 1
  Yearly PUE         PUE = Σ total kWh / Σ IT kWh   over the hours of a weather year
  Tower water        1.48 L per kWh of heat × CoC / (CoC − 1) ;  WUE = L / IT kWh
  Unavailability     U = MTTR / (MTBF + MTTR) ;  downtime = U × 8760 h
  Spare units        U = P(fewer than n of m work) + β × U_unit   (β = common cause)
  Two sides (2N)     U = U_side² + β × U_unit
  Voltage dip        ΔU = X'd × s / (1 + X'd × s) ,  s = step kVA / running kVA
  Present value      PV = Σ C × (1 + e)^(y−1) / (1 + d)^y

3. UPS
----------------------------------------------------------------------------
  Required kVA       S_req = max( P / (PF_ups × loading),  (P/PF_load) / loading )
  Modules            N = ⌈S_req / S_module⌉  ;  N+1, N+2, 2N, 2(N+1)
  Losses             P_loss = P × (1/η − 1)
  Input power        P_in = P/η + P_recharge ;  S_in = P_in / PF_in
  Example: 864 kW, PF_ups 1.0, 80 % max → 1080 kVA… with PF_load 0.95 → 1137 kVA
           → 5 × 250 kVA (N) + 1 = 6 modules (N+1)

4. BATTERY  (IEEE 485 / IEEE 1184 / IEC 62485-2)
----------------------------------------------------------------------------
  Battery power      P_b = P_load / η_inverter
  Energy             E = P_b × t
  Cells in series    n = V_bus / V_cell       (VRLA 2.0 V ; LFP 3.2 V ; NMC 3.7 V)
  End voltage        V_min = n × EODV         (VRLA 1.75 V/cell ; LFP 2.8 V/cell)
  Max current        I_max = P_b / V_min
  Power per cell     W/cell = P_b × K_age × K_temp × K_margin / n   → manufacturer table
  Capacity           Ah = I_max × t × K_age × K_temp × K_margin / DoD / availability
  Factors            K_age = 1.25 (lead-acid end-of-life 80 %), K_margin 1.10-1.15
  VRLA vent air      Q = 0.05 × n × I_gas × C_rt × 10⁻³ m³/h   (I_gas 1 mA/Ah float)

5. GENERATOR
----------------------------------------------------------------------------
  Vector sum         S = √(ΣP² + ΣQ²) , Q_i = P_i × tan(arccos PF_i)
  UPS allowance      S1 = S + S_UPS × (k_rect − 1)    k_rect 1.1-1.25 IGBT, 1.5-2 SCR
  Steady state       S_req1 = S1 × (1 + margin)
  Motor start        S_start = P_m / (η × PF) × k_start   (DOL 6, Y-Δ 2.5, soft 3, VFD 1.2)
                     S_req2 = (S1 − S_m,run + S_start) / k_transient
  Derating           S_req = max(S_req1, S_req2) / k_altitude·k_temperature
  Rating             kWe = kVA × 0.8
  Fuel               L/h ≈ kW × 0.27 (diesel, ~75-100 % load) ; tank = L/h × hours × 1.1

6. TRANSFORMER & SHORT CIRCUIT
----------------------------------------------------------------------------
  Rating             S = S_load × (1 + growth) / loading → next standard size
  Full-load current  I_FL = S / (√3 × V)
  Fault current      Isc = I_FL / Z%   (infinite bus, nominal Z)
  Maximum (IEC)      Isc = c_max × I_FL / (K_T×z_t + c_Q×S_tx/S_source)
                     c_max = 1.05 (LV), c_Q = 1.1 (MV), K_T = 0.95 c_max / (1 + 0.6 x_T)  [IEC 60909-0]
  Maximum (ANSI)     Isc = I_FL / (z_t×(1 − 7.5 %) + S_tx/S_source)   [C57.12.00 tolerance]
  Peak current       ip = κ√2 × Isc,  κ = 1.02 + 0.98 e^(−3/(X/R))   (X/R 8 → ip ≈ 2.39 × Isc)
  Breaker (IEC)      Icu ≥ Isc and Icm = n × Icu ≥ ip   (n = 2.1 for 20-50 kA, 2.2 above 50 kA)
  Breaker (UL)       I_duty = Isc × (1 + e^(−π/(X/R))) / (1 + e^(−π/4.9))   (test X/R 4.9)
  Example: 2000 kVA, 400 V, 6 % → I_FL 2887 A, Isc ≈ 48 kA (infinite bus)

7. CABLE SIZING  (IEC 60364-5-52 / NEC 310.16)
----------------------------------------------------------------------------
  Coordination       Ib ≤ In ≤ Iz        (NEC: OCPD ≥ 1.25 × continuous load)
  Derating           Iz = It × ka × kg × n_parallel
  Ambient factor     ka = √((Tc − Ta)/(Tc − 30))   Tc = 90 °C XLPE, 75 °C NEC column
  Voltage drop 3φ    ΔV = √3 × I × L × (R cos φ + X sin φ)
  Voltage drop 1φ/DC ΔV = 2 × I × L × (R cos φ + X sin φ)
  Resistance         R = ρ20 (1 + α(T − 20)) / S   ρ20 Cu = 0.017241 Ω·mm²/m, α = 0.00393
  Short circuit      S ≥ I × √t / k   (k = 143 Cu/XLPE, 115 Cu/PVC)
  CPC (IEC 54.7)     S ≤ 16 → S ; 16 < S ≤ 35 → 16 ; S > 35 → S/2
  EGC (NEC)          Table 250.122 by OCPD rating
  Limits             3 % final circuits / 5 % total (typical)

8. HEAT LOAD & COOLING
----------------------------------------------------------------------------
  Heat               1 W electrical = 1 W heat = 3.412 BTU/h
  Refrigeration      1 TR = 12 000 BTU/h = 3.517 kW
  Airflow (SI)       V [m³/s] = Q [kW] / (ρ 1.2 × cp 1.005 × ΔT)
  Airflow (imp.)     CFM = BTU/h / (1.08 × ΔT°F)
  Chilled water      L/s = Q [kW] / (4.186 × ΔT)   ;  gpm = TR × 24 / ΔT°F
  Pipe size          d = √(4 Q / (π v))  (v ≈ 1.5-2.5 m/s)
  Plant power        P = Q / COP
  Example: 100 kW at ΔT 12 K → 100/(1.2×1.005×12) = 6.91 m³/s = 24 876 m³/h = 14 640 CFM

9. PSYCHROMETRICS — RH FROM DEW POINT
----------------------------------------------------------------------------
  Saturation VP      es(T) = 6.1094 × exp(17.625 T / (243.04 + T))   [hPa]
  RH from dew point  RH = 100 × exp(17.625 Td/(243.04+Td)) / exp(17.625 T/(243.04+T))
  Dew point from RH  γ = ln(RH/100) + 17.625 T/(243.04+T) ;  Td = 243.04 γ / (17.625 − γ)
  Humidity ratio     W = 0.621945 × e / (p − e)
  Enthalpy           h = 1.006 T + W (2501 + 1.86 T)   [kJ/kg]
  Pressure/altitude  p = 101.325 (1 − 2.25577e-5 h)^5.2559 kPa
  Example: T = 25 °C, Td = 15 °C → es(25)=31.6, e=17.0 hPa → RH = 53.8 %
  ASHRAE TC 9.9 recommended: 18-27 °C, dew point −9 to 15 °C, RH ≤ 60 %
  Class A1 allowable: 15-32 °C, dew point ≤ 17 °C, RH 8-80 %

10. EARTHING / GROUNDING
----------------------------------------------------------------------------
  Single rod         R = ρ/(2πL) × (ln(8L/d) − 1)
  n rods (BS 7430)   R_n = R1 (1 + λα)/n ,  α = ρ/(2π R1 s) ,  λ ≈ 2 Σ_{k=2..n} 1/k
  Ring electrode     R = ρ/(4π² a) × (ln(8a/d) + ln(4a/s)) ,  a = P/2π, s = 2 × depth
  Grid (IEEE 80)     R = ρ [1/L_T + 1/√(20A) × (1 + 1/(1 + h√(20/A)))]
  Conductor          S = I √t / k   (bare Cu k 159-228, PVC 143, XLPE 176)
  TBB (TIA-607)      ≤4 m 6 AWG … 16-20 m 2/0 … >20 m 3/0
  SRG mesh           L = n_y × L + n_x × W , crossings = n_x × n_y  (0.6 m grid)
  Example: ρ = 100 Ω·m, 3 m × 16 mm rod → R = 100/(2π×3) × (ln(1500) − 1) = 33.5 Ω
  Targets: ≤ 1 Ω data centre practice, ≤ 5 Ω TIA-607, 25 Ω NEC single rod

11. FIRE SUPPRESSION  (NFPA 2001 / ISO 14520)
----------------------------------------------------------------------------
  Halocarbon mass    W = (V/S) × C/(100 − C) ,  S = k1 + k2 T
                     FM-200: k1 0.1269, k2 0.0005131 ; Novec 1230: 0.0664, 0.0002741
  Inert volume       X = 2.303 (Vs/S) log10(100/(100 − C)) × V
  Altitude           × correction factor (1.00 sea level, 0.89 @ 3000 ft…)

12. LIGHTING
----------------------------------------------------------------------------
  Lumen method       N = E × A / (Φ_lum × UF × MF)  — 500 lux in data halls

DISCLAIMER: Preliminary design tool. Verify all results against the current
editions of the applicable codes (IEC/BS/NEC/NFPA/ASHRAE/TIA), local
regulations and manufacturer data before construction.
"""
