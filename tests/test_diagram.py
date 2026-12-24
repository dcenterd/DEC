"""The diagram must show the quantities of the design and stay readable."""

import unittest
import xml.etree.ElementTree as ET

from dccalc.calculators import BY_ID
from dccalc.design import design
from dccalc.diagram import build, from_tabs, to_svg

SITE = dict(racks=40, kw_per_rack=10.0, method="2N")
CASES = [({}, {}), (dict(method="N"), {}), (SITE, {}), ({**SITE, "plant_method": "N+1"}, {}),
         ({**SITE, "plant_method": "N"}, {"cooling": "in-row DX|30"}), ({}, {"cooling": "in-row DX|25"}),
         ({**SITE, "gen_count": 2}, {}), ({**SITE, "gen_count": 4}, {}), ({**SITE, "gen_count": 16}, {}),
         ({**SITE, "gen_count": 9, "plant_method": "N+1"}, {}), (dict(gen_count=16), {}), (dict(rack_types="48 x 7; 12 x 6; 10 x 12.5"), {}),
         (dict(rack_types="48 x 7; 12 x 6; 10 x 12.5; 2 x 3", method="2N"), {}), (dict(liquid_use="Yes", liquid_pct=70.0), {}),
         ({**SITE, "liquid_use": "Yes", "liquid_pct": 75.0}, {}), ({**SITE, "liquid_use": "Yes", "liquid_pct": 75.0}, {"cooling": "in-row DX|30"}),
         (dict(racks=60, kw_per_rack=30.0, buffer_min=0.0), {})]


class DiagramTests(unittest.TestCase):
    def test_layout(self):
        for site, ch in CASES:
            for std in ("IEC", "NEC"):
                with self.subTest(site=site, std=std):
                    dg = build(design(site, ch, std))
                    for b in dg.boxes:
                        self.assertTrue(b.x >= 0 and b.y >= 0 and b.right <= dg.width and b.bottom <= dg.height)
                        self.assertGreaterEqual(b.h, 20 + 15 * len(b.lines))
                    for i, a in enumerate(dg.boxes):
                        for b in dg.boxes[i + 1:]:
                            self.assertFalse(a.x < b.right and b.x < a.right and a.y < b.bottom and b.y < a.bottom,
                                             (a.title, b.title))
                    ET.fromstring(to_svg(dg))

    def test_quantities_2n_with_shared_generators(self):
        d = design({**SITE, "plant_method": "N+1"})
        boxes = {b.title: b.lines for b in build(d).boxes}
        self.assertEqual([t for t in boxes if t.startswith("Generator DP")], ["Generator DP"])
        sets = [t for t in boxes if t[0] == "G" and t[1:].isdigit()]
        self.assertEqual(len(sets), d.value("generator", "gen_units"))
        self.assertEqual(sum("spare" in boxes[t] for t in sets), 1)
        self.assertIn(f"{d.value('ups', 'ups_modules') // 2} × ", boxes["UPS A"][0])
        self.assertIn(f"{d.value('battery', 'battery_strings')} string", boxes["Battery B"][0])
        self.assertIn(f"{d.value('cooling', 'cool_units')} × ", boxes["Room units (CRAH)"][0])

    def test_battery_in_every_mode_and_type(self):
        b, d = BY_ID["battery"], design(SITE)
        for mode in b.fields[0].choices:
            for kind in next(f for f in b.fields if f.key == "chemistry").choices:
                with self.subTest(mode=mode, kind=kind):
                    vals = {**d.values, "battery": {**d.values["battery"], "mode": mode, "chemistry": kind, "strings": 7}}
                    dg = build(from_tabs(vals, {**d.results, "battery": b.run(vals["battery"], "IEC")}))
                    lines = next(x.lines for x in dg.boxes if x.title == "Battery A")
                    self.assertIn(kind, lines)
                    if mode.startswith("Installed"):
                        self.assertIn("7 strings", lines[0])

    def test_boxes_show_the_calculated_values(self):
        d = design(SITE)
        text = {b.title: " ".join(b.lines) for b in build(d).boxes}
        self.assertIn(d.value("cable", "conductor"), text["Main DP A"])
        self.assertIn(f"{d.value('battery', 'battery_kwh_installed'):,.0f} kWh", text["Battery A"])
        self.assertIn("PUE", text["Whole design"])
        other = {**d.values, "cable": {**d.values["cable"], "load_kw": 50.0}}  # the tab used for another circuit
        self.assertFalse(any("UPS feeder" in ln for b in build(from_tabs(other, d.results)).boxes for ln in b.lines))

    def test_panels_follow_the_design_method(self):
        for method, sides in (("N", [""]), ("N+1", [""]), ("2N", [" A", " B"])):
            for count in (2, 4):
                dg = build(design(dict(method=method, gen_count=count)))
                titles = [b.title for b in dg.boxes]
                for dp in ("Generator DP", "Main DP", "UPS output DP", "Rack DP"):
                    self.assertEqual([t for t in titles if t.startswith(dp)], [dp + s for s in sides])
                self.assertEqual(sum(t[0] == "G" and t[1:].isdigit() for t in titles), count)
                y = {b.title: b.y for b in dg.boxes}
                s = sides[0]
                path = ["Utility", "G1", "Generator DP" + s, "Main DP" + s, "UPS" + s, "UPS output DP" + s, "Rack DP" + s, "IT racks"]
                self.assertEqual([y[t] for t in path], sorted(y[t] for t in path))

    def test_dx_has_condensers_and_no_chillers(self):
        titles = [b.title for b in build(design({}, {"cooling": "in-row DX|25"})).boxes]
        self.assertIn("DX condensers", titles)
        self.assertNotIn("Chillers", titles)


if __name__ == "__main__":
    unittest.main()
