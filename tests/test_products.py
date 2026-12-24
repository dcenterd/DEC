"""Suggested products must really meet the design."""

import re
import unittest

from dccalc import products
from dccalc.core.electrical import SCOPE_FANS
from dccalc.design import PRODUCT_GROUPS, design

SITE = dict(racks=40, kw_per_rack=10.0, method="2N", altitude_m=300.0, ups_scope=SCOPE_FANS)


def names(d, cat):
    return [f"{p.brand} {p.model}" for p in products.suggest(d)[cat]]


class ProductTests(unittest.TestCase):
    def test_every_entry_has_a_source(self):
        for std in ("IEC", "NEC"):
            for site in (SITE, {}, dict(racks=60, kw_per_rack=30.0), dict(racks=2, kw_per_rack=2.0, method="N"),
                         dict(racks=400, kw_per_rack=8.0)):
                got = products.suggest(design(site, None, std))
                self.assertEqual(set(got), set(PRODUCT_GROUPS))
                for p in sum(got.values(), []):
                    self.assertRegex(p.url, r"^https://\S+$")
                    self.assertTrue(p.brand and p.model and p.rating)

    def test_battery_power_interpolation(self):
        t, w = (5, 10, 15), (729.9, 544.9, 431.5)
        self.assertEqual(round(products.block_power(t, w, 10), 1), 544.9)
        self.assertTrue(431.5 < products.block_power(t, w, 12) < 544.9)
        self.assertIsNone(products.block_power(t, w, 4))
        self.assertIsNone(products.block_power(t, w, 16))

    def test_batteries_meet_watts_per_cell(self):
        # 40-rack site needs 537 W/cell for 10 min: 12HX400 (478.5) and HRL12390W (476.8) are too small
        got = products.suggest(design(SITE))["battery"]
        self.assertEqual([p.model for p in got], ["HRL12540W", "DataSafe 12HX505"])  # 12HX450+ has 1 % reserve only
        for p in got:
            have, need = (float(x) for x in re.findall(r"([\d.]+) W/cell", p.rating))
            self.assertGreaterEqual(have, need)

    def test_generators_meet_needed_power(self):
        # 828 kWe per set: C1100D5B (823 kWe continuous) is just too small
        d = design(SITE, {"generator": "1"})
        self.assertIn("Cummins C1400D5", names(d, "generator"))
        # 4 sets per side, 207 kWe each: no data-centre rating at this size, so the text must ask for a letter
        got = products.suggest(design(SITE, {"generator": "4"}))["generator"]
        self.assertIn("C400D5", [p.model for p in got])
        self.assertNotIn("P275-5", [p.model for p in got])  # 200 kWe prime
        self.assertTrue(all("unlimited-hours" in p.note for p in got))

    def test_cooling_units_meet_airflow(self):
        d = design(SITE)
        self.assertIn("Vertiv Liebert PCW PH201", names(d, "cooling"))
        kw, flow = products._duty(d)
        for _b, model, row, q, air, _u in products.COOLERS:
            if any(model in n for n in names(d, "cooling")):
                self.assertTrue(not row and q >= kw and air >= flow)

    def test_ups_modules_match_size_and_standard(self):
        d = design(SITE, {"ups": "100"})
        self.assertIn("Huawei UPS5000-H", names(d, "ups"))
        n = names(design(SITE, {"ups": "100"}, "NEC"), "ups")
        self.assertEqual(n, ["Huawei UPS5000-H (480 V)", "ABB Conceptpower DPA 500 UL"])

    def test_products_reach_the_report(self):
        text = design(SITE).summary().to_text()
        self.assertIn("EXAMPLE PRODUCTS FOR THE SELECTED OPTIONS", text)
        self.assertIn(products.DISCLAIMER[:40], text)
        self.assertIn("Battery: EnerSys DataSafe 12HX505", text)
        # nothing in the list has 200 kVA modules for 480 V: say so instead of suggesting a wrong unit
        self.assertIn("UPS: " + products.NONE_FOUND, design(SITE, None, "NEC").summary().to_text())


class PickedProductTests(unittest.TestCase):
    def pick(self, cat, key, site=SITE, std="IEC", **choices):
        return design(site, {**choices, f"product:{cat}": key}, std)

    def test_checks_agree_with_the_calculator_for_every_model(self):
        sites = ((SITE, {"generator": "4"}), (SITE, {}), ({}, {}), (dict(racks=60, kw_per_rack=30.0, method="N"), {}),
                 ({}, {"cooling": "in-row DX|25"}), (dict(battery_type="Li-ion NMC"), {"cooling": "in-row|30"}))
        for std in ("IEC", "NEC"):
            for site, ch in sites:
                base = design(site, ch, std)
                for cat in PRODUCT_GROUPS:
                    for m in base.models[cat]:
                        d = self.pick(cat, m.key, site, std, **ch)
                        with self.subTest(std=std, site=site, model=m.key):
                            p = d.products[cat]
                            rows = products.checks(cat, p, d)
                            self.assertTrue(rows)
                            failed = any(s == products.FAIL for _n, _t, s in rows)
                            self.assertEqual(failed, any(m.key in w and "too small" in w for w in d.warnings))
                            if "size" not in p.data:
                                continue
                            n = products._needed(cat, p, d)
                            if cat == "battery":
                                self.assertEqual(d.value("battery", "battery_strings"), n)
                            elif cat == "cooling":
                                v = d.values["cooling"]
                                spare = n if v["redundancy"] == "2N" else v["redundant_units"]
                                self.assertEqual(d.value("cooling", "cool_units"), n + spare)
                            else:
                                g = d.values["generator"]
                                n = max(n, d.card["generator"])
                                spare = n if g["redundancy"] == "2N" else g["units_redundant"]
                                self.assertEqual(d.value("generator", "gen_units"), n + spare)
                                text = next(t for name, t, _s in rows if name.startswith("Loading, "))
                                self.assertAlmostEqual(float(text.split()[0]),
                                                       d.value("generator", "gen_loading_n_pct"), delta=1.0)

    def test_bigger_generator_keeps_the_chosen_number_of_sets(self):
        d = self.pick("generator", "Cummins C400D5", generator="4")
        self.assertEqual((d.value("generator", "gen_units"), d.value("generator", "gen_unit_kva")), (8, 360))
        self.assertIn("PRP (prime) rating", next(b.spec for b in d.results["generator"].bom if "generator set" in b.item))
        # without the product the generic size is back
        self.assertEqual(design(SITE, {"generator": "4"}).value("generator", "gen_unit_kva"), 300)

    def test_picking_a_product_does_not_change_the_offer(self):
        for site, ch in ((SITE, {"generator": "4"}), ({}, {})):
            base = design(site, ch)
            want = {c: [p.key for p in v] for c, v in base.offers.items()}
            for cat in PRODUCT_GROUPS:
                for m in base.models[cat]:
                    got = self.pick(cat, m.key, site, **ch).offers[cat]
                    self.assertEqual([p.key for p in got], want[cat], m.key)

    def test_prime_rating_is_never_a_clean_pass(self):
        d = self.pick("generator", "Cummins C400D5", generator="4")
        states = {n: s for n, _t, s in products.checks("generator", d.products["generator"], d)}
        self.assertEqual(states["Hours limit"], products.CHECK)

    def test_too_small_model_fails(self):
        d = self.pick("generator", "FG Wilson P275-5", generator="4")  # 200 kWe prime, 207 needed
        states = {n: s for n, _t, s in products.checks("generator", d.products["generator"], d)}
        self.assertEqual(states["Sets per side"], products.FAIL)
        self.assertEqual(d.value("generator", "gen_units"), 10)

    def test_battery_runtime_from_the_makers_table(self):
        d = self.pick("battery", "CSB HRL12540W")
        rows = {n: t for n, t, _s in products.checks("battery", d.products["battery"], d)}
        self.assertGreaterEqual(float(rows["Runtime at end of life"].split()[0]), 10)
        self.assertGreater(float(rows["Runtime when new"].split()[0]),
                           float(rows["Runtime at end of life"].split()[0]))

    def test_product_of_another_option_is_removed(self):
        d = self.pick("battery", "Vertiv EnergyCore Li5")  # selected option is VRLA
        self.assertNotIn("battery", d.products)
        self.assertTrue(any("was removed" in w for w in d.warnings))

    def test_picked_product_is_in_the_report(self):
        text = self.pick("generator", "Cummins C1400D5").summary().to_text()
        self.assertIn("SELECTED PRODUCTS AND THEIR CHECKS", text)
        self.assertIn("Cummins C1400D5 [OK] Hours limit", text)


class InRowAndGalaxyTests(unittest.TestCase):
    DX = {"cooling": "in-row DX|25"}

    def test_defaults_still_recommend_chilled_water(self):
        for site in ({}, SITE, dict(racks=20, kw_per_rack=15.0)):
            d = design(site)
            self.assertFalse(d.chosen["cooling"].key.startswith("in-row DX"))
            kinds = {o.key.split("|")[0] for o in d.options["cooling"]}
            self.assertTrue({"in-row", "in-row DX"} <= kinds)

    def test_dx_has_no_chilled_water_plant(self):
        d = design({}, self.DX)
        r = d.results["cooling"]
        self.assertNotIn("chw_ls", r.outputs)
        self.assertNotIn("buffer_m3", r.outputs)
        items = [b.item for b in r.bom]
        self.assertFalse([i for i in items if "hiller" in i or "pump" in i or "tank" in i])
        self.assertEqual(next(b.qty for b in r.bom if b.item == "DX outdoor condensers"), r.value("cool_units"))
        self.assertEqual(d.offers["chiller"], [])
        self.assertIn("Chillers: not needed", d.summary().to_text())
        self.assertTrue(any("no cooling reserve" in w for w in d.warnings))

    def test_dx_and_chilled_water_models_do_not_mix(self):
        dx = {p.model for p in design({}, self.DX).models["cooling"]}
        cw = {p.model for p in design({}, {"cooling": "in-row|30"}).models["cooling"]}
        self.assertTrue({"InRow ACRD301S", "InRow ACRD600P", "InRow ACRD101S"} <= dx | {
            p.model for p in design({}, {"cooling": "in-row DX|10"}).models["cooling"]})
        self.assertTrue({"InRow ACRC301S", "InRow ACRC301H", "InRow ACRC600P", "InRow ACRC331S2B"} <= cw)
        self.assertFalse(dx & cw)

    def test_discontinued_models_are_marked(self):
        d = design({}, {**self.DX, "product:cooling": "Schneider Electric InRow ACRD600P"})
        p = d.products["cooling"]
        self.assertEqual(p.status, "DISCONTINUED since 15 Oct 2026")
        self.assertIn(("Availability", products.CHECK), [(n, s) for n, _t, s in products.checks("cooling", p, d)])
        self.assertIn("InRow ACRD600P [DISCONTINUED since 15 Oct 2026]", d.summary().to_text())
        self.assertEqual(products.Product("a", "b", "", "", True, ends="2999-12-31").status,
                         "TO BE DISCONTINUED on 31 Dec 2999")

    def test_galaxy_cabinet(self):
        for std, end in (("IEC", "IEC"), ("NEC", "UL")):
            d = design(dict(battery_type="Li-ion NMC"), {}, std)
            key = f"Schneider Electric Galaxy Lithium-ion LIBSESMG17{end}"
            self.assertIn(key, [p.key for p in d.models["battery"]])
            self.assertEqual(d.value("battery", "battery_cells"), 136)
            self.assertFalse([w for w in d.warnings if "whole number" in w])
            d = design(dict(battery_type="Li-ion NMC"), {"product:battery": key}, std)
            rows = {n: s for n, _t, s in products.checks("battery", d.products["battery"], d)}
            self.assertEqual((rows["UPS"], rows["Runtime table"]), (products.CHECK, products.CHECK))
        # 184 kW per cabinet for a full discharge
        d = design(dict(racks=40, kw_per_rack=10.0, battery_type="Li-ion NMC", runtime_min=2.0))
        kw = d.value("ups", "battery_load_kw") / (d.values["battery"]["inverter_eff_pct"] / 100)
        self.assertLessEqual(kw / d.value("battery", "battery_strings"), 184)
