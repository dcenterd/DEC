"""Design engine and the calculation fixes it relies on."""

import math
import unittest

from dccalc.calculators import BY_ID, CHAIN, LINKS, default_values
from dccalc.core import cable, cooling, electrical
from dccalc.design import (BASIS_LOAD, BASIS_RATING, CATEGORIES, FANS_PUMPS_PCT, LFP, LFP_MAX_C, METHODS, VRLA,
                           compare_methods, design)


def bom(res, item):
    return next(b.qty for b in res.bom if b.item.startswith(item))


class FixTests(unittest.TestCase):
    def test_battery_quantities_cover_both_2n_systems(self):
        args = (500, 10, 97, "VRLA (lead-acid)", 480, 1.25, 1.0, 1.1, None, 200)
        one, two = (electrical.battery_sizing(*args, systems=n) for n in (1, 2))
        self.assertEqual(two.value("battery_units"), 2 * one.value("battery_units"))
        self.assertEqual(bom(two, "Battery 12"), 2 * bom(one, "Battery 12"))
        self.assertEqual(two.value("battery_strings"), one.value("battery_strings"))
        mode = electrical.BATTERY_MODES[1]
        one, two = (electrical.battery_sizing(*args, mode=mode, strings=3, systems=n) for n in (1, 2))
        self.assertEqual(bom(two, "Battery 12"), 2 * bom(one, "Battery 12"))

    def test_2n_battery_on_design_load_carries_full_load(self):
        r = electrical.ups_sizing(400, 1.0, 1.0, 80, "2N", 500, 95, 400, 0.99, 0, battery_basis=BASIS_LOAD)
        self.assertEqual(r.value("battery_load_kw"), 400)

    def test_battery_discharge_rate_limit(self):
        # 485 kW / 0.97 = 500 kW; one string 16 × 32 V × 50 Ah = 25.6 kWh → ⌈500 / (4 × 25.6)⌉ = 5
        r = electrical.battery_sizing(485, 1, 97, LFP, 512, 1.0, 1.0, 1.0, None, 50, block_v=32, max_c_rate=4)
        self.assertEqual(r.value("battery_strings"), 5)

    def test_plant_2n_doubles_n(self):
        v = default_values(BY_ID["generator"])
        n = BY_ID["generator"].run({**v, "units_redundant": 0, "unit_kva": 500.0}, "IEC").value("gen_units")
        self.assertEqual(BY_ID["generator"].run({**v, "redundancy": "2N", "unit_kva": 500.0},
                                                "IEC").value("gen_units"), 2 * n)
        v = default_values(BY_ID["cooling"])
        n = cooling.heat_load(**{**v, "redundant_units": 0}).value("cool_units")
        self.assertEqual(cooling.heat_load(**{**v, "redundancy": "2N"}).value("cool_units"), 2 * n)

    def test_transformer_redundancy_and_unit_size(self):
        v = {**default_values(BY_ID["transformer"]), "load_kva": 1600.0, "growth_pct": 0.0, "unit_kva": 1000.0}
        for red, total in (("N", 2), ("N+1", 3), ("2N", 4)):  # 1600 / 0.8 = 2000 kVA → N = 2
            r = electrical.transformer_sizing(**{**v, "redundancy": red})
            self.assertEqual((r.value("tx_count"), r.value("tx_installed")), (2, total))
            self.assertEqual(bom(r, "Distribution transformer"), total)

    def test_paralleled_transformers_add_fault_current(self):
        v = {**default_values(BY_ID["transformer"]), "load_kva": 1600.0, "growth_pct": 0.0,
             "unit_kva": 1000.0, "redundancy": "N+1", "source_mva": 0.0}
        par = electrical.transformer_sizing(**v)
        split = electrical.transformer_sizing(**{**v, "lv_bus": electrical.LV_BUS[1]})
        self.assertAlmostEqual(par.value("isc_ka"), 3 * split.value("isc_ka"))  # infinite source
        self.assertAlmostEqual(par.value("isc_unit_ka"), split.value("isc_ka"))
        v["source_mva"] = 500.0  # shared source impedance: less than 3 ×
        par = electrical.transformer_sizing(**v)
        self.assertLess(par.value("isc_ka"), 3 * par.value("isc_unit_ka"))

    def test_generator_sized_on_engine_kw(self):
        v = {**default_values(BY_ID["generator"]), "ups_input_kva": 1000.0, "ups_input_pf": 1.0,
             "rectifier_factor": 1.0, "mech_kw": 0.0, "other_kw": 0.0, "largest_motor_kw": 0.0,
             "margin_pct": 15.0, "altitude_m": 0.0, "ambient_c": 25.0}
        r = BY_ID["generator"].run(v, "IEC")  # 1000 kW × 1.15 / 0.8 = 1437.5 kVA, not 1150
        self.assertAlmostEqual(r.value("gen_required_kva"), 1437.5)

    def test_2n_generators_40_racks(self):
        # hand check: 713.1 kW with both chargers, 60 kW charger lost → 653.1 kW; × 1.15 / 0.8 = 938.8 kVA
        site = dict(racks=40, kw_per_rack=10.0, method="2N", altitude_m=300.0, cop=4.0, ups_scope=electrical.SCOPE_IT)
        for key, sets, unit in (("1", 2, 1000), ("4", 8, 250)):
            g = design(site, {"generator": key}).results["generator"]
            self.assertAlmostEqual(g.value("gen_required_kva"), 938.8, places=0)
            self.assertEqual((g.value("gen_units"), g.value("gen_unit_kva")), (sets, unit))
            self.assertAlmostEqual(g.value("gen_loading_n_pct"), 81.6, places=1)
            self.assertEqual(bom(g, "ATS / paralleling"), 2)
            # each side: 4 × 200 kW (or 800 kW) × SFC × 48 h × 1.33
            sfc = 0.285 if unit == 250 else 0.25
            self.assertAlmostEqual(g.value("gen_tank_l"), 2 * 800 * sfc * 48 * 1.33, places=3)
        # shared N+1 plant feeds both chargers: full 713.1 kW
        g = design({**site, "plant_method": "N+1"}).results["generator"]
        self.assertAlmostEqual(g.value("gen_required_kva"), 1025.1, places=0)

    def test_vrla_strings_match_published_power(self):
        # 432 kW, 10 min: 510.3 W/cell in each of 5 strings; published ~100 Ah high-rate blocks give
        # 467-495 W/cell to 1.75 V, so 5 strings fail and 6 (425 W/cell) pass.
        r = electrical.battery_sizing(432, 10, 97, VRLA, 480, 1.25, 1.0, 1.1, None, 100)
        self.assertEqual(r.value("battery_strings"), 6)
        self.assertLess(r.value("battery_w_per_cell"), 466.9)
        # large block: 809 W/cell published, so 3 strings (850 W/cell) must not be offered
        d = design(dict(racks=40, kw_per_rack=10.0, method="2N"), {"battery": f"{VRLA}|200"})
        self.assertLess(d.value("battery", "battery_w_per_cell"), 809)

    def test_plant_cop_by_outdoor_temperature(self):
        self.assertEqual(cooling.plant_cop(40), 2.65)
        self.assertEqual(cooling.plant_cop(20), cooling.plant_cop(35))  # no credit below 35 °C
        self.assertGreater(cooling.plant_cop(35), cooling.plant_cop(45))

    def test_fans_on_ups_counted_once(self):
        site = dict(racks=40, kw_per_rack=10.0, method="N")
        on, off = (design({**site, "ups_scope": x}) for x in (electrical.SCOPE_FANS, electrical.SCOPE_IT))
        ups_kw = on.results["ups"].links["ups_mech_kw"]
        self.assertAlmostEqual(ups_kw, 432 * 0.053, places=6)
        direct = on.value("cooling", "cooling_gen_kw")
        self.assertAlmostEqual(direct, on.value("cooling", "cooling_elec_kw") - ups_kw, places=1)
        self.assertEqual(on.values["generator"]["mech_kw"], round(direct, 2))
        # only the extra UPS losses, not the fans themselves, are added to the site load
        extra = on.value("generator", "gen_running_kw") - off.value("generator", "gen_running_kw")
        self.assertLess(abs(extra), 0.5 * ups_kw)
        self.assertTrue(any("on UPS power" in w for w in off.warnings))
        self.assertFalse(any("on UPS power" in w for w in on.warnings))

    def test_cooling_unit_airflow_buffer_and_tiles(self):
        v = {**default_values(BY_ID["cooling"]), "it_kw": 432.0, "ups_loss_kw": 18.0, "area_m2": 102.82,
             "racks": 40, "altitude_m": 300.0, "unit_kw": 200.0, "redundant_units": 0, "buffer_min": 5.0,
             "cold_aisle_m2": 14.4}
        r = cooling.heat_load(**v)
        self.assertEqual(r.value("cool_units"), 3)
        # (517.2 + 14.0) kW / (4.186 × 6 K) = 21.15 L/s; × 300 s / 0.85 = 7.46 m³
        self.assertAlmostEqual(r.value("chw_ls"), 21.15, places=1)
        self.assertAlmostEqual(r.value("buffer_m3"), 7.46, places=1)
        self.assertTrue(any("cold aisles hold 40" in w for w in r.warnings))
        # in-row 46 kW unit with 6,150 m³/h carries 23.9 kW at 12 K → 22 units, not 12
        r = cooling.heat_load(**{**v, "unit_kw": 46.0, "unit_airflow_m3h": 6150.0,
                                 "unit_type": cooling.UNIT_TYPES[1]})
        self.assertAlmostEqual(r.links["unit_eff_kw"], 23.9, places=0)
        self.assertEqual(r.value("cool_units"), 22)

    def test_too_many_in_row_units_is_flagged(self):
        flagged = lambda d: any("not practical" in w for w in d.warnings)
        self.assertTrue(flagged(design({"racks": 60, "kw_per_rack": 30.0})))
        d = design({"racks": 40, "kw_per_rack": 10.0, "method": "2N", "altitude_m": 300.0})
        self.assertFalse(flagged(d))
        need = d.value("cooling", "airflow_m3h") / 3
        self.assertGreater(need, 41947)  # a 200 kW-class unit with this airflow would not be enough
        self.assertTrue(any(f"{need:,.0f} m³/h" in x for x in d.assumptions))

    def test_large_feeder_is_split(self):
        v = {**default_values(BY_ID["cable"], "NEC"), "load_kw": 3800.0}
        with self.assertRaises(ValueError):
            cable.cable_sizing(**{**v, "feeders": 1}, std="NEC")
        r = cable.cable_sizing(**{**v, "systems": 2}, std="NEC")
        n = r.value("feeders") // 2
        self.assertGreater(n, 1)
        self.assertEqual(bom(r, "Feeder circuit breaker"), 2 * n)
        self.assertAlmostEqual(r.value("ib"), 3800e3 / n / (math.sqrt(3) * 480 * v["pf"]), places=3)

    def test_room_size_follows_the_hall(self):
        for method in electrical.AREA_METHODS:
            r = BY_ID["load"].run({**default_values(BY_ID["load"]), "area_method": method}, "IEC")
            self.assertAlmostEqual(r.links["ws_len_m"] * r.links["ws_wid_m"], r.value("area_m2"), places=6)
        self.assertIn(("fire", "room_l"), LINKS[("load", "ws_len_m")])


class DesignTests(unittest.TestCase):
    CASES = [("IEC", {}), ("IEC", dict(racks=2, kw_per_rack=2.0)), ("IEC", dict(racks=100, kw_per_rack=10.0)),
             ("NEC", dict(racks=60, kw_per_rack=30.0, runtime_min=5.0)),
             ("IEC", dict(racks=400, kw_per_rack=8.0)),
             ("IEC", dict(racks=40, runtime_min=60.0, altitude_m=2000.0, ambient_c=50.0))]

    def test_offers_are_adequate(self):
        for std, case in self.CASES:
            for method in METHODS:
                with self.subTest(std=std, case=case, method=method):
                    d = design({**case, "method": method}, None, std)
                    self.assertEqual(set(d.options), set(CATEGORIES))
                    self.assertEqual(set(d.results), set(CHAIN))
                    for opts in d.options.values():
                        self.assertEqual(sum(o.recommended for o in opts), 1)
                        self.assertEqual(len({o.label for o in opts}), len(opts))
                    spare = {"N": lambda n: n, "N+1": lambda n: n + 1, "2N": lambda n: 2 * n}[method]
                    g, c, t = d.results["generator"], d.results["cooling"], d.results["transformer"]
                    n = math.ceil(g.value("gen_required_kva") / g.value("gen_unit_kva"))
                    self.assertEqual(g.value("gen_units"), spare(n))
                    lost = d.values["generator"]["side_lost_kva"] * d.values["generator"]["ups_input_pf"]
                    self.assertEqual(lost > 0, method == "2N")
                    self.assertGreaterEqual(n * g.value("gen_unit_kva") * 0.8 + 0.1,
                                            1.15 * (g.value("gen_running_kw") - lost))
                    cv = d.values["cooling"]
                    n = max(math.ceil(c.value("cool_kw") / cv["unit_kw"]),
                            math.ceil(c.value("airflow_m3h") / cv["unit_airflow_m3h"]))
                    self.assertEqual(c.value("cool_units"), spare(n))
                    self.assertEqual(t.value("tx_installed"), spare(t.value("tx_count")))
                    n = math.ceil(d.value("ups", "ups_required_kva") / d.values["ups"]["module_kva"])
                    self.assertEqual(d.value("ups", "ups_modules"), spare(n))
                    self.assertEqual(d.values["battery"]["systems"], 2 if method == "2N" else 1)
                    self.assertFalse(t.links["fault_too_high"])
                    self.assertGreaterEqual(t.value("breaker_ka"), t.value("isc_ka"))
                    for cid in ("cable", "earthing"):
                        self.assertAlmostEqual(d.values[cid]["fault_ka"], t.value("isc_ka"), places=2)
                    self.assertIn("SELECTED", d.summary().to_text())

    def test_battery_gives_the_runtime_at_end_of_life(self):
        for kind in (VRLA, LFP):
            for t in (5.0, 10.0, 30.0):
                d = design(dict(racks=40, runtime_min=t, battery_type=kind))
                b = d.values["battery"]
                self.assertEqual(b["chemistry"], kind)
                r = d.results["battery"]
                rt = electrical.battery_check(
                    b["load_kw"], t, b["inverter_eff_pct"], kind, b["aging"], b["temp_factor"],
                    b["rate_availability_pct"], b["block_ah"], b["block_v"],
                    r.value("battery_blocks_per_string"), r.value("battery_strings"))
                self.assertGreaterEqual(rt.value("battery_autonomy_eol"), t)
                if kind == LFP:
                    kw = b["load_kw"] / b["inverter_eff_pct"] * 100
                    self.assertLessEqual(kw / r.value("battery_kwh_installed"), LFP_MAX_C + 1e-9)

    def test_runtime_basis(self):
        load, rating = (design(dict(battery_basis=b, ups_scope=electrical.SCOPE_FANS)) for b in (BASIS_LOAD, BASIS_RATING))
        self.assertAlmostEqual(load.values["battery"]["load_kw"],
                               load.value("load", "it_kw") * (1 + FANS_PUMPS_PCT / 100), places=2)
        self.assertGreater(rating.values["battery"]["load_kw"], load.values["battery"]["load_kw"])

    def test_choice_carries_to_later_equipment(self):
        base = design({})
        other = next(o for o in base.options["ups"] if not o.recommended)
        d = design({}, {"ups": other.key})
        self.assertEqual(d.chosen["ups"].key, other.key)
        self.assertEqual(d.values["ups"]["module_kva"], float(other.key))
        self.assertNotEqual(d.value("generator", "gen_running_kva"), base.value("generator", "gen_running_kva"))
        self.assertTrue(design({}, {"ups": "no such option"}).chosen["ups"].recommended)

    def test_plant_can_differ_from_the_ups(self):
        d = design(dict(method="2N", plant_method="N+1"))
        self.assertEqual(d.values["battery"]["systems"], 2)
        self.assertEqual(d.values["generator"]["redundancy"], "N+x")
        self.assertEqual(d.results["transformer"].value("tx_installed"),
                         2 * d.results["transformer"].value("tx_count"))

    def test_room_cooling_for_low_density_racks(self):
        self.assertIn("CRAH", design(dict(racks=20, kw_per_rack=5.0)).chosen["cooling"].label)
        self.assertIn("in-row", design(dict(racks=20, kw_per_rack=20.0)).chosen["cooling"].label)

    def test_existing_room(self):
        small = design(dict(room_l=8.0, room_w=6.0))
        self.assertTrue(any("do not fit" in w for w in small.warnings))
        self.assertEqual((small.values["fire"]["room_l"], small.values["fire"]["room_w"]), (8.0, 6.0))
        self.assertFalse(any("do not fit" in w for w in design(dict(room_l=20.0, room_w=10.0)).warnings))

    def test_bad_answers(self):
        for bad in (dict(racks=0), dict(runtime_min=0.0), dict(diversity=1.2), dict(room_l=10.0),
                    dict(method="3N"), dict(racks=2000, kw_per_rack=20.0)):
            with self.subTest(bad), self.assertRaises(ValueError):
                design(bad)

    def test_number_of_generators_entered(self):
        site = dict(racks=40, kw_per_rack=10.0)
        for method in ("N", "N+1", "2N"):
            for count in (2, 4):
                d = design({**site, "method": method, "gen_count": float(count)})
                g = d.results["generator"]
                self.assertEqual(g.value("gen_units"), count)
                working = {"N": count, "N+1": count - 1, "2N": count // 2}[method]
                self.assertGreaterEqual(working * g.value("gen_unit_kva"), g.value("gen_required_kva"))
                self.assertEqual(next(b.qty for b in g.bom if b.item.startswith("Diesel")), count)
        for bad in (dict(method="2N", gen_count=3.0), dict(method="N+1", gen_count=1.0), dict(gen_count=2.5),
                    dict(gen_count=0.0), dict(racks=300, kw_per_rack=20.0, method="N", gen_count=1.0)):
            with self.assertRaises(ValueError):
                design({**site, **bad})
        got = compare_methods({**site, "gen_count": 3.0})
        self.assertIn("not possible", got["2N"]["Generators"])
        self.assertNotEqual(got["2N"]["UPS"], "—")

    def test_guide_covers_every_question_group(self):
        from dccalc.design import QUESTIONS
        from dccalc.gui.wizard import GUIDE
        targets = [t for _title, _text, t in GUIDE]
        groups = [g for g, _f in QUESTIONS]
        self.assertEqual(targets[:len(groups)], groups)

    def test_compare_methods(self):
        m = compare_methods({})
        self.assertEqual(list(m), METHODS)
        self.assertIn("2 systems", m["2N"]["UPS"])
        self.assertIn("error", compare_methods(dict(racks=2000, kw_per_rack=20.0))["N"])


if __name__ == "__main__":
    unittest.main()
