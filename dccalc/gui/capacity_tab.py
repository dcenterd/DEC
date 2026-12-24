"""'Capacity' tab: pick equipment by clicking shapes, get IT / non-IT capacity."""

from __future__ import annotations

import math
import tkinter as tk
from tkinter import ttk

from ..core import capacity as cap
from ..core import parts
from ..core.report import Result, fmt
from ..help import SECTIONS as SECTION_HELP
from ..help import explain
from .parts_ui import PartLookup, tip

COLORS = {"rack": "#455a64", "ups": "#2e7d32", "pdu": "#ef6c00", "generator": "#c62828",
          "cooling": "#0277bd", "transformer": "#6a1b9a"}
SEL_BG, SEL_EDGE, EDGE = "#e3f2fd", "#1565c0", "#c5c5c5"


# ---------------------------------------------------------------------------
# Shapes
# ---------------------------------------------------------------------------
def draw_icon(c: tk.Canvas, kind: str, x: float, y: float, w: float, h: float,
              variant: str = "", fill_frac: float = 0.6) -> None:
    """Draw an equipment shape inside the box (x, y, w, h)."""
    col = COLORS.get(kind.split("_")[0], "#333")
    cx = x + w / 2
    if kind == "rack":
        rw = w * 0.42
        x0, x1 = cx - rw / 2, cx + rw / 2
        c.create_rectangle(x0, y, x1, y + h, outline=col, width=2, fill="#eceff1")
        n = 8
        lit = round(n * fill_frac)
        for i in range(n):
            yy = y + h - 4 - (i + 1) * (h - 8) / n
            c.create_rectangle(x0 + 3, yy + 1, x1 - 3, yy + (h - 8) / n - 1,
                               outline=col, fill=col if i < lit else "white")
    elif kind == "ups_modular":
        c.create_rectangle(x + w * 0.2, y, x + w * 0.8, y + h, outline=col, width=2, fill="#e8f5e9")
        for i in range(5):
            yy = y + 4 + i * (h - 8) / 5
            c.create_rectangle(x + w * 0.26, yy + 1, x + w * 0.74, yy + (h - 8) / 5 - 1,
                               outline=col, fill="white")
            r = 2
            c.create_oval(x + w * 0.66 - r, yy + (h - 8) / 10 - r, x + w * 0.66 + r,
                          yy + (h - 8) / 10 + r, fill="#43a047", outline="")
    elif kind == "ups_standalone":
        c.create_rectangle(x + w * 0.15, y, x + w * 0.85, y + h, outline=col, width=2, fill="#e8f5e9")
        c.create_rectangle(x + w * 0.27, y + h * 0.1, x + w * 0.73, y + h * 0.3,
                           outline=col, fill="#a5d6a7")
        # battery symbol
        bx0, by0, bx1, by1 = x + w * 0.3, y + h * 0.5, x + w * 0.7, y + h * 0.8
        c.create_rectangle(bx0, by0, bx1, by1, outline=col, width=2)
        c.create_rectangle(bx1, by0 + (by1 - by0) * 0.3, bx1 + 4, by1 - (by1 - by0) * 0.3,
                           fill=col, outline=col)
        c.create_text((bx0 + bx1) / 2, (by0 + by1) / 2, text="+ −", fill=col,
                      font=("TkDefaultFont", 7, "bold"))
    elif kind == "pdu":
        pw = w * 0.22
        three = variant == "3-phase"
        c.create_line(cx, y, cx, y + h * 0.12, fill=col, width=3)
        c.create_rectangle(cx - pw / 2, y + h * 0.12, cx + pw / 2, y + h, outline=col, width=2,
                           fill="#fff3e0")
        for i in range(6):
            yy = y + h * 0.2 + i * h * 0.13
            c.create_oval(cx - 3, yy, cx + 3, yy + 6, outline=col, fill="white")
        if three:
            c.create_text(cx + pw / 2 + 8, y + h * 0.1, text="3φ", fill=col,
                          font=("TkDefaultFont", 7, "bold"))
    elif kind == "generator":
        c.create_rectangle(x + w * 0.08, y + h * 0.3, x + w * 0.92, y + h * 0.88, outline=col,
                           width=2, fill="#ffebee")
        c.create_rectangle(x + w * 0.7, y + h * 0.08, x + w * 0.78, y + h * 0.3, outline=col,
                           fill=col)
        for i in range(4):
            xx = x + w * (0.14 + i * 0.06)
            c.create_line(xx, y + h * 0.42, xx, y + h * 0.76, fill=col)
        r = min(w, h) * 0.15
        gx, gy = x + w * 0.64, y + h * 0.59
        c.create_oval(gx - r, gy - r, gx + r, gy + r, outline=col, width=2, fill="white")
        c.create_text(gx, gy, text="G", fill=col, font=("TkDefaultFont", 9, "bold"))
        c.create_rectangle(x + w * 0.12, y + h * 0.88, x + w * 0.88, y + h * 0.95, fill=col, outline=col)
    elif kind == "cooling":
        if variant == "inrow":
            bx0, bx1 = cx - w * 0.17, cx + w * 0.17
        else:
            bx0, bx1 = x + w * 0.1, x + w * 0.9
        c.create_rectangle(bx0, y, bx1, y + h, outline=col, width=2, fill="#e1f5fe")
        fans = [(cx, y + h * 0.35)] if variant != "fanwall" else [
            (x + w * 0.32, y + h * 0.28), (x + w * 0.68, y + h * 0.28),
            (x + w * 0.32, y + h * 0.62), (x + w * 0.68, y + h * 0.62)]
        if variant == "inrow":
            fans = [(cx, y + h * 0.25), (cx, y + h * 0.55)]
        r = min(bx1 - bx0, h) * (0.16 if variant == "fanwall" else 0.3 if variant == "inrow" else 0.24)
        for fx, fy in fans:
            c.create_oval(fx - r, fy - r, fx + r, fy + r, outline=col, width=2, fill="white")
            for k in range(3):
                ang = k * 2 * math.pi / 3
                c.create_line(fx, fy, fx + r * 0.85 * math.cos(ang), fy + r * 0.85 * math.sin(ang),
                              fill=col, width=2)
        if variant != "fanwall":
            sy = y + h * 0.82
            for k in range(3):
                ang = k * math.pi / 3
                dx, dy = 6 * math.cos(ang), 6 * math.sin(ang)
                c.create_line(cx - dx, sy - dy, cx + dx, sy + dy, fill=col, width=2)
    elif kind == "transformer":
        r = min(w * 0.22, h * 0.24)
        c.create_line(cx, y, cx, y + h / 2 - r * 1.6, fill=col, width=2)
        c.create_oval(cx - r, y + h / 2 - r * 1.6, cx + r, y + h / 2 + r * 0.4, outline=col, width=2)
        c.create_oval(cx - r, y + h / 2 - r * 0.4, cx + r, y + h / 2 + r * 1.6, outline=col, width=2)
        c.create_line(cx, y + h / 2 + r * 1.6, cx, y + h, fill=col, width=2)


class Tile(tk.Canvas):
    """A clickable equipment shape with a caption."""

    W, H = 84, 102

    def __init__(self, master, kind: str, caption: str, values: dict, on_pick, variant: str = "",
                 fill_frac: float = 0.6, match: list[str] | None = None):
        super().__init__(master, width=self.W, height=self.H, highlightthickness=0,
                         background="white", cursor="hand2")
        self.values = values
        # Keys that identify this shape (the loading limit a shape sets is not one of them).
        self.match = match or [k for k in values if k != "pdu_max_loading_pct"]
        self.kind, self.variant, self.caption, self.fill_frac = kind, variant, caption, fill_frac
        self.selected = False
        self._draw()
        self.bind("<Button-1>", lambda e: on_pick(self))

    def _draw(self):
        self.delete("all")
        bg = SEL_BG if self.selected else "white"
        self.configure(background=bg)
        self.create_rectangle(2, 2, self.W - 2, self.H - 2,
                              outline=SEL_EDGE if self.selected else EDGE,
                              width=3 if self.selected else 1)
        draw_icon(self, self.kind, 8, 8, self.W - 16, self.H - 48, self.variant, self.fill_frac)
        lines = self.caption.split("\n")
        for i, line in enumerate(lines):
            self.create_text(self.W / 2, self.H - 25 + i * 12 - (len(lines) - 1) * 4, text=line,
                             font=("TkDefaultFont", 8, "bold" if self.selected else "normal"),
                             fill=SEL_EDGE if self.selected else "#333")

    def set_selected(self, sel: bool):
        if sel != self.selected:
            self.selected = sel
            self._draw()


# ---------------------------------------------------------------------------
# Option catalogues (shapes)
# ---------------------------------------------------------------------------
def rack_tiles():
    return [("rack", f"{v} kW/rack", {"kw_per_rack": float(v)}, "", min(1.0, v / 30))
            for v in (5, 8, 10, 15, 20, 30, 50)]


def _cached_tiles(kind: str, icon, caption) -> list:
    """Shapes for parts looked up by part number (they match on the part number only)."""
    out = []
    for spec in parts.cached_parts(kind):
        try:
            vals, _basis = parts.calc_values(spec)
        except ValueError:
            continue
        key = next(k for k in vals if k.endswith("_part"))
        ic, variant = icon(vals)
        out.append((ic, f"{spec.part}\n{caption(vals)}", vals, variant, 0, [key]))
    return out


def ups_type_tiles():
    return [("ups_modular", "Modular",
             {"ups_type": "Modular", "ups_unit_kva": 100.0, "ups_units": 2,
              "ups_modules_per_frame": 12, "ups_frame_kva": 1200.0, "ups_part": ""}, "", 0, ["ups_type"]),
            ("ups_standalone", "Standalone",
             {"ups_type": "Standalone", "ups_unit_kva": 1200.0, "ups_units": 2, "ups_part": ""}, "", 0,
             ["ups_type"])]


def ups_size_tiles(ups_type: str):
    if ups_type == "Modular":
        out = [("ups_modular", f"{v} kVA\nmodule", {"ups_unit_kva": float(v), "ups_part": ""}, "", 0)
               for v in (25, 50, 100, 125, 250)]
    else:
        out = [("ups_standalone", f"{v} kVA\nunit", {"ups_unit_kva": float(v), "ups_part": ""}, "", 0)
               for v in (300, 400, 500, 600, 800, 1000, 1200)]
    return out + _cached_tiles(
        "ups", lambda v: ("ups_modular" if v["ups_type"] == "Modular" else "ups_standalone", ""),
        lambda v: (f"{fmt(v['ups_frame_kva'])} kVA" if v["ups_type"] == "Modular"
                   else f"{fmt(v['ups_unit_kva'])} kVA"))


def pdu_tiles(std: str):
    opts = ([("1-phase", 208, 30), ("3-phase", 208, 30), ("3-phase", 208, 50), ("3-phase", 208, 60),
             ("3-phase", 415, 30), ("3-phase", 415, 60)] if std == "NEC" else
            [("1-phase", 230, 16), ("1-phase", 230, 32), ("3-phase", 400, 16), ("3-phase", 400, 32),
             ("3-phase", 400, 63)])
    out = []
    for ph, v, a in opts:
        kw = cap.pdu_kw(ph, v, a, 1.0, 100)
        out.append(("pdu", f"{'3φ' if ph == '3-phase' else '1φ'} {v} V {a} A\n{fmt(kw)} kVA",
                    {"pdu_phase": ph, "pdu_voltage": float(v), "pdu_amps": float(a),
                     "pdu_part": "", "pdu_rated_kva": 0.0, "pdu_max_loading_pct": 80.0}, ph, 0))
    return out + _cached_tiles(
        "pdu", lambda v: ("pdu", v["pdu_phase"]),
        lambda v: f"{fmt(v['pdu_rated_kva'] or cap.pdu_kw(v['pdu_phase'], v['pdu_voltage'], v['pdu_amps'], 1.0, 100))} kVA")


def cooling_tiles():
    return [("cooling", f"In-row\n{v} kW", {"cool_unit_kw": float(v), "cool_part": ""}, "inrow", 0)
            for v in (30, 50)] + \
           [("cooling", f"CRAH\n{v} kW", {"cool_unit_kw": float(v), "cool_part": ""}, "crah", 0)
            for v in (100, 150, 200)] + \
           [("cooling", f"Fan wall\n{v} kW", {"cool_unit_kw": float(v), "cool_part": ""}, "fanwall", 0)
            for v in (400,)] + \
           _cached_tiles("cooling", lambda v: ("cooling", "inrow" if v["cool_unit_kw"] <= 80 else "crah"),
                         lambda v: f"{fmt(v['cool_unit_kw'])} kW")


def gen_tiles():
    return [("generator", f"{v} kVA", {"gen_unit_kva": float(v), "gen_part": ""}, "", 0)
            for v in (500, 800, 1000, 1250, 1500, 2000, 2500, 3000)] + \
           _cached_tiles("generator", lambda v: ("generator", ""), lambda v: f"{fmt(v['gen_unit_kva'])} kVA")


def tr_tiles(std: str):
    sizes = ((500, 750, 1000, 1500, 2000, 2500, 3000, 3750) if std == "NEC"
             else (630, 800, 1000, 1250, 1600, 2000, 2500, 3150))
    return [("transformer", f"{v} kVA", {"tr_unit_kva": float(v)}, "", 0) for v in sizes]


# Section layout: (title, [tile-group factories], [(key, label, unit, kind, choices)])
SECTIONS = [
    ("rack", "Racks", [lambda std, t: rack_tiles()],
     [("racks", "Number of racks", "", "int", None),
      ("kw_per_rack", "Design load per rack", "kW", "float", None),
      ("diversity", "Diversity factor", "", "float", None)]),
    ("pdu", "Rack PDU size", [lambda std, t: pdu_tiles(std)],
     [("pdu_part", "Part number", "", "text", None),
      ("pdu_rated_kva", "Rated capacity (0 = V×I)", "kVA", "float", None),
      ("pdu_phase", "PDU type", "", "choice", cap.PDU_PHASES),
      ("pdu_voltage", "PDU voltage", "V", "float", None),
      ("pdu_amps", "PDU rated current", "A", "float", None),
      ("pdus_per_rack", "PDUs per rack", "", "int", None),
      ("pdu_ab_feed", "A+B feed (2N)", "", "bool", None),
      ("pdu_max_loading_pct", "PDU max loading", "%", "float", None),
      ("it_pf", "IT load PF", "", "float", None)]),
    ("ups", "UPS — click a type, then a size", [lambda std, t: ups_type_tiles(),
                                               lambda std, t: ups_size_tiles(t)],
     [("ups_part", "Part number", "", "text", None),
      ("ups_units", "Frames", "", "int", None),
      ("ups_modules_per_frame", "Modules per frame", "", "int", None),
      ("ups_frame_kva", "Frame rating (0 = no cap)", "kVA", "float", None),
      ("ups_unit_kva", "Module / unit rating", "kVA", "float", None),
      ("ups_redundancy", "Redundancy", "", "choice", cap.UPS_REDUNDANCY),
      ("ups_pf", "UPS output PF (kW/kVA)", "", "float", None),
      ("ups_max_loading_pct", "UPS max loading", "%", "float", None),
      ("ups_eff_pct", "UPS efficiency", "%", "float", None),
      ("dist_loss_pct", "Distribution losses", "% of IT", "float", None)]),
    ("cooling", "Cooling (in-row / CRAH)", [lambda std, t: cooling_tiles()],
     [("cool_part", "Part number", "", "text", None),
      ("cool_unit_kw", "Unit net sensible capacity", "kW", "float", None),
      ("cool_units", "Units installed", "", "int", None),
      ("cool_redundant", "Redundant units (N+x)", "", "int", None),
      ("cop", "Cooling plant COP", "", "float", None)]),
    ("generator", "Generator", [lambda std, t: gen_tiles()],
     [("gen_part", "Model / part number", "", "text", None),
      ("gen_unit_kva", "Genset rating (prime)", "kVA", "float", None),
      ("gen_units", "Gensets installed", "", "int", None),
      ("gen_redundant", "Redundant gensets (N+x)", "", "int", None),
      ("gen_pf", "Genset rated PF", "", "float", None),
      ("gen_derate_pct", "Site derating (altitude/temp.)", "%", "float", None),
      ("gen_max_loading_pct", "Genset max loading", "%", "float", None)]),
    ("transformer", "Transformer", [lambda std, t: tr_tiles(std)],
     [("tr_unit_kva", "Transformer rating", "kVA", "float", None),
      ("tr_units", "Transformers installed", "", "int", None),
      ("tr_redundancy", "Redundancy", "", "choice", cap.TR_REDUNDANCY),
      ("tr_max_loading_pct", "Transformer max loading", "%", "float", None),
      ("facility_pf", "Total load power factor", "", "float", None)]),
    ("other", "Other non-IT load", [],
     [("lighting_kw", "Lighting (white space)", "kW", "float", None),
      ("other_kw", "Other (BMS, security, offices)", "kW", "float", None)]),
]

FIELD_KIND = {f[0]: f[3] for s in SECTIONS for f in s[3]}
PART_FIELD = {"pdu": "pdu_part", "ups": "ups_part", "cooling": "cool_part", "generator": "gen_part"}
FIELD_LABEL = {f[0]: f[1] for s in SECTIONS for f in s[3]}


# ---------------------------------------------------------------------------
class CapacityTab(ttk.Frame):
    """Equipment selector + capacity calculation."""

    def __init__(self, master, app):
        super().__init__(master)
        from .app import C, FONTS, CalcBar, ResultPanes, ScrollFrame, SummaryCard, make_output  # late import
        self.app = app
        self.result: Result | None = None
        self.vars: dict[str, tk.Variable] = {}
        self.widgets: dict[str, tk.Widget] = {}
        self.labels: dict[str, ttk.Label] = {}
        self.tile_rows: dict[tuple[str, int], ttk.Frame] = {}
        self.tiles: list[Tile] = []
        self._after = None
        self.lookups: dict[str, PartLookup] = {}

        paned = ttk.PanedWindow(self, orient="horizontal")
        paned.pack(fill="both", expand=True)

        left = ttk.Frame(paned, padding=(8, 8, 4, 8))
        ttk.Label(left, text="Datacenter Capacity — select equipment", font=FONTS["h1"]).pack(anchor="w")
        ttk.Label(left, text="Click a shape to choose rack density, PDU, UPS (modular or standalone), "
                             "cooling, generator and transformer. Each click fills the ratings below, "
                             "which you can still edit. The tab works out the IT and non-IT "
                             "capacity those numbers support.",
                  wraplength=600, foreground="#555").pack(anchor="w", pady=(2, 6))
        sf = ScrollFrame(left)
        sf.canvas.configure(width=640)
        sf.pack(fill="both", expand=True)
        form = sf.inner

        defaults = cap.defaults(app.std.get())
        self.vars["ups_type"] = tk.StringVar(value=defaults["ups_type"])  # chosen by its shapes
        for sid, title, _groups, fields in SECTIONS:
            lf = ttk.LabelFrame(form, text=title, padding=6)
            lf.pack(fill="x", pady=4, padx=(0, 4))
            if SECTION_HELP.get(sid):
                ttk.Label(lf, text=SECTION_HELP[sid], foreground="#555", wraplength=600,
                          font=("TkDefaultFont", 8)).pack(anchor="w", pady=(0, 4))
            for gi in range(len(_groups)):
                row = ttk.Frame(lf)
                row.pack(fill="x", anchor="w", pady=(0, 4))
                self.tile_rows[(sid, gi)] = row
            grid = ttk.Frame(lf)
            grid.pack(fill="x")
            for i, (key, label, unit, kind, choices) in enumerate(fields):
                self._add_field(grid, i // 2, (i % 2) * 3, key, label, unit, kind, choices, defaults[key])
            for col in (1, 4):
                grid.columnconfigure(col, weight=1)
            if sid in PART_FIELD:
                key = PART_FIELD[sid]
                lk = PartLookup(self, app, sid, lambda k=key: str(self.vars[k].get()),
                                self._apply_part, self._forget_part)
                self.lookups[sid] = lk
                lk.buttons(lf).pack(fill="x", pady=(4, 0))
                self.widgets[key].bind("<Return>", lambda e, lk=lk: (lk.lookup(), "break")[1])

        btns = ttk.Frame(left)
        btns.pack(fill="x", pady=(8, 0))
        ttk.Button(btns, text="▶ Calculate", style="Accent.TButton", command=self.calculate).pack(side="left")
        ttk.Button(btns, text="Example values", command=self.load_defaults).pack(side="left", padx=4)
        ttk.Button(btns, text="Use IT Load tab", command=self.import_design).pack(side="left")
        ttk.Button(btns, text="Copy", command=self.copy).pack(side="left", padx=4)

        right = ttk.Frame(paned, padding=(6, 12, 12, 10))
        self.calcbar = CalcBar(right)
        self.calcbar.pack(fill="x", pady=(0, 6))
        self.panes = panes = ResultPanes(right, chart_height=240, extra_height=200)
        panes.pack(fill="both", expand=True)
        self.card = SummaryCard(panes.head)
        self.card.MAX_KPIS = 0  # the diagram below already shows the totals
        self.card.pack(fill="x", pady=(0, 8))
        self.diagram = tk.Canvas(panes.extra, height=190, background="white", highlightthickness=1,
                                 highlightbackground=C["border"])
        self.diagram.pack(fill="both", expand=True, pady=(0, 4))
        self.diagram.bind("<Configure>", lambda e: self.draw_diagram())
        self.charts, calc = panes.charts, panes.calc
        self.out = make_output(calc)
        self.out.frame.pack(fill="both", expand=True)  # type: ignore[attr-defined]

        paned.add(left, weight=0)
        paned.add(right, weight=1)

        self.build_tiles()
        self._update_ups_fields()
        for var in self.vars.values():
            var.trace_add("write", lambda *_: self._schedule())

    # ------------------------------------------------------------ widgets
    def _add_field(self, grid, row, col, key, label, unit, kind, choices, default):
        lbl = ttk.Label(grid, text=label)
        lbl.grid(row=row, column=col, sticky="w", padx=(0 if col == 0 else 14, 4), pady=2)
        if kind == "choice":
            var = tk.StringVar(value=default)
            w = ttk.Combobox(grid, textvariable=var, values=choices, state="readonly", width=10)
        elif kind == "bool":
            var = tk.BooleanVar(value=bool(default))
            w = ttk.Checkbutton(grid, variable=var)
        else:
            var = tk.StringVar(value=str(default))
            w = ttk.Entry(grid, textvariable=var, width=9, justify="left" if kind == "text" else "right")
        w.grid(row=row, column=col + 1, sticky="we", pady=2)
        ttk.Label(grid, text=unit, foreground="#666").grid(row=row, column=col + 2, sticky="w", padx=(3, 0))
        self.vars[key], self.widgets[key], self.labels[key] = var, w, lbl
        for wid in (lbl, w):
            tip(wid, explain("capacity", key))

    def build_tiles(self):
        std = self.app.std.get()
        t = self.vars["ups_type"].get()
        for sid, _title, groups, _f in SECTIONS:
            for gi, factory in enumerate(groups):
                row = self.tile_rows[(sid, gi)]
                for child in row.winfo_children():
                    child.destroy()
                for i, spec in enumerate(factory(std, t)):
                    kind, caption, values, variant, frac = spec[:5]
                    tile = Tile(row, kind, caption, values, self.pick, variant, frac or 0.6,
                                spec[5] if len(spec) > 5 else None)
                    tile.grid(row=i // 7, column=i % 7, padx=2, pady=2)
        self.tiles = [w for row in self.tile_rows.values() for w in row.winfo_children()
                      if isinstance(w, Tile)]
        self.refresh_tiles()

    def refresh_tiles(self):
        for tile in self.tiles:
            tile.set_selected(all(self._matches(k, tile.values[k]) for k in tile.match))

    def _matches(self, key, value) -> bool:
        if key not in self.vars:
            return False
        cur = self.vars[key].get()
        if isinstance(value, str):
            return str(cur).strip().upper() == value.upper()
        try:
            return abs(float(cur) - float(value)) < 1e-6
        except (TypeError, ValueError):
            return False

    def pick(self, tile: Tile):
        type_change = "ups_type" in tile.values and tile.values["ups_type"] != self.vars["ups_type"].get()
        for k, v in tile.values.items():
            self.vars[k].set(v if FIELD_KIND.get(k) != "int" else int(v))
        if type_change:
            self.build_tiles()
            self._update_ups_fields()
        self.refresh_tiles()
        self.calculate(quiet=True)
        self.app.status(f"Selected {tile.caption.replace(chr(10), ' ')}.")

    def _update_ups_fields(self):
        modular = self.vars["ups_type"].get() == "Modular"
        self.labels["ups_units"].configure(text="Frames" if modular else "UPS units installed")
        self.labels["ups_unit_kva"].configure(text="Module rating" if modular else "Unit rating")
        for k in ("ups_modules_per_frame", "ups_frame_kva"):
            self.widgets[k].configure(state="normal" if modular else "disabled")

    def _schedule(self):
        """Recalculate shortly after the user stops typing."""
        if self.app.batch or not self.app.live.get():
            return
        if self._after:
            self.after_cancel(self._after)
        self._after = self.after(400, lambda: self.calculate(quiet=True))
        self.calcbar.pending(400)

    # ------------------------------------------------------------ values
    def values(self) -> dict:
        vals: dict = {"ups_type": self.vars["ups_type"].get()}
        for key, kind in FIELD_KIND.items():
            raw = self.vars[key].get()
            w = self.widgets[key]
            if type(w) is ttk.Entry:
                w.configure(style="TEntry")
            try:
                if kind == "text":
                    vals[key] = str(raw).strip().upper()
                elif kind == "choice":
                    vals[key] = raw
                elif kind == "bool":
                    vals[key] = bool(raw)
                elif kind == "int":
                    vals[key] = int(float(str(raw).replace(",", "")))
                else:
                    vals[key] = float(str(raw).replace(",", ""))
            except ValueError:
                if type(w) is ttk.Entry:
                    w.configure(style="Error.TEntry")
                raise ValueError(f"'{FIELD_LABEL[key]}' must be a number (got '{raw}').") from None
        return vals

    def load_defaults(self):
        for k, v in cap.defaults(self.app.std.get()).items():
            self.vars[k].set(v)
        self.build_tiles()
        self._update_ups_fields()
        self.calculate(quiet=True)

    def import_design(self):
        """Copy racks, kW/rack and diversity from the IT Load tab, COP from Cooling."""
        tabs = self.app.tabs
        for src, skey, dkey in (("load", "racks", "racks"), ("load", "kw_per_rack", "kw_per_rack"),
                                ("load", "diversity", "diversity"), ("cooling", "cop", "cop"),
                                ("ups", "efficiency_pct", "ups_eff_pct")):
            if src in tabs and skey in tabs[src].vars:
                self.vars[dkey].set(tabs[src].vars[skey].get())
        self.calculate(quiet=True)
        mixed = "load" in tabs and tabs["load"].vars["rack_types"].get()
        self.app.status("Copied racks, kW/rack, diversity, COP and UPS efficiency from the design tabs."
                        + (" The racks differ: kW/rack is their average, so check the rack PDU for the largest rack." if mixed else ""))

    def apply_standard(self, old: str, new: str):
        """Swap IEC/NEC defaults the user left unchanged, and rebuild the PDU/transformer shapes."""
        d_old, d_new = cap.defaults(old), cap.defaults(new)
        for k in ("pdu_voltage", "pdu_amps", "tr_unit_kva"):
            if self._matches(k, d_old[k]):
                self.vars[k].set(d_new[k])
        self.build_tiles()

    # ------------------------------------------------------------ calculate
    def calculate(self, quiet: bool = False) -> Result | None:
        from tkinter import messagebox
        if self._after:  # an explicit calculation replaces a pending live one
            self.after_cancel(self._after)
        self._after = None
        self.refresh_tiles()
        try:
            res = cap.capacity_plan(**self.values(), std=self.app.std.get())
        except Exception as exc:  # noqa: BLE001 - show any input/calc error
            self.card.update_result(None, str(exc))
            self.calcbar.error(str(exc))
            self.app.status(f"⚠ Capacity: {exc}")
            if not quiet:
                messagebox.showerror("Capacity", str(exc), parent=self)
            return None
        self.result = res
        self.calcbar.done(res, self.app.live.get())
        self.card.update_result(res)
        self.charts.show(res.charts)
        self.after_idle(self.panes.fit)
        self.out.configure(state="normal")
        self.out.delete("1.0", "end")
        for text, tag in res.segments():
            self.out.insert("end", text, tag)
        self.out.configure(state="disabled")
        self.draw_diagram()
        self.app.on_result("capacity", res)
        self.app.status(f"Capacity: max IT {fmt(res.value('it_max_kw'))} kW, limited by "
                        f"{res.value('limiting')} ({len(res.warnings)} warning(s)).")
        return res

    def copy(self):
        if self.result:
            self.clipboard_clear()
            self.clipboard_append(self.result.to_text())
            self.app.status("Capacity report copied to clipboard.")

    # ------------------------------------------------------------ part lookup
    def _apply_part(self, vals: dict, basis: str, spec) -> None:
        type_change = "ups_type" in vals and vals["ups_type"] != self.vars["ups_type"].get()
        for k, v in vals.items():
            self.vars[k].set(int(v) if FIELD_KIND.get(k) == "int" else v)
        if type_change:
            self._update_ups_fields()
        self.build_tiles()
        self.calculate(quiet=True)

    def _forget_part(self, part: str) -> None:
        for key in PART_FIELD.values():
            if str(self.vars[key].get()).strip().upper() == part:
                self.vars[key].set("")
                if key == "pdu_part":
                    self.vars["pdu_rated_kva"].set(0.0)
                    self.vars["pdu_max_loading_pct"].set(80.0)
        self.build_tiles()
        self.calculate(quiet=True)

    # ------------------------------------------------------------ diagram
    def draw_diagram(self):
        c = self.diagram
        c.delete("all")
        res = self.result
        if not res:
            return
        width = max(c.winfo_width(), 500)
        try:
            v = self.values()
        except ValueError:
            return
        items = [("transformer", "Transformer", "transformer", "", f"{v['tr_units']}×{fmt(v['tr_unit_kva'])} kVA"),
                 ("generator", "Generator", "generator", "", f"{v['gen_units']}×{fmt(v['gen_unit_kva'])} kVA"),
                 ("ups", "UPS", "ups_modular" if v["ups_type"] == "Modular" else "ups_standalone", "",
                  f"{v['ups_redundancy']} {v['ups_type'].lower()}"),
                 ("rack", "Racks / PDU", "rack", "", f"{v['racks']}×{fmt(v['kw_per_rack'])} kW"),
                 ("cooling", "Cooling", "cooling", "crah", f"{v['cool_units']}×{fmt(v['cool_unit_kw'])} kW")]
        limiting = res.value("limiting")
        n = len(items)
        slot = width / n
        for i, (key, name, kind, variant, caption) in enumerate(items):
            x = i * slot
            pct = res.links.get(f"load_{key}", 0.0)
            colr = "#2e7d32" if pct <= 80 else "#f9a825" if pct <= 100 else "#c62828"
            if name == limiting:
                c.create_rectangle(x + 4, 4, x + slot - 4, 150, outline="#c62828", width=2, dash=(4, 2))
                c.create_text(x + slot / 2, 14, text="LIMIT", fill="#c62828", font=("TkDefaultFont", 8, "bold"))
            draw_icon(c, kind, x + slot / 2 - 28, 22, 56, 62, variant, min(1.0, pct / 100))
            c.create_text(x + slot / 2, 94, text=name, font=("TkDefaultFont", 9, "bold"))
            c.create_text(x + slot / 2, 108, text=caption, font=("TkDefaultFont", 8), fill="#555")
            bx0, bx1 = x + 14, x + slot - 14
            c.create_rectangle(bx0, 120, bx1, 132, outline="#bbb", fill="#f2f2f2")
            c.create_rectangle(bx0, 120, bx0 + (bx1 - bx0) * min(pct, 100) / 100, 132, outline="", fill=colr)
            c.create_text(x + slot / 2, 143, text=f"{fmt(pct, 1)} % loaded", font=("TkDefaultFont", 8), fill=colr)
            if i < 3:
                c.create_line(x + slot / 2 + 34, 53, x + slot * 1.5 - 34, 53, arrow="last", fill="#999")
        summary = (f"Design IT {fmt(res.value('it_design_kw'))} kW   ·   Max IT {fmt(res.value('it_max_kw'))} kW   ·   "
                   f"Non-IT {fmt(res.value('nonit_kw'))} kW   ·   Total load {fmt(res.value('total_kw'))} kW   ·   "
                   f"PUE {fmt(res.value('pue'), 2)}")
        c.create_text(width / 2, 172, text=summary, font=("TkDefaultFont", 10, "bold"),
                      fill="#c62828" if res.warnings else "#0b3d91")
