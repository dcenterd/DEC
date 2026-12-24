"""Unit tests against hand-checked engineering values.  Run:  python3 -m unittest -v"""

import math
import unittest

from dccalc.calculators import CALCS, default_values
from dccalc.core import cable, capacity, cooling, earthing, electrical, misc, rack
from dccalc.core.tables import ambient_factor, iec_cpc_table_54_7, nec_egc, nec_gec, tia_tbb


class PowerTests(unittest.TestCase):
    def test_three_phase_current(self):
        r = electrical.power_basics("kW", 100, "3-phase", 400, 0.9)
        self.assertAlmostEqual(r.value("amps"), 160.375, places=2)
        self.assertAlmostEqual(r.value("kva"), 111.111, places=2)
        self.assertAlmostEqual(r.value("kvar"), 48.432, places=2)

    def test_single_phase_and_from_amps(self):
        r = electrical.power_basics("A", 10, "1-phase", 230, 1.0)
        self.assertAlmostEqual(r.value("kw"), 2.3, places=6)
        r = electrical.power_basics("A", 100, "3-phase", 480, 0.8)
        self.assertAlmostEqual(r.value("kva"), math.sqrt(3) * 48, places=3)

    def test_pf_correction(self):
        r = electrical.power_basics("kW", 100, "3-phase", 400, 0.8, target_pf=0.95)
        # Qc = 100 × (tan(acos .8) − tan(acos .95)) = 100 × (0.75 − 0.3287) = 42.13
        self.assertAlmostEqual(r.value("qc"), 42.13, places=1)


class UpsBatteryGenTests(unittest.TestCase):
    def test_ups_n_plus_1(self):
        r = electrical.ups_sizing(864, 0.95, 1.0, 80, "N+1", 250, 96, 400, 0.99, 10)
        self.assertAlmostEqual(r.value("ups_required_kva"), 864 / 0.95 / 0.8, places=2)
        self.assertEqual(r.value("ups_modules"), 6)
        self.assertAlmostEqual(r.value("ups_losses_kw"), 36.0, places=3)

    def test_ups_2n(self):
        r = electrical.ups_sizing(400, 1.0, 1.0, 80, "2N", 500, 95, 400, 0.99, 0)
        self.assertEqual(r.value("ups_modules"), 2)
        self.assertAlmostEqual(r.value("ups_loading_pct"), 40.0, places=3)

    def test_battery_energy(self):
        r = electrical.battery_sizing(100, 15, 95, "VRLA (lead-acid)", 480, 1.25, 1.0, 1.1, None, 100)
        self.assertAlmostEqual(r.value("battery_kwh_needed"), 100 / 0.95 * 0.25, places=4)
        self.assertEqual(r.value("battery_cells"), 240)
        # I_max = 105.26 kW / (240 × 1.75) = 250.6 A
        self.assertAlmostEqual(r.value("battery_i_max"), 105263.16 / 420, places=1)

    def test_generator_selects_standard_size(self):
        r = electrical.generator_sizing(500, 0.99, 1.25, 100, 0.85, 20, 0.9, 0, "VFD (1.2×)", 1.5,
                                        10, 0, 25, 1, 0.5, 1, 0, 400, 0.27, 24)
        self.assertGreaterEqual(r.value("gen_unit_kva"), r.value("gen_required_kva"))
        self.assertEqual(r.value("gen_units"), 2)

    def test_battery_check_installed(self):
        # 40 × 12 V × 100 Ah, 1 string = 48 kWh; VRLA 55 % → 26.4 kWh new, /1.25 → 21.12 kWh EOL
        r = electrical.battery_check(100, 10, 95, "VRLA (lead-acid)", 1.25, 1.0, None,
                                     100, 12, 40, 1)
        self.assertAlmostEqual(r.value("battery_kwh_installed"), 48.0)
        self.assertAlmostEqual(r.value("battery_autonomy_new"), 26.4 / (100 / 0.95) * 60, places=3)
        self.assertAlmostEqual(r.value("battery_max_kw_eol"), 21.12 * 0.95 / (10 / 60), places=3)
        # dispatch through battery_sizing's mode
        r2 = electrical.battery_sizing(100, 10, 95, "VRLA (lead-acid)", 480, 1.25, 1.0, 1.1, None,
                                       100, electrical.BATTERY_MODES[1], 12, 40, 1)
        self.assertAlmostEqual(r2.value("battery_max_kw_eol"), r.value("battery_max_kw_eol"))

    def test_battery_runtime_without_target(self):
        # 2 cabinets × 16 × 32 V 67 Ah LFP; required autonomy left blank
        r = electrical.battery_sizing(360, None, 97, "Li-ion LFP", 512, 1.0, 1.0, 1.0, None, 67,
                                      electrical.BATTERY_MODES[1], 32, 16, 2)
        self.assertAlmostEqual(r.value("battery_kwh_installed"), 68.608)
        self.assertAlmostEqual(r.value("battery_autonomy_new"), 9.48, places=2)

    def test_battery_sizing_counts_modules(self):
        r = electrical.battery_sizing(360, 9.5, 97, "Li-ion LFP", 512, 1.0, 1.0, 1.0, None, 67,
                                      block_v=32)
        self.assertEqual(r.value("battery_cells"), 160)
        self.assertEqual(r.value("battery_blocks_per_string"), 16)
        self.assertEqual(r.value("battery_units"), 16 * r.value("battery_strings"))

    def test_battery_li_sizing_matches_runtime(self):
        # Li-ion sizing uses the energy method, so it agrees with the autonomy mode
        for load in (300, 355, 360, 500):
            sz = electrical.battery_sizing(load, 9.5, 97, "Li-ion LFP", 512, 1.0, 1.0, 1.0, None,
                                           67, block_v=32)
            n = sz.value("battery_strings")
            rt = electrical.battery_check(load, None, 97, "Li-ion LFP", 1.0, 1.0, None,
                                          67, 32, 16, n)
            self.assertGreaterEqual(rt.value("battery_autonomy_new"), 9.5 - 1e-9)
            if n > 1:
                rt1 = electrical.battery_check(load, None, 97, "Li-ion LFP", 1.0, 1.0, None,
                                               67, 32, 16, n - 1)
                self.assertLess(rt1.value("battery_autonomy_new"), 9.5)

    def test_rack_failover_explanation(self):
        # 6 × 1600 W on 2 × 3-phase 400 V 16 A PDUs: 87 % of 11 kW, but the surviving PDU overloads
        racks = [{"name": "B01", "capacity_kw": 11, "rack_u": 42, "pdus_per_feed": 1, "dual_feed": True,
                  "pdu_phase": "3-phase", "pdu_voltage": 400, "pdu_amps": 16,
                  "items": [{"name": "srv", "kind": "Server", "qty": 6, "watts": 1600, "u": 2}]}]
        r = rack.rack_capacity(racks, explain_failover=True)
        s = r.rack_status[0]
        self.assertEqual(s["status"], "PDU overload")
        self.assertAlmostEqual(s["i_norm"], 9600 / 0.95 / 2 / (3 ** 0.5 * 400), places=3)
        self.assertAlmostEqual(s["i_fail"], 2 * s["i_norm"], places=6)
        text = " ".join(s["explain"])
        self.assertIn("OVERLOAD", text)
        self.assertIn("32 A PDUs", text)
        self.assertTrue(any("OVERLOAD" in n for sec in r.sections for n in sec.notes))
        # without the option the report carries no explanation notes
        r2 = rack.rack_capacity(racks)
        self.assertFalse(any("surviving PDU" in n for sec in r2.sections for n in sec.notes))

    def test_rack_pdu_split(self):
        racks = [{"name": "B01", "capacity_kw": 11, "rack_u": 42, "pdus_per_feed": 1, "dual_feed": True,
                  "pdu_phase": "3-phase", "pdu_voltage": 400, "pdu_amps": 16,
                  "items": [{"name": "srv", "kind": "Server", "qty": 6, "watts": 1600, "u": 2},
                            {"name": "sw", "kind": "Network switch", "qty": 2, "watts": 150, "u": 1}]}]
        r = rack.rack_capacity(racks, show_pdu_split=True)
        sp = r.rack_status[0]["split"]
        self.assertAlmostEqual(sp["share_pct"], 50.0)
        self.assertAlmostEqual(sp["rows"][0]["per_pdu_w_each"], 800.0)
        self.assertAlmostEqual(sp["per_pdu_kw"], 4.95)
        self.assertAlmostEqual(sp["fail_kw"], 9.9)
        self.assertTrue(any(n.startswith("Split:") for sec in r.sections for n in sec.notes))
        racks[0]["pdus_per_feed"] = 2   # 4 PDUs: 25 % each, 50 % on each survivor
        sp = rack.rack_capacity(racks).rack_status[0]["split"]
        self.assertAlmostEqual(sp["share_pct"], 25.0)
        self.assertAlmostEqual(sp["fail_kw"], 4.95)

    def test_rack_pdu_banks(self):
        base = {"name": "B01", "capacity_kw": 11, "rack_u": 42, "pdus_per_feed": 1, "dual_feed": True,
                "pdu_phase": "3-phase", "pdu_voltage": 400, "pdu_amps": 32,
                "items": [{"name": "srv", "kind": "Server", "qty": 6, "watts": 1600, "u": 2}]}
        # 32 A PDU is fine; 6 × 16 A banks fine; 3 × 16 A banks overload on failover
        s = rack.rack_capacity([dict(base, pdu_banks=6, bank_amps=16)]).rack_status[0]
        self.assertEqual(s["status"], "Near limit")
        self.assertAlmostEqual(s["bank"]["i_fail"], 9600 / 0.95 / 6 / (400 / 3 ** 0.5), places=3)
        s = rack.rack_capacity([dict(base, pdu_banks=3, bank_amps=16)]).rack_status[0]
        self.assertEqual(s["status"], "PDU overload")
        self.assertAlmostEqual(s["kw_max"], 3 * 12.8 * 400 / 3 ** 0.5 * 0.95 / 1000, places=6)
        self.assertIn("6 banks per PDU", s["explain"][-1])
        # 0 banks = not checked; examples carry the defaults
        self.assertIsNone(rack.rack_capacity([dict(base, pdu_banks=0)]).rack_status[0]["bank"])
        self.assertEqual(rack.example_racks()[1]["pdu_banks"], 3)
        self.assertEqual(rack.example_racks()[1]["pdu_amps"], 16.0)

    def test_transformer_fault_level(self):
        r = electrical.transformer_sizing(1500, 0, 80, 11, 400, 6, 0, 4)
        self.assertEqual(r.value("tx_kva"), 2000)
        self.assertAlmostEqual(r.value("tx_i_secondary"), 2886.75, places=1)
        # infinite bus: nominal 2887 / 0.06 = 48.1 kA; IEC 60909 max = 1.05 × 2887 / (0.963 × 0.06)
        self.assertAlmostEqual(r.value("isc_ka"), 52.45, places=1)

    def test_transformer_max_fault_iec60909(self):
        # 2000 kVA, 6 %, X/R 8, 500 MVA source: c=1.05, K_T=0.963, c_Q=1.1 → 48.7 kA
        r = electrical.transformer_sizing(1500, 0, 80, 11, 400, 6, 500, 4, 8)
        self.assertAlmostEqual(r.value("isc_ka"), 48.74, places=1)
        self.assertAlmostEqual(r.value("ip_ka"), 116.7, places=0)
        # Icu 50 kA would give Icm 2.1 × 50 = 105 kA < ip → 65 kA
        self.assertEqual(r.value("breaker_ka"), 65)

    def test_transformer_max_fault_ansi(self):
        # 2000 kVA, 5.75 % − 7.5 %, 500 MVA → 42.1 kA; X/R 8 → MF 1.097 → 46.2 kA duty → 50 kA
        r = electrical.transformer_sizing(1500, 0, 80, 13.8, 480, 5.75, 500, 4, 8, 7.5, std="NEC")
        self.assertAlmostEqual(r.value("isc_ka"), 42.07, places=1)
        self.assertEqual(r.value("breaker_ka"), 50)


class CableTests(unittest.TestCase):
    def test_parallel_cables_count_in_iec_group(self):
        # 1.1 MW feeder on a tray with 2 other circuits: 4 parallel cables → 6 circuits (0.73),
        # so 4 × 240 mm² (Iz ≈ 1.48 kA) no longer passes a 1600 A breaker.
        r = cable.cable_sizing(986.4, 0.99, 400, "3-phase", 60, "E", 35, 3, 3, 0, 30, 0.1)
        self.assertEqual(r.value("breaker"), 1600)
        self.assertGreaterEqual(r.value("iz"), 1600)
        self.assertNotEqual(r.value("conductor"), "4 × 240 mm²")

    def test_ambient_factor_matches_table(self):
        self.assertAlmostEqual(ambient_factor(40, 90), 0.91, places=2)   # IEC B.52.14
        self.assertAlmostEqual(ambient_factor(40, 75), 0.88, places=2)   # NEC 310.15(B)(1)

    def test_iec_small_circuit(self):
        # 20 kW, 400 V, PF 0.9 → Ib 32.1 A → 40 A breaker → 6 mm² (method E, 54 A)
        # MCB clears in ~10 ms → SC minimum 6k×√0.01/143 = 4.2 mm² (not governing)
        r = cable.cable_sizing(20, 0.9, 400, "3-phase", 20, "E", 30, 1, 5, 1, 6, 0.01)
        self.assertEqual(r.value("breaker"), 40)
        self.assertIn("6 mm²", r.value("conductor"))

    def test_nec_continuous(self):
        # 40 A continuous → 50 A OCPD → 8 AWG (50 A at 75 °C)
        kw = 40 * math.sqrt(3) * 480 * 1.0 / 1000
        r = cable.cable_sizing(kw, 1.0, 480, "3-phase", 10, "E", 30, 1, 5, 1, 10, 0.01, True,
                               terminal_c="75 °C", std="NEC")
        self.assertEqual(r.value("breaker"), 50)
        self.assertIn("8 AWG", r.value("conductor"))
        # ≤ 100 A with unmarked (60 °C) terminals, NEC 110.14(C): 8 AWG is 40 A → 6 AWG (55 A)
        r = cable.cable_sizing(kw, 1.0, 480, "3-phase", 10, "E", 30, 1, 5, 1, 10, 0.01, True, std="NEC")
        self.assertIn("6 AWG", r.value("conductor"))

    def test_nec_voltage_drop_uses_table9(self):
        # 500 kcmil steel conduit: R 0.029, X 0.048 Ω/kft
        from dccalc.core.cable import _vd
        vd, r_m, x_m = _vd(400, 304.8, 253, 0.85, "3-phase", 75, "500", "Steel conduit")
        self.assertAlmostEqual(r_m * 304.8, 0.029)
        self.assertAlmostEqual(x_m * 304.8, 0.048)
        self.assertAlmostEqual(vd, 1.732050808 * 400 * (0.029 * 0.85 + 0.048 * 0.5268), places=1)

    def test_short_circuit_drives_size(self):
        r = cable.cable_sizing(20, 0.9, 400, "3-phase", 20, "E", 30, 1, 5, 1, 6, 0.1)
        self.assertEqual(r.value("conductor"), "1 × 16 mm²")   # 6k×√0.1/143 = 13.3 → 16

    def test_voltage_drop_drives_size(self):
        short = cable.cable_sizing(20, 0.9, 400, "3-phase", 10, "E", 30, 1, 3, 1, 6, 0.1)
        long_ = cable.cable_sizing(20, 0.9, 400, "3-phase", 300, "E", 30, 1, 3, 1, 6, 0.1)
        self.assertLessEqual(long_.value("vd_pct"), 3.0)
        self.assertNotEqual(short.value("conductor"), long_.value("conductor"))

    def test_protective_conductor_tables(self):
        self.assertEqual(iec_cpc_table_54_7(10), 10)
        self.assertEqual(iec_cpc_table_54_7(25), 16)
        self.assertEqual(iec_cpc_table_54_7(240), 120)
        self.assertEqual(nec_egc(100), "8")
        self.assertEqual(nec_egc(400), "3")
        self.assertEqual(nec_gec(250 * 0.5067), "2")
        self.assertEqual(tia_tbb(30), "3/0")


class CoolingTests(unittest.TestCase):
    def test_conversions(self):
        r = misc.convert(1, "TR (tons refrig.)")
        kw = r.sections[0].steps[0].value
        self.assertAlmostEqual(kw, 3.517, places=3)

    def test_airflow(self):
        r = cooling.heat_load(100, 0, 0, 0, 0, 0, 0, 0, 12, 50, 0, 6, 4, 0)
        self.assertAlmostEqual(r.value("airflow_m3h"), 100 / (1.2 * 1.005 * 12) * 3600, places=1)
        self.assertAlmostEqual(r.value("cool_tr"), 100 / 3.516853, places=3)
        # the water also removes the cooling-unit fan heat (2.7 %)
        self.assertAlmostEqual(r.value("chw_ls"), 102.7 / (4.186 * 6), places=4)

    def test_rh_from_dew_point(self):
        self.assertAlmostEqual(cooling.rh_from_dewpoint(25, 15), 53.8, delta=0.2)
        self.assertAlmostEqual(cooling.rh_from_dewpoint(20, 20), 100.0, places=6)

    def test_dew_point_round_trip(self):
        for t, rh in ((24, 50), (18, 30), (27, 60)):
            td = cooling.dewpoint_from_rh(t, rh)
            self.assertAlmostEqual(cooling.rh_from_dewpoint(t, td), rh, places=6)

    def test_psychro_report(self):
        r = cooling.psychrometrics("Temperature + dew point → RH", 24, 12, 0, 0, 15)
        self.assertAlmostEqual(r.value("rh"), 47.0, delta=0.3)
        self.assertAlmostEqual(r.value("humidity_ratio"), 8.7, delta=0.15)  # ASHRAE chart ≈ 8.7 g/kg
        self.assertFalse(r.warnings)


class EarthingTests(unittest.TestCase):
    def test_single_rod(self):
        # 100 Ω·m, 3 m, 16 mm: 100/(2π·3)·(ln(1500) − 1) = 33.49 Ω
        self.assertAlmostEqual(earthing.rod_resistance(100, 3, 0.016), 33.49, places=1)

    def test_parallel_rods_bs7430(self):
        self.assertAlmostEqual(earthing.lambda_line(3), 1.6667, places=3)
        r1 = earthing.rod_resistance(100, 3, 0.016)
        r2 = earthing.rods_parallel(100, r1, 2, 6)
        self.assertLess(r2, r1)
        self.assertGreater(r2, r1 / 2)  # mutual coupling: never better than ideal

    def test_design_meets_target_low_resistivity(self):
        args = default_values(next(c for c in CALCS if c.id == "earthing"))
        args["soil_rho"] = 30.0
        r = earthing.earthing_design(**args)
        self.assertLessEqual(r.value("r_system"), 1.0)
        self.assertTrue(any(b.item.startswith("Earth rods") for b in r.bom))


class FireTests(unittest.TestCase):
    def test_fm200(self):
        r = misc.fire_suppression("HFC-227ea (FM-200)", 10, 10, 3, 0, 0, 7.0, 20, 0, 100)
        s = 0.1269 + 0.0005131 * 20
        self.assertAlmostEqual(r.value("agent_qty"), 300 / s * 7 / 93, places=2)


class CapacityTests(unittest.TestCase):
    def test_example_balanced(self):
        for std in ("IEC", "NEC"):
            r = capacity.capacity_plan(**capacity.defaults(std), std=std)
            self.assertAlmostEqual(r.value("it_design_kw"), 900.0)
            # rack PDUs can deliver more than the design load, so an infrastructure item limits
            self.assertEqual(r.value("limiting"), "UPS")
            self.assertGreater(r.value("lim_rack"), r.value("it_design_kw"))
            self.assertEqual(r.warnings, [])

    def test_hand_checked_limits(self):
        r = capacity.capacity_plan(**capacity.defaults("IEC"), std="IEC")
        # UPS: 2N of 24 × 100 kVA → 12 × 100 × min(1.0, 0.95) × 0.9 = 1026 kW; / (1 + 0.02)
        self.assertAlmostEqual(r.value("lim_ups"), 1200 * 0.95 * 0.9 / 1.02, places=3)
        # h = 1.02/0.96 ; cooling (8 × 150 − 3) / h
        h = 1.02 / 0.96
        self.assertAlmostEqual(r.value("lim_cooling"), (1200 - 3) / h, places=3)
        # a = h(1 + 1/4) × 1.015, b = (3 × 1.25 + 20) × 1.015 (upstream losses)
        a, b = h * 1.25 * 1.015, (3 * 1.25 + 20) * 1.015
        self.assertAlmostEqual(r.value("lim_generator"), (1440 - b) / a, places=3)
        # transformer 2N: 1 × 2000 × 0.8 = 1600 kVA × 0.95 PF
        self.assertAlmostEqual(r.value("lim_transformer"), (1600 * 0.95 - b) / a, places=3)
        # PUE at 900 kW IT
        self.assertAlmostEqual(r.value("total_kw"), a * 900 + b, places=6)
        self.assertAlmostEqual(r.value("pue"), (a * 900 + b) / 900, places=6)

    def test_pdu_limit_and_standalone(self):
        v = capacity.defaults("IEC")
        v.update(pdu_phase="1-phase", pdu_voltage=230.0, pdu_amps=16.0)   # 2.80 kW per rack
        v.update(ups_type="Standalone", ups_unit_kva=500.0, ups_units=3, ups_redundancy="N+1")
        r = capacity.capacity_plan(**v, std="IEC")
        p_pdu = 230 * 16 / 1000 * 0.95 * 0.8
        self.assertAlmostEqual(r.value("lim_rack"), 100 * p_pdu * 0.9, places=3)
        self.assertAlmostEqual(r.value("lim_ups"), 2 * 500 * 0.95 * 0.9 / 1.02, places=3)
        self.assertTrue(r.warnings)

    def test_bad_redundancy(self):
        v = capacity.defaults("IEC")
        v.update(ups_type="Standalone", ups_units=3, ups_redundancy="2N")
        with self.assertRaises(ValueError):
            capacity.capacity_plan(**v)


class RackLayoutTests(unittest.TestCase):
    def test_hall_from_rack_layout(self):
        args = default_values(next(c for c in CALCS if c.id == "load"))
        r = electrical.it_load(**args)
        # 100 racks, 10 per row → 10 rows, 5 cold + 4 hot aisles
        # L = 10 × 0.6 + 2 × 1.2 = 8.4 m; B = 10 × 1.2 + 5 × 1.2 + 4 × 1.0 + 2 × 1.0 = 24 m
        self.assertEqual(r.value("rows"), 10)
        self.assertAlmostEqual(r.value("area_m2"), 8.4 * 24 * 1.2, places=6)
        self.assertAlmostEqual(r.value("floor_kpa"), 100 * 1000 * 9.81 / (8.4 * 24) / 1000, places=6)

    def test_odd_rows_and_fixed_method(self):
        args = default_values(next(c for c in CALCS if c.id == "load"))
        args.update(racks=25, racks_per_row=10, support_pct=0)
        r = electrical.it_load(**args)
        # 3 rows (last row 5 racks): 2 cold + 1 hot aisle
        self.assertAlmostEqual(r.value("area_m2"), 8.4 * (3 * 1.2 + 2 * 1.2 + 1 * 1.0 + 2 * 1.0), places=6)
        args.update(area_method=electrical.AREA_METHODS[1], area_per_rack=3.0)
        self.assertAlmostEqual(electrical.it_load(**args).value("area_m2"), 75.0)


    def _bom(self, r):
        return {b.item: b for b in r.bom}

    @staticmethod
    def _qty(b):
        return b.qty

    def test_containment_options(self):
        args = default_values(next(c for c in CALCS if c.id == "load"))
        self.assertEqual(args["containment"], electrical.CONTAINMENT[0])
        areas = set()
        # 100 racks, 10 rows: 5 cold aisles, 4 hot aisles, rows 1 and 10 back onto walls
        for c, item, qty in ((0, "Cold-aisle containment (roof panels + doors both ends)", 5),
                             (1, "Hot-aisle containment (roof panels + doors both ends)", 4),
                             (1, "Rack chimney ducts for wall-side rows (or wall-side hot-aisle enclosure)", 20),
                             (2, "Rack chimney ducts (vertical exhaust)", 100)):
            args.update(containment=electrical.CONTAINMENT[c])
            r = electrical.it_load(**args)
            areas.add(round(r.value("area_m2"), 6))
            self.assertIn(item, self._bom(r))
            self.assertEqual(self._qty(self._bom(r)[item]), qty)
        self.assertEqual(len(areas), 1)  # containment does not change the hall size
        # 25 racks, 3 rows: one hot aisle, only row 1 backs onto a wall
        args.update(racks=25, containment=electrical.CONTAINMENT[1])
        bom = self._bom(electrical.it_load(**args))
        self.assertEqual(self._qty(bom["Hot-aisle containment (roof panels + doors both ends)"]), 1)
        self.assertEqual(self._qty(bom["Rack chimney ducts for wall-side rows (or wall-side hot-aisle "
                                       "enclosure)"]), 10)
        # no containment: no containment BOM line, and a warning above 5 kW/rack
        args.update(containment=electrical.CONTAINMENT[3])
        r = electrical.it_load(**args)
        self.assertFalse([k for k in self._bom(r) if "ontainment" in k or "himney" in k])
        self.assertTrue(any("No containment" in w for w in r.warnings))
        with self.assertRaises(ValueError):
            electrical.it_load(**dict(args, containment="Hot"))


class RackCapacityTests(unittest.TestCase):
    def _rack(self, **kw):
        base = {"name": "T", "capacity_kw": 10.0, "rack_u": 42, "pdus_per_feed": 1, "dual_feed": True,
                "pdu_phase": "3-phase", "pdu_voltage": 400.0, "pdu_amps": 32.0,
                "items": [{"name": "srv", "kind": "Server", "qty": 10, "watts": 500.0, "u": 2}]}
        base.update(kw)
        return base

    def test_total_and_failover_current(self):
        r = rack.rack_capacity([self._rack()], pf=0.95)
        s = r.rack_status[0]
        self.assertAlmostEqual(s["kw"], 5.0)
        # survivor carries all 5/0.95 kVA: I = 5263.2 / (√3 × 400) = 7.597 A; normal is half
        self.assertAlmostEqual(s["i_fail"], 5000 / 0.95 / (math.sqrt(3) * 400), places=6)
        self.assertAlmostEqual(s["i_norm"], s["i_fail"] / 2, places=6)
        self.assertAlmostEqual(s["allowed"], 25.6)
        self.assertAlmostEqual(s["i_norm_max"], 12.8)
        self.assertAlmostEqual(s["kw_max"], 25.6 * math.sqrt(3) * 400 * 0.95 / 1000, places=6)
        self.assertEqual(s["status"], "OK")

    def test_single_phase_imbalance_and_nameplate(self):
        r = rack.rack_capacity([self._rack(pdu_phase="1-phase", pdu_voltage=230.0)], pf=1.0,
                               power_basis=rack.POWER_BASIS[1], nameplate_pct=60, imbalance_pct=10)
        s = r.rack_status[0]
        self.assertAlmostEqual(s["kw"], 3.0)
        self.assertAlmostEqual(s["i_fail"], 3000 / 230, places=6)  # imbalance only on 3-phase
        r3 = rack.rack_capacity([self._rack()], pf=1.0, imbalance_pct=10)
        self.assertAlmostEqual(r3.rack_status[0]["i_fail"], 5000 / (math.sqrt(3) * 400) * 1.1, places=6)

    def test_status_rules(self):
        exact = self._rack(items=[{"name": "x", "kind": "Server", "qty": 20, "watts": 500.0, "u": 1}])
        self.assertEqual(rack.rack_capacity([exact]).rack_status[0]["status"], "Oversized")  # = 100 %
        u_over = self._rack(items=[{"name": "x", "kind": "Server", "qty": 22, "watts": 10.0, "u": 2}])
        self.assertEqual(rack.rack_capacity([u_over]).rack_status[0]["status"], "Oversized")
        pdu = self._rack(capacity_kw=50.0, pdu_amps=16.0,
                         items=[{"name": "x", "kind": "Server", "qty": 20, "watts": 500.0, "u": 1}])
        self.assertEqual(rack.rack_capacity([pdu]).rack_status[0]["status"], "PDU overload")
        with self.assertRaises(ValueError):
            rack.rack_capacity([self._rack(pdu_amps="abc")])

    def test_examples_one_of_each_both_standards(self):
        for std in ("IEC", "NEC"):
            res = rack.rack_capacity(rack.example_racks(std), std=std)
            self.assertEqual([s["status"] for s in res.rack_status], ["OK", "Near limit", "Oversized"], std)
            types = {c["type"] for c in res.charts}
            self.assertIn("racks", types)
            for ch in res.charts:
                for _lbl, v, _role in ch.get("items", []):
                    self.assertTrue(math.isfinite(v))


class SmokeTests(unittest.TestCase):
    def test_all_defaults_both_standards(self):
        for std in ("IEC", "NEC"):
            for spec in CALCS:
                res = spec.run(default_values(spec, std), std)
                self.assertTrue(res.to_text())
                self.assertIn("<pre>", res.to_html())

    def test_charts_have_valid_data(self):
        need = {"bars": ("items",), "line": ("series",), "triangle": ("kw", "kvar", "kva", "pf"),
                "psychro": ("t", "td", "envelopes", "rh_lines"),
                "layout": ("hall_l", "hall_w", "rows", "per_row", "racks")}
        for std in ("IEC", "NEC"):
            for spec in CALCS:
                res = spec.run(default_values(spec, std), std)
                self.assertTrue(res.charts, f"{spec.id} has no chart")
                for ch in res.charts:
                    for key in need[ch["type"]]:
                        self.assertIn(key, ch, f"{spec.id}: {ch['title']}")
                    for _lbl, v, _role in ch.get("items", []):
                        self.assertTrue(math.isfinite(v), f"{spec.id}: {ch['title']}")
                    for _n, pts, _role in ch.get("series", []):
                        self.assertTrue(all(math.isfinite(y) for _x, y in pts), f"{spec.id}: {ch['title']}")
        tri = electrical.power_basics("kW", 100, "3-phase", 400, 0.8)
        t = next(c for c in tri.charts if c["type"] == "triangle")
        self.assertAlmostEqual(t["kva"], 125, places=6)
        self.assertAlmostEqual(t["kvar"], 75, places=6)


if __name__ == "__main__":
    unittest.main()
