"""Design check behind the Result tab."""

import unittest

from dccalc import review as rv
from dccalc.calculators import BY_ID, CHAIN, LINKED, LINKS, REQUIRED, default_values, link_round
from dccalc.design import design


def tabs(changes=None, std="IEC", user_links=()):
    """Tab entries and results after a full run with auto-link."""
    vals = {c: {**default_values(BY_ID[c], std), **(changes or {}).get(c, {})} for c in [*CHAIN, "power"]}
    res, err = {}, {}
    for c in CHAIN:
        try:
            res[c] = BY_ID[c].run(vals[c], std)
        except ValueError as exc:
            err[c] = str(exc)
            continue
        for (src, key), targets in LINKS.items():
            if src == c and key in res[c].links:
                for dst, f in targets:
                    if (dst, f) not in user_links:
                        whole = next(x.kind for x in BY_ID[dst].fields if x.key == f) == "int"
                        vals[dst][f] = int(res[c].links[key]) if whole else link_round(res[c].links[key])
    return vals, res, err, std


def source(r, cid, key):
    return next(v.source for v in r.values if (v.calc, v.field.key) == (cid, key))


class ReviewTests(unittest.TestCase):
    def test_required_fields_exist_and_are_not_linked(self):
        for cid, keys in REQUIRED.items():
            for k in keys:
                self.assertIn(k, [f.key for f in BY_ID[cid].fields])
                self.assertNotIn((cid, k), LINKED)
        self.assertTrue(all(k in REQUIRED[c] for c, k in rv.ASKED))

    def test_example_values_must_be_confirmed(self):
        for std in ("IEC", "NEC"):
            r = rv.review(*tabs(std=std))
            self.assertEqual(len(r.to_confirm), sum(map(len, REQUIRED.values())))
            self.assertFalse([c for c in r.checks if "gives" in c.text])
            self.assertEqual(r.count(rv.ERROR), 0)
            self.assertEqual(r.verdict()[0], rv.WARN)

    def test_entered_and_confirmed(self):
        r = rv.review(*tabs({"load": {"racks": 60}}), confirmed={("load", "kw_per_rack"): "8.0", ("ups", "redundancy"): "2N"})
        self.assertEqual(source(r, "load", "racks"), rv.USER)
        self.assertEqual(source(r, "load", "kw_per_rack"), rv.CONFIRMED)
        self.assertEqual(source(r, "ups", "redundancy"), rv.EXAMPLE)  # confirmed for another value
        self.assertEqual(source(r, "ups", "load_kw"), rv.AUTO)
        self.assertEqual(source(r, "battery", "eodv_cell"), rv.BLANK)
        self.assertEqual(source(r, "ups", "load_pf"), rv.STANDARD)

    def test_typed_over_link_is_reported(self):
        r = rv.review(*tabs({"ups": {"load_kw": 500.0}}, user_links={("ups", "load_kw")}))
        found = [c for c in r.checks if ("ups", "load_kw") in c.fields or ("battery", "load_kw") in c.fields]
        self.assertEqual([(c.calc, c.level) for c in found], [("ups", rv.WARN)])
        self.assertIn("500.0 kW", found[0].text)
        self.assertIn("864 kW", found[0].text)

    def test_error_and_converter_note(self):
        r = rv.review(*tabs({"ups": {"module_kva": 0.0}, "power": {"value": "750"}}))
        self.assertEqual(r.verdict()[0], rv.ERROR)
        self.assertEqual((r.checks[0].calc, r.checks[0].level), ("ups", rv.ERROR))
        self.assertTrue(any(c.calc == "power" and c.level == rv.INFO and "750 kW" in c.text for c in r.checks))

    def test_wizard_design(self):
        d = design({"method": "2N"})
        r = rv.review({**d.values, "power": default_values(BY_ID["power"])}, d.results, {}, "IEC", design=d)
        self.assertFalse([c for c in r.checks if "gives" in c.text])
        left = {(v.calc, v.field.key) for v in r.to_confirm}
        self.assertFalse(left & rv.ASKED)
        self.assertIn(("earthing", "soil_rho"), left)
        everything = {(v.calc, v.field.key): v.text for v in r.to_confirm}
        r = rv.review({**d.values, "power": default_values(BY_ID["power"])}, d.results, {}, "IEC", design=d, confirmed=everything)
        self.assertEqual(r.to_confirm, [])

    def test_all_fine(self):
        r = rv.Review(checks=[rv.Check(rv.OK, "ups", ""), rv.Check(rv.INFO, "cost", "")])
        self.assertEqual(r.verdict()[0], rv.OK)


if __name__ == "__main__":
    unittest.main()
