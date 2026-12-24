"""Design check: which values are in the tabs, where each comes from, and what still needs attention."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from . import hints
from .calculators import BY_ID, CHAIN, LINKED, LINKS, REQUIRED, Field, link_round
from .core.report import Result, fmt

DESIGN_TABS = [c for c in CHAIN if c != "psychro"]  # RH / dew point is a stand-alone tool
HEADLINE = {"load": ("it_kw", "racks", "area_m2")}  # results shown for a tab without remarks; others: the first three

# where a value comes from
USER, WIZARD, AUTO, EXAMPLE, STANDARD, BLANK = (
    "Entered by you", "Design wizard", "From another tab", "Example value: confirm", "Standard value", "Blank (optional)")
CONFIRMED, TYPED_OVER, ASSUMED = "Confirmed by you", "Typed over the link", "Assumed by the wizard: confirm"
TO_CONFIRM = (EXAMPLE, ASSUMED)
ERROR, WARN, INFO, OK = "error", "warn", "info", "ok"

# required fields that the design wizard asks for, so a finished wizard design has them confirmed
ASKED = {("load", "racks"), ("load", "kw_per_rack"), ("ups", "redundancy"), ("battery", "autonomy_min"),
         ("cooling", "redundancy"), ("cooling", "altitude_m"), ("generator", "redundancy"), ("generator", "altitude_m"),
         ("generator", "ambient_c"), ("generator", "runtime_h"), ("transformer", "redundancy"), ("transformer", "primary_kv"),
         ("fire", "agent"), ("fire", "room_h"), ("energy", "location")}


@dataclass
class Value:
    calc: str
    field: Field
    text: str
    source: str
    required: bool


@dataclass
class Check:
    level: str
    calc: str
    text: str
    fields: list[tuple[str, str]] = field(default_factory=list)  # (tab, field) that solve it, most important first
    rule: str = ""  # recognises the same remark after a recalculation; empty: it is about the field itself


@dataclass
class Review:
    values: list[Value] = field(default_factory=list)
    checks: list[Check] = field(default_factory=list)

    def count(self, level: str) -> int:
        return sum(c.level == level for c in self.checks)

    @property
    def to_confirm(self) -> list[Value]:
        return [v for v in self.values if v.required and v.source in TO_CONFIRM]

    def verdict(self) -> tuple[str, str]:
        errors, warns, open_ = self.count(ERROR), self.count(WARN), len(self.to_confirm)
        confirm = f"{open_} required value{'s are' if open_ != 1 else ' is'} not confirmed yet"
        if errors:
            return ERROR, f"Not complete: {errors} tab{'s' if errors != 1 else ''} cannot be calculated"
        if warns:
            return WARN, f"{warns} point{'s' if warns != 1 else ''} to check" + (f", and {confirm}" if open_ else "")
        if open_:
            return WARN, f"The calculations pass, but {confirm}"
        return OK, "Design OK: every check passes and all required values are confirmed"


def _number(v: Any) -> float | None:
    try:
        return float(str(v).replace(",", "").strip().rstrip("%"))
    except ValueError:
        return None


def same(a: Any, b: Any) -> bool:
    """Equal as numbers (to the rounding of linked values) or as text; None and "" are both blank."""
    a, b = ("" if v is None else v for v in (a, b))
    if isinstance(a, bool) or isinstance(b, bool):
        return str(a) == str(b)
    x, y = _number(a), _number(b)
    if x is not None and y is not None:
        return link_round(x) == link_round(y)
    return str(a).strip() == str(b).strip()


def review(values: dict[str, dict], results: dict[str, Result], errors: dict[str, str], std: str, *,
           unused: dict[str, set] | None = None, design: Any = None, confirmed: dict | None = None) -> Review:
    """Check the raw tab inputs ``values`` {tab: {field: entry}} with their ``results`` or ``errors``."""
    out, unused, confirmed = Review(), unused or {}, confirmed or {}
    given = design.values if design is not None and design.std == std else {}
    fixed = design.fixed if given else set()
    sources = {t: src for src, targets in LINKS.items() for t in targets}
    for cid in DESIGN_TABS:
        spec = BY_ID[cid]
        for f in spec.fields:
            if f.key in unused.get(cid, ()):
                continue
            at, cur = (cid, f.key), values[cid][f.key]
            cur = "" if cur is None else cur
            blank = str(cur).strip() == ""
            by_wizard = f.key in given.get(cid, {}) and same(cur, given[cid][f.key])
            example = same(cur, f.default_for(std))
            required = f.key in REQUIRED.get(cid, ())
            if blank:
                source = BLANK
            elif at in LINKED:
                source = AUTO
                src, key = sources[at]
                expected = results[src].links.get(key) if src in results and not errors.get(src) else None
                if expected is not None and f.kind == "int":
                    expected = int(expected)
                if expected is not None and not same(cur, expected):
                    source = WIZARD if at in fixed and by_wizard else TYPED_OVER
                    if source == TYPED_OVER:
                        out.checks.append(Check(WARN, cid, f"{f.label} is {cur} {f.unit}".rstrip() + f", but the {BY_ID[src].title} tab gives "
                                                f"{fmt(expected)} {f.unit}".rstrip() + ". To use that value, clear the field and press Run full design.", [at]))
            elif confirmed.get(at) is not None and same(cur, confirmed[at]):
                source = CONFIRMED
            elif by_wizard and at in ASKED:
                source = WIZARD
            elif by_wizard and not example:
                source = ASSUMED if required else WIZARD
            elif example:
                source = EXAMPLE if required else STANDARD
            else:
                source = USER
            text = ("Yes" if str(cur) in ("True", "1") else "No") if f.kind == "bool" else str(cur)
            out.values.append(Value(cid, f, text, source, required))
        if errors.get(cid):
            out.checks.append(Check(ERROR, cid, f"Cannot be calculated: {errors[cid]}",
                                    hints.fields(cid, errors[cid], values[cid]), hints.rule(cid, errors[cid])))
        elif cid in results:
            res = results[cid]
            # missing prices do not make a design wrong
            out.checks += [Check(INFO if cid == "cost" else WARN, cid, w, hints.fields(cid, w), hints.rule(cid, w)) for w in res.warnings]
            if not res.warnings:
                key = [f"{label} {fmt(v)} {unit}".strip() for label, v, unit in
                       [res.outputs[k] for k in HEADLINE.get(cid, list(res.outputs)[:3])]]
                out.checks.append(Check(OK, cid, "; ".join(key)))
        else:
            out.checks.append(Check(ERROR, cid, "Not calculated yet. Press Run full design."))
    power = values.get("power")
    if power and not all(same(power[f.key], f.default_for(std)) for f in BY_ID["power"].fields):
        out.checks.append(Check(INFO, "power", f"{power['value']} {power['known']} is entered here, but this tab is only a converter: it is "
                                "not part of the design. The design load comes from the racks in the IT Load tab.", [("power", "value")]))
    order = (ERROR, WARN, INFO, OK)
    out.checks.sort(key=lambda c: order.index(c.level))
    return out
