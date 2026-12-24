"""Which loads are on the UPS and battery, and liquid cooling / DX choices."""
import unittest

from dccalc.calculators import BY_ID, SCOPE_INPUTS, default_values
from dccalc.core.cooling import DX_ROW
from dccalc.core.electrical import SCOPE_ALL, SCOPE_FANS, SCOPE_IT, SCOPE_LIGHT, UPS_SCOPES
from dccalc.design import CHILLED, DX_COOLING, LFP, NMC, VRLA, design
from dccalc.diagram import build, from_tabs

SITE = dict(racks=40, kw_per_rack=10.0)


class UpsScope(unittest.TestCase):
    def test_tab(self):
        v = {**default_values(BY_ID["ups"]), "load_kw": 100.0, "cooling_kw": 40.0, "liquid_kw": 5.0, "other_kw": 8.0, "lighting_kw": 2.0}
        for scope, kw in ((SCOPE_IT, 100), (SCOPE_LIGHT, 102), (SCOPE_FANS, 105.3), (SCOPE_ALL, 153)):
            r = BY_ID["ups"].run({**v, "scope": scope}, "IEC")
            self.assertAlmostEqual(r.value("battery_load_kw"), kw)

    def test_no_load_counted_twice(self):
        """The site load differs between the choices only by UPS losses, charger and the cooling of those losses."""
        for extra in ({}, {"method": "2N"}, {"liquid_use": "Yes"}, {"cool_type": DX_COOLING}):
            with self.subTest(extra):
                site = {}
                for scope in UPS_SCOPES:
                    d = design({**SITE, **extra, "ups_scope": scope})
                    u, g = d.results["ups"], d.results["generator"]
                    raw = (d.value("load", "it_kw") + d.value("cooling", "cooling_elec_kw")
                           + d.results["liquid"].links["liquid_elec_kw"] + d.values["generator"]["other_kw"])
                    ups_own = u.value("ups_input_kw") - u.value("battery_load_kw")
                    self.assertAlmostEqual(g.value("gen_running_kw"), raw + ups_own, delta=0.1)
                    site[scope] = d.value("battery", "battery_kwh_needed")
                self.assertLess(site[SCOPE_IT], site[SCOPE_FANS])
                self.assertLess(site[SCOPE_FANS], site[SCOPE_ALL])

    def test_all_loads_is_settled(self):
        d = design({**SITE, "ups_scope": SCOPE_ALL, "liquid_use": "Yes"})
        u = d.values["ups"]
        self.assertAlmostEqual(u["cooling_kw"], d.value("cooling", "cooling_elec_kw"), delta=0.006)
        self.assertAlmostEqual(d.value("ups", "battery_load_kw"),
                               d.value("load", "it_kw") + sum(u[k] for k in SCOPE_INPUTS[SCOPE_ALL]), places=6)
        self.assertLess(d.value("cooling", "cooling_gen_kw"), 0.02)


class RowsAndTabDiagram(unittest.TestCase):
    def test_lighting_is_the_default_and_cooling_stays_on_the_grid(self):
        d = design(SITE)
        self.assertAlmostEqual(d.value("ups", "battery_load_kw"), 432 + d.value("lighting", "lighting_kw"), delta=0.006)
        self.assertEqual(d.value("cooling", "cooling_gen_kw"), d.value("cooling", "cooling_elec_kw"))

    def test_rows(self):
        for std in ("IEC", "NEC"):
            for racks, rows, counts in ((20, 2, [10, 10]), (20, 6, [4, 4, 3, 3, 3, 3]), (7, 7, [1] * 7), (5, 1, [5])):
                r = design(dict(racks=racks, rows=float(rows)), std=std).results["load"]
                self.assertEqual(r.value("rows"), rows)
                self.assertEqual(next(c for c in r.charts if c["type"] == "layout")["counts"], counts)
        for bad in (0.0, 2.5, 21.0):
            with self.assertRaises(ValueError):
                design(dict(racks=20, rows=bad))

    def test_diagram_from_tabs(self):
        """The same boxes as the wizard's diagram, and no crash or overlap for combinations only the tabs allow."""
        for site in ({}, {**SITE, "method": "2N"}, {"cool_type": DX_COOLING, "liquid_use": "Yes"}):
            d = design(site)
            self.assertEqual(build(from_tabs(d.values, d.results)).boxes, build(d).boxes)
        base = design({**SITE, "liquid_use": "Yes"})
        for ups in ("N", "N+2", "2N", "2(N+1)"):
            for tx in ("N", "N+1", "2N"):
                for gen in ("N+x", "2N"):
                    vals = {c: dict(v) for c, v in base.values.items()}
                    vals["ups"]["redundancy"], vals["transformer"]["redundancy"], vals["generator"]["redundancy"] = ups, tx, gen
                    res = {c: BY_ID[c].run(vals[c], "IEC") for c in vals}
                    with self.subTest(ups=ups, tx=tx, gen=gen):
                        dg = build(from_tabs(vals, res))
                        for i, a in enumerate(dg.boxes):
                            self.assertFalse(any(ln.startswith("0 ×") for ln in a.lines), a.title)
                            for b in dg.boxes[i + 1:]:
                                self.assertFalse(a.x < b.right and b.x < a.right and a.y < b.bottom and b.y < a.bottom)


class BatteryType(unittest.TestCase):
    def test_type_is_followed_whatever_card_was_picked(self):
        for kind in (VRLA, LFP, NMC):
            for pick in (None, f"{VRLA}|100", f"{LFP}|55", f"{NMC}|67"):
                with self.subTest(kind=kind, pick=pick):
                    d = design({**SITE, "battery_type": kind}, {"battery": pick} if pick else None)
                    self.assertEqual(d.values["battery"]["chemistry"], kind)
                    self.assertEqual({o.inputs["chemistry"] for o in d.options["battery"]}, {kind})
                    self.assertIn(kind, next(b for b in build(d).boxes if b.title == "Battery").lines)
        self.assertEqual(design(SITE, {"battery": f"{NMC}|67"}).values["battery"]["chemistry"], NMC)  # no preference: any card


class CoolingChoice(unittest.TestCase):
    def test_liquid_only_when_ticked(self):
        d = design({**SITE, "liquid_pct": 75.0})
        self.assertFalse(d.values["liquid"]["use"])
        self.assertEqual(d.values["cooling"]["liquid_kw"], 0)
        with self.assertRaises(ValueError):
            design({**SITE, "liquid_use": "Yes", "liquid_pct": 0.0})

    def test_room_cooling_type(self):
        for liquid in ("No", "Yes"):
            for kind, dx in ((DX_COOLING, True), (CHILLED, False)):
                d = design({**SITE, "cool_type": kind, "liquid_use": liquid})
                self.assertEqual(d.values["cooling"]["unit_type"] == DX_ROW, dx)
                self.assertEqual(d.values["liquid"]["use"], liquid == "Yes")
        d = design({**SITE, "cool_type": DX_COOLING}, {"cooling": "CRAH|30"})  # a card of the other type is ignored
        self.assertEqual({o.inputs["unit_type"] for o in d.options["cooling"]}, {DX_ROW})


if __name__ == "__main__":
    unittest.main()
