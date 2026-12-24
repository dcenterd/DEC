"""Design engine: a few questions in, a complete datacenter design with equipment options out.

:func:`design` runs the same calculators as the tabs, in the same order and with the same
links.  At each equipment step (UPS, battery, cooling, generator, transformer, fire agent) it
calculates several candidate configurations, ranks them with the simple rules below and carries
the recommended one, or the one the user picked, to the next step.

The sizes are generic market sizes; :mod:`dccalc.products` lists example products for them.  No prices are used: the ranking favours
little oversizing, few units and healthy loading.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any, Callable

from .calculators import BY_ID, CHAIN, LINKS, MAX_ROUNDS, UPS_LOOP, USER_KEPT, Field, default_values, link_round
from .core.cooling import DX_ROW, UNIT_TYPES, dx_cop, plant_cop
from .core.electrical import LV_BUS, SCOPE_ALL, SCOPE_FANS, SCOPE_LIGHT, UPS_SCOPES, vrla_availability
from .core.misc import AGENTS
from .core.planning import AIR, AIR_FREE, DX, DX_RELIABILITY, LOCATIONS
from .core.electrical import parse_rack_types, rack_text, rack_totals
from .core.report import Result, fmt
from .core.tables import (GENSET_KVA, IEC_TRANSFORMERS_KVA, NEC_TRANSFORMERS_KVA, SQRT3,
                          next_size)
from .products import DISCLAIMER, FAIL, NONE_FOUND, Product, checks, inputs, models, offer, suggest

METHODS = ["N", "N+1", "2N"]
METHOD_NOTE = {
    "N": "Just enough equipment. Any failure or maintenance interrupts the load.",
    "N+1": "One spare unit in each group. One unit can fail or be serviced; the distribution path "
           "is still single.",
    "2N": "Two complete, independent systems. A whole system can be lost without dropping the load.",
}
SAME = "Same as above"
NO_PREF = "No preference"
VRLA, LFP, NMC = "VRLA (lead-acid)", "Li-ion LFP", "Li-ion NMC"
CHILLED, DX_COOLING = "Chilled water", "DX (no chilled water)"
BASIS_LOAD, BASIS_RATING = "Design load", "UPS rating (N modules)"

UPS_MODULE_KVA = [10, 20, 25, 50, 100, 125, 200, 250, 500]
MAX_UPS_MODULES = 12        # capacity modules (N) in one UPS system
FANS_PUMPS_PCT = 5.3        # cooling fans and pumps on UPS, % of IT load (≈ 23 kW at 432 kW)
# Largest airflow per kW of rating: room units 13,100-52,700 m³/h at 204 kW, 45,800 at 173 kW and
# 37,400 at 146 kW; in-row 6,150 m³/h at 46 kW.
AIRFLOW_PER_KW = {"CRAH": 255.0, "in-row": 133.0, "in-row DX": 200.0}  # DX: 6,800 m³/h at 34 kW (ACRD600)
COOLING_UNITS = [("in-row", kw) for kw in (15, 30, 60)] + [("CRAH", kw) for kw in (30, 50, 80, 100, 150, 200)] + [
    ("in-row DX", kw) for kw in (10, 25, 30)]
ROOM_UNIT, ROW_UNIT, DX_UNIT = "CRAH", "in-row", "in-row DX"
UNIT_TYPE = dict(zip((ROOM_UNIT, ROW_UNIT, DX_UNIT), UNIT_TYPES))
VRLA_AH = [40, 65, 100, 150, 200]
LFP_AH = [55, 100]          # 512 V cabinets of 10 × 51.2 V modules
NMC_AH = [67]               # Schneider Galaxy cabinet: 17 modules of 8 cells, 67 Ah, ends at 408 V
NMC_MAX_C = 5.45            # its 184 kW for a full discharge (231 kW is for a partial one only)
MAX_STRINGS = 6             # parallel VRLA strings per system before the option is marked down
LFP_MAX_C = 4.0             # published limits run from 4.1 C to 8.5 C by product: use the low end
MAX_LV_INCOMER_A = 6300
MAX_GENSETS = 16            # largest number of sets that can be entered
SMALL_GENSET_SFC = 0.285    # L/kWh at full load up to 300 kVA (Cummins C250 D5); larger sets 0.25
MAX_BUS_KA = 125.0          # above this the LV bus is split: a 300 mm² cable withstands ≈ 135 kA for 0.1 s
# Large 12 V blocks give less power per Ah at short runtimes (EnerSys 12HX700F: 809 W/cell for
# 10 min, about 0.9 × the per-Ah value of ~100 Ah blocks). Engineering judgement, not a standard.
LARGE_BLOCK_AH, LARGE_BLOCK_FACTOR = 150, 0.9

F = Field
# (group, fields) asked by the wizard; everything else keeps a listed assumption.
QUESTIONS: list[tuple[str, list[Field]]] = [
    ("Rack load", [
        F("racks", "Number of racks", 20, kind="int", help="Racks with IT equipment. For racks with different loads use the button below."),
        F("rows", "Number of rack rows (blank = auto)", None, kind="optfloat",
          help="Rows the racks stand in, for example 2 or 4. The racks are spread evenly over them. Blank: rows of up to 10 racks."),
        F("kw_per_rack", "Load per rack", 5.0, "kW", help="Design power of one rack (real power, kW)."),
        F("rack_types", "Racks with different kW", "", kind="racktypes",
          help="One line per rack type, for example 48 racks of 7 kW and 12 racks of 6 kW."),
        F("diversity", "Diversity factor", 0.9,
          help="Share of the racks' design load drawn at the same time, 0.8-1.0. Use 1.0 to be conservative."),
        F("growth_pct", "Growth margin", 20.0, "%", help="Added to the IT load for future growth.")]),
    ("Design method", [
        F("method", "Redundancy", "N+1", kind="choice", choices=METHODS,
          help="N: no spare. N+1: one spare unit per group. 2N: two complete systems."),
        F("plant_method", "Generators & cooling", SAME, kind="choice", choices=[SAME, "N", "N+1"],
          help="Many 2N sites use 2N for UPS and transformers but N+1 for generators and cooling.")]),
    ("UPS & battery", [
        F("ups_scope", "Loads on UPS & battery", SCOPE_LIGHT, kind="choice", choices=UPS_SCOPES,
          help="What keeps running on the battery until the generators start. IT only: smallest battery. IT + lighting: cooling "
               "stays on the grid and generators. IT + fans & pumps: advised above about 4 kW per rack. All loads: also the compressors, lighting and other "
               "loads; needs a much larger UPS and battery."),
        F("runtime_min", "UPS runtime", 10.0, "min",
          help="Time the battery must carry the load at end of battery life. 5-15 min is usual with generators."),
        F("battery_basis", "Runtime calculated at", BASIS_LOAD, kind="choice", choices=[BASIS_LOAD, BASIS_RATING],
          help="Design load: your racks incl. growth. UPS rating: the full UPS capacity, so a larger battery "
               "that still gives the runtime when the UPS is filled up."),
        F("battery_type", "Battery type", NO_PREF, kind="choice", choices=[NO_PREF, VRLA, LFP, NMC],
          help="No preference: the engine decides. VRLA: lower purchase cost, heavier, shorter life. Li-ion LFP: smaller, longer life, "
               "stricter fire rules. Li-ion NMC: used here for the Schneider Galaxy cabinet, for Galaxy UPSs (its manual gives 3.8 V per cell, not the chemistry).")]),
    ("Site", [
        F("altitude_m", "Altitude", 0.0, "m", help="Derates the generators and raises the cooling airflow; corrects the fire agent. "
                                                   "Check the cooling units' own altitude derating."),
        F("ambient_c", "Max outdoor temperature", 40.0, "°C", help="Derates the generators above 40 °C."),
        F("room_h", "Room height", 3.5, "m", help="Raised floor to ceiling. Sets the fire-protection volume."),
        F("room_l", "Available room length (blank = any)", None, "m", kind="optfloat",
          help="Give length and width to check that the racks fit in an existing room."),
        F("room_w", "Available room width (blank = any)", None, "m", kind="optfloat",
          help="Give length and width to check that the racks fit in an existing room."),
        F("location", "Climate for yearly PUE", "Frankfurt", kind="choice", choices=LOCATIONS[:-1], nec="Washington DC (Ashburn)",
          help="Nearest listed city, for the yearly PUE and free cooling. It does not change the equipment size: that follows "
               "from the maximum outdoor temperature. Own climate values can be entered in the PUE/Water tab."),
        F("primary_kv", "Utility supply voltage", 11.0, "kV", nec=13.8, help="Transformer primary voltage.")]),
    ("Diesel & cooling", [
        F("gen_count", "Number of diesel generators (blank = auto)", None, kind="optfloat",
          help="Sets installed on the whole site, spare included, for example 2 or 4. N+1: one of them is the spare. "
               "2N: half on each side, so an even number. The set size follows from the number."),
        F("fuel_h", "Generator fuel autonomy", 48.0, "h", help="Hours at full load without a fuel delivery."),
        F("cool_type", "Room cooling", NO_PREF, kind="choice", choices=[NO_PREF, CHILLED, DX_COOLING],
          help="Chilled water: room or in-row units with chillers, pumps and a buffer tank. DX: units with their own "
               "compressor and outdoor condenser. No preference: the engine decides."),
        F("liquid_use", "Liquid cooling is used", "No", kind="yesno",
          help="Tick it if the servers are liquid-cooled (direct-to-chip). The room cooling above still takes the rest of the heat, "
               "so liquid cooling can be combined with chilled water or DX."),
        F("liquid_pct", "IT heat taken by liquid cooling", 75.0, "%",
          help="Used only if liquid cooling is ticked. Direct-to-chip cooling with CDUs typically takes 70-80 % of the server heat; the rest "
               "still needs air cooling. Usual above about 30 kW per rack."),
        F("free_cooling", "Free cooling in the chillers", "No", kind="choice", choices=["No", "Yes"],
          help="Yes: chillers with free-cooling coils, which need no compressor in cold weather. Affects the yearly PUE and cost only."),
        F("cop", "Cooling plant COP (blank = auto)", None, kind="optfloat",
          help="Cooling kW per electrical kW, including fans and pumps. Blank: air-cooled chillers at your "
               "maximum outdoor temperature (2.65 at 40 °C)."),
        F("buffer_min", "Chilled-water buffer", 10.0, "min",
          help="Tank that cools while the chillers restart: 10-15 min typical, 4-5 min quick-start. 0 = none.")]),
]
QUESTION_FIELDS = [f for _g, fs in QUESTIONS for f in fs]

CATEGORIES = {"ups": "UPS", "battery": "Battery", "cooling": "Cooling", "generator": "Diesel generators",
              "transformer": "Transformers", "fire": "Fire suppression"}
PRODUCT_GROUPS = {"ups": "UPS", "battery": "Battery", "cooling": "Cooling units", "chiller": "Chillers",
                  "generator": "Diesel generators", "transformer": "Transformers", "fire": "Fire suppression"}


def default_answers(std: str = "IEC") -> dict:
    return {f.key: f.default_for(std) for f in QUESTION_FIELDS}


@dataclass
class Option:
    """One candidate for an equipment category."""
    key: str                          # stable identity, used to remember the user's pick
    label: str                        # "3 × 50 kVA modules"
    facts: list[tuple[str, str]]      # short comparison values
    score: float                      # lower is better
    reason: str = ""
    inputs: dict = field(default_factory=dict)  # calculator inputs that give this option
    recommended: bool = False


@dataclass
class Design:
    std: str
    answers: dict
    values: dict[str, dict]           # inputs of every calculator tab
    fixed: set[tuple[str, str]]       # linked inputs the design sets itself (links must not overwrite)
    results: dict[str, Result]
    options: dict[str, list[Option]]
    chosen: dict[str, Option]
    warnings: list[str]
    assumptions: list[str]
    card: dict[str, int]              # units of the selected option (per side, without spares)
    products: dict[str, Product]      # real products the user picked
    models: dict[str, list[Product]]  # every listed model that can be checked
    offers: dict[str, list[Product]]  # those that meet the selected option, best first

    def value(self, calc: str, key: str) -> Any:
        return self.results[calc].value(key)

    def summary(self) -> Result:
        return _summary(self)


# ===========================================================================
def _validate(a: dict) -> None:
    for key, name in (("racks", "Number of racks"), ("kw_per_rack", "Load per rack"),
                      ("runtime_min", "UPS runtime"), ("room_h", "Room height"),
                      ("fuel_h", "Fuel autonomy"), ("primary_kv", "Utility voltage")):
        if not a[key] or a[key] <= 0:
            raise ValueError(f"{name} must be greater than 0.")
    if not 0 < a["diversity"] <= 1:
        raise ValueError("Diversity factor must be between 0 and 1.")
    if a["cop"] is not None and a["cop"] <= 0:
        raise ValueError("COP must be greater than 0, or blank.")
    if a["buffer_min"] < 0:
        raise ValueError("Chilled-water buffer time cannot be negative.")
    if a["growth_pct"] < 0:
        raise ValueError("Growth margin cannot be negative.")
    if not 0 <= a["liquid_pct"] <= 95:
        raise ValueError("Heat taken by liquid cooling must be between 0 and 95 %.")
    if a["liquid_use"] == "Yes" and not a["liquid_pct"]:
        raise ValueError("Liquid cooling is ticked: enter the share of the IT heat it takes, or untick it.")
    if a["ups_scope"] not in UPS_SCOPES:
        raise ValueError(f"Unknown choice of loads on the UPS '{a['ups_scope']}'.")
    if a["location"] not in LOCATIONS[:-1]:
        raise ValueError(f"Unknown climate '{a['location']}'.")
    if a["method"] not in METHODS:
        raise ValueError(f"Unknown design method '{a['method']}'.")
    if bool(a["room_l"]) != bool(a["room_w"]):
        raise ValueError("Give both room length and width, or leave both blank.")
    if a["room_l"] and min(a["room_l"], a["room_w"]) <= 0:
        raise ValueError("Room length and width must be greater than 0.")


class GeneratorCountError(ValueError):
    """The number of generators asked for does not suit the design method or the load."""


class _Builder:
    def __init__(self, answers: dict, choices: dict, std: str, user: dict | None = None):
        self.a, self.choices, self.std = answers, choices, std
        self.answers = answers  # same name as in Design, for the product checks
        self.values = {cid: default_values(BY_ID[cid], std) for cid in CHAIN}
        for (cid, key), val in (user or {}).items():
            if (cid, key) in USER_KEPT:
                self.values[cid][key] = val
        self.fixed: set[tuple[str, str]] = set()
        self.results: dict[str, Result] = {}
        self.options: dict[str, list[Option]] = {}
        self.chosen: dict[str, Option] = {}
        self.warnings: list[str] = []
        self.assumptions: list[str] = []
        self.method = answers["method"]
        self.card: dict[str, int] = {}
        self.products: dict[str, Product] = {}
        self.models: dict[str, list[Product]] = {}
        self.offers: dict[str, list[Product]] = {}
        self.plant = self.method if answers["plant_method"] == SAME else answers["plant_method"]

    # ------------------------------------------------------------ helpers
    def fix(self, cid: str, **vals: Any) -> None:
        for k, v in vals.items():
            self.values[cid][k] = v
            self.fixed.add((cid, k))

    def trial(self, cid: str, **vals: Any) -> Result:
        return BY_ID[cid].run({**self.values[cid], **vals}, self.std)

    def commit(self, cid: str) -> Result:
        """Run a calculator and pass its results on, exactly as auto-link does in the tabs."""
        res = self.results[cid] = BY_ID[cid].run(self.values[cid], self.std)
        for key, val in res.links.items():
            for dst, fkey in LINKS.get((cid, key), []):
                if dst in self.values and (dst, fkey) not in self.fixed:
                    kind = next(f.kind for f in BY_ID[dst].fields if f.key == fkey)
                    self.values[dst][fkey] = int(val) if kind == "int" else link_round(val)
        return res

    def offer(self, cat: str, opts: list[Option], keep: int = 4,
              prefer: Callable[[Option], bool] | None = None) -> Option:
        """Rank the options, keep the best few and select the user's pick or the best one."""
        opts.sort(key=lambda o: o.score)
        best = next((o for o in opts if prefer and prefer(o)), opts[0])
        best.recommended = True
        pick = next((o for o in opts if o.key == self.choices.get(cat)), best)
        shown = [best] + [o for o in opts if o is not best][:keep - 1]
        if pick not in shown:
            shown.append(pick)
        self.options[cat], self.chosen[cat] = shown, pick
        self.values[cat].update(pick.inputs)
        return pick

    def value(self, calc: str, key: str) -> Any:
        return self.results[calc].value(key)

    def product(self, cat: str, cid: str | None = None) -> Result:
        """Calculate with the published rating of the product the user picked, if any."""
        cid = cid or cat
        key = self.choices.get(f"product:{cat}")
        self.models[cat] = models(cat, self)
        self.offers[cat] = offer(cat, self.models[cat], self)
        p = next((p for p in self.models[cat] if p.key == key), None) if key else None
        if key and p is None:
            self.warnings.append(f"{PRODUCT_GROUPS[cat]}: {key} does not belong to the selected option and was removed.")
        if p:
            self.products[cat] = p
            self.warnings += [f"{PRODUCT_GROUPS[cat]}: {key} is too small. {n}: {t}."
                              for n, t, state in checks(cat, p, self) if state == FAIL]
            vals = inputs(cat, p, self)
            if vals:
                self.values[cid].update(vals)
                return self.commit(cid)
        return self.results[cid]

    # ------------------------------------------------------------ steps
    def load(self) -> None:
        a = self.a
        self.values["load"].update(racks=a["racks"], kw_per_rack=a["kw_per_rack"], rack_types=a["rack_types"],
                                   diversity=a["diversity"], growth_pct=a["growth_pct"], rows=a["rows"])
        res = self.trial("load")
        if a["room_l"]:
            long, short = max(a["room_l"], a["room_w"]), min(a["room_l"], a["room_w"])

            def fits(r: Result) -> bool:
                hall = sorted((r.links["hall_l_m"], r.links["hall_w_m"]))
                return hall[0] <= short and hall[1] <= long and r.value("area_m2") <= long * short
            default = self.values["load"]["racks_per_row"]
            for per_row in [default] if a["rows"] else sorted(range(2, 31), key=lambda n: abs(n - default)):
                if fits(self.trial("load", racks_per_row=per_row)):
                    self.values["load"]["racks_per_row"] = per_row
                    self.assumptions.append(f"{a['rows']:g} rows of racks, which fit the available room." if a["rows"] else
                                            f"Rows of up to {per_row} racks, which fit the available room.")
                    break
            else:
                self.warnings.append(
                    ("With this number of rows: " if a["rows"] else "") + f"The racks do not fit in {fmt(long)} × {fmt(short)} m: about "
                    f"{fmt(res.value('area_m2'))} m² is needed with aisles and support space, "
                    f"{fmt(long * short)} m² is available.")
            self.fix("fire", room_l=long, room_w=short)
            self.fix("earthing", ws_len_m=long, ws_wid_m=short)
            for cid in ("cooling", "lighting"):
                self.fix(cid, area_m2=round(long * short, 2))
        res = self.commit("load")
        e = self.values["earthing"]
        k = math.sqrt(100 / self.values["load"]["whitespace_pct"])
        e["bldg_len_m"], e["bldg_wid_m"] = (float(math.ceil(e[x] * k)) for x in ("ws_len_m", "ws_wid_m"))
        self.assumptions.append(f"Building about twice the white space ({fmt(e['bldg_len_m'])} × "
                                f"{fmt(e['bldg_wid_m'])} m) for the earth ring; soil resistivity "
                                f"{fmt(e['soil_rho'])} Ω·m (measure on site).")

    def ups(self) -> None:
        a = self.a
        if a["ups_scope"] == SCOPE_LIGHT:  # needs only the area, so it is known before the Lighting tab's turn
            self.values["ups"]["lighting_kw"] = link_round(self.trial("lighting").value("lighting_kw"))
        self.values["ups"].update(redundancy=self.method, battery_basis=a["battery_basis"],
                                  scope=a["ups_scope"], mech_ups_pct=FANS_PUMPS_PCT)
        opts = []
        for kva in UPS_MODULE_KVA:
            r = self.trial("ups", module_kva=float(kva))
            req, inst = r.value("ups_required_kva"), r.value("ups_installed_kva")
            n = math.ceil(req / kva)
            if n > MAX_UPS_MODULES:
                continue
            systems = r.value("ups_systems")
            total, loading = r.value("ups_modules"), r.value("ups_loading_pct")
            over = inst * systems / req
            per = total // systems
            opts.append(Option(
                str(kva), (f"{systems} systems × {per} × {kva} kVA" if systems > 1 else f"{total} × {kva} kVA"),
                [("Installed", f"{fmt(inst * systems)} kVA"), ("Normal loading", f"{loading:.0f} %"),
                 ("Modules", str(total))],
                over + 0.05 * total + (0.3 if loading < 25 else 0),
                f"{over:.1f}× the required {fmt(req)} kVA installed, {total} module(s) in total",
                {"module_kva": float(kva)}))
        if not opts:
            raise ValueError(
                f"{fmt(self.results['load'].value('it_kw'))} kW is too large for one UPS system "
                f"(more than {MAX_UPS_MODULES} × {UPS_MODULE_KVA[-1]} kVA). Split the site into "
                "separate power blocks and design each one.")
        self.offer("ups", opts)
        self.commit("ups")
        r = self.product("ups")
        i_max = max(r.value("ups_input_max_a"), r.value("ups_bypass_a"))
        if i_max > MAX_LV_INCOMER_A:
            self.warnings.append(f"UPS input current {fmt(i_max, 0)} A is above the largest LV breaker "
                                 f"({MAX_LV_INCOMER_A} A): split the site into smaller power blocks.")

    def battery(self) -> None:
        t = self.a["runtime_min"]
        b = self.values["battery"]
        b.update(autonomy_min=t)
        avail = vrla_availability(t)
        kinds = {
            VRLA: (VRLA_AH, dict(chemistry=VRLA, dc_bus_v=480.0, block_v=12.0,
                                 rate_availability_pct=avail, max_c_rate=None)),
            LFP: (LFP_AH, dict(chemistry=LFP, dc_bus_v=512.0, block_v=51.2, rate_availability_pct=None,
                               max_c_rate=LFP_MAX_C)),
            NMC: (NMC_AH, dict(chemistry=NMC, dc_bus_v=503.2, block_v=29.6, rate_availability_pct=None,
                               max_c_rate=NMC_MAX_C)),
        }
        opts = []
        for chem, (sizes, base) in kinds.items():
            for ah in sizes:
                inputs = {**base, "block_ah": float(ah)}
                if chem == VRLA and ah >= LARGE_BLOCK_AH:
                    inputs["rate_availability_pct"] = round(avail * LARGE_BLOCK_FACTOR, 1)
                r = self.trial("battery", **inputs)
                strings, kwh, need = (r.value(k) for k in ("battery_strings", "battery_kwh_installed",
                                                           "battery_kwh_needed"))
                sysn = b["systems"]
                name = "VRLA" if chem == VRLA else chem
                # a single string is a single point of failure unless a second system backs it up
                single = strings == 1 and sysn == 1
                many = strings > MAX_STRINGS and chem == VRLA
                opts.append(Option(
                    f"{chem}|{ah}", f"{name}: " + (f"{sysn} systems × " if sysn > 1 else "")
                    + f"{strings} string{'s' if strings > 1 else ''} × {ah} Ah",
                    [("Batteries", f"{r.value('battery_units')} × {fmt(base['block_v'])} V"),
                     ("Installed", f"{fmt(kwh * sysn, 0)} kWh"), ("Cabinets", str(strings * sysn))],
                    kwh / need + 0.15 * strings + (0.6 if single else 0) + (strings - MAX_STRINGS if many else 0),
                    ("one string only, no spare path" if single else f"{strings} parallel string(s) per system")
                    + (f", more than the usual limit of {MAX_STRINGS}" if many else ""), inputs))
        opts.sort(key=lambda o: o.score)
        vr = [o for o in opts if o.inputs["chemistry"] == VRLA]
        li = [o for o in opts if o.inputs["chemistry"] == LFP]
        nmc = [o for o in opts if o.inputs["chemistry"] == NMC]
        want = self.a["battery_type"]
        if want == NO_PREF:
            many = max(1, round(self._strings(vr[0]))) > MAX_STRINGS
            want = LFP if many else VRLA
            why = (f"VRLA would need more than {MAX_STRINGS} parallel strings per system" if many
                   else "VRLA is enough here at a lower purchase cost; Li-ion saves space and lasts longer")
        else:
            why = f"best size for the battery type you chose ({want})"
        best = {LFP: li, NMC: nmc}.get(want, vr)[0]
        best.reason = f"{why}; {best.reason}"
        shown = vr[:2] + li[:2] + nmc[:1]
        if self.a["battery_type"] != NO_PREF:  # only the type that was asked for, so a card cannot contradict it
            opts = {LFP: li, NMC: nmc}.get(want, vr)
            shown = opts[:4]
        shown += [o for o in opts if o.key == self.choices.get("battery") and o not in shown]
        self.offer("battery", shown, keep=6, prefer=lambda o: o is best)
        self.card["battery"] = self.commit("battery").value("battery_strings")
        self.product("battery")
        if "battery" in self.products and "size" in self.products["battery"].data:
            self.assumptions.append(f"Battery strings from the maker's power table for {self.products['battery'].key}. "
                                    f"The {b['block_ah']:g} Ah in the Battery tab is the size class of the option, not "
                                    "this block's own Ah: check the ventilation with the real value.")
        elif b["chemistry"] == VRLA:
            self.assumptions.append(f"VRLA gives {b['rate_availability_pct']:g} % of its C10 capacity in {t:g} min to "
                                    "1.75 V/cell. Order by W/cell from the maker's constant-power table, "
                                    "not by Ah alone.")
        elif b["chemistry"] == NMC:
            self.assumptions.append(f"Li-ion NMC discharge limited to {NMC_MAX_C:g} C: the 184 kW full-discharge limit of the "
                                    "17-module Schneider Galaxy cabinet. Its manual gives 3.8 V per cell but does not name the "
                                    "chemistry; it is calculated as NMC at 3.7 V. Use it "
                                    "with a Galaxy V-series UPS and ask Schneider for the runtime at end of life.")
        else:
            self.assumptions.append(f"Li-ion LFP discharge limited to {LFP_MAX_C:g} C (the low end of "
                                    "published UPS products; check the datasheet).")

    def _strings(self, o: Option) -> int:
        return self.trial("battery", **o.inputs).value("battery_strings")

    def _spares(self) -> dict:
        return {"N": ("N+x", 0), "N+1": ("N+x", 1), "2N": ("2N", 1)}[self.plant]

    def cooling(self) -> None:
        a, c = self.a, self.values["cooling"]
        red, spare = self._spares()
        cop = a["cop"] or plant_cop(a["ambient_c"])
        c.update(cop=cop, buffer_min=a["buffer_min"], altitude_m=a["altitude_m"], redundancy=red, redundant_units=spare)
        air_per_rack = a["kw_per_rack"] * (1 - a["liquid_pct"] / 100)
        dense = air_per_rack > 10
        opts = []
        for name, kw in COOLING_UNITS:
            inputs = {"unit_kw": float(kw), "unit_type": UNIT_TYPE[name],
                      "unit_airflow_m3h": kw * AIRFLOW_PER_KW[name]}
            is_dx = name == DX_UNIT
            if is_dx:
                inputs |= {"cop": a["cop"] or dx_cop(a["ambient_c"]), "buffer_min": 0.0}
            r = self.trial("cooling", **inputs)
            eff = r.links["unit_eff_kw"]
            q, total = r.value("cool_kw"), r.value("cool_units")
            over = total * eff / q
            in_row = name != ROOM_UNIT
            fit = in_row == dense
            opts.append(Option(
                f"{name}|{kw}", f"{total} × {kw} kW {name}",
                [("Usable", f"{fmt(total * eff, 0)} kW"), ("Design load", f"{fmt(q, 0)} kW"),
                 ("Loading", f"{q / (total * eff) * 100:.0f} %"),
                 ("Floor space", f"{fmt(r.value('cooling_space_m2'), 0)} m²")],
                over + 0.04 * min(total, 25) + (0 if fit else 1.0 if dense else 0.4)
                + (0.5 * total / a["racks"] if total > a["racks"] else 0)
                + (2.0 if is_dx else 0),  # no cooling reserve after a power loss: offered, not recommended
                f"{over:.1f}× the design load installed; "
                + ("no chillers, pumps or tank, but one outdoor condenser per unit and no cooling reserve" if is_dx else
                 "in-row units suit racks above 10 kW" if in_row and dense else
                 "room units suit racks up to 10 kW" if fit else
                 "works, but in-row units suit racks above 10 kW better" if dense else
                 "close-coupled cooling, more units to maintain"),
                inputs))
        want = a["cool_type"]
        if want != NO_PREF:
            opts = [o for o in opts if (o.inputs["unit_type"] == DX_ROW) == (want == DX_COOLING)]
        pick = self.offer("cooling", opts)
        for kind in (ROW_UNIT, DX_UNIT):  # always show one of each kind; opts is sorted by now
            if not any(o.key.split("|")[0] == kind for o in self.options["cooling"]):
                self.options["cooling"] += [o for o in opts if o.key.split("|")[0] == kind][:1]
        res = self.commit("cooling")
        dx = c["unit_type"] == DX_ROW
        cop = c["cop"]
        total = res.value("cool_units")
        self.card["cooling"] = total // 2 if red == "2N" else total - spare
        self.product("chiller", "cooling")
        res = self.product("cooling")
        if pick.key.startswith("in-row"):
            self.warnings.append(f"In-row units need about {fmt(res.value('cooling_space_m2'), 0)} m² between the "
                                 "racks, which is not in the hall size: the rows get longer.")
            n_units = res.value("cool_units")
            if n_units > a["racks"] / 2:
                self.warnings.append(f"{n_units} in-row units for {a['racks']} racks is not practical. At a 12 K air "
                                     f"temperature rise one unit carries only {fmt(res.links['unit_eff_kw'], 0)} kW. "
                                     "Use a larger air temperature rise if the servers allow it, or "
                                     + ("more liquid cooling." if a["liquid_pct"] else "liquid cooling."))
        else:
            hot = [(n, kw) for n, kw in parse_rack_types(a["rack_types"]) if kw * (1 - a["liquid_pct"] / 100) > 10]
            if hot and not dense:
                self.warnings.append(f"{rack_text(hot)}: above 10 kW of air cooling per rack. The room units are sized for the total "
                                     "load; give these racks in-row units or contained aisles of their own.")
            ld = self.results["load"]
            free = self.values["cooling"]["area_m2"] - ld.links["hall_l_m"] * ld.links["hall_w_m"]
            need = res.value("cooling_space_m2")
            if need > free:
                self.warnings.append(f"The room units need about {fmt(need, 0)} m² with service space, but only "
                                     f"{fmt(max(free, 0), 0)} m² is free beside the racks: plan separate cooling "
                                     "corridors at the row ends.")
        if air_per_rack > 30:
            self.warnings.append(f"{fmt(air_per_rack)} kW of air-cooled heat per rack is above what air cooling normally "
                                 "handles: enter a (larger) share for liquid cooling under \"Diesel & cooling\".")
        if dx:
            if a["ups_scope"] == SCOPE_FANS:
                self.assumptions.append("DX units have no chilled-water pumps, but the UPS is still sized with the fan and pump share.")
            if a["ambient_c"] > 35:
                self.warnings.append(f"DX units: published capacities are for 35 °C outdoor. At {fmt(a['ambient_c'])} °C they "
                                     "are lower: ask for a selection with the matching condenser.")
        self.assumptions.append(f"{'Air-cooled DX units' if dx else 'Air-cooled chilled-water plant'}, COP {fmt(cop)} at {fmt(a['ambient_c'])} °C "
                                + ("(you entered it)" if a["cop"] else "(estimate: replace it with the supplier's value)")
                                + "; 12 K air temperature rise across the racks, about 36 °C return air.")
        n = max(1, res.value("cool_units") // 2 if red == "2N" else res.value("cool_units") - spare)
        self.assumptions.append(f"Each cooling unit must deliver at least {fmt(res.value('airflow_m3h') / n, 0)} m³/h "
                                f"and {fmt(res.value('cool_kw') / n, 0)} kW net sensible with {n} running. Units of the "
                                "same nominal kW differ in airflow: check the datasheet, or add a unit.")
        if a["buffer_min"] and not dx:
            self.assumptions.append(f"The chillers must be back at full capacity within {fmt(a['buffer_min'])} min "
                                    "of a power loss; otherwise use a larger buffer tank.")

    def liquid(self) -> None:
        a, v = self.a, self.values["liquid"]
        use = a["liquid_pct"] > 0
        v.update(use=use, it_share_pct=100.0, ambient_c=a["ambient_c"], redundancy=self.plant)
        if use:
            v["capture_pct"] = a["liquid_pct"]
            q = self.results["load"].value("it_kw") * a["liquid_pct"] / 100
            sizes = (100, 200, 300, 500, 800, 1000, 1500, 2000)
            v["cdu_kw"] = float(min(sizes, key=lambda kw: (math.ceil(q / kw) > 6, math.ceil(q / kw) * kw / q + 0.12 * math.ceil(q / kw))))
        r = self.commit("liquid")
        if use:
            self.assumptions.append(
                f"Liquid cooling takes {fmt(a['liquid_pct'])} % of the heat of every rack: {r.value('cdu_units')} × {fmt(v['cdu_kw'])} kW CDUs, "
                f"{fmt(v['fws_c'])} °C facility water, {fmt(v['dt_k'])} K rise. The servers must accept this water. "
                + {SCOPE_FANS: "The UPS is sized with the fan and pump share, which must also cover the CDU pumps.",
                   SCOPE_ALL: "The CDU pumps and heat rejection are on the UPS."}.get(
                       a["ups_scope"], "The CDU pumps are NOT in the UPS load: choose fans & pumps or all loads on the UPS."))

    def genstep(self) -> None:
        self.commit("genstep")
        self.assumptions.append("Generator load steps: transient reactance 20 % and a largest engine step of 50 % are estimates "
                                "until the maker's data is known.")

    def energy(self) -> None:
        a, v = self.a, self.values["energy"]
        dx = self.values["cooling"]["unit_type"] == DX_ROW
        v.update(location=a["location"], ambient_c=a["ambient_c"], other_kw=self.values["generator"]["other_kw"],
                 system=DX if dx else AIR_FREE if a["free_cooling"] == "Yes" else AIR)
        # the target PUE of the IT Load tab only sets that tab's own estimates: use the calculated value there,
        # and do not check the result against itself
        self.fix("energy", target_pue=0.0)
        self.values["load"]["pue"] = round(self.trial("energy").value("pue_annual"), 2)
        self.commit("load")
        self.commit("energy")

    def uptime(self) -> None:
        if self.values["cooling"]["unit_type"] == DX_ROW:
            self.values["uptime"].update(zip(("cool_mtbf", "cool_mttr"), DX_RELIABILITY))
        self.commit("uptime")

    def cost(self) -> None:
        self.commit("cost")

    def _working_sets(self) -> int | None:
        """Generators needed to carry the load (per side for 2N), from the total number the user entered."""
        total = self.a["gen_count"]
        if total is None:
            return None
        if total != int(total) or not 1 <= total <= MAX_GENSETS:
            raise GeneratorCountError(f"Number of diesel generators: enter a whole number from 1 to {MAX_GENSETS}, or leave it blank.")
        total = int(total)
        if self.plant == "2N" and total % 2:
            raise GeneratorCountError(f"{total} diesel generators cannot be split over the two sides of a 2N plant: "
                                      "enter an even number.")
        if self.plant == "N+1" and total < 2:
            raise GeneratorCountError("N+1 generators need at least 2 sets: one to carry the load and one spare.")
        return total // 2 if self.plant == "2N" else total - 1 if self.plant == "N+1" else total

    def generator(self) -> None:
        a, g = self.a, self.values["generator"]
        red, spare = self._spares()
        it = self.results["load"].value("it_kw")
        other = round(max(5.0, 0.03 * it) + self.results["lighting"].value("lighting_kw"), 1)
        # with all loads on the UPS no motor starts directly on the generators
        motor = 0.0 if a["ups_scope"] == SCOPE_ALL else round(0.3 * self.results["cooling"].value("cooling_elec_kw"), 1)
        g.update(altitude_m=a["altitude_m"], ambient_c=a["ambient_c"], runtime_h=a["fuel_h"], other_kw=other,
                 largest_motor_kw=motor, redundancy=red, units_redundant=spare)
        self.assumptions.append(f"Lighting and auxiliary loads {fmt(other)} kW; "
                                + (f"largest motor {fmt(motor)} kW on a variable-speed drive." if motor else
                                   "all motors are fed by the UPS."))
        req = self.trial("generator").value("gen_required_kva")
        asked = self._working_sets()
        if asked and next_size(req / asked, GENSET_KVA) is None:
            raise GeneratorCountError(
                f"{a['gen_count']:g} diesel generators are too few: each would need {fmt(req / asked, 0)} kVA and the largest "
                f"set is {fmt(GENSET_KVA[-1])} kVA. Enter a larger number, or leave it blank.")
        opts = []
        for n in [asked] if asked else range(1, 9):
            kva = next_size(req / n, GENSET_KVA)
            if not asked and (kva is None or (n > 1 and kva < 100) or math.ceil(req / kva) != n):
                continue
            inputs = {"unit_kva": float(kva), "sfc_l_per_kwh": SMALL_GENSET_SFC if kva <= 300 else 0.25}
            if asked:
                inputs["units_min"] = n
            r = self.trial("generator", **inputs)
            total = r.value("gen_units")
            loading = r.value("gen_running_kva") / (total * kva) * 100
            opts.append(Option(
                str(n), f"{total} × {fmt(kva)} kVA",
                [("Installed", f"{fmt(total * kva)} kVA"), ("Loading", f"{loading:.0f} %, {r.value('gen_loading_n_pct'):.0f} % without spares"),
                 ("Bulk fuel", f"{fmt(r.value('gen_tank_l'), 0)} L")],
                total * kva / req + 0.12 * total + (0.4 if n > 1 and kva < 500 else 0)
                + (0.3 if loading < 30 else 0),
                ("the number of sets you entered: " if asked else "") + f"{n} needed + {total - n} spare"
                + ("; below 30 % load each, needs a load bank"
                                                     if loading < 30 else ""),
                inputs))
        if not opts:
            raise ValueError(f"{fmt(req)} kVA of generators is too large for one plant. Split the site into "
                             "separate power blocks and design each one.")
        self.card["generator"] = int(self.offer("generator", opts).key)
        self.commit("generator")
        self.product("generator")
        self.assumptions.append("Generator kW must be available for unlimited hours at site conditions: get this "
                                "in writing from the manufacturer. Small sets often have a lower rating.")
        if red == "2N":
            self.assumptions.append("The two generator sides are isolated (no tie), each with its own fuel for "
                                    "the full time.")

    def transformer(self) -> None:
        t, nec = self.values["transformer"], self.std == "NEC"
        # growth is already in the IT load
        t.update(primary_kv=self.a["primary_kv"], growth_pct=0.0, redundancy=self.method)

        def z(kva: float) -> float:  # minimum impedance by size (IEC 60076-5 Table 1; typical US values)
            if nec:
                return 4.0 if kva < 750 else 5.75
            return 4.0 if kva <= 630 else 5.0 if kva <= 1250 else 6.0 if kva <= 2500 else 7.0
        req = t["load_kva"] / (t["max_loading_pct"] / 100)
        opts = []
        for n in range(1, 9):
            kva = next_size(req / n, NEC_TRANSFORMERS_KVA if nec else IEC_TRANSFORMERS_KVA)
            if kva is None or (n > 1 and kva < 300) or math.ceil(req / kva) != n:
                continue
            amps = kva * 1000 / (SQRT3 * t["secondary_v"])
            if amps > MAX_LV_INCOMER_A:
                continue
            inputs = {"unit_kva": float(kva), "z_pct": z(kva), "lv_bus": LV_BUS[0]}
            r = self.trial("transformer", **inputs)
            high = r.links["fault_too_high"] or r.value("isc_ka") > MAX_BUS_KA
            split = bool(high) and r.value("tx_installed") > 1
            if split:  # too much for breakers and cables in parallel: one transformer per bus section
                inputs["lv_bus"] = LV_BUS[1]
                r = self.trial("transformer", **inputs)
            total = r.value("tx_installed")
            opts.append(Option(
                str(n), f"{total} × {fmt(kva)} kVA",
                [("Installed", f"{fmt(total * kva)} kVA"), ("Bus fault level", f"{r.value('isc_ka'):.0f} kA"),
                 ("LV current", f"{fmt(amps, 0)} A each")],
                total * kva / req + 0.12 * total + (0.5 if kva > 2500 else 0) + (0.3 if n > 1 and kva < 1000 else 0)
                + (0.4 if split else 0) + (2 if r.links["fault_too_high"] else 0),
                f"{n} needed + {total - n} spare" + ("; very large unit, high fault level" if kva > 2500 else "")
                + ("; needs a split LV bus with open ties, fault level too high in parallel" if split else ""),
                inputs))
        if not opts:
            raise ValueError(f"{fmt(req)} kVA of transformers is too large for one site supply. Split the "
                             "site into separate power blocks and design each one.")
        self.offer("transformer", opts)
        self.commit("transformer")
        self.product("transformer")

    def fire(self) -> None:
        a = self.a
        self.values["fire"].update(room_h=a["room_h"], altitude_m=a["altitude_m"])
        notes = {"HFC-227ea (FM-200)": (1.0, "few cylinders, but banned or phased down in many countries (F-gas)"),
                 "FK-5-1-12 (ex-Novec 1230)": (0.5, "few cylinders; confirm supply and PFAS rules"),
                 "IG-541 (Inergen)": (0.0, "natural gases, no phase-out risk; needs more cylinder space"),
                 "IG-55 (Argonite)": (0.1, "natural gases, no phase-out risk; needs more cylinder space")}
        opts = []
        for agent in AGENTS:
            r = self.trial("fire", agent=agent)
            _lbl, qty, unit = r.outputs["agent_qty"]
            opts.append(Option(agent, agent, [("Agent", f"{fmt(qty, 0)} {unit}"),
                                              ("Cylinders", str(r.value("cylinders"))),
                                              ("Volume", f"{fmt(r.value('protected_volume'), 0)} m³")],
                               notes[agent][0], notes[agent][1], {"agent": agent}))
        self.offer("fire", opts)
        self.commit("fire")
        self.product("fire")
        f = self.values["fire"]
        self.assumptions.append(f"Fire volume includes a {fmt(f['floor_void_h'])} m floor void and a "
                                f"{fmt(f['ceiling_void_h'])} m ceiling void.")

    def build(self) -> Design:
        a = self.a
        self.values["psychro"]["altitude_m"] = self.a["altitude_m"]
        steps = {"load": self.load, "ups": self.ups, "battery": self.battery, "cooling": self.cooling,
                 "generator": self.generator, "transformer": self.transformer, "fire": self.fire,
                 "liquid": self.liquid, "genstep": self.genstep, "energy": self.energy, "uptime": self.uptime, "cost": self.cost}
        for cid in CHAIN:
            if cid in steps:
                steps[cid]()
                continue
            try:
                self.commit(cid)
            except ValueError as exc:  # e.g. no cable fits: report it and keep the rest of the design
                self.warnings.append(f"{BY_ID[cid].title}: {exc}")
        c = self.values["cable"]
        self.assumptions.append(f"UPS feeder route {fmt(c['length_m'])} m.")
        for cid in CHAIN:
            if cid in self.results and cid != "cost":  # prices are entered later, in its tab
                self.warnings += [f"{BY_ID[cid].title}: {w}" for w in self.results[cid].warnings
                                  if not (a["liquid_pct"] and "consider" in w and "liquid cooling" in w)]
        return Design(self.std, self.a, self.values, self.fixed, self.results, self.options,
                      self.chosen, self.warnings, self.assumptions, self.card, self.products,
                      self.models, self.offers)


def design(answers: dict, choices: dict | None = None, std: str = "IEC", user: dict | None = None) -> Design:
    """Design a datacenter. ``choices`` maps a category to the key of the option the user picked.

    ``user`` holds the user's own prices and failure data, {(calculator, field): value} (see USER_KEPT)."""
    a = {**default_answers(std), **answers}
    types = parse_rack_types(a["rack_types"])
    if types:
        a["racks"], total = rack_totals(types)
        a["kw_per_rack"] = total / a["racks"]
        a["rack_types"] = "; ".join(f"{n} x {kw:.10g}" for n, kw in types)
    if a["liquid_use"] != "Yes":
        a["liquid_pct"] = 0.0
    _validate(a)
    loop: dict[str, float] = {}
    for _ in range(MAX_ROUNDS):
        b = _Builder(a, choices or {}, std, user)
        b.values["ups"].update(loop)
        d = b.build()
        new = {k: d.values["ups"][k] for k in UPS_LOOP}
        if a["ups_scope"] != SCOPE_ALL or new == loop:
            break
        loop = new
    return d


COMPARE = [("UPS", "ups"), ("Battery", "battery"), ("Cooling", "cooling"),
           ("Generators", "generator"), ("Transformers", "transformer")]


UPTIME, PUE = "Expected uptime", "Yearly PUE"
COMPARE_ROWS = [name for name, _cat in COMPARE] + [UPTIME, PUE]


def _uptime_text(d: Design) -> str:
    return f"{d.value('uptime', 'availability_pct')} %, about {fmt(d.value('uptime', 'downtime_min'), 0)} min/year down"


def compare_methods(answers: dict, std: str = "IEC", user: dict | None = None) -> dict[str, dict[str, str]]:
    """The recommended equipment for N, N+1 and 2N, for a side-by-side view."""
    out = {}
    for m in METHODS:
        try:
            try:
                d, bad = design({**answers, "method": m}, None, std, user), None
            except GeneratorCountError as exc:  # e.g. 3 sets do not suit 2N: compare the rest with an automatic number
                d, bad = design({**answers, "method": m, "gen_count": None}, None, std, user), str(exc)
            out[m] = {name: d.chosen[cat].label for name, cat in COMPARE}
            out[m] |= {UPTIME: _uptime_text(d), PUE: f"{d.value('energy', 'pue_annual'):.2f}"}
            if bad:
                out[m] |= {"Generators": f"not possible with {answers['gen_count']:g} sets", "error": bad}
        except ValueError as exc:
            out[m] = {name: "—" for name in COMPARE_ROWS} | {"error": str(exc)}
    return out


def racks_label(a: dict) -> str:
    """"48 × 7 kW + 12 × 6 kW" for the answers of a design."""
    return rack_text(parse_rack_types(a["rack_types"]) or [(a["racks"], a["kw_per_rack"])])


def _summary(d: Design) -> Result:
    a = d.answers
    r = Result(f"Design summary: {racks_label(a)}, {a['method']}, "
               f"{fmt(a['runtime_min'])} min", d.std)
    for f in QUESTION_FIELDS:
        if a[f.key] not in (None, ""):
            r.inp(f.label, a[f.key], f.unit)
    r.section("IT load")
    raw = r.step("Rack load", "racks × kW per rack", racks_label(a),
                 a["racks"] * a["kw_per_rack"], "kW")
    r.step("Design IT load", "P = rack load × diversity × (1 + growth)",
           f"{fmt(raw)} × {fmt(a['diversity'])} × (1 + {fmt(a['growth_pct'])}/100)", d.value("load", "it_kw"), "kW")
    r.note(f"{a['method']}: {METHOD_NOTE[a['method']]}")
    for cat, name in CATEGORIES.items():
        r.section(name)
        for o in d.options[cat]:
            marks = [m for m, on in (("SELECTED", o is d.chosen[cat]), ("recommended", o.recommended)) if on]
            r.step(o.label + (f"  [{', '.join(marks)}]" if marks else ""),
                   subst="  |  ".join(f"{k} {v}" for k, v in o.facts))
            r.note(o.reason)
    if d.products:
        r.section("Selected products and their checks")
        for cat, p in d.products.items():
            r.step(f"{PRODUCT_GROUPS[cat]}: {p.label}", subst=p.rating)
            for name, text, state in checks(cat, p, d):
                r.note(f"{p.key} [{state}] {name}: {text}")
            r.note(f"{p.key} source: {p.url}")
    products = suggest(d)
    r.section("Example products for the selected options")
    r.note(DISCLAIMER)
    for cat, name in PRODUCT_GROUPS.items():
        if cat == "chiller" and d.values["cooling"]["unit_type"] == DX_ROW:
            r.note(f"{name}: not needed, DX units have their own compressors.")
            continue
        for p in products[cat]:
            r.note(f"{name}: {p.line()}. [{p.source}] {p.url}")
        if not products[cat]:
            r.note(f"{name}: {NONE_FOUND}")
    r.section("Assumptions")
    for t in d.assumptions:
        r.note(t)
    r.out("it_kw", "Design IT load", d.value("load", "it_kw"), "kW")
    for cat in ("ups", "battery", "cooling", "generator", "transformer"):
        r.out(cat, CATEGORIES[cat], d.chosen[cat].label)
    r.out("area", "White-space area", d.value("load", "area_m2"), "m²")
    r.out("uptime", UPTIME, _uptime_text(d))
    r.out("pue", f"{PUE} ({a['location']})", d.value("energy", "pue_annual"))
    r.out("water", "Cooling water per year", d.value("energy", "water_m3"), "m³")
    r.out("dip", "Generator voltage dip, largest", d.value("genstep", "dip_pct"), "%")
    if d.values["liquid"]["use"]:
        r.out("liquid", "Liquid cooling", f"{d.value('liquid', 'cdu_units')} × {fmt(d.values['liquid']['cdu_kw'])} kW CDU")
    r.out("fuel", "Bulk fuel storage", d.value("generator", "gen_tank_l"), "L")
    r.out("fire", CATEGORIES["fire"], d.chosen["fire"].label)
    for cat, p in d.products.items():
        r.out(f"product_{cat}", f"Product, {PRODUCT_GROUPS[cat].lower()}", p.label)
    if "cable" in d.results:
        r.out("cable", "UPS feeder", d.value("cable", "cable_desc"))
    for w in d.warnings:
        r.warn(w)
    r.general_note("Preliminary design with generic equipment sizes. Options are ranked by oversizing, "
                   "number of units and loading, not by price. Verify with suppliers and a qualified engineer.")
    return r
