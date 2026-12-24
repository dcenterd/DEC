"""Liquid cooling, load steps, yearly energy, uptime and cost."""

import unittest

from dccalc.calculators import BY_ID, CHAIN, LINKS, default_values, link_round
from dccalc.core import planning as p
from dccalc.core.planning import TIER_CHOICES
from dccalc.design import METHODS, UPTIME, compare_methods, design


def run(cid, **kw):
    return BY_ID[cid].run({**default_values(BY_ID[cid]), **kw}, "IEC")


class LiquidTests(unittest.TestCase):
    def test_flow_and_cdus(self):
        r = run("liquid", it_kw=1000.0, capture_pct=80.0, cdu_kw=300.0, coolant="Treated water", use=True)
        self.assertAlmostEqual(r.value("liquid_heat_kw"), 800)
        self.assertAlmostEqual(r.value("liquid_lpm"), 800 / (992 * 4.186 * 10) * 60000, delta=1)
        self.assertEqual(r.value("cdu_units"), 4)  # ⌈800/300⌉ + 1
        self.assertAlmostEqual(p.COOLANTS["PG25 (25 % propylene glycol)"][0] * 3.95 / 60000 * 10, 1 / 1.5, delta=0.01)

    def test_dry_coolers_only_when_water_is_warm_enough(self):
        self.assertTrue(run("liquid", fws_c=46.0).links["liquid_dry"])
        part, none = run("liquid", fws_c=40.0), run("liquid", fws_c=20.0)
        self.assertFalse(part.links["liquid_dry"])
        self.assertLess(part.value("liquid_power_kw"), none.value("liquid_power_kw"))

    def test_what_if_changes_nothing(self):
        r = run("liquid")
        self.assertEqual((r.links["liquid_kw"], r.links["liquid_elec_kw"], r.bom, r.warnings), (0, 0, [], []))

    def test_design_moves_the_heat_from_air_to_liquid(self):
        site = dict(racks=40, kw_per_rack=60.0)
        air, liq = design(site), design({**site, "liquid_use": "Yes", "liquid_pct": 75.0})
        self.assertAlmostEqual(liq.values["cooling"]["liquid_kw"], 0.75 * liq.value("load", "it_kw"), places=1)
        self.assertLess(liq.value("cooling", "cool_kw"), 0.4 * air.value("cooling", "cool_kw"))
        self.assertAlmostEqual(liq.values["generator"]["liquid_kw"], liq.value("liquid", "liquid_power_kw"), places=1)
        self.assertLess(liq.value("energy", "pue_annual"), air.value("energy", "pue_annual"))
        self.assertTrue(any("above what air cooling" in w for w in air.warnings))
        self.assertFalse(any("above what air cooling" in w for w in liq.warnings))
        self.assertGreater(liq.values["cost"]["liquid_kw"], 0)


class GeneratorStepTests(unittest.TestCase):
    def test_dip_formula(self):
        self.assertAlmostEqual(p.voltage_dip(1000, 1000, 0.25), 20.0)
        self.assertAlmostEqual(p.voltage_dip(2000, 1000, 0.25), 100 * 0.5 / 1.5)

    def test_more_steps_reduce_the_dip(self):
        one, four = run("genstep", ups_steps=1), run("genstep", ups_steps=4)
        self.assertGreater(one.value("dip_pct"), four.value("dip_pct"))
        self.assertTrue(run("genstep", mech_steps=1, mech_start="DOL (7× FLC)", sets=1, mech_kw=600.0).warnings)


class EnergyTests(unittest.TestCase):
    def test_climate_covers_a_year(self):
        for city, (_lo, hours, wb) in p.CLIMATE.items():
            self.assertEqual(len(hours), len(wb))
            self.assertAlmostEqual(sum(hours), 8760, delta=15, msg=city)
        self.assertAlmostEqual(sum(h for _t, h, _w in p.own_climate(25, 2, 60)), 8760, places=6)

    def test_free_cooling_follows_the_climate(self):
        free = {c: run("energy", location=c, system=p.AIR_FREE) for c in ("Stockholm", "Frankfurt", "Singapore")}
        h = [free[c].value("free_h") for c in ("Stockholm", "Frankfurt", "Singapore")]
        self.assertTrue(h[0] > h[1] > h[2] == 0)
        self.assertLess(free["Stockholm"].value("pue_annual"), run("energy", location="Stockholm").value("pue_annual"))

    def test_energy_balance_and_water(self):
        # no cooling influence of weather: hand check of the IT and loss part
        r = run("energy", it_kw=1000.0, avg_util_pct=100.0, ups_eff_pct=100.0, dist_loss_pct=0.0, tx_loss_pct=0.0, other_kw=0.0)
        self.assertGreater(r.value("pue_annual"), 1 + p.FAN_SHARE + p.PUMP_SHARE)
        self.assertLess(r.value("pue_annual"), 1 + 1 / 2.65)  # never worse than the design day
        self.assertAlmostEqual(r.value("energy_kwh"), r.value("pue_annual") * 8.76e6, places=2)
        t = run("energy", system=p.TOWER)
        self.assertEqual(r.value("water_m3"), 0)
        self.assertTrue(1.5 < t.value("wue") < 3.0)

    def test_tower_free_cooling_saves_energy(self):
        self.assertLess(run("energy", system=p.TOWER_FREE).value("energy_kwh"), run("energy", system=p.TOWER).value("energy_kwh"))


class UptimeTests(unittest.TestCase):
    def test_k_of_n(self):
        self.assertAlmostEqual(p.k_of_n(1, 1, 0.1), 0.1)
        self.assertAlmostEqual(p.k_of_n(1, 2, 0.1), 0.01)
        self.assertAlmostEqual(p.k_of_n(2, 3, 0.1), 3 * 0.01 * 0.9 + 0.001)

    def test_single_path_by_hand(self):
        """N everywhere, no battery failures: power path, supply and cooling multiplied by hand."""
        r = run("uptime", ups_n=1, ups_total=1, gen_n=1, gen_total=1, tx_n=1, tx_total=1, cool_n=1, cool_total=1, ch_n=0,
                ch_total=0, beta_pct=0.0, batt_fail_pct=0.0, start_fail_pct=1.0)
        u = {k: t / (m + t) for k, (m, t) in {**p.RELIABILITY, "util": p.UTILITY}.items()}
        gen = 1 - (1 - u["gen"]) * 0.99
        source = ((1 - u["util"]) * u["tx"] + u["util"]) * gen
        a = (1 - source) * (1 - u["ats"]) * (1 - u["dp"]) ** 3 * (1 - u["ups"]) * (1 - u["cool"])
        self.assertAlmostEqual(r.value("downtime_min"), (1 - a) * 525600, delta=0.01)

    def test_more_redundancy_more_uptime(self):
        for site in ({}, dict(racks=100, kw_per_rack=10.0)):
            down = [design({**site, "method": m}).value("uptime", "downtime_min") for m in METHODS]
            self.assertTrue(down[0] > down[1] > down[2] > 0, down)

    def test_design_quantities_reach_the_uptime_tab(self):
        d = design(dict(racks=40, kw_per_rack=10.0, method="2N", plant_method="N+1", gen_count=4.0))
        v = d.values["uptime"]
        self.assertEqual((v["ups_systems"], v["gen_total"], v["gen_n"], v["gen_sides"], v["cool_systems"]), (2, 4, 3, 1, 1))
        self.assertEqual(v["tx_total"], d.value("transformer", "tx_installed"))
        self.assertEqual(v["ups_total"] * 2, d.value("ups", "ups_modules"))
        dx = design({}, {"cooling": "in-row DX|25"})
        self.assertEqual((dx.values["uptime"]["ch_n"], dx.values["uptime"]["cool_mtbf"]), (0, p.DX_RELIABILITY[0]))
        self.assertEqual(dx.values["energy"]["system"], p.DX)

    def test_bad_input(self):
        for bad in (dict(ups_total=4), dict(ups_systems=3), dict(tx_total=0), dict(tier="Own value", target_pct=100.0), dict(tx_mtbf=0.0)):
            with self.subTest(bad), self.assertRaises(ValueError):
                run("uptime", **bad)


class CostTests(unittest.TestCase):
    def test_present_value(self):
        r = run("cost", years=3, discount_pct=0.0, escalation_pct=0.0, energy_cost=100.0, price_ups=1.0, maint_pct=10.0,
                battery_life=1, price_battery=1.0, battery_kwh=50.0)
        ups = 6 * 250
        self.assertAlmostEqual(r.value("capex"), ups + 50)
        self.assertAlmostEqual(r.value("tco"), ups + 50 + 300 + 0.1 * (ups + 50) * 3 + 2 * 50)  # 2,465
        r = run("cost", years=2, discount_pct=10.0, escalation_pct=0.0, energy_cost=121.0)
        self.assertAlmostEqual(r.value("tco"), 110 + 100)

    def test_missing_prices_are_named(self):
        self.assertIn("Generators", run("cost", price_ups=1.0).warnings[0])
        full = run("cost", **{f.key: 1.0 for f in BY_ID["cost"].fields if f.key.startswith("price_")})
        self.assertFalse(full.warnings)


class WiringTests(unittest.TestCase):
    @staticmethod
    def chain(changes, std="IEC"):
        """Run all tabs from their example values with auto-link, as "Run full design" does."""
        vals = {c: {**default_values(BY_ID[c], std), **changes.get(c, {})} for c in CHAIN}
        res = {}
        for c in CHAIN:
            res[c] = BY_ID[c].run(vals[c], std)
            for (src, key), targets in LINKS.items():
                if src == c and key in res[c].links:
                    for dst, f in targets:
                        whole = next(x.kind for x in BY_ID[dst].fields if x.key == f) == "int"
                        vals[dst][f] = int(res[c].links[key]) if whole else link_round(res[c].links[key])
        return res

    def test_redundancy_changed_in_one_tab_only(self):
        base = self.chain({})
        for cid in ("ups", "generator", "transformer", "cooling", "liquid"):
            for red in next(f for f in BY_ID[cid].fields if f.key == "redundancy").choices:
                for std in ("IEC", "NEC"):
                    with self.subTest(cid=cid, red=red, std=std):
                        self.assertGreater(self.chain({cid: {"redundancy": red}}, std)["uptime"].value("downtime_min"), 0)
        two = self.chain({"ups": {"redundancy": "2N"}, "cost": {"price_ups": 1.0}})
        self.assertLess(two["uptime"].value("downtime_min"), base["uptime"].value("downtime_min"))
        self.assertEqual(two["cost"].value("capex"), two["ups"].value("ups_modules") * 250)
        for cid in ("ups", "generator", "transformer", "cooling"):  # 2N is never worse than one spare
            red = next(f for f in BY_ID[cid].fields if f.key == "redundancy").choices
            one = {"redundancy": "N+1" if "N+1" in red else "N+x"}
            self.assertLessEqual(self.chain({cid: {"redundancy": "2N"}})["uptime"].value("downtime_min"),
                                 self.chain({cid: one})["uptime"].value("downtime_min") * 1.002, cid)
        both = self.chain({"generator": {"redundancy": "2N"}})  # two generator groups feeding one UPS path
        self.assertLessEqual(both["uptime"].value("downtime_min"), base["uptime"].value("downtime_min") + 1)

    def test_uptime_percent_entered(self):
        for pct, year, month, week, day in ((99.0, 5256, 438, 100.8, 14.4), (99.9, 525.6, 43.8, 10.08, 1.44), (99.999, 5.256, 0.438, 0.1008, 0.0144)):
            r = run("uptime", tier="Own value", target_pct=pct)
            for key, want in (("allowed_year", year), ("allowed_month", month), ("allowed_week", week), ("allowed_day", day)):
                _, val, unit = r.outputs[key]
                self.assertEqual(unit, "min" if want >= 1 else "s")
                self.assertAlmostEqual(val / (1 if unit == "min" else 60), want, places=6)
        need = {p: run("uptime", tier="Own value", target_pct=p).value("method_needed") for p in (99.9, 99.98, 99.995, 99.99999)}
        self.assertEqual(need, {99.9: "N", 99.98: "N+1", 99.995: "2N", 99.99999: "None of N, N+1, 2N"})
        self.assertIn("99.99999 %", run("uptime", tier="Own value", target_pct=99.99999).outputs["allowed_year"][0])
        self.assertNotEqual(run("uptime", tier="Own value", target_pct=99.9, planned_h=20.0).value("method_needed"), "N")

    def test_tier_selected(self):
        tiers = list(TIER_CHOICES)
        two = dict(ups_systems=2, ups_total=5, gen_total=4, gen_sides=2, tx_total=2, tx_sides=2, cool_total=14, cool_systems=2, ch_total=4)
        need = []
        for t, minutes in zip(tiers, (1729.2, 1361.3, 94.6, 26.3)):
            r = run("uptime", tier=t, target_pct=50.0)  # the Tier wins over the number
            self.assertAlmostEqual(r.value("allowed_year"), minutes, delta=0.05)
            need.append(r.value("method_needed"))
        self.assertEqual(need, ["N", "N+1", "N+1 with 2 paths", "2N"])
        self.assertEqual(run("uptime").value("tier_fit"), "Tier II")
        self.assertEqual(run("uptime", ups_total=5).value("tier_fit"), "Tier I")
        self.assertEqual(run("uptime", **two).value("tier_fit"), "Tier IV")
        self.assertEqual(run("uptime", **{**two, "gen_sides": 1}).value("tier_fit"), "Tier III")
        self.assertTrue(any("second power path" in w for w in run("uptime", tier=tiers[2]).warnings))
        self.assertFalse(run("uptime", tier=tiers[3], **two).warnings)
        self.assertEqual({m: design({"method": m}).value("uptime", "tier_fit") for m in METHODS},
                         {"N": "Tier I", "N+1": "Tier II", "2N": "Tier IV"})
        d = design({}, user={("uptime", "tier"): tiers[3], ("uptime", "target_pct"): 99.995})
        self.assertEqual(d.results["uptime"].value("method_needed"), "2N")

    def test_racks_with_different_kw(self):
        one, mixed = run("load", racks=60, kw_per_rack=6.8), run("load", racks=1, kw_per_rack=1.0, rack_types="48 x 7; 12 x 6")
        for key in ("it_kw", "facility_kw", "racks", "area_m2", "annual_kwh"):
            self.assertAlmostEqual(mixed.value(key), one.value(key), places=6, msg=key)
        self.assertAlmostEqual(mixed.value("it_kw"), (48 * 7 + 12 * 6) * 0.9 * 1.2)
        # PDUs follow each type, not the average: 2 racks of 30 kW need larger ones
        r = run("load", rack_types="48 x 5; 2 x 30")
        pdus = {b.item: (b.qty, b.spec.split(" A ")[0]) for b in r.bom if b.item.startswith("Rack PDUs")}
        self.assertEqual(pdus, {"Rack PDUs (A+B feed), 5 kW racks": (96, "16"), "Rack PDUs (A+B feed), 30 kW racks": (4, "63")})
        self.assertTrue(any("30 kW/rack is high density" in w for w in r.warnings))
        self.assertEqual(run("load", rack_types="100 x 8").value("it_kw"), run("load").value("it_kw"))
        for bad in ("48 x", "x 7", "4.5 x 7", "0 x 7", "48 x 0", "48 x 7,5", "48 x 7; 12", "a x b", "-3 x 7"):
            with self.subTest(bad=bad), self.assertRaisesRegex(ValueError, "Rack type"):
                run("load", rack_types=bad)

    def test_design_with_different_racks(self):
        for std in ("IEC", "NEC"):
            for method in METHODS:
                d = design(dict(rack_types="48 x 7; 12 x 6", method=method), std=std)
                same = design(dict(racks=60, kw_per_rack=6.8, method=method), std=std)
                self.assertAlmostEqual(d.value("load", "it_kw"), 440.64)
                self.assertEqual([o.label for o in d.chosen.values()], [o.label for o in same.chosen.values()])
                self.assertIn("48 × 7 kW + 12 × 6 kW", d.summary().title)
        self.assertTrue(any("2 × 30 kW" in w for w in design(dict(rack_types="60 x 5; 2 x 30")).warnings))

    def test_users_failure_data_reaches_the_design(self):
        user = {("uptime", "beta_pct"): 10.0, ("uptime", "utility_mtbf"): 1000.0, ("cost", "price_ups"): 3.0, ("load", "racks"): 7}
        d, plain = design({"method": "2N"}, user=user), design({"method": "2N"})
        self.assertGreater(d.value("uptime", "downtime_min"), plain.value("uptime", "downtime_min"))
        self.assertEqual((d.values["uptime"]["utility_mtbf"], d.values["cost"]["price_ups"], d.values["load"]["racks"]), (1000.0, 3.0, 20))
        text = d.value("uptime", "availability_pct")
        self.assertIn(text, compare_methods({}, user=user)["2N"][UPTIME])
        self.assertIn(text, d.summary().value("uptime"))

    def test_every_link_exists(self):
        for (src, key), targets in LINKS.items():
            for std in ("IEC", "NEC"):
                self.assertIn(key, BY_ID[src].run(default_values(BY_ID[src], std), std).links if key != "ws_len_m" else [key])
            for dst, fkey in targets:
                self.assertIn(fkey, [f.key for f in BY_ID[dst].fields], (dst, fkey))

    def test_building_area(self):
        r = run("load", whitespace_pct=40.0)
        self.assertAlmostEqual(r.value("building_m2"), r.value("area_m2") / 0.4)


if __name__ == "__main__":
    unittest.main()
