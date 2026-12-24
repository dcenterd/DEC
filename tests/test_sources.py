"""Update sources: every answer of a site must be reported for what it is."""

import io
import tempfile
import unittest
import urllib.error
from pathlib import Path
from unittest import mock

from dccalc import products, sources
from dccalc.design import design

P = products.Product("Schneider Electric", "InRow X", "", "https://maker.example/manual.pdf", True, part="ACRX1")
SHEET = sources.DATASHEET.format(part="ACRX1")


class Answer(io.BytesIO):
    headers: dict = {}


def site(pages):
    def opener(req, timeout=0):
        got = pages[req.full_url]
        if isinstance(got, int):
            raise urllib.error.HTTPError(req.full_url, got, "x", {}, None)
        if isinstance(got, Exception):
            raise got
        return Answer(got)
    return opener


class SourceTests(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.path = Path(self.dir.name) / "s.json"
        self.addCleanup(self.dir.cleanup)
        self.addCleanup(products.UPDATED_ENDS.clear)

    def run_update(self, manual, sheet=b"%PDF-1", text="ACRX1\nAir flow    3200 ft"):
        with mock.patch.object(sources, "_pdf_text", return_value=text):
            return sources.update([P], site({P.url: manual, SHEET: sheet}), self.path)

    def test_ok_then_changed(self):
        run = self.run_update(b"%PDF-1 one")
        self.assertEqual({r["state"] for r in run.values()}, {sources.OK})
        run = self.run_update(b"%PDF-1 two", text="ACRX1\nDiscontinued on: Jul 20, 2026\nAir flow    3300 ft")
        self.assertEqual(run[P.url]["state"], sources.CHANGED)
        self.assertIn("2026-07-20", run[SHEET]["text"])
        self.assertIn("3300", run[SHEET]["text"])
        sources.apply(sources.load(self.path))
        self.assertEqual(products.UPDATED_ENDS, {"ACRX1": "2026-07-20"})

    def test_no_answer_is_not_a_fault_and_keeps_what_was_known(self):
        self.run_update(b"%PDF-1 one", text="ACRX1\nDiscontinued on: Jul 20, 2026")
        for bad in (403, urllib.error.URLError("offline"), TimeoutError()):
            run = self.run_update(bad, bad)
            self.assertEqual({r["state"] for r in run.values()}, {sources.UNKNOWN})
            sources.apply(sources.load(self.path))
            self.assertEqual(products.UPDATED_ENDS, {"ACRX1": "2026-07-20"})
        self.assertEqual(self.run_update(b"%PDF-1 two")[P.url]["state"], sources.CHANGED)  # compared with the first one

    def test_missing_page(self):
        run = self.run_update(404)
        self.assertEqual(sources.result_for(P, run)["state"], sources.BROKEN)

    def test_datasheet_missing_is_not_a_missing_product(self):
        world = SHEET.replace("/us/en/", "/ww/en/")
        with mock.patch.object(sources, "_pdf_text", return_value="ACRX1"):
            run = sources.update([P], site({P.url: b"%PDF-1", SHEET: 404, world: 404}), self.path)
            self.assertEqual(sources.result_for(P, run)["state"], sources.UNKNOWN)
            run = sources.update([P], site({P.url: b"%PDF-1", SHEET: 404, world: b"%PDF-1"}), self.path)
            self.assertEqual(sources.result_for(P, run)["state"], sources.OK)

    def test_wrong_or_unreadable_datasheet(self):
        self.assertEqual(self.run_update(b"%PDF-1", text="other part")[SHEET]["state"], sources.UNKNOWN)
        self.assertEqual(self.run_update(b"%PDF-1", sheet=b"<html>")[SHEET]["state"], sources.UNKNOWN)

    def test_new_end_of_sale_date_reaches_the_offer(self):
        products.UPDATED_ENDS["ACRC301S"] = "2020-01-02"
        d = design({}, {"cooling": "in-row|30"})
        self.assertEqual(next(p for p in d.models["cooling"] if p.part == "ACRC301S").status, "DISCONTINUED since 2 Jan 2020")


if __name__ == "__main__":
    unittest.main()
