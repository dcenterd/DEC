# DEC — Datacenter Engineering Calculator

A desktop calculator (Python + Tkinter, no extra packages) for datacenter
electrical, mechanical and earthing design. Every result shows its
calculation base: the formula, the numbers substituted into it, the result,
and the checks against the relevant code.

> 🧪 **This is a beta version (v0.9).** If you find a bug, a result you disagree with, or
> anything unclear, I'd be happy to get your feedback. Please
> [open an issue](../../issues/new?template=bug_report.yml). Every report helps.
>
> DEC is a preliminary design tool, not a substitute for a qualified engineer. Check every
> result against the applicable codes, local regulations and manufacturer data before you rely
> on it. See [Disclaimer](#disclaimer).

## Screenshots

**Racks & PDU failover**: why an 11 kW rack with 6 × 1600 W servers is overloaded on A+B 3-phase 16 A PDUs
![Racks tab](docs/screenshots/racks.png)

**Battery autonomy**: 2 cabinets × 16 × 32 V 67 Ah Li-ion modules at 355 kW, new and end of life
![Battery tab](docs/screenshots/battery.png)

<details>
<summary>More: Capacity, UPS, Cable, RH / dew point</summary>

**Capacity**: the whole chain from transformer to cooling, with the limiting component
![Capacity tab](docs/screenshots/capacity.png)

**UPS sizing**
![UPS tab](docs/screenshots/ups.png)

**Cable & breaker**
![Cable tab](docs/screenshots/cable.png)

**RH / dew point with ASHRAE envelope**
![RH / Dew point tab](docs/screenshots/rh-dewpoint.png)

</details>

## Download (Windows)

Download **DEC.exe** from the [latest release](../../releases/latest) and double-click it. You
don't need to install anything.

The .exe is not code-signed, so Windows may show **"Windows protected your PC"**. Click
**More info → Run anyway**. You can check the source and the build: the .exe is built from this
repository by the [Windows build workflow](.github/workflows/windows-build.yml).

## Run from source (Windows, macOS, Linux)

```bash
python3 main.py          # or:  python3 -m dccalc
```

You need Python 3.10 or newer with Tkinter (included in the python.org installers for Windows
and macOS). On Debian/Ubuntu: `sudo apt install python3-tk`.

## Testing and bug reports

Please test it and report what you find! Open an issue with the
[bug report form](../../issues/new?template=bug_report.yml): the tab, the inputs you used, the
result you expected (and where that value comes from), and what DEC showed. The **Copy**
button at the bottom of each tab copies the full calculation, which you can paste into the report.

Known limitations:
- Reading PDF datasheets by part number needs `pdftotext` (poppler). It is not bundled with
  the Windows .exe yet. Saved HTML or text datasheets still work.

Run the tests:

```bash
python3 -m unittest -v
```

## Design wizard

Press **Design wizard…** and answer a few questions: racks, rack rows, kW per rack, design method
(**N**, **N+1** or **2N**), which loads the UPS and battery carry (IT only, IT + lighting, IT + cooling fans & pumps, or all loads), UPS runtime, battery type, site, room cooling (chilled water or DX), liquid cooling yes/no, number of diesel generators (blank = automatic) and fuel hours. A step-by-step guide at the top
of the window leads from the first question to the result; **Next** moves to the next part and highlights it,
**Finish** on the last step uses the design, **Hide guide** removes the guide. The engine then:

- offers several options for the UPS, battery, cooling, diesel generators, transformers and fire
  suppression, marks one as recommended and says why;
- compares N, N+1 and 2N side by side;
- carries the option you pick through to the later equipment;
- draws an **end-to-end diagram** from top to bottom: utility and every diesel generator, the distribution panels (DP) of
  the design method (one path for N and N+1, A and B for 2N), UPS, battery, racks and cooling. It can be opened large, saved as SVG and is part of the HTML report;
- lists its assumptions and the points to check.

Under each equipment group it also lists **example products** (brand, model, published rating) that meet the
selected option. Click a product to calculate with its published rating and see each check as OK, CHECK or FAIL;
**Check another model** tests any other model in the list. The picked products go into the BOM and the report.
**Source** opens the web page; "not verified" means only a search extract was seen, not the
datasheet. The list (`dccalc/products.py`, December 2026) is not complete and has no prices: confirm every
model with the supplier. NEC has fewer products than IEC.

The list includes the Schneider (APC) InRow units, chilled water (CRAH) and DX (CRAC), and the Galaxy lithium-ion
battery cabinets. Models that the maker no longer sells, or will stop selling, stay in the list and are marked
**DISCONTINUED** with the date. **Update sources** checks on the internet that the sources of the listed products are
still online and unchanged, and reads the end-of-sale date and airflow from the Schneider datasheets (needs
`pdftotext`). It does not search for new models and does not change the kW ratings.

**Use this design** fills the calculator tabs, the BOM and the report, so every number can be checked
and changed. Limits: all racks carry the same load, cooling is chilled water (in-row or CRAH) or
in-row DX, with direct-to-chip liquid cooling for a share of the heat, and sizes are generic. Options are ranked by oversizing, number of units and loading,
not by price. Loads too large for one UPS system must be split into separate power blocks.

## Tabs

| Tab | What it calculates |
|---|---|
| Power | kW ↔ kVA ↔ kVAR ↔ A (1φ, 3φ, DC, HP), phase angle, PF-correction capacitor kVAR and µF |
| IT Load | racks × kW/rack, also several rack types with different kW (e.g. 48 × 7 kW + 12 × 6 kW), diversity, growth, PUE/DCiE, area and W/m², gross building area, aisle containment (cold aisle, hot aisle, chimney cabinets or none), rack PDU rating, annual kWh, cost, CO₂ |
| Racks | equipment per rack → load vs capacity, U used, A+B PDU current normal and on loss of a feed, outlet banks, failover explanation and 50 % A/B split |
| UPS | loads on UPS and battery (IT only, IT + lighting, IT + cooling fans & pumps, or all loads; the same choice is shown in the Battery tab), required kVA, modules for N / N+1 / N+2 / 2N / 2(N+1), loading, failure loading, losses/heat, input kVA and current |
| Battery | energy, cells per string, end voltage, max DC current, W/cell (IEEE 485 method), Ah, strings, VRLA room ventilation (IEC 62485-2); number of batteries counted from the entered voltage per battery (12 V VRLA, 32 V Li-ion module…); or installed battery → autonomy (number × V × Ah × strings → runtime at load, new and end of life; required autonomy optional, gives max kW for that time) |
| Cooling | heat load (IT, UPS, distribution, lighting, people, envelope), kW/BTU/h/TR, CRAH count N+x, airflow m³/h and CFM, chilled-water flow, pipe size, plant kW (COP) |
| RH/Dew pt | RH from dew point (Magnus), or dew point from RH; humidity ratio, absolute humidity, enthalpy, wet bulb, specific volume; ASHRAE TC 9.9 envelope and condensation check |
| Liquid | direct-to-chip liquid cooling: heat split between liquid and air, coolant flow, CDUs, pumps, ASHRAE water class, dry coolers or chillers. Changes the other tabs only when *Liquid cooling is used* is ticked (also shown in the Cooling tab); it can be combined with chilled-water or DX room cooling |
| PUE/Water | PUE over a weather year (31 cities or own values), free-cooling hours, water use and WUE, yearly cost and CO₂; compares five cooling systems |
| Gen steps | voltage dip and engine load for each load step, checked against ISO 8528-5 G1-G3 |
| Uptime | select Tier I–IV or enter the uptime % you need: downtime allowed per year, month, week and day, and which design reaches it and what yours lacks for the Tier; expected uptime of your design by cause |
| Cost | purchase, energy, maintenance and battery cost as present value for N, N+1 and 2N, from your own unit prices |
| Lighting | lumen method: luminaires, lighting kW, W/m² |
| Generator | vector-sum running load, UPS rectifier oversizing, motor starting, altitude and temperature derating, standard genset size, N+x, fuel L/h, bulk and day tanks |
| Transformer | kVA (standard IEC/ANSI sizes), full-load currents, LV short circuit with source impedance, peak current, switchgear kA rating |
| Cable | design current, breaker (Ib ≤ In ≤ Iz, NEC 125%), ambient and grouping derating, ampacity (IEC 60364-5-52 / NEC 310.16), voltage drop, short-circuit withstand, parallel runs, CPC/EGC size |
| Earthing | rod (Dwight), rods in parallel (BS 7430), ring (IEEE 142), grid (IEEE 80 Sverak); conductor sizes (adiabatic, NEC 250.66, TIA-607 TBB); signal reference grid; full earthing and bonding material list |
| Fire | FM-200, Novec 1230, IG-541 and IG-55 agent quantity (NFPA 2001 / ISO 14520), altitude correction, cylinders, nozzles, NOAEL check |
| Units | kW ↔ kVA ↔ kVAR ↔ A (any voltage, PF, 1φ/3φ/DC), W/MW/HP; BTU/h, TR, kcal/h, MBH; kWh/MWh/GJ/therm/diesel L; air flow (m³/h, CFM, L/s) and water flow (L/s, m³/h, gpm) with cooling capacity at a ΔT; °C/°F/K and ΔT; m/ft/in and rack U; m²/ft², W/m², floor loading (kg/m², psf, kN/m²); mm²/kcmil/AWG with next size up; bar/psi/kPa/Pa/in WC/m head; L/US gal/UK gal; kg/lb/t; GB/GiB/TB/TiB, Gbit/s; PUE ↔ DCiE |
| Capacity | pick rack density, rack PDU, UPS (modular or standalone), cooling, generator and transformer by clicking shapes; calculates the maximum IT load each one supports after redundancy and loading limits, names the limiting component, and gives non-IT load (UPS/distribution losses, cooling, lighting, other), PUE, loading and headroom |
| BOM | combined bill of materials from all tabs; exports to CSV |
| Result | end-to-end diagram of the values in the tabs; click a warning to open the right tab with the fields to change coloured; whether the design is fine: errors, warnings and mismatches between tabs, and every value with its source (entered, example, wizard or another tab); required values are marked * in the tabs |
| Formulas | full formula reference sheet with worked examples |

The weather data is from [Open-Meteo.com](https://open-meteo.com/) (CC BY 4.0), hourly, 2021-2025. Equipment failure and repair
times are from TM 5-698-5 (US Army, 22 July 2006); the utility figure is from an IEEE IAS paper that uses IEEE 493-2007. Generator start failures, common cause and battery failure are
assumptions you can change. There is no price list in DEC.

## Features

- **IEC/NEC switch.** Toggles voltages, frequencies, cable tables (mm² or AWG/kcmil), breaker sizes, transformer sizes and earthing tables.
- **Auto-link.** Results feed downstream tabs: IT load → UPS → battery, generator and cooling → transformer → cable and earthing.
  A linked field you type your own number into keeps it (Run full design will not overwrite it); clear the field or press *Example values* to link it again.
- **▶▶ Run full design.** Calculates every tab in order and fills the BOM.
- **Export.** One HTML (or text) report with every calculation, the BOM and the formula sheet.
- **Worked examples.** Every tab opens with example values; the *Example values* button restores them.

## Layout

DEC opens with a dark-blue splash screen (logo, loading bar following the start-up steps)
and then the main window. On every tab the results column is split into resizable panes —
summary card, charts (plus the equipment diagram on Capacity) and the full calculation:
drag the handles between them, or use "⤢ Expand" to give the full calculation the whole
height (click "⤡ Restore" to go back). The divider between inputs and results also drags.

## Live calculation

Every tab recalculates about 0.35 s after you stop typing, with no need to press Calculate, and
linked downstream tabs update in turn. A strip above the results shows "Updating…" (with a
short progress line), then "✔ Calculated at hh:mm:ss" with the warning count, or the input
error in red. Untick "Live calculation" in the header to calculate only on Calculate / Enter.

## Charts

Every tab shows charts between the summary card and the full calculation (hover a chart for
values; drag the divider to resize). Calculators attach them with `Result.chart(...)`;
`dccalc/gui/charts.py` draws them.

| Tab | Charts |
|---|---|
| Power | power triangle (P, Q, S, φ, PF, before/after correction); current vs power factor |
| IT Load | IT load and total load; annual energy |
| UPS | loading normal / one module lost against limits; input, max input and output currents |
| Battery | back-up time vs UPS load, new and end of life, against required autonomy |
| Generator | running load, required, N and installed capacity; fuel storage criteria |
| Transformer | fault current vs breaker rating; peak current vs making capacity |
| Cable | Ib ≤ In ≤ Iz; voltage drop vs length against the limit |
| Cooling | heat load by source; cooling capacity N / installed |
| RH / Dew pt | ASHRAE recommended and allowable envelope with the air state; condensation margin |
| Lighting | required vs installed luminous flux |
| Earthing | electrode resistances vs target; resistance vs number of rods |
| Fire | design concentration vs minimum and NOAEL; agent required vs cylinders |
| Capacity | IT limit per component; total load breakdown |
| Units | power triangle and current by voltage (electrical); airflow / water flow vs ΔT (heat, flow) |

## Audit corrections (December 2026)

The formulas were audited against the standards. Main changes:

- **Transformer:** maximum fault current per IEC 60909-0 (c = 1.05, K_T) or ANSI (−7.5 % impedance), 500 MVA default source, κ from X/R, breaker Icu/Icm (IEC 60947-2) or UL rating with X/R factor.
- **Cable:** parallel cables count in IEC grouping; each parallel conductor must withstand the full fault; NEC voltage drop from Chapter 9 Table 9 by raceway; 60 °C terminations ≤ 100 A; neutral as CCC option; EGC up-sized per 250.122(B); 10 A in 240.6(A).
- **UPS:** loading on the larger of kW and kVA; maximum input current (rated output + charger at low-line voltage) feeds the Cable tab; bypass and output currents at the output voltage; battery sized for the design load by default (or the UPS rating).
- **Battery:** cell count fitted to the UPS DC window, end-of-discharge voltage input, boost-charge ventilation with opening area, NiCd ventilation, Li-ion safety notes.
- **Battery capacity at rate:** VRLA sizing uses 28 / 42 / 52 % of C10 at 5 / 10 / 15 min, from published constant-power tables (was 55 %).
- **Cooling plant:** COP estimated from the outdoor temperature (2.65 at 40 °C, was 4), fans and pumps on the UPS, fan heat on the chillers, unit airflow limit, floor-tile and floor-space checks, chilled-water buffer tank.
- **Generator power:** sized on engine kW as well as kVA; kW governs when the load PF is above 0.8. In 2N each side is sized for the site without the lost side's charger and has its own full fuel storage.
- **Generator:** per-unit loading with all units paralleled, part-load fuel rate, NFPA 110 133 % and Uptime 12 h tank-out storage, day tank per unit with NFPA 37 check, ISO 8528-1 rating classes, rectifier factor 1.1.
- **Fire:** ISO 14520 concentrations on the IEC basis, agent-specific cylinder default, nozzle coverage input, F-gas / PFAS notes.
- **Cooling / RH:** air density at altitude, margin on airflow, ASHRAE 2021 classes A1–A4/H1 with altitude derating and RH limit by contamination, ASHRAE wet bulb.
- **Capacity / IT load:** PDU-deliverable white-space limit, UPS limited by load PF, upstream losses, annual energy at average utilisation, PDU loading limit.
- **Earthing:** corrected Dwight ring formula, NEC 0.76 m ring depth, TIA-607-E names (PBB/SBB/RBB) and targets.

Still to verify in licensed copies (flagged in the output): IEC method C ampacity row, TIA-607 TBB sizes beyond 20 m, ISO 14520 values for FK-5-1-12 / IG-55, NiCd gas currents, NEC Table 9 values.

## Equipment datasheets by part number

Enter a part number and press **🔍 Look up** to read the ratings from the manufacturer's datasheet:

| Equipment | Where | Ratings read → used in the calculation |
|---|---|---|
| Rack PDU | Capacity tab | phase, voltage, current, load capacity → PDU kVA per rack |
| UPS | Capacity tab | kVA / kW, modular (modules, slots, frame max) or standalone, efficiency → UPS capacity |
| Cooling (in-row / CRAH) | Capacity tab | net sensible kW (+ conditions, airflow, input power) → cooling capacity |
| Generator | Capacity tab | DCC / continuous / prime / standby kVA and kW, PF, fuel L/h → genset rating |
| Battery cabinet / module | Battery tab | chemistry, DC bus voltage, Ah (+ blocks per string, runtime) → battery sizing |

- Online lookup uses Schneider Electric's datasheet endpoint (APC, Galaxy, Symmetra, Uniflair
  InRow). Generators have no online source: use **Import datasheet…** with the maker's PDF.
- A review window shows every value with its datasheet line and source before it is applied.
  Required values are coloured: **red** = missing, **orange** = conflicting / to check,
  **green** = filled. Nothing is guessed.
- Conservative rules: lower of conflicting figures; nominal voltage (first listed, line-to-line
  for wye pairs); efficiency only for normal (double-conversion) mode; battery *module* voltage
  is not used as the DC bus; genset rating preference DCC → continuous → prime → standby
  (standby is flagged for Tier III/IV).
- Applied parts are cached in `~/.cache/dccalc/parts.json` (override with `DCCALC_CACHE`), work
  offline and appear as their own shapes. **Forget** removes one.
- Known gaps in Schneider datasheets: InRow units often omit net sensible capacity, UPS
  "efficiency at full load" is not a number in the PDF text, battery Ah and runtime are given
  only in graphs — enter those by hand from the manufacturer's selection data.
- To add a manufacturer or equipment type, see the docstring of `dccalc/core/parts.py`.

## Explanations

Hover over any input for a one- or two-sentence explanation with typical values; each Capacity
section has a short description. The **Formulas & glossary** tab starts with a glossary of terms
and abbreviations (kW vs kVA, PF, PUE, N+1/2N, COP, RH, dew point, …).

## Disclaimer

This is a preliminary design tool. Its ampacity, earthing and agent tables are condensed
from the referenced standards. Before construction, verify every result against the
current editions of IEC/BS/NEC/NFPA/ASHRAE/TIA, local regulations and manufacturer data.

## License

[MIT](LICENSE). You may use, change and share it freely. It comes with no warranty.
