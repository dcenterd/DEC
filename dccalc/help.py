"""Plain-language explanations shown as hover tooltips, plus a glossary.

Keys are "<tab id>.<field key>"; ``explain(tab, key)`` falls back to the
generic entry "*.<key>".  Keep each text to one or two short sentences with a
typical value.
"""

HELP: dict[str, str] = {
    # ---------------------------------------------------------------- generic
    "*.pf": "Power factor: how much of the current does useful work (kW ÷ kVA). 1.0 is ideal; "
            "IT servers are about 0.95–0.99, motors 0.8–0.9.",
    "*.voltage": "Supply voltage. For 3-phase use line-to-line (e.g. 400 V or 480 V); for 1-phase "
                 "line-to-neutral (230 V or 120 V).",
    "*.phase": "3-phase for large loads and distribution boards; 1-phase for small loads; DC for "
               "batteries and DC systems.",
    "*.racks": "Number of IT cabinets (racks) in the white space.",
    "*.altitude_m": "Site height above sea level. Thin air above ~1000 m cools and burns less well, so "
                    "equipment is derated.",
    "*.margin_pct": "Extra spare capacity added on top of the calculated value, for uncertainty.",
    "*.growth_pct": "Allowance for future load growth, added on top of today's load.",
    "*.area_m2": "Floor area of the room, in square metres.",
    "*.fault_ka": "Prospective short-circuit current: the current that flows if a bolted fault occurs. "
                  "Breakers and cables must withstand it.",
    "*.it_kw": "Power drawn by the IT equipment (servers, storage, network). Almost all of it becomes heat.",
    "*.load_kw": "The electrical load being supplied, in kilowatts.",
    "*.max_loading_pct": "Highest loading you allow on the equipment in normal operation, to keep a "
                         "safety margin (80–90 % is common).",
    "*.redundancy": "Spare units for failures and maintenance. N = just enough; N+1 = one spare; "
                    "2N = two complete independent systems (A and B).",

    # ---------------------------------------------------------------- Power
    "power.motor_eff": "Motor efficiency, used only when the known quantity is HP: shaft HP is "
                       "divided by it to get the electrical input (IE3 motors ≈ 0.90-0.96).",
    "power.known": "Which quantity you know: real power (kW), apparent power (kVA), current (A) or "
                   "motor horsepower (HP).",
    "power.value": "The known value, in the unit chosen above.",
    "power.target_pf": "Power factor you want after adding capacitors (0.95–0.98 typical). Avoids "
                       "utility penalties and frees capacity.",
    "power.frequency": "Mains frequency: 50 Hz (IEC countries) or 60 Hz (North America).",

    # ---------------------------------------------------------------- IT load
    "load.avg_util_pct": "Average IT load over the year as % of the design load; used for annual "
                          "energy, cost and CO₂ (real sites typically run 40-70 %).",
    "load.pdu_util_pct": "Highest loading allowed on a rack PDU (IEC basis). NEC always uses 80 % "
                         "for continuous loads.",
    "load.kw_per_rack": "Average power per rack at design. Enterprise 5–10 kW, high density 15–30 kW, "
                        "AI/GPU 40 kW and more.",
    "load.rack_types": "For racks with different loads: one line per rack type, for example 48 racks of 7 kW and 12 racks of 6 kW. "
                       "Total and average are filled in, and the rack PDUs are sized for each type.",
    "load.diversity": "Racks rarely all run at full power together. 0.9 means the real total is 90 % "
                      "of the sum of nameplates (0.8–1.0 typical).",
    "load.pue": "Power Usage Effectiveness = total load ÷ IT load. 1.0 is perfect; modern "
                "sites 1.2–1.5.",
    "load.area_per_rack": "Used only with the 'Fixed area per rack' method: floor area per rack "
                          "including its share of aisles (2–3 m² typical).",
    "load.area_method": "From rack layout: the hall is laid out from rack size, rows and aisle "
                        "widths. Fixed area per rack: area = racks × the value below.",
    "load.containment": "Cold aisle (CAC): enclose the aisles between rack fronts; the room runs "
                        "warm. Hot aisle (HAC): enclose the aisles between rack backs and return "
                        "the hot air via a ceiling plenum or in-row coolers; the room stays cool. "
                        "Rows backing onto a wall have no shared hot aisle and need chimneys or a "
                        "wall-side enclosure. Chimney cabinets: a duct on every rack. "
                        "None: open hall (low density only).",
    "load.rack_w_mm": "Rack (cabinet) width: 600 mm standard, 750-800 mm for network racks with "
                      "cable management. US: 24 in = 610 mm.",
    "load.rack_d_mm": "Rack depth: 1000-1200 mm for servers (1070 mm = 42 in); deeper racks give "
                      "room for PDUs and cables at the back.",
    "load.rows": "Rows the racks stand in. The racks are spread evenly over them. Blank: the rows follow from \"Racks per row\".",
    "load.racks_per_row": "Most racks in one row. Rows longer than about 10-15 racks need "
                          "intermediate crossings for escape routes; the last row may be part-filled.",
    "load.cold_aisle_mm": "Aisle between rack fronts (cold air supply). 1200 mm (4 ft, two "
                          "600 mm floor tiles) is the usual minimum.",
    "load.hot_aisle_mm": "Aisle between rack backs (hot exhaust). 900-1200 mm typical; check "
                         "service access for PDUs and cabling.",
    "load.end_aisle_mm": "Service aisle at each end of the rows (equipment moves, escape route). "
                         "1200 mm typical.",
    "load.perimeter_mm": "Clearance between the outer rows and the walls, each side.",
    "load.support_pct": "Extra space inside the hall for CRAH/CRAC units, PDUs, RPPs and "
                        "fire/BMS panels, as % of the rack-and-aisle area (15-30 % typical; 0 if "
                        "all of it is in separate galleries).",
    "load.rack_weight_kg": "Fully loaded rack weight: about 600-1000 kg for servers, up to "
                           "1500 kg+ for GPU / storage racks. Used for floor loading.",
    "load.tariff": "Price of one kWh of electricity, for the annual cost estimate.",
    "load.co2_factor": "CO₂ emitted per kWh by your grid (0.2–0.8 kg/kWh depending on country).",
    "load.pdu_phase": "Rack power strip (PDU) supply: 3-phase PDUs deliver more power per rack.",
    "load.pdu_voltage": "Voltage feeding the rack PDU.",
    "load.pf": "IT equipment power factor (modern servers ≈ 0.95–0.99).",

    # ---------------------------------------------------------------- UPS
    "ups.output_voltage": "UPS output voltage (L-L); sets output and bypass current. US units are "
                          "often 480 V in / 480 V or 208 V out.",
    "ups.input_tol_pct": "How far the input voltage may sag below nominal; the maximum input "
                         "current is worked out at this low-line voltage.",
    "ups.battery_basis": "UPS rating: battery carries the full rated kW of the N modules (usual "
                         "specification, IEEE 1184). Design load: the load chosen above, incl. growth.",
    "ups.load_kw": "Critical IT load the UPS must carry without a break.",
    "ups.load_pf": "Power factor of the IT load the UPS supplies.",
    "ups.ups_pf": "UPS output rating in kW per kVA. Modern UPSs are 0.9–1.0 (a 100 kVA unit gives "
                  "90–100 kW).",
    "ups.module_kva": "Rating of one UPS module (modular UPS) or one UPS unit (standalone).",
    "ups.efficiency_pct": "Share of input power delivered to the load in normal (double-conversion) "
                          "mode; the rest is heat. 95–97 % typical.",
    "ups.input_voltage": "Voltage at the UPS input (line-to-line).",
    "ups.input_pf": "Power factor the UPS presents to the supply (≈0.99 for modern IGBT rectifiers).",
    "ups.recharge_pct": "Charger power as % of the UPS rating (from the datasheet charger limit), typically 5–15 %. Extra input power used to recharge the batteries after an outage.",

    # ---------------------------------------------------------------- Battery
    "battery.eodv_cell": "Cell voltage at the end of discharge. Blank = 1.75 V (VRLA), 2.8 V (LFP), "
                         "3.0 V (NMC), 1.0 V (NiCd). VRLA UPS batteries are often run to 1.67 V "
                         "for 5-15 min discharges — use the value the UPS cuts off at.",
    "battery.dc_min_v": "Lowest DC voltage the UPS inverter runs at (datasheet). With the maximum, "
                        "the cell count is chosen to fit this window. Optional.",
    "battery.dc_max_v": "Highest DC voltage the UPS accepts (float / charge). Optional.",
    "battery.boost_charge": "Tick if the charger can boost-charge; the room ventilation is then "
                            "sized for boost gassing (8× float for VRLA).",
    "battery.mode": "Size battery: enter the load, required autonomy and the voltage / Ah of one "
                    "battery to get the number of batteries and strings needed. "
                    "Installed battery → autonomy: enter number of batteries, voltage, Ah and "
                    "strings to get the runtime at the load (required autonomy optional: if given, "
                    "also the maximum kW for that time).",
    "battery.blocks_per_string": "Number of batteries (monoblocs / modules) in series in one string.",
    "battery.block_v": "Nominal voltage of one battery / module, e.g. 12 V VRLA monobloc or 32 V "
                       "Li-ion module. Sets cells per battery and the battery count in both modes.",
    "battery.strings": "Number of identical strings connected in parallel.",
    "battery.load_kw": "Power the battery must supply through the UPS inverter.",
    "battery.autonomy_min": "How long the batteries must carry the load when the mains fails (5–15 "
                            "min, enough for generators to start). Needed for sizing; optional in "
                            "autonomy mode, where the runtime is calculated.",
    "battery.inverter_eff_pct": "Efficiency of the UPS inverter when running on battery (≈95 %).",
    "battery.chemistry": "Battery type. VRLA = sealed lead-acid (cheap, heavy); Li-ion (LFP/NMC) = "
                         "lighter, longer life; NiCd = robust, mainly industrial.",
    "battery.dc_bus_v": "Nominal DC voltage of one battery string, set by the UPS (e.g. 480 V = 240 "
                        "lead-acid cells).",
    "battery.aging": "Capacity reserve so the battery still meets autonomy at end of life: 1.25 for "
                     "lead-acid (replaced at 80 % capacity, IEEE 485). Li-ion: 1 ÷ supplier's "
                     "end-of-life capacity (e.g. 70 % → 1.43). Use 1.0 to compare with a datasheet "
                     "runtime for a new battery. See Formulas tab → Battery correction factors.",
    "battery.temp_factor": "Capacity loss in a cold room. 1.0 at 25 °C; VRLA ≈ 1.04 at 21 °C, 1.11 at "
                           "15.6 °C, 1.19 at 10 °C (IEEE 485). Keep 1.0 above 25 °C. Li-ion: 1.0 at "
                           "15–35 °C. See Formulas tab → Battery correction factors.",
    "battery.design_margin": "Extra reserve for load growth and uncertainty (1.1–1.25 typical). Used "
                             "in sizing mode only.",
    "battery.rate_availability_pct": "Share of the rated Ah available at a fast (minutes) "
                                     "discharge. Blank = typical value: VRLA by runtime when sizing (28 % at 5 min, 42 % at 10, 52 % at 15) and 55 % in "
                                     "runtime mode, Li-ion 95 %, NiCd "
                                     "70 %. Best: adjust until the runtime matches the datasheet.",
    "battery.block_ah": "Rated capacity of one battery block or module, from its datasheet.",

    # ---------------------------------------------------------------- Cooling
    "cooling.ups_loss_kw": "Heat given off by the UPS (its losses).",
    "cooling.dist_loss_pct": "Losses in cables, PDUs and transformers, as a share of IT load (1–3 %).",
    "cooling.lighting_w_m2": "Lighting power per square metre (LED ≈ 5–10 W/m²).",
    "cooling.people": "People normally in the room; each gives off about 100 W of heat.",
    "cooling.envelope_kw": "Heat entering through walls, roof, sun and fresh-air ventilation.",
    "cooling.supply_dt_c": "Temperature rise of air through the servers (cold aisle → hot aisle), "
                           "10–15 K typical. Larger ΔT needs less airflow.",
    "cooling.unit_kw": "Net sensible cooling of one CRAH / in-row unit: the heat it removes at your "
                       "design temperatures (from the manufacturer's selection data).",
    "cooling.redundant_units": "Spare cooling units (N+1 = one spare).",
    "cooling.chw_dt_c": "Chilled-water temperature rise through the coils (5–8 K typical).",
    "cooling.cop": "Coefficient of Performance of the whole plant incl. fans and pumps, at your hottest day: kW of "
                   "heat removed per kW of electricity. Air-cooled at 40 °C about 2.3-3.2; higher in cool weather.",

    # ---------------------------------------------------------------- RH / dew point
    "psychro.ashrae_class": "ASHRAE TC 9.9 class of the IT equipment: A1 enterprise (15-32 °C), A2 "
                            "(10-35 °C, most servers), A3 (5-40 °C), A4 (5-45 °C), H1 high-density "
                            "(15-25 °C). The maximum drops above 900 m altitude.",
    "psychro.corrosion": "Gaseous contamination measured with copper/silver coupons. ASHRAE 2021 "
                         "allows up to 70 % RH where corrosion is low, 50 % where it is high.",
    "psychro.mode": "Calculate relative humidity from a dew point, or the dew point from relative humidity.",
    "psychro.dry_bulb_c": "Normal air temperature, as read by an ordinary thermometer or room sensor "
                          "(\"dry\" bulb, unlike a wet-bulb thermometer wrapped in a wet cloth, which "
                          "reads lower). In a data centre use the server inlet (cold-aisle) air "
                          "temperature from the CRAH display, a rack inlet sensor or the BMS. ASHRAE "
                          "recommends 18–27 °C.",
    "psychro.dew_point_c": "Temperature the air must cool to before its moisture condenses (dew, "
                           "water on a cold pipe). It measures how much water is in the air and does "
                           "not change when the air is heated or cooled above it, so it is the best "
                           "humidity control value. Read it from a humidity sensor, the CRAH display "
                           "or the BMS (most show it next to RH). ASHRAE recommends −9 to 15 °C at "
                           "the server inlet.",
    "psychro.rh_pct": "Relative humidity: how full of moisture the air is compared with the most it "
                      "could hold at this temperature (100 % = saturated). The same moisture gives a "
                      "lower RH in warm air and a higher RH in cold air, so always pair RH with the "
                      "dry-bulb temperature it was measured at. Read it from a humidity sensor, the "
                      "CRAH display or the BMS. ASHRAE recommends at most 60 % (70 % if corrosion "
                      "coupons show a clean room); too high risks corrosion and condensation, too "
                      "low static.",
    "psychro.surface_c": "Coldest surface in the room (chilled-water pipe, coil). If it is at or below "
                         "the dew point, water condenses on it.",

    # ---------------------------------------------------------------- Lighting
    "lighting.lux": "Light level required on the working plane (data hall ≈ 500 lux).",
    "lighting.lumens_per_fixture": "Light output of one luminaire, from its datasheet.",
    "lighting.uf": "Utilisation factor: share of the lamp's light that reaches the working plane "
                   "(0.5–0.7).",
    "lighting.mf": "Maintenance factor: allowance for dirt and lamp ageing (0.8 typical).",
    "lighting.watts_per_fixture": "Electrical power of one luminaire.",

    # ---------------------------------------------------------------- Generator
    "generator.rating_type": "ISO 8528-1 rating class. Data centres need unlimited run hours at N "
                             "load: DCP (or the maker's DCC) or COP. PRP is limited to a 70 % "
                             "24-h average; ESP standby to about 200 h/yr.",
    "generator.bulk_tanks": "Number of bulk fuel tanks. With 2 or more, storage is checked for "
                            "Uptime's 12 h at N load with one tank out of service.",
    "generator.day_tank_h": "Hours each genset's day tank holds at the unit's full rated load "
                            "(commonly 4-8 h; NFPA 37 limits tanks outside a rated room to 2,500 L).",
    "generator.ups_input_kva": "Power the UPS draws from the generator, including battery recharge.",
    "generator.ups_input_pf": "Power factor of the UPS input.",
    "generator.rectifier_factor": "Generators must be oversized for UPS rectifiers' distorted current. "
                                  "IGBT rectifier 1.1–1.25; older 6-pulse 1.5–2.0.",
    "generator.mech_kw": "Electrical power of the cooling plant (chillers, pumps, fans).",
    "generator.mech_pf": "Power factor of the mechanical (motor) loads.",
    "generator.other_kw": "Lighting, BMS, security, offices and other auxiliary loads.",
    "generator.other_pf": "Power factor of the other loads.",
    "generator.largest_motor_kw": "Largest motor that starts while on generator; its inrush current "
                                  "causes a voltage dip.",
    "generator.motor_start": "How that motor starts. VFDs and soft starters draw much less inrush "
                             "current than direct-on-line (DOL).",
    "generator.transient_capability": "How much short-term overload the genset accepts during a motor "
                                      "start (× its rating, from the manufacturer).",
    "generator.ambient_c": "Hottest outdoor air temperature at the generator; above 40 °C it is derated.",
    "generator.alt_derate_pct_per_100m": "Output lost per 100 m above 1000 m (from the engine datasheet).",
    "generator.temp_derate_pct_per_c": "Output lost per °C above 40 °C (from the engine datasheet).",
    "generator.units_redundant": "Spare generators (N+1 = one spare).",
    "generator.units_min": "Run at least this many sets (per side for 2N), even if fewer would be enough. 0 = as needed.",
    "generator.unit_kva": "Size of one generator; 0 lets the tool choose a standard size.",
    "generator.voltage": "Generator output voltage.",
    "generator.sfc_l_per_kwh": "Specific fuel consumption: litres of diesel per kWh produced "
                               "(≈0.25–0.30 at full load).",
    "generator.runtime_h": "Hours the stored fuel must last without delivery (24–72 h typical).",

    # ---------------------------------------------------------------- Transformer
    "transformer.load_kva": "Total load the transformer supplies (IT, cooling, losses, lighting), in kVA.",
    "transformer.primary_kv": "Medium-voltage supply from the utility (e.g. 11 kV, 13.8 kV, 20 kV).",
    "transformer.secondary_v": "Low-voltage output feeding the building (400 V or 480 V).",
    "transformer.z_pct": "Impedance Uk: voltage drop inside the transformer at full load. It limits "
                         "short-circuit current (4–8 % typical).",
    "transformer.source_mva": "Short-circuit power of the utility network upstream; 0 = infinite "
                              "(worst case).",
    "transformer.x_r": "Reactance-to-resistance ratio of the fault path at the LV terminals "
                       "(typically 6-10 for 1-3 MVA transformers). It sets the peak current and, "
                       "for UL breakers, the interrupting-rating multiplying factor.",
    "transformer.z_tol_pct": "Allowed negative tolerance on transformer impedance (ANSI C57.12.00: "
                             "7.5 %). Used for the US maximum fault; the IEC basis uses the IEC "
                             "60909-0 K_T correction instead.",
    "transformer.k_factor": "Rating for harmonic currents from IT power supplies; K-4 is common for "
                            "data centres.",

    # ---------------------------------------------------------------- Cable
    "cable.length_m": "One-way cable route length; longer cables have more voltage drop.",
    "cable.method": "How the cable is installed: E = on perforated tray / free air (cools better); "
                    "C = clipped to a wall.",
    "cable.ambient_c": "Air temperature around the cable; hotter air lowers the current it can carry.",
    "cable.grouped": "Number of circuits run together, counting this feeder once; grouped cables heat "
                     "each other and must be derated. With IEC, each extra parallel cable of this "
                     "feeder is added to the group automatically.",
    "cable.max_vd_pct": "Largest allowed voltage drop along the cable (3 % feeders, 5 % total typical).",
    "cable.raceway": "NEC: conduit type, which sets the conductor AC resistance and reactance "
                     "(NEC Chapter 9 Table 9) for the voltage drop. Steel is the conservative choice.",
    "cable.neutral_loaded": "NEC 310.15(E)(3): tick for a 4-wire wye circuit feeding IT (nonlinear) "
                            "loads — the neutral then counts as a current-carrying conductor for "
                            "derating. Leave clear for 3-wire feeders such as a UPS input.",
    "cable.terminal_c": "NEC 110.14(C): equipment terminals for circuits ≤ 100 A are 60 °C unless "
                        "marked 75 °C. Auto applies the 60 °C column to circuits ≤ 100 A.",
    "battery.systems": "Independent UPS systems, each with its own full battery: 1 for N or N+1, 2 for 2N. "
                       "Multiplies the battery quantities.",
    "battery.max_c_rate": "Highest discharge rate the battery allows (power ÷ rated energy). UPS-grade LFP "
                          "modules are often about 4-6 C; it can add strings at short runtimes. Blank = no limit.",
    "generator.redundancy": "N+x adds x spare gensets; 2N installs two complete sets, each able to carry the site.",
    "generator.side_lost_kva": "2N with isolated sides: charger input of one UPS system. It disappears when "
                               "its side is lost, so the surviving side does not carry it. 0 = carry everything.",
    "ups.scope": "What the UPS and its battery keep running when the mains fail. IT load only: smallest battery. IT load + lighting: "
                 "cooling stays on the grid and generators. IT + cooling fans & pumps: advised above about 4 kW per rack."
                 " All loads: also compressors, lighting and other loads; needs a much larger "
                 "UPS and battery. The same setting is shown in the Battery tab.",
    "ups.lighting_kw": "Lighting load, from the Lighting tab. Used only with the choice IT load + lighting.",
    "ups.cooling_kw": "Electrical load of the cooling plant, from the Cooling tab. Used only with all loads on the UPS.",
    "ups.liquid_kw": "Pumps and heat rejection of the liquid cooling, from the Liquid tab. Used only with all loads on the UPS.",
    "ups.other_kw": "Lighting, BMS and other loads, from the Generator tab. Used only with all loads on the UPS.",
    "generator.ups_other_kw": "Lighting, other and liquid-cooling loads that the UPS feeds. They are in the UPS input already, so "
                              "they are not counted twice.",
    "energy.ups_extra_kw": "Cooling and other loads fed by the UPS. They add to its losses.",
    "ups.mech_ups_pct": "Cooling-unit fans and chilled-water pumps kept running by the UPS, as a share of the IT "
                        "load (about 5 %). Needed above about 4 kW per rack.",
    "cooling.unit_type": "Room units (CRAH) stand beside the hall; in-row units stand between the racks. "
                         "DX units (CRAC) have their own compressor and outdoor condenser and need no chilled water.",
    "cooling.unit_airflow_m3h": "Largest airflow of one unit from its datasheet. A unit can only carry the heat "
                                "its air can move at the chosen ΔT. Blank = capacity only.",
    "cooling.ups_mech_kw": "Fans and pumps already counted in the UPS load, so the generator does not count them twice.",
    "cooling.cold_aisle_m2": "Cold-aisle floor area, to check that enough floor tiles fit. Comes from IT Load.",
    "cooling.buffer_min": "Minutes of cooling stored in a chilled-water tank while the chillers restart: "
                          "10-15 min is typical, 4-5 min for quick-start chillers. 0 = no tank.",
    "cooling.redundancy": "N+x adds x spare units; 2N installs two complete cooling systems.",
    "transformer.redundancy": "N: just enough units. N+1: one spare. 2N: two groups, each able to carry the site.",
    "transformer.unit_kva": "Rating of one transformer; the number of units follows. 0 selects the next standard size.",
    "transformer.lv_bus": "Paralleled: the units feed one bus, so their fault currents add up. Split: each "
                          "unit has its own bus section and interlocked, open ties.",
    "cable.feeders": "Equal, separate feeders that share the load, each with its own breaker. 0 uses the fewest "
                     "that work: one, or more when the current is too large for one feeder.",
    "cable.systems": "Identical UPS systems fed this way (2 for 2N). Multiplies the material quantities only.",
    "cable.parallel_runs": "Cables in parallel per phase for large currents; 0 lets the tool choose.",
    "cable.clear_time_s": "Time for the breaker to clear a fault; the cable must survive the heat until then.",
    "cable.continuous": "NEC: loads running 3 h or more need breakers and cables sized at 125 %.",

    # ---------------------------------------------------------------- Earthing
    "earthing.soil_rho": "Soil resistivity: how well the ground conducts. Wet clay 20–100 Ω·m, "
                         "sand/rock 1000 Ω·m and more (measure on site).",
    "earthing.target_ohm": "Required earth resistance; data centres usually target 1–5 Ω.",
    "earthing.rod_len_m": "Length of one earth rod driven into the ground.",
    "earthing.rod_dia_mm": "Earth rod diameter.",
    "earthing.rod_spacing_m": "Distance between rods; at least the rod length so they don't shield "
                              "each other.",
    "earthing.bldg_len_m": "Building length, for the earth ring around it.",
    "earthing.bldg_wid_m": "Building width, for the earth ring around it.",
    "earthing.ring_offset_m": "Distance of the buried earth ring from the building wall.",
    "earthing.depth_m": "Depth at which the earth conductor is buried.",
    "earthing.slab_mesh_m": "Spacing of an earth mesh under the floor slab; 0 = ring only.",
    "earthing.fault_time_s": "How long an earth fault lasts before protection clears it.",
    "earthing.conductor_type": "Earth conductor material and insulation; sets how much fault heat it "
                               "can take (k factor).",
    "earthing.main_cond_len_m": "Length of the conductor from the main earthing terminal (MET) to the ring.",
    "earthing.service_area_mm2": "Cross-section of one incoming supply phase conductor (sets NEC "
                                 "electrode conductor size).",
    "earthing.tbb_len_m": "Length of the telecom bonding backbone that links telecom earth bars.",
    "earthing.ws_len_m": "White space (IT room) length, for the signal reference grid.",
    "earthing.ws_wid_m": "White space (IT room) width.",
    "earthing.mesh_spacing_m": "Spacing of the copper grid under the raised floor (0.6 m = every "
                               "floor pedestal).",
    "earthing.mesh_mm2": "Size of the signal reference grid conductors.",
    "earthing.tgb_count": "Telecom grounding busbars: one per row or telecom room.",
    "earthing.equipment_items": "Other metal items to bond (CRAHs, PDUs, ladders, doors …).",
    "earthing.tray_len_m": "Total length of cable tray to be bonded.",
    "earthing.pedestal_every": "Bond every Nth raised-floor pedestal to the grid.",
    "earthing.rod_section_m": "Length of one coupled rod section.",

    # ---------------------------------------------------------------- Fire
    "fire.agent": "Gas used to put out fires without damaging IT: chemical agents (FM-200, Novec) or "
                  "inert gases (IG-541, IG-55).",
    "fire.room_l": "Protected room length.",
    "fire.room_w": "Protected room width.",
    "fire.room_h": "Room height, floor to ceiling.",
    "fire.floor_void_h": "Height of the space under the raised floor (also protected).",
    "fire.ceiling_void_h": "Height of the space above the false ceiling (also protected).",
    "fire.design_conc": "Agent concentration needed to extinguish; blank = minimum Class A value (ISO 14520 on the IEC basis, NFPA 2001 on NEC).",
    "fire.min_temp_c": "Lowest room temperature expected; colder gas is denser, so more is needed.",
    "fire.per_cylinder": "Agent stored in one cylinder (kg for chemical agents, m³ for inert gases). "
                         "Blank = 100 kg, or 16 m³ for an 80 L inert-gas cylinder at 200 bar.",
    "fire.nozzle_area_m2": "Floor area one nozzle covers, from the supplier's listed nozzle data "
                           "(typically 30-100 m² depending on height and nozzle type).",

    # ---------------------------------------------------------------- Units
    "convert.value": "Number to convert.",
    "convert.unit": "Unit the number is in.",
    "convert.voltage": "Voltage used for kW / kVA / kVAR ↔ amps (line-to-line for 3-phase).",
    "convert.pf": "Power factor used between kW, kVA, kVAR and amps (IT loads ≈ 0.95-0.99).",
    "convert.phase": "3-phase: I = kVA×1000/(√3·V); 1-phase: I = kVA×1000/V; DC: PF = 1.",
    # ------------------------------------------------- planning tabs
    'load.whitespace_pct': 'White space as a share of the whole building; the rest is plant rooms, offices and corridors. 50 % is a common first estimate.',
    'cooling.liquid_kw': 'IT heat that goes to liquid cooling instead of the room air. Comes from the Liquid tab when that is used in the design.',
    'generator.liquid_kw': 'Pumps and heat rejection of the liquid cooling. Comes from the Liquid tab when that is used in the design.',
    'liquid.use': 'Ticked: the servers are liquid-cooled, and the cooling, generator, PUE and cost tabs use this result. Not ticked: air cooling only, and this tab is a what-if. The room cooling type (chilled water or DX) is chosen in the Cooling tab and takes the rest of the heat.',
    'liquid.it_share_pct': 'Share of the IT load that sits in liquid-cooled racks. 100 % = every rack.',
    'liquid.capture_pct': 'Part of the heat of those racks that goes to the liquid. Direct-to-chip is typically 70–80 %; the rest stays in the air.',
    'liquid.coolant': 'PG25 is the usual direct-to-chip coolant. It carries a little less heat than water.',
    'liquid.dt_k': 'Coolant return minus supply temperature. 10 K gives about 1.5 L/min per kW.',
    'liquid.cdu_kw': 'Rating of one coolant distribution unit at your approach temperature, from its datasheet.',
    'liquid.redundancy': 'Spare CDUs. N = just enough, N+1 = one spare, 2N = two complete sets.',
    'liquid.approach_k': 'How much warmer the rack loop is than the facility water. A smaller approach needs a larger heat exchanger.',
    'liquid.head_kpa': 'Pressure the CDU pumps must overcome: cold plates, hoses, manifolds and pipes.',
    'liquid.pump_eff_pct': 'Combined efficiency of pump, motor and drive.',
    'liquid.fws_c': 'Temperature of the water supplied to the CDUs. Warm water (40 °C or more) can often be made without chillers.',
    'liquid.ambient_c': 'Hottest outdoor temperature. Decides whether dry coolers are enough.',
    'liquid.dry_approach_k': 'How much warmer the dry-cooler water is than the outdoor air.',
    'genstep.unit_kva': 'Rating of one generator, from the Generator tab.',
    'genstep.sets': 'Generators already running in parallel when the load is connected. Use the number needed, without the spare (per side for 2N).',
    'genstep.xd_pct': 'Alternator transient reactance, from its datasheet; typically 15–25 %. Lower gives a smaller voltage dip.',
    'genstep.max_step_pct': 'Largest load the engine accepts in one step, from the maker. Highly turbocharged engines accept less.',
    'genstep.iso_class': 'ISO 8528-5 class: allowed voltage dip is 25 % (G1), 20 % (G2) or 15 % (G3). G3 is usual for data centres.',
    'genstep.ups_kva': 'UPS input including battery charging, from the Generator tab.',
    'genstep.ups_steps': 'Steps in which the UPS takes its load from the generator (walk-in, or one UPS after the other).',
    'genstep.mech_kw': 'Cooling plant load on the generators.',
    'genstep.mech_steps': 'Number of groups in which chillers and pumps restart.',
    'genstep.mech_start': 'How the chillers and pumps start. Direct-on-line draws about 7 times the running current.',
    'genstep.other_kw': 'Lighting, controls and other loads, connected first.',
    'energy.location': 'Nearest city with weather data, or your own monthly means. Used for the yearly result only, not for sizing.',
    'energy.hot_month_c': 'Mean day-and-night temperature of the hottest month. Used only with your own climate values.',
    'energy.cold_month_c': 'Mean day-and-night temperature of the coldest month. Used only with your own climate values.',
    'energy.rh_pct': 'Mean outdoor relative humidity. Matters for cooling towers. Used only with your own climate values.',
    'energy.system': 'How the heat leaves the building. The result compares all five systems.',
    'energy.supply_c': 'Chilled-water supply temperature. Warmer water gives many more hours of free cooling.',
    'energy.approach_k': 'How much colder the outdoor air must be than the chilled-water supply for full free cooling.',
    'energy.cop': 'Cooling kW per electrical kW of the whole plant at the design temperature.',
    'energy.ambient_c': 'Outdoor temperature for which that COP is valid.',
    'energy.cop_wc': 'COP of a water-cooled chiller alone, at 30 °C condenser water.',
    'energy.coc': 'How many times the tower water is concentrated before it is drained. Higher saves water; 3–7 is common.',
    'energy.avg_util_pct': 'Mean IT load over the year as a share of the design load.',
    'energy.ups_eff_pct': 'UPS efficiency at the average load, which can be lower than at full load.',
    'energy.dist_loss_pct': 'Losses in cables and PDUs after the UPS.',
    'energy.tx_loss_pct': 'Losses in transformers and main switchgear.',
    'energy.other_kw': 'Lighting, controls and offices, as a yearly average.',
    'energy.liquid_kw': 'Design heat taken by liquid cooling, from the Liquid tab.',
    'energy.liquid_pump_kw': 'CDU pump power, running all year.',
    'energy.fws_c': 'Facility water temperature for the CDUs.',
    'energy.liquid_dt_k': 'Temperature rise of the facility water.',
    'energy.dry_approach_k': 'How much warmer the dry-cooler water is than the outdoor air.',
    'energy.water_price': 'Price of make-up water including drainage. 0 = not counted.',
    'energy.target_pue': 'Compared with the result. Comes from the IT Load tab.',
    'uptime.tier': 'Selecting a Tier fills in its often-quoted uptime and checks the arrangement: spare units, second power path, separate A and B systems. Typing another % changes this to Own value.',
    'uptime.target_pct': 'Filled in by the Tier, or type your own, for example 99.99. The tab shows the downtime it allows per year, month, week and day, and which design reaches it. 99.982 % (95 minutes per year) is often quoted for Tier III; 99.99 % allows 53.',
    'uptime.planned_h': 'Hours per year the site is shut down for maintenance. 0 if everything can be serviced while running.',
    'uptime.ups_systems': '1 = one power path, 2 = separate A and B paths (2N).',
    'uptime.gen_sides': '2 if each side of a 2N system has its own generators, otherwise 1.',
    'uptime.cool_systems': '2 for two complete cooling systems, otherwise 1.',
    'uptime.ch_n': 'Chillers needed to carry the load. 0 for DX units, which have no chillers.',
    'uptime.utility_mtbf': 'Mean time between utility outages. Ask your utility company; 4,478 h is about 2 outages per year.',
    'uptime.utility_mttr': 'Mean length of a utility outage.',
    'uptime.start_fail_pct': 'Share of starts on which a generator fails to start. Assumption; monthly tests under load keep it low.',
    'uptime.beta_pct': 'Share of failures that take down the spare or the other side too: common controls, fuel, software, human error. Assumption; 1–10 % is usual.',
    'uptime.batt_fail_pct': 'Chance that the battery does not carry the load during an outage. Assumption; battery monitoring lowers it.',
    'uptime.recovery_h': 'Time until the IT services run again after a power drop.',
    'cost.years': 'Period of the comparison.',
    'cost.discount_pct': "Yearly rate that turns future money into today's value.",
    'cost.escalation_pct': 'Yearly rise of energy and maintenance prices.',
    'cost.energy_cost': 'First-year electricity and water cost, from the PUE/Water tab.',
    'cost.maint_pct': 'Yearly maintenance as a share of the equipment price.',
    'cost.battery_life': 'Years until the batteries are replaced. VRLA is typically 5–8 years, Li-ion 10–15.',
    'cost.install_pct': 'Installation, engineering and commissioning as a share of the equipment price.',
    'cost.price_other': 'Anything not listed: switchgear, cables, fire protection, permits.',
    'cost.battery_kwh': 'Nominal battery energy of one UPS system; counted twice for 2N.',
    'cost.price_ups': 'Your price for UPS, per kVA installed. DEC has no price list.',
    'cost.price_battery': 'Your price for batteries, per kWh installed. DEC has no price list.',
    'cost.price_gen': 'Your price for generators, per kVA installed. DEC has no price list.',
    'cost.price_tx': 'Your price for transformers, per kVA installed. DEC has no price list.',
    'cost.price_cool': 'Your price for cooling units, per kW installed. DEC has no price list.',
    'cost.price_chiller': 'Your price for chillers, per kW installed. DEC has no price list.',
    'cost.price_liquid': 'Your price for CDUs, piping and dry coolers, per kW of heat. DEC has no price list.',
    'cost.price_rack': 'Your price for one rack with its PDUs. DEC has no price list.',
    'cost.price_building': 'Your price for building, per m² of gross area. DEC has no price list.',
    'uptime.gen_mtbf': "Mean time between failures of one generator. Default: US Army survey TM 5-698-5; use the maker's data if you have it.",
    'uptime.gen_mttr': 'Mean time to repair one generator, including waiting for parts and staff.',
    'uptime.tx_mtbf': "Mean time between failures of one transformer. Default: US Army survey TM 5-698-5; use the maker's data if you have it.",
    'uptime.tx_mttr': 'Mean time to repair one transformer, including waiting for parts and staff.',
    'uptime.ats_mtbf': "Mean time between failures of one transfer switch. Default: US Army survey TM 5-698-5; use the maker's data if you have it.",
    'uptime.ats_mttr': 'Mean time to repair one transfer switch, including waiting for parts and staff.',
    'uptime.dp_mtbf': "Mean time between failures of one distribution panel. Default: US Army survey TM 5-698-5; use the maker's data if you have it.",
    'uptime.dp_mttr': 'Mean time to repair one distribution panel, including waiting for parts and staff.',
    'uptime.ups_mtbf': "Mean time between failures of one UPS module. Default: US Army survey TM 5-698-5; use the maker's data if you have it.",
    'uptime.ups_mttr': 'Mean time to repair one UPS module, including waiting for parts and staff.',
    'uptime.cool_mtbf': "Mean time between failures of one cooling unit. Default: US Army survey TM 5-698-5; use the maker's data if you have it.",
    'uptime.cool_mttr': 'Mean time to repair one cooling unit, including waiting for parts and staff.',
    'uptime.chiller_mtbf': "Mean time between failures of one chiller. Default: US Army survey TM 5-698-5; use the maker's data if you have it.",
    'uptime.chiller_mttr': 'Mean time to repair one chiller, including waiting for parts and staff.',
    'uptime.ups_n': 'UPS modules needed to carry the load in one system.',
    'uptime.ups_total': 'UPS modules installed in one system, spares included.',
    'uptime.gen_n': 'Generators needed to carry the load, without spares (per side if each side has its own).',
    'uptime.gen_total': 'All generators on site, spares included.',
    'uptime.tx_n': 'Transformers needed to carry the load (per side for 2N).',
    'uptime.tx_total': 'All transformers on site.',
    'uptime.cool_n': 'Cooling units needed (per system).',
    'uptime.cool_total': 'All cooling units, spares included.',
    'uptime.ch_total': 'All chillers, spares included. 0 for DX.',
    'energy.chw_dt_c': 'Chilled-water return minus supply temperature. A larger rise gives more partial free cooling.',
    'cost.ups_n': 'UPS modules needed; used for the N, N+1 and 2N comparison.',
    'cost.ups_kva': 'Rating of one UPS module.',
    'cost.gen_n': 'Generators needed; used for the N, N+1 and 2N comparison.',
    'cost.gen_kva': 'Rating of one generator.',
    'cost.tx_n': 'Transformers needed; used for the N, N+1 and 2N comparison.',
    'cost.tx_kva': 'Rating of one transformer.',
    'cost.cool_n': 'Cooling units needed; used for the N, N+1 and 2N comparison.',
    'cost.cool_kw': 'Rating of one cooling unit.',
    'cost.ch_n': 'Chillers needed; 0 for DX.',
    'cost.ch_kw': 'Duty of one chiller.',
    'cost.liquid_kw': 'Heat taken by liquid cooling, from the Liquid tab.',
    'cost.building_m2': 'Whole building, from the IT Load tab.',
    "genstep.ups_pf": "Power factor at the UPS input; about 0.99 for modern UPSs.",
    "genstep.mech_pf": "Power factor of the running chillers, pumps and fans; about 0.85.",
    "genstep.other_pf": "Power factor of lighting and small loads; about 0.9.",
    "energy.tariff": "Average price of one kWh. Comes from the IT Load tab.",
    "energy.co2_factor": "CO₂ per kWh of your electricity supply. Comes from the IT Load tab.",
    'uptime.tx_sides': '2 if each side of a 2N system has its own transformers, otherwise 1.',
    'cost.ups_systems': '1 = one UPS system, 2 = separate A and B systems (2N).',
    'cost.ups_total': 'UPS modules installed in one system, spares included.',
    'cost.gen_total': 'All generators on site; these are priced.',
    'cost.tx_total': 'All transformers on site; these are priced.',
    'cost.cool_total': 'All cooling units on site; these are priced.',
    'cost.ch_total': 'All chillers on site; these are priced. 0 for DX.',
    "convert.dt_k": "Temperature rise used to turn an air or water flow into cooling capacity "
                    "(air ≈ 10-15 K, chilled water ≈ 6-10 K).",

    # ---------------------------------------------------------------- Capacity tab
    "capacity.kw_per_rack": "Average power per rack at design (enterprise 5–10 kW, AI/GPU 40 kW +).",
    "capacity.diversity": "Racks rarely all peak together: 0.9 = real load is 90 % of the nameplate sum.",
    "capacity.pdu_part": "Manufacturer part number of your rack PDU (e.g. APC AP8868). Use Look up to "
                         "read its datasheet.",
    "capacity.pdu_rated_kva": "Maximum load the PDU datasheet allows. 0 = calculate from voltage × current.",
    "capacity.pdu_phase": "1-phase or 3-phase rack PDU.",
    "capacity.pdu_voltage": "PDU input voltage (line-to-line for 3-phase).",
    "capacity.pdu_amps": "PDU input current rating per phase.",
    "capacity.pdus_per_rack": "Rack PDUs in each rack (usually 2: one on feed A, one on feed B).",
    "capacity.pdu_ab_feed": "Two independent feeds (A and B). If one fails, the other PDU must carry "
                            "the whole rack, so only half the PDUs count.",
    "capacity.pdu_max_loading_pct": "Continuous load limit for the PDU: 80 % of the breaker rating "
                                    "(NEC rule), or 100 % if the datasheet maximum is used.",
    "capacity.it_pf": "Power factor of the IT load (servers ≈ 0.95–0.99).",
    "capacity.ups_part": "UPS part number (e.g. APC Galaxy VS GVSUPS50KHS). Use Look up to read the datasheet.",
    "capacity.ups_units": "Modular UPS: number of frames. Standalone: number of UPS units.",
    "capacity.ups_modules_per_frame": "Power modules installed in each modular UPS frame.",
    "capacity.ups_frame_kva": "Maximum rating of one modular frame; caps capacity even if more modules "
                              "fit. 0 = no limit.",
    "capacity.ups_unit_kva": "Rating of one power module (modular) or one UPS (standalone).",
    "capacity.ups_redundancy": "Spare UPS capacity. N+1 = one spare module/unit; 2N = two complete UPS "
                               "systems (A and B), each able to carry all the IT load.",
    "capacity.ups_pf": "UPS output kW per kVA (modern UPSs 0.9–1.0).",
    "capacity.ups_max_loading_pct": "Highest loading you allow on the UPS in normal operation.",
    "capacity.ups_eff_pct": "UPS efficiency in normal mode; the losses become heat and non-IT power.",
    "capacity.dist_loss_pct": "Losses in cables and PDUs after the UPS, as a share of IT load (1–3 %).",
    "capacity.cool_part": "Cooling unit part number (e.g. APC InRow ACRD301P). Use Look up to read "
                          "the datasheet.",
    "capacity.cool_unit_kw": "Net sensible cooling of one unit at your design temperatures.",
    "capacity.cool_units": "Cooling units installed, including spares.",
    "capacity.cool_redundant": "How many of them are spares (N+1 = one).",
    "capacity.cop": "kW of heat removed per kW of electricity for the whole cooling plant on the hottest day "
                    "(air-cooled at 40 °C about 2.3-3.2).",
    "capacity.gen_part": "Generator model. Gensets are not looked up online: import the maker's "
                         "datasheet PDF or enter the rating.",
    "capacity.gen_unit_kva": "Rating of one generator. Use the prime/continuous rating for data centres.",
    "capacity.gen_units": "Generators installed, including spares.",
    "capacity.gen_redundant": "How many of them are spares (N+1 = one).",
    "capacity.gen_pf": "Generator rated power factor (normally 0.8): kW = kVA × 0.8.",
    "capacity.gen_derate_pct": "Output left after altitude and temperature derating (100 % = none).",
    "capacity.gen_max_loading_pct": "Highest loading you allow on the generators.",
    "capacity.tr_unit_kva": "Rating of one transformer.",
    "capacity.tr_units": "Transformers installed.",
    "capacity.tr_redundancy": "N = all share load; N+1 = one spare; 2N = A and B, each able to carry "
                              "everything.",
    "capacity.tr_max_loading_pct": "Highest loading you allow on the transformers (80 % typical).",
    "capacity.facility_pf": "Power factor of the total load, for converting kW to kVA.",
    "capacity.lighting_kw": "Lighting in the white space; it also adds heat to remove.",
    "capacity.other_kw": "BMS, security, offices and other non-IT loads (not in white-space heat).",
}

SECTIONS: dict[str, str] = {
    "rack": "IT cabinets and how much power each one is designed for.",
    "pdu": "The power strip in each rack. Its rating limits how much power a rack can take.",
    "ups": "Uninterruptible Power Supply: keeps IT running from batteries during a mains failure "
           "until the generators start. Modular = hot-swappable power modules in a frame; "
           "Standalone = one complete UPS per unit.",
    "cooling": "Units that remove the heat produced by IT and the UPS. In-row units sit between "
               "racks; CRAH units are perimeter air handlers.",
    "generator": "Diesel generators supply the site during long mains failures.",
    "transformer": "Convert the utility's medium voltage to the building's low voltage.",
    "other": "Non-IT loads that are not covered above.",
}

GLOSSARY = r"""
GLOSSARY — TERMS AND ABBREVIATIONS
============================================================================
kW      Real power: what does useful work and becomes heat.
kVA     Apparent power: what cables, transformers and UPSs must be sized for.
          kW = kVA × PF.
PF      Power factor (cos φ), kW ÷ kVA. 1.0 is ideal.
A       Ampere, electric current. 3-phase: I = kVA × 1000 ÷ (√3 × V).
L-L/L-N Line-to-line / line-to-neutral voltage (400/230 V, 480/277 V, 208/120 V).
IT load Power used by servers, storage and network equipment.
Non-IT  Everything else: cooling, UPS and cable losses, lighting, offices.
PUE     Power Usage Effectiveness = total load kW ÷ IT kW (1.0 = perfect).
DCiE    1 ÷ PUE, as a percentage.
UPS     Uninterruptible Power Supply: batteries + inverter, no break on mains failure.
PDU     Power Distribution Unit. Rack PDU = power strip in the rack;
          floor PDU = distribution cabinet feeding many racks.
N, N+1  N = units needed for the load; N+1 = one spare; N+2 = two spares.
2N      Two complete independent systems (A and B), each able to carry everything.
A+B     Dual power feeds to each rack from the two systems.
CRAH    Computer Room Air Handler (chilled-water cooling unit).
CRAC    Computer Room Air Conditioner (with its own compressor, DX).
In-row  Cooling unit placed between racks, close to the heat.
DX      Direct expansion: refrigerant cools the air directly (no chilled water).
COP     Coefficient of Performance: kW of heat removed per kW of electricity.
Sensible heat   Heat that changes air temperature (what IT produces).
Latent heat     Heat that removes moisture (condensation on the coil).
TR      Ton of refrigeration = 3.517 kW = 12 000 BTU/h.
BTU/h   British thermal unit per hour; 1 kW = 3412 BTU/h.
CFM     Cubic feet per minute (airflow); 1 m³/h = 0.589 CFM.
ΔT      Temperature difference (e.g. air in vs. air out of a server).
RH      Relative humidity, % of the moisture the air could hold at its temperature.
Dew point  Temperature at which moisture condenses; a measure of absolute moisture.
ASHRAE  US engineering society whose TC 9.9 guide sets IT air temperature/humidity limits.
Prime / Standby / DCC  Generator ratings: standby = emergency use only, limited hours;
          prime = unlimited hours at variable load; DCC = data-center continuous.
SFC     Specific fuel consumption, litres of fuel per kWh produced.
VRLA    Valve-regulated lead-acid battery (sealed).
LFP/NMC Lithium-ion types: lithium iron phosphate / nickel manganese cobalt.
Ah      Ampere-hour, battery charge capacity.
Autonomy  Time the batteries can carry the load.
Uk / Z% Transformer impedance; limits short-circuit current.
Isc, kA Short-circuit current, in kiloamperes.
K-factor  Transformer rating for harmonic currents from IT power supplies.
Ib/In/Iz  Design current / breaker rating / cable current capacity (Ib ≤ In ≤ Iz).
CPC/EGC Protective earth conductor (IEC) / equipment grounding conductor (NEC).
MET     Main earthing terminal.  TBB / TGB: telecom bonding backbone / grounding busbar.
SRG     Signal reference grid: copper mesh under the raised floor.
NOAEL   Highest gas concentration with no adverse effect on people.

BATTERY CORRECTION FACTORS (Battery tab)
============================================================================
Autonomy mode:  E_usable = E_nominal × capacity-at-rate × DoD ÷ K_temp   (new)
                E_eol    = E_usable ÷ K_age                                (end of life)
Sizing mode:    Ah needed = Ah at rate × K_age × K_temp × K_margin ÷ DoD ÷ capacity-at-rate

Temperature correction K_temp — capacity lost when the battery room is cold.
  Rated at 25 °C. Above 25 °C keep 1.0: no credit is taken for the small gain,
  and heat shortens life (VRLA life roughly halves per +8–10 °C).
  Lead-acid (IEEE 485, values to confirm in the standard / datasheet):
      25 °C (77 °F)   1.00        15.6 °C (60 °F)   1.11
      21 °C (70 °F)  ≈1.04        10 °C   (50 °F)   1.19
                                   4.4 °C (40 °F)   1.30
  Li-ion (LFP / NMC): ≈1.0 from about 15 to 35 °C. Below 15 °C use the
  capacity-vs-temperature curve of the module datasheet (K = 1 ÷ capacity share).

Aging factor K_age — reserve so the battery still meets the time at end of life.
  Lead-acid: 1.25 (replaced when capacity falls to 80 %, IEEE 485 / 1188).
  Li-ion: 1 ÷ end-of-life capacity given by the supplier (80 % → 1.25, 70 % → 1.43).
  Use 1.0 to compare with a manufacturer runtime, which is for a new battery.

Design margin K_margin — reserve for load growth and uncertainty (sizing only),
  typically 1.10–1.25.

Capacity at rate — share of the rated (C10) Ah the battery gives at a fast,
  minutes-long discharge. Defaults: Li-ion 95 %, NiCd 70 %; VRLA when
  sizing 28 % at 5 min, 42 % at 10 min, 52 % at 15 min, 65 % at 30 min (from published
  constant-power tables to 1.75 V/cell), and 55 % in runtime mode.
  Best value: adjust it until the calculated runtime matches the datasheet
  runtime / constant-power table at the same load.

Depth of discharge DoD (fixed per chemistry): lead-acid / NiCd 1.0, Li-ion 0.9.

"""


def explain(tab: str, key: str) -> str:
    return HELP.get(f"{tab}.{key}") or HELP.get(f"*.{key}", "")
