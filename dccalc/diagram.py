"""End-to-end diagram of a design, top to bottom: utility and generators to the racks, and the cooling chain.

:func:`build` turns a Design into boxes and lines without any GUI.  The design wizard draws them on a
canvas, :func:`to_svg` writes them into the report.
"""

from __future__ import annotations

import html
import textwrap
from dataclasses import dataclass, field
from types import SimpleNamespace

from .core.cooling import DX_ROW, UNIT_TYPES
from .core.electrical import SCOPE_ALL, SCOPE_FANS, SCOPE_LIGHT
from .core.report import fmt
from .design import racks_label

W, GAP, PAD = 204, 28, 16       # box width, gap between columns, margin
ROW = 28                        # gap between rows
GEN_W, GEN_GAP = 58, 8          # one generator
LINE, TITLE = 15, 20            # line heights
CHAR_W = 6.3                    # width of a character, to wrap the text
# kind: (line / border colour, fill)
STYLE = {"power": ("#1f5fbf", "#eaf1fb"), "gen": ("#b45309", "#fff4e5"), "battery": ("#2e7d32", "#e8f5e9"),
         "cool": ("#0e7c86", "#e3f4f5"), "rack": ("#0f2a4a", "#ffffff"), "safety": ("#5f6b7a", "#f3f5f8")}
LEGEND = [("power", "Normal power"), ("gen", "Generator power"), ("battery", "Battery"), ("cool", "Cooling")]


@dataclass
class Box:
    kind: str
    title: str
    lines: list[str]
    x: float
    w: float
    y: float = 0
    h: float = 0

    @property
    def cx(self) -> float:
        return self.x + self.w / 2

    @property
    def cy(self) -> float:
        return self.y + self.h / 2

    @property
    def right(self) -> float:
        return self.x + self.w

    @property
    def bottom(self) -> float:
        return self.y + self.h


@dataclass
class Diagram:
    title: str
    width: float
    height: float = 0
    boxes: list[Box] = field(default_factory=list)
    links: list[tuple[str, list[tuple[float, float]]]] = field(default_factory=list)  # (kind, points), arrow at the end


def _spare(n: int) -> str:
    return f" ({n} spare)" if n > 0 else ""


NEEDED = ("load", "ups", "battery", "cooling", "generator", "transformer", "fire")  # without these there is no diagram


def from_tabs(values: dict[str, dict], results: dict) -> SimpleNamespace:
    """The calculator tabs in the form of a Design, so that :func:`build` can draw values typed there.

    ``values`` and ``results`` must hold every tab in NEEDED, and the liquid tab if it is used."""
    v = values
    answers = {**{k: v["load"][k] for k in ("racks", "kw_per_rack", "rack_types")}, "method": v["ups"]["redundancy"],
               "primary_kv": v["transformer"]["primary_kv"], "fuel_h": v["generator"]["runtime_h"],
               "runtime_min": v["battery"]["autonomy_min"], "buffer_min": v["cooling"]["buffer_min"], "ups_scope": v["ups"]["scope"]}
    kind = dict(zip(UNIT_TYPES, ("CRAH", "in-row", "in-row DX")))[v["cooling"]["unit_type"]]
    return SimpleNamespace(answers=answers, values=v, results=results, products={}, card={"generator": results["generator"].links["n"]},
                           chosen={"cooling": SimpleNamespace(key=kind), "fire": SimpleNamespace(label=v["fire"]["agent"])},
                           value=lambda cid, key: results[cid].value(key))


def build(d) -> Diagram:
    """Boxes and lines for a :class:`dccalc.design.Design`, from the utility at the top to the racks at the bottom.

    The design method decides the distribution panels (DP): one path for N and N+1, two separate paths A and B
    for 2N, drawn as mirror images with the generators in the middle. Every diesel generator is drawn."""
    a, v = d.answers, d.values
    two = d.value("ups", "ups_systems") > 1
    gen_two = v["generator"]["redundancy"] == "2N"     # own generators for each side
    cool_two = v["cooling"]["redundancy"] == "2N"
    sides = ("A", "B") if two else ("",)
    gens = d.value("generator", "gen_units")
    gen_groups = 2 if gen_two and two else 1
    per_group = gens // gen_groups

    # ---- columns: per side the main path and, beside it, generators and battery; cooling at the right
    row_of_sets = per_group * (GEN_W + GEN_GAP) - GEN_GAP
    side_w = max(W, row_of_sets) if gen_groups == len(sides) else max(W, (row_of_sets - GAP) / 2)
    main_x, side_x = [PAD], [PAD + W + GAP]
    if two:
        side_x.append(side_x[0] + side_w + GAP)
        main_x.append(side_x[1] + side_w + GAP)
    end_x = main_x[1] + W if two else side_x[0] + side_w
    cool_x = end_x + GAP
    dg = Diagram(f"{racks_label(a)}, {a['method']}", cool_x + W + PAD)

    def box(kind: str, title: str, lines: list[str], x: float, w: float = W, product: str = "") -> Box:
        text = [t for ln in [*lines, *([d.products[product].label] if product in d.products else [])] if ln
                for t in textwrap.wrap(ln, int((w - 12) / CHAR_W))]
        b = Box(kind, title, text, x, w, h=TITLE + LINE * len(text) + 12)
        dg.boxes.append(b)
        return b

    def link(kind: str, *pts: tuple[float, float]) -> None:
        dg.links.append((kind, list(pts)))

    def bom(cid: str, start: str):
        return next((b for b in d.results[cid].bom if b.item.startswith(start)), None)

    def rating(cid: str, start: str) -> str:
        """First part of the specification in the material list, e.g. "≥ 866 A"."""
        b = bom(cid, start)
        return b.spec.split(", ")[0] if b else ""

    def out(cid: str, key: str):
        """A result that is not there in every mode of the tab, or None."""
        return d.results[cid].outputs[key][1] if cid in d.results and key in d.results[cid].outputs else None

    def name(text: str, side: str) -> str:
        return f"{text} {side}".rstrip()

    def place(y: float, *row: Box) -> float:
        """Put boxes in one row of equal height; returns the top of the next row."""
        h = max(b.h for b in row)
        for b in row:
            b.y, b.h = y, h
        return y + h + ROW

    # ---- utility
    util = box("power", "Utility", [f"{fmt(a['primary_kv'])} kV supply, peak load {fmt(d.value('generator', 'gen_running_kw'), 0)} kW / "
                                    f"{fmt(d.value('generator', 'facility_kva'), 0)} kVA"], PAD, end_x - PAD if two else W)
    y = place(PAD, util)

    # ---- transformers and generators, generator DP
    n_tx, volts = d.value("transformer", "tx_installed"), v["transformer"]
    tx_two = two and volts["redundancy"] == "2N"  # otherwise both sides share the transformers
    txs = [box("power", name("Transformer", s if tx_two or not two else ""),
               [f"{n_tx // 2 if tx_two else n_tx} × {fmt(d.value('transformer', 'tx_kva'))} kVA"
                + _spare(0 if tx_two else n_tx - d.value("transformer", "tx_count")),
                f"{fmt(volts['primary_kv'])} kV / {fmt(volts['secondary_v'])} V, Z {fmt(volts['z_pct'])} %",
                f"{fmt(d.value('transformer', 'tx_i_secondary'), 0)} A secondary each"], main_x[i], product="transformer")
           for i, s in enumerate(sides if tx_two else sides[:1])]
    working = per_group if gen_groups == 2 else d.card["generator"] if gen_two else max(d.card["generator"], gens - v["generator"]["units_redundant"])
    sets: list[list[Box]] = []
    gen_dps = []
    for g in range(gen_groups):
        gx = side_x[g]
        gw = side_w if gen_groups == len(sides) else side_x[1] + side_w - gx
        x0 = gx + (gw - row_of_sets) / 2
        sets.append([box("gen", f"G{g * per_group + i + 1}",
                         [fmt(d.value("generator", "gen_unit_kva")), "kVA", *(["spare"] if i >= working else [])],
                         x0 + i * (GEN_W + GEN_GAP), GEN_W) for i in range(per_group)])
        dp = box("gen", name("Generator DP", sides[g] if gen_groups == 2 else ""),
                 [f"{per_group} diesel set{'s in parallel' if per_group > 1 else ''}",
                  f"{fmt(d.value('generator', 'gen_required_kva'), 0)} kVA needed",
                  f"{d.value('generator', 'gen_loading_n_pct'):.0f} % load without spares",
                  f"{fmt(d.value('generator', 'gen_tank_l') / gen_groups, 0)} L fuel, {fmt(a['fuel_h'])} h"], gx, gw, "generator")
        gen_dps.append(dp)
    y = place(y, *txs, *(b for group in sets for b in group))
    y = place(y, *gen_dps)

    # ---- main DP, UPS and battery, UPS output DP, rack DP
    cable = ""  # the Cable tab can also be used for another circuit: show it only if it is the UPS feeder
    if "cable" in d.results and "cable" in v and abs(v["cable"]["load_kw"] - d.value("ups", "ups_feeder_kw")) <= 0.01 * v["cable"]["load_kw"]:
        n = (out("cable", "feeders") or 1) // max(1, v["cable"]["systems"])
        cable = (f"UPS feeder: {f'{n} × ' if n > 1 else ''}{fmt(d.value('cable', 'breaker'))} A breaker, "
                 f"{d.value('cable', 'conductor')} per phase, {fmt(v['cable']['length_m'])} m")
    mains = [box("power", name("Main DP", s),
                 [f"{fmt(volts['secondary_v'])} V, incomer {rating('transformer', 'LV main')}, "
                  f"{fmt(d.value('transformer', 'isc_ka'), 0)} kA fault level", "Utility / generator changeover (ATS)", cable],
                 min(main_x[i], side_x[i]), W + GAP + side_w) for i, s in enumerate(sides)]
    y = place(y, *mains)
    bv = v["battery"]
    strings = out("battery", "battery_strings") or bv["strings"]  # runtime mode: the number is an input
    per_string = out("battery", "battery_blocks_per_string") or bv["blocks_per_string"]
    runtime = out("battery", "battery_autonomy_new")
    minutes = (f"{runtime:.1f} min new, {d.value('battery', 'battery_autonomy_eol'):.1f} aged" if runtime is not None
               else f"{fmt(a['runtime_min'])} min at {fmt(bv['load_kw'], 0)} kW")
    n_mod = d.value("ups", "ups_modules") // d.value("ups", "ups_systems")
    upss = [box("power", name("UPS", s), [f"{n_mod} × {fmt(v['ups']['module_kva'])} kVA modules",
                                          f"{fmt(d.value('ups', 'ups_installed_kva'))} kVA, {d.value('ups', 'ups_loading_pct'):.0f} % normal load",
                                          f"Efficiency {fmt(v['ups']['efficiency_pct'])} %",
                                          f"Input {fmt(d.value('ups', 'ups_input_max_a'), 0)} A max"], main_x[i], product="ups")
            for i, s in enumerate(sides)]
    bats = [box("battery", name("Battery", s),
                [f"{strings} string{'s' if strings > 1 else ''} × {fmt(bv['block_ah'])} Ah",
                 bv["chemistry"], f"{per_string} × {fmt(bv['block_v'])} V per string",
                 f"{fmt(d.value('battery', 'battery_kwh_installed'), 0)} kWh installed", minutes], side_x[i], product="battery")
            for i, s in enumerate(sides)]
    if two:  # next to its UPS, also when the generators need a wide column
        bats[1].x = main_x[1] - GAP - W
    outs = [box("power", name("UPS output DP", s), [f"{rating('ups', 'UPS output')}, {fmt(v['ups']['output_voltage'])} V",
                f"{fmt(d.value('ups', 'battery_load_kw'), 0)} kW" + (" if one side is lost" if two else " on UPS"), {SCOPE_ALL: "All loads", SCOPE_LIGHT: "IT load and lighting", SCOPE_FANS: "IT load, fans and pumps"}.get(
                    a["ups_scope"], "IT load only")], main_x[i])
            for i, s in enumerate(sides)]
    n_dp = int(bom("load", "Remote power").qty)
    dp_kva = bom("load", "Remote power").spec.split(", ")[1].split(" at ")[0]  # "≈ 20 racks each, 164 kVA at 90 % …"
    pdus = [b for b in d.results["load"].bom if b.item.startswith("Rack PDUs")]
    pdu_a = ", ".join(dict.fromkeys(b.spec.split(" A ")[0] + " A" for b in pdus))
    rack_dps = [box("power", name("Rack DP", s),
                    [f"{n_dp // len(sides)} floor PDU × {dp_kva}", f"Feed {s} of every rack" if two else "All fed from one UPS path"],
                    main_x[i]) for i, s in enumerate(sides)]

    # ---- cooling: beside the UPS, output DP and rack DP rows
    dx = v["cooling"]["unit_type"] == DX_ROW
    units = d.value("cooling", "cool_units")
    kind = d.chosen["cooling"].key.split("|")[0]
    elec = f"{fmt(d.value('cooling', 'cooling_elec_kw'), 0)} kW electrical"
    systems = " (2 systems)" if cool_two else ""
    if dx:
        chain = [box("cool", "DX condensers", [f"{fmt(bom('cooling', 'DX outdoor').qty)} outdoor units", elec,
                                               f"{fmt(d.value('cooling', 'cool_kw'), 0)} kW heat to remove"], cool_x)]
    else:
        tank = d.results["cooling"].outputs.get("buffer_m3")
        chain = [box("cool", "Chillers", [f"{fmt(bom('cooling', 'Chillers').qty)} × {fmt(d.results['cooling'].links['ch_kw'], 0)} kW{systems}",
                                           f"{fmt(d.value('cooling', 'cool_kw'), 0)} kW heat to remove", f"{elec} (plant)"],
                     cool_x, product="chiller"),
                 box("cool", "Pumps, buffer tank" if tank else "Pumps",
                     [f"{fmt(bom('cooling', 'Chilled-water pumps').qty)} pumps",
                      f"{'2 × ' if cool_two else ''}{fmt(tank[1])} m³, {fmt(a['buffer_min'])} min" if tank else "No buffer tank",
                      f"{fmt(d.value('cooling', 'chw_ls'))} L/s, ΔT {fmt(v['cooling']['chw_dt_c'])} K"], cool_x)]
    air = box("cool", {"CRAH": "Room units (CRAH)", "in-row": "In-row units", "in-row DX": "In-row DX (CRAC)"}[kind],
              [f"{units} × {fmt(v['cooling']['unit_kw'])} kW"
               + (systems or _spare(v["cooling"]["redundant_units"])),
               f"{fmt(d.value('cooling', 'airflow_m3h'), 0)} m³/h needed",
               {SCOPE_FANS: "Fans and pumps on UPS", SCOPE_ALL: "Whole plant on UPS"}.get(a["ups_scope"], "Fans not on UPS")], cool_x, product="cooling")
    chain.append(air)
    y = place(y, *upss, *bats, chain[0])
    cdu = None
    if v["liquid"]["use"]:  # in the free place under battery A, straight above the racks
        lq = d.results["liquid"]
        cdu = box("cool", "Liquid cooling (CDU)",
                  [f"{lq.value('cdu_units')} × {fmt(v['liquid']['cdu_kw'])} kW, {v['liquid']['redundancy']}",
                   f"{fmt(lq.value('liquid_heat_kw'), 0)} kW heat taken",
                   f"{fmt(lq.value('liquid_lpm'), 0)} L/min at {fmt(lq.value('coolant_supply_c'))} °C", "To dry coolers" if lq.links["liquid_dry"] else "To chillers on hot days"],
                  side_x[0])
    y = place(y, *outs, *([cdu] if cdu else []), *([] if dx else [chain[1]]))
    y = place(y, *rack_dps, air)

    racks = box("rack", "IT racks", [f"{racks_label(a)}, {fmt(d.value('load', 'it_kw'))} kW design load, "
                                     f"{fmt(d.value('load', 'area_m2'))} m²",
                                     f"Rack PDUs: {fmt(sum(b.qty for b in pdus))} × {pdu_a} {v['load']['pdu_phase']} "
                                     f"{fmt(v['load']['pdu_voltage'])} V. Containment: {v['load']['containment']}",
                                     "Two feeds, A + B: one can be lost" if two else "One UPS path"], PAD, end_x - PAD)
    y = place(y, racks)
    safe = [box("safety", "Fire suppression", [d.chosen["fire"].label, f"{d.value('fire', 'cylinders')} cylinders",
                                               f"{fmt(d.value('fire', 'protected_volume'), 0)} m³ protected"], PAD,
                product="fire")]
    if "earthing" in d.results:
        e = d.results["earthing"]
        safe.append(box("safety", "Earthing", [f"{e.value('n_rods')} rods and ring", f"{fmt(e.value('r_system'))} Ω",
                                               f"Ring {e.value('ring_conductor')}"], side_x[0]))
    pue, uptime = out("energy", "pue_annual"), out("uptime", "availability_pct")
    safe.append(box("safety", "Whole design", [f"PUE {fmt(pue)} over the year" if pue else f"PUE {fmt(v['load']['pue'])} (target)",
                                               f"{fmt(out('energy', 'energy_kwh') / 1000, 0)} MWh/year" if pue else "",
                                               f"Availability {str(uptime).rstrip('%')} %" if uptime else ""], cool_x))
    place(y, *safe)

    # ---- lines
    def down(kind: str, p: Box, q: Box, x: float | None = None) -> None:
        x = p.cx if x is None else x
        link(kind, (x, p.bottom), (x, q.y))
    for i in range(len(sides)):
        if i < len(txs):
            down("power", util, txs[i], txs[i].cx)
            down("power", txs[i], mains[i])
        else:  # one group of transformers feeds both sides
            level, x = txs[0].bottom + ROW / 2, main_x[i] + W / 2
            link("power", (txs[0].cx, txs[0].bottom), (txs[0].cx, level), (x, level), (x, mains[i].y))
        down("gen", gen_dps[min(i, gen_groups - 1)], mains[i], side_x[i] + side_w / 2)
        down("power", mains[i], upss[i], upss[i].cx)
        down("power", upss[i], outs[i])
        down("power", outs[i], rack_dps[i])
        down("power", rack_dps[i], racks)
        if bats[i].x > upss[i].x:
            link("battery", (bats[i].x, bats[i].cy), (upss[i].right, upss[i].cy))
        else:
            link("battery", (bats[i].right, bats[i].cy), (upss[i].x, upss[i].cy))
    for group, dp in zip(sets, gen_dps):
        for g in group:
            down("gen", g, dp)
    for p, q in zip(chain, chain[1:]):
        down("cool", p, q)
    link("cool", (air.cx, air.bottom), (air.cx, racks.cy), (racks.right, racks.cy))
    if cdu:
        down("cool", cdu, racks)
        link("power", (outs[0].right, outs[0].cy), (cdu.x, cdu.cy))  # its pumps must not stop: fed from the UPS
        if two:
            link("power", (outs[1].x, outs[1].cy), (cdu.right, cdu.cy))
    plant, last = chain[0], mains[-1]
    link("power", (last.right, last.cy), (plant.cx, last.cy), (plant.cx, plant.y))
    if two:  # the second supply of the plant, under main DP B
        level = mains[0].bottom + ROW / 2
        x0 = mains[0].right - 24
        link("power", (x0, mains[0].bottom), (x0, level), (plant.x + 30, level), (plant.x + 30, plant.y))
    dg.height = max(b.bottom for b in dg.boxes) + 40  # legend below
    return dg


def to_svg(dg: Diagram) -> str:
    e = html.escape
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {dg.width:g} {dg.height:g}" width="100%" '
           f'style="max-width:{dg.width:g}px" font-family="Segoe UI, DejaVu Sans, Arial, sans-serif" role="img" '
           f'aria-label="End-to-end diagram: {e(dg.title, quote=True)}">',
           f'<rect width="{dg.width:g}" height="{dg.height:g}" fill="#ffffff"/>', "<defs>"]
    for kind, (line, _fill) in STYLE.items():
        out.append(f'<marker id="a-{kind}" viewBox="0 0 8 8" refX="7" refY="4" markerWidth="8" markerHeight="8" '
                   f'markerUnits="userSpaceOnUse" orient="auto"><path d="M0,0 L8,4 L0,8 z" fill="{line}"/></marker>')
    out.append("</defs>")
    for kind, pts in dg.links:
        out.append(f'<polyline points="{" ".join(f"{x:g},{y:g}" for x, y in pts)}" fill="none" stroke="{STYLE[kind][0]}" '
                   f'stroke-width="2" marker-end="url(#a-{kind})"/>')
    for b in dg.boxes:
        line, fill = STYLE[b.kind]
        out.append(f'<rect x="{b.x:g}" y="{b.y:g}" width="{b.w:g}" height="{b.h:g}" rx="4" fill="{fill}" stroke="{line}" '
                   'stroke-width="1.5"/>')
        ty = _text_top(b)
        out.append(f'<text x="{b.x + 8:g}" y="{ty + 12:g}" font-size="12" font-weight="bold" fill="{line}">{e(b.title)}</text>')
        for i, t in enumerate(b.lines):
            out.append(f'<text x="{b.x + 8:g}" y="{ty + TITLE + 10 + i * LINE:g}" font-size="11" fill="#1f2933">{e(t)}</text>')
    for i, (kind, text) in enumerate(LEGEND):
        x, y = PAD + i * 145, dg.height - 16
        out.append(f'<line x1="{x}" y1="{y:g}" x2="{x + 24}" y2="{y:g}" stroke="{STYLE[kind][0]}" stroke-width="3"/>'
                   f'<text x="{x + 30}" y="{y + 4:g}" font-size="11" fill="#5f6b7a">{e(text)}</text>')
    return "\n".join([*out, "</svg>"])


def _text_top(b: Box) -> float:
    """Text is centred when the row is higher than the box needs."""
    return b.y + (b.h - TITLE - LINE * len(b.lines)) / 2


def draw(canvas, dg: Diagram, scale: float, family: str) -> None:
    """Draw on a Tk canvas. Negative font sizes are pixels, so the text scales with the boxes."""
    canvas.delete("all")

    def font(px: float, bold: bool = False) -> tuple:
        return (family, -max(round(px * scale), 6), "bold" if bold else "normal")
    for kind, pts in dg.links:
        canvas.create_line(*[c * scale for p in pts for c in p], fill=STYLE[kind][0], width=max(1, 2 * scale), arrow="last",
                           arrowshape=(8 * scale, 8 * scale, 4 * scale), joinstyle="miter")
    for b in dg.boxes:
        line, fill = STYLE[b.kind]
        canvas.create_rectangle(b.x * scale, b.y * scale, b.right * scale, b.bottom * scale, fill=fill, outline=line,
                                width=max(1, 1.5 * scale))
        ty = _text_top(b)
        canvas.create_text((b.x + 8) * scale, (ty + 1) * scale, text=b.title, anchor="nw", font=font(12, True), fill=line)
        for i, t in enumerate(b.lines):
            canvas.create_text((b.x + 8) * scale, (ty + TITLE + i * LINE) * scale, text=t, anchor="nw", font=font(11),
                               fill="#1f2933")
    for i, (kind, text) in enumerate(LEGEND):
        x, y = PAD + i * 145, dg.height - 16
        canvas.create_line(x * scale, y * scale, (x + 24) * scale, y * scale, fill=STYLE[kind][0], width=max(1, 3 * scale))
        canvas.create_text((x + 30) * scale, y * scale, text=text, anchor="w", font=font(11), fill="#5f6b7a")
