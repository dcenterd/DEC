"""Every warning must lead to the fields that solve it."""

import ast
import unittest
from pathlib import Path

from dccalc import hints
from dccalc.calculators import BY_ID, default_values
from dccalc.review import DESIGN_TABS

CORE = Path(hints.__file__).parent / "core"


def text(node) -> str:
    """The fixed parts of a message; numbers become 1."""
    if isinstance(node, ast.Constant):
        return str(node.value)
    if isinstance(node, ast.JoinedStr):
        return "".join(text(v) if isinstance(v, ast.Constant) else "1" for v in node.values)
    if isinstance(node, ast.BinOp):
        return text(node.left) + text(node.right)
    return ""


def warnings_of(func) -> list[str]:
    tree = ast.parse((CORE / (func.__module__.split(".")[-1] + ".py")).read_text(encoding="utf-8"))
    defs = {n.name: n for n in tree.body if isinstance(n, ast.FunctionDef)}
    todo, seen, out = [func.__name__], set(), []
    while todo:
        name = todo.pop()
        if name in seen or name not in defs:
            continue
        seen.add(name)
        for n in ast.walk(defs[name]):
            if not isinstance(n, ast.Call):
                continue
            if isinstance(n.func, ast.Name):
                todo.append(n.func.id)
            elif isinstance(n.func, ast.Attribute) and n.func.attr == "warn" or (
                    isinstance(n.func, ast.IfExp) and getattr(n.func.body, "attr", "") == "warn"):
                out.append(text(n.args[0]))
    return out


class HintTests(unittest.TestCase):
    def test_rules_name_existing_fields(self):
        texts = [f for rules in hints.RULES.values() for _p, f in rules] + list(hints.TIER_FIELDS.values())
        for t in texts:
            for at in hints._split(t):
                self.assertIn(at, hints.ALL_FIELDS)
        for key in hints.PRICES.values():
            self.assertIn(("cost", f"price_{key}"), hints.ALL_FIELDS)

    def test_every_warning_has_fields(self):
        found = 0
        for cid in DESIGN_TABS:
            for w in warnings_of(BY_ID[cid].func):
                if cid == "cost" or "Missing:" in w:
                    continue  # built from lists: see below
                found += 1
                with self.subTest(tab=cid, warning=w):
                    self.assertTrue(hints.fields(cid, w))
        self.assertGreater(found, 35)

    def test_tier_and_prices(self):
        r = BY_ID["cost"].run(default_values(BY_ID["cost"]), "IEC")
        keys = {k for _c, k in hints.fields("cost", r.warnings[0])}
        self.assertIn("price_ups", keys)
        self.assertIn("price_building", keys)
        got = hints.fields("uptime", "Tier III needs … Missing: spare generators, a second power path (A and B).")
        self.assertIn(("generator", "redundancy"), got)
        self.assertIn(("ups", "redundancy"), got)
        self.assertNotIn(("cooling", "redundancy"), got)

    def test_input_errors(self):
        raw = {**default_values(BY_ID["cooling"]), "unit_kw": "0"}
        self.assertEqual(hints.fields("cooling", "IT load, ΔT and unit capacity must be > 0", raw), [("cooling", "unit_kw")])
        raw["unit_kw"] = ""
        label = next(f.label for f in BY_ID["cooling"].fields if f.key == "unit_kw")
        self.assertEqual(hints.fields("cooling", f"'{label}' is blank: enter a number.", raw), [("cooling", "unit_kw")])


if __name__ == "__main__":
    unittest.main()
