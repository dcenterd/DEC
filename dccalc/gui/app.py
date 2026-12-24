"""Tkinter GUI for the Datacenter Engineering Calculator."""

from __future__ import annotations

import csv
import datetime as _dt
import re
import tkinter as tk
import tkinter.font as tkfont
import webbrowser
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from .. import __version__, hints
from ..calculators import BY_ID, CALCS, CHAIN, LINKED, LINKS, LOOP_SCOPES, MAX_ROUNDS, REQUIRED, SCOPE_INPUTS, UPS_LOOP, USER_KEPT, CalcSpec, Field, link_round
from ..core.misc import UNIT_GROUPS
from ..core.cooling import DX_ROW, dx_cop, plant_cop
from ..core.planning import AIR, DX, DX_RELIABILITY, OWN_TARGET, TIER_CHOICES
from ..core.report import HTML_HEAD, Result, fmt
from ..formulas import REFERENCE
from ..help import GLOSSARY, explain
from .parts_ui import PartLookup, escape, tip, toggle_full_screen
from .rack_types import RackTypes

FONTS: dict[str, tkfont.Font] = {}

# Colour palette (one accent, neutral greys, status colours)
C = {
    "bg": "#f3f5f8", "panel": "#ffffff", "border": "#d9dee5", "header": "#0f2a4a",
    "header_fg": "#ffffff", "header_muted": "#a9bbd1", "accent": "#1f5fbf",
    "accent_dark": "#174a96", "text": "#1f2933", "muted": "#5f6b7a", "readonly": "#eef1f5",
    "ok": "#2e7d32", "ok_bg": "#e8f5e9", "warn": "#b45309", "warn_bg": "#fff4e5", "err_bg": "#fdecea", "mark": "#f0a040", "need": "#ffd9a8", "open": "#fff6bf",
    "err": "#b71c1c",
}


def init_fonts(root: tk.Misc) -> None:
    """Resolve real font families (named fonts like TkFixedFont cannot be used in tuples)."""
    mono_family = tkfont.nametofont("TkFixedFont", root=root).actual("family")
    ui_family = tkfont.nametofont("TkDefaultFont", root=root).actual("family")
    FONTS["mono"] = tkfont.Font(root=root, family=mono_family, size=10)
    FONTS["mono_b"] = tkfont.Font(root=root, family=mono_family, size=10, weight="bold")
    FONTS["title"] = tkfont.Font(root=root, family=ui_family, size=13, weight="bold")
    FONTS["h1"] = tkfont.Font(root=root, family=ui_family, size=12, weight="bold")
    FONTS["ui_b"] = tkfont.Font(root=root, family=ui_family, size=10, weight="bold")
    FONTS["ui"] = tkfont.Font(root=root, family=ui_family, size=10)
    FONTS["small"] = tkfont.Font(root=root, family=ui_family, size=9)
    FONTS["group"] = tkfont.Font(root=root, family=ui_family, size=9, weight="bold")
    FONTS["kpi"] = tkfont.Font(root=root, family=ui_family, size=15, weight="bold")
    FONTS["app"] = tkfont.Font(root=root, family=ui_family, size=14, weight="bold")


def tag_styles() -> dict:
    return {
        "title": {"font": FONTS["title"], "foreground": "#0b3d91"},
        "h": {"font": FONTS["mono_b"], "foreground": "#0b3d91"},
        "label": {"font": FONTS["mono_b"]},
        "formula": {"foreground": "#6a1b9a"},
        "subst": {"foreground": "#455a64"},
        "result": {"foreground": "#1b5e20", "font": FONTS["mono_b"]},
        "warn": {"foreground": "#b71c1c", "font": FONTS["mono_b"]},
        "ok": {"foreground": "#2e7d32"},
        "note": {"foreground": "#6d4c41"},
        "plain": {},
    }


class ScrollFrame(ttk.Frame):
    """A vertically scrollable frame."""

    def __init__(self, master, **kw):
        super().__init__(master, **kw)
        self.canvas = tk.Canvas(self, highlightthickness=0, width=430, background=C["bg"])
        vsb = ttk.Scrollbar(self, orient="vertical", command=self.canvas.yview)
        self.inner = ttk.Frame(self.canvas)
        self.inner.bind("<Configure>",
                        lambda e: self.canvas.configure(scrollregion=self.canvas.bbox("all")))
        self._win = self.canvas.create_window((0, 0), window=self.inner, anchor="nw")
        self.canvas.bind("<Configure>", lambda e: self.canvas.itemconfigure(self._win, width=e.width))
        self.canvas.configure(yscrollcommand=vsb.set)
        vsb.pack(side="right", fill="y")  # before the canvas, so a narrow panel cannot push it out
        self.canvas.pack(side="left", fill="both", expand=True)
        for seq in WHEEL:
            self.bind_all(seq, _wheel)


WHEEL = ("<MouseWheel>", "<Button-4>", "<Button-5>")


def _wheel(e) -> None:
    """Scroll the ScrollFrame under the pointer, whatever widget is there."""
    w = e.widget
    if isinstance(w, str) or w.winfo_class() in ("Text", "Treeview", "Listbox"):  # these scroll themselves
        return
    while w is not None and not isinstance(w, ScrollFrame):
        w = w.master
    if w is None or w.canvas.yview() == (0.0, 1.0):
        return
    up = e.num == 4 or (e.num != 5 and e.delta > 0)
    steps = max(1, abs(int(e.delta / 120))) if e.num not in (4, 5) else 2
    w.canvas.yview_scroll(-steps if up else steps, "units")


def wheel_scrolls_form(w: tk.Misc) -> None:
    """On a combobox the wheel scrolls the form instead of changing the value."""
    def handler(e):
        _wheel(e)
        return "break"
    for seq in WHEEL:
        w.bind(seq, handler)


def make_output(master) -> tk.Text:
    frame = ttk.Frame(master)
    txt = tk.Text(frame, wrap="none", font=FONTS["mono"], padx=14, pady=10,
                  background=C["panel"], foreground=C["text"], relief="flat", undo=False,
                  highlightthickness=1, highlightbackground=C["border"],
                  highlightcolor=C["border"], borderwidth=0)
    vsb = ttk.Scrollbar(frame, orient="vertical", command=txt.yview)
    hsb = ttk.Scrollbar(frame, orient="horizontal", command=txt.xview)
    txt.configure(yscrollcommand=vsb.set, xscrollcommand=hsb.set)
    txt.grid(row=0, column=0, sticky="nsew")
    vsb.grid(row=0, column=1, sticky="ns")
    hsb.grid(row=1, column=0, sticky="ew")
    frame.rowconfigure(0, weight=1)
    frame.columnconfigure(0, weight=1)
    for tag, style in tag_styles().items():
        txt.tag_configure(tag, **style)
    txt.frame = frame  # type: ignore[attr-defined]
    return txt


SHORT = {"power": "Power", "load": "IT Load", "ups": "UPS", "battery": "Battery",
         "cooling": "Cooling", "psychro": "RH/Dew pt", "lighting": "Lighting",
         "generator": "Generator", "transformer": "Transformer", "cable": "Cable",
         "earthing": "Earthing", "fire": "Fire", "convert": "Units",
         "liquid": "Liquid", "genstep": "Gen steps", "energy": "PUE/Water", "uptime": "Uptime", "cost": "Cost"}


# Input groups: first field key of each group → heading shown above it
GROUPS = {
    "power": {"known": "Quantity", "phase": "Supply", "target_pf": "Power-factor correction",
              "motor_eff": "Motor"},
    "load": {"racks": "Racks & load", "pue": "Efficiency", "area_method": "Rack layout & area",
             "tariff": "Energy & carbon",
             "pdu_phase": "Rack PDU", "avg_util_pct": "Annual energy"},
    "ups": {"load_kw": "Load", "max_loading_pct": "UPS configuration",
            "input_voltage": "Electrical", "battery_basis": "Battery"},
    "battery": {"mode": "Calculation", "load_kw": "Load & back-up time", "chemistry": "Battery",
                "blocks_per_string": "Installed battery (autonomy mode)",
                "eodv_cell": "UPS DC limits & room", "systems": "Systems & rate limit"},
    "cooling": {"it_kw": "Heat sources", "margin_pct": "Air side", "unit_type": "Cooling units",
                "chw_dt_c": "Plant", "racks": "Site",
                "unit_airflow_m3h": "Unit limits & continuity"},
    "psychro": {"mode": "Calculation", "dry_bulb_c": "Air condition", "altitude_m": "Site",
                "ashrae_class": "ASHRAE check"},
    "lighting": {"area_m2": "Room", "lumens_per_fixture": "Luminaire"},
    "generator": {"ups_input_kva": "Loads", "largest_motor_kw": "Motor starting",
                  "margin_pct": "Margin & site derating", "redundancy": "Gensets",
                  "sfc_l_per_kwh": "Fuel"},
    "transformer": {"load_kva": "Load", "primary_kv": "Transformer",
                    "source_mva": "Short circuit"},
    "cable": {"load_kw": "Circuit", "method": "Installation", "max_vd_pct": "Limits",
              "fault_ka": "Short circuit", "continuous": "NEC options",
              "feeders": "Number of feeders"},
    "earthing": {"soil_rho": "Soil & target", "rod_len_m": "Earth rods",
                 "bldg_len_m": "Building & ring", "fault_ka": "Fault & conductors",
                 "ws_len_m": "White space bonding", "tray_len_m": "Other bonding"},
    "fire": {"agent": "Agent", "room_l": "Protected room", "design_conc": "Design",
             "per_cylinder": "Equipment"},
    "liquid": {"use": "Load", "coolant": "Rack loop", "cdu_kw": "CDU", "fws_c": "Facility water"},
    "genstep": {"unit_kva": "Generators", "ups_kva": "Loads, in connection order"},
    "energy": {"location": "Climate", "system": "Cooling system", "it_kw": "Loads", "liquid_kw": "Liquid cooling",
               "tariff": "Prices & target"},
    "uptime": {"tier": "Tier or uptime %", "ups_systems": "Installed equipment", "utility_mtbf": "Failure data",
               "beta_pct": "Assumptions"},
    "cost": {"years": "Money", "price_ups": "Your unit prices", "ups_systems": "Equipment"},
    "convert": {"value": "Convert", "voltage": "Electrical units", "dt_k": "Flow units"},
}


class CalcBar(tk.Frame):
    """Thin strip above the results: updating… / ✔ calculated at hh:mm:ss / ✖ input error."""

    STATES = {  # state: (fg, bg, flash bg)
        "pending": (C["accent"], "#e8f0fc", None),
        "done": (C["ok"], C["panel"], C["ok_bg"]),
        "error": (C["err"], "#fdecea", None),
    }

    def __init__(self, master):
        super().__init__(master, background=C["panel"], highlightthickness=1,
                         highlightbackground=C["border"])
        self.label = tk.Label(self, anchor="w", font=FONTS["small"], padx=10, pady=3,
                              background=C["panel"], foreground=C["muted"],
                              text="Not calculated yet")
        self.label.pack(side="left", fill="x", expand=True)
        self.progress = tk.Frame(self, height=3, background=C["panel"])
        self.progress.place(relx=0, rely=1.0, anchor="sw", relwidth=0, height=3)
        self._fade: str | None = None
        self._anim: str | None = None

    def _set(self, state: str, text: str) -> None:
        fg, bg, flash = self.STATES[state]
        for job in (self._fade, self._anim):
            if job:
                self.after_cancel(job)
        self._fade = self._anim = None
        start = flash or bg
        self.configure(background=start, highlightbackground=fg if state != "done" else C["border"])
        self.label.configure(text=text, foreground=fg, background=start)
        if flash:  # brief green flash, then settle back to the panel colour
            self._fade = self.after(1500, lambda: (self.configure(background=bg),
                                                   self.label.configure(background=bg)))

    def pending(self, delay_ms: int) -> None:
        self._set("pending", "⟳  Updating…")
        self.progress.configure(background=C["accent"])
        steps, t0 = 10, delay_ms / 10

        def grow(i=1):
            self.progress.place_configure(relwidth=i / steps)
            if i < steps:
                self._anim = self.after(int(t0), lambda: grow(i + 1))
        grow()

    def done(self, res, live: bool) -> None:
        import time
        self.progress.place_configure(relwidth=0)
        w = len(res.warnings)
        extra = f"  ·  {w} warning{'s' if w != 1 else ''}" if w else "  ·  all checks OK"
        self._set("done", f"✔  Calculated at {time.strftime('%H:%M:%S')}"
                          f"{'  ·  live' if live else ''}{extra}")

    def error(self, msg: str) -> None:
        self.progress.place_configure(relwidth=0)
        self._set("error", f"✖  Not calculated — {msg}")


class SummaryCard(tk.Frame):
    """Key results in large type, with OK / warning badges, above the full calculation."""

    MAX_KPIS = 8

    def __init__(self, master):
        super().__init__(master, background=C["panel"], highlightthickness=1,
                         highlightbackground=C["border"], padx=14, pady=10)
        top = tk.Frame(self, background=C["panel"])
        top.pack(fill="x")
        self.title = tk.Label(top, text="Results", font=FONTS["h1"], background=C["panel"],
                              foreground=C["text"], anchor="w")
        self.title.pack(side="left")
        self.badges = tk.Frame(top, background=C["panel"])
        self.badges.pack(side="right")
        self.grid_f = tk.Frame(self, background=C["panel"])
        self.grid_f.pack(fill="x", pady=(8, 0))
        self.msg = tk.Label(self, text="", font=FONTS["small"], background=C["panel"],
                            foreground=C["warn"], anchor="w", justify="left", wraplength=640)
        self.msg.pack(fill="x", pady=(6, 0))
        self.bind("<Configure>", lambda e: self.msg.configure(wraplength=max(200, e.width - 40)))

    @staticmethod
    def _badge(parent, text, fg, bg):
        tk.Label(parent, text=text, font=FONTS["ui_b"], foreground=fg, background=bg,
                 padx=8, pady=2).pack(side="left", padx=(6, 0))

    def update_result(self, res: Result | None, error: str = "") -> None:
        for w in list(self.badges.winfo_children()) + list(self.grid_f.winfo_children()):
            w.destroy()
        if error:
            self.title.configure(text="Could not calculate")
            self._badge(self.badges, "✖ Input error", C["err"], "#fdecea")
            self.msg.configure(text=error, foreground=C["err"])
            return
        if res is None:
            return
        self.title.configure(text=res.title)
        if res.oks:
            self._badge(self.badges, f"✔ {len(res.oks)} OK", C["ok"], C["ok_bg"])
        if res.warnings:
            self._badge(self.badges, f"⚠ {len(res.warnings)} warning"
                        f"{'s' if len(res.warnings) > 1 else ''}", C["warn"], C["warn_bg"])
        items = [(label, value, unit) for label, value, unit in res.outputs.values()
                 if not (isinstance(value, str) and len(value) > 40)][:self.MAX_KPIS]
        if not items and res.sections:  # e.g. unit converter: show the first results
            items = [(st.label, st.value, st.unit) for st in res.sections[0].steps
                     if isinstance(st.value, (int, float, str)) and st.value != ""][:self.MAX_KPIS]
        cols = 4
        for i, (label, value, unit) in enumerate(items):
            cell = tk.Frame(self.grid_f, background=C["panel"])
            cell.grid(row=i // cols, column=i % cols, sticky="nw", padx=(0, 18), pady=(0, 8))
            tk.Label(cell, text=label, font=FONTS["small"], foreground=C["muted"],
                     background=C["panel"], anchor="w", wraplength=130, justify="left").pack(anchor="w")
            row = tk.Frame(cell, background=C["panel"])
            row.pack(anchor="w")
            text = fmt(value)
            # long values ("58.66 / 46.93", part names) in a smaller font so the unit still fits
            tk.Label(row, text=text, font=FONTS["kpi"] if len(text) <= 9 else FONTS["h1"],
                     foreground=C["text"], background=C["panel"]).pack(side="left")
            if unit:
                tk.Label(row, text=" " + unit, font=FONTS["ui"], foreground=C["muted"],
                         background=C["panel"]).pack(side="left", anchor="s", pady=(0, 3))
        for c in range(cols):
            self.grid_f.columnconfigure(c, weight=1, uniform="kpi")
        self.msg.configure(text="\n".join(f"⚠ {w}" for w in res.warnings[:2]),
                           foreground=C["warn"])


class CalcTab(ttk.Frame):
    def __init__(self, master, spec: CalcSpec, app: "App"):
        super().__init__(master)
        self.spec, self.app = spec, app
        self.vars: dict[str, tk.Variable] = {}
        self.widgets: dict[str, tk.Widget] = {}
        self.cells: dict[str, ttk.Frame] = {}  # field → frame around its label
        self.result: Result | None = None
        self.unused: set[str] = set()  # inputs the chosen mode does not use
        self.error: str = ""  # reason the last calculation failed, if it did

        paned = ttk.PanedWindow(self, orient="horizontal")
        paned.pack(fill="both", expand=True)

        left = ttk.Frame(paned, padding=(12, 12, 6, 10))
        ttk.Label(left, text=spec.title, font=FONTS["title"], foreground=C["text"]).pack(anchor="w")
        ttk.Label(left, text=spec.description, wraplength=410, foreground=C["muted"],
                  font=FONTS["small"]).pack(anchor="w", pady=(2, 8))
        if spec.id in REQUIRED:
            key = ttk.Frame(left)
            key.pack(fill="x", pady=(0, 4))
            for text, colour in (("*", "err"), (" required for your project    ", "muted"), ("auto", "accent"),
                                 (" from another tab    others: usual value, change if needed", "muted")):
                ttk.Label(key, text=text, foreground=C[colour], font=FONTS["small"]).pack(side="left")
        self.note = tk.Frame(left, background=C["warn_bg"], highlightthickness=1, highlightbackground=C["mark"])  # see show_marks()
        self.marks: dict[str, str] = {}  # field → "need" (solves the remark) or "open" (example value, to confirm)
        self.shared = ttk.Frame(left)  # settings of another tab repeated here, see share()
        self.shared.pack(fill="x")
        sf = ScrollFrame(left)
        sf.pack(fill="both", expand=True)
        form = sf.inner
        form.columnconfigure(1, weight=1)
        groups = GROUPS.get(spec.id, {})
        row = 0
        for f in spec.fields:
            if f.key in groups:
                ttk.Label(form, text=groups[f.key].upper(), font=FONTS["group"],
                          foreground=C["accent"]).grid(row=row, column=0, columnspan=3, sticky="w",
                                                       pady=(10 if row else 0, 2))
                ttk.Separator(form).grid(row=row + 1, column=0, columnspan=3, sticky="ew", pady=(0, 4))
                row += 2
            self._add_field(form, row, f)
            row += 1
        self.scroll = sf

        if spec.id in self.DATASHEET_KINDS:
            self._datasheet_bar(left, self.DATASHEET_KINDS[spec.id])

        btns = ttk.Frame(left)
        btns.pack(fill="x", pady=(10, 0))
        ttk.Button(btns, text="▶ Calculate", style="Accent.TButton", command=self.calculate).pack(side="left")
        ttk.Button(btns, text="Example values", command=self.load_defaults).pack(side="left", padx=4)
        ttk.Button(btns, text="Copy", command=self.copy).pack(side="left")
        ttk.Button(btns, text="Save…", command=self.save).pack(side="left", padx=4)

        right = ttk.Frame(paned, padding=(6, 12, 12, 10))
        self.calcbar = CalcBar(right)
        self.calcbar.pack(fill="x", pady=(0, 6))
        self.panes = panes = ResultPanes(right)
        panes.pack(fill="both", expand=True)
        self.card = SummaryCard(panes.head)
        self.card.pack(fill="both", expand=True, pady=(0, 4))
        self.charts, calc = panes.charts, panes.calc
        self.out = make_output(calc)
        self.out.frame.pack(fill="both", expand=True)  # type: ignore[attr-defined]

        paned.add(left, weight=0)
        paned.add(right, weight=1)
        self.bind_all_enter(left)
        if spec.id in self.PHASE_VOLTS:
            pk, vk = self.PHASE_VOLTS[spec.id]
            self._last_phase = self.vars[pk].get()
            self.vars[pk].trace_add("write", lambda *_: self._phase_changed())
        if spec.id in self.MODE_INPUTS:
            self.vars[self.MODE_KEY.get(spec.id, "mode")].trace_add(
                "write", lambda *_: self._mode_changed())
            self._mode_changed()
        if spec.id == "load":
            self.vars["rows"].trace_add("write", lambda *_: self._mode_changed())
        if spec.id == "battery":
            self._chemistry = self.vars["chemistry"].get()
            self.vars["chemistry"].trace_add("write", lambda *_: self._chemistry_changed())
        if spec.id == "cooling":
            self._was_dx = False
            self.vars["unit_type"].trace_add("write", lambda *_: self._cooling_type_changed())
        if spec.id == "uptime":
            self.vars["tier"].trace_add("write", lambda *_: self._tier_changed())
            self.vars["target_pct"].trace_add("write", lambda *_: self._target_typed())
        # Live calculation: any input change recalculates this tab shortly after typing stops.
        self._live_after: str | None = None
        self._calculating = False
        for var in self.vars.values():
            var.trace_add("write", lambda *_: self.schedule())
        if hasattr(self, "_part_entry"):  # Enter in the part field looks it up, not Calculate
            self._part_entry.bind("<Return>", lambda e: (self._part_lookup.lookup(), "break")[1])

    DATASHEET_KINDS = {"battery": "battery"}  # tab id → parts kind

    # tab id → function(mode) giving the inputs that mode does not use (shown read-only)
    # tab → (phase field, voltage field); typical voltages per standard and phase
    PHASE_VOLTS = {"power": ("phase", "voltage"), "load": ("pdu_phase", "pdu_voltage"),
                   "convert": ("phase", "voltage")}
    TYPICAL_V = {"IEC": {"3-phase": 400.0, "1-phase": 230.0, "DC": 400.0},
                 "NEC": {"3-phase": 480.0, "1-phase": 208.0, "DC": 380.0}}

    def _phase_changed(self) -> None:
        """Switch the voltage to the typical value for the new phase, unless the user typed one."""
        pk, vk = self.PHASE_VOLTS[self.spec.id]
        new, old = self.vars[pk].get(), self._last_phase
        self._last_phase = new
        typ = self.TYPICAL_V[self.app.std.get()]
        f = next(f for f in self.spec.fields if f.key == vk)
        old_vals = {typ.get(old), f.default_for(self.app.std.get())}
        try:
            cur = float(self.vars[vk].get())
        except (TypeError, ValueError):
            return
        if cur in old_vals and new in typ:
            self.vars[vk].set(typ[new])

    # usual battery per chemistry, the same as in the design wizard: V per battery, DC bus V, Ah, batteries per string, max C
    BATTERY_KEYS = ("block_v", "dc_bus_v", "block_ah", "blocks_per_string", "max_c_rate")
    BATTERIES = {"VRLA (lead-acid)": (12.0, 480.0, 200.0, 40, None), "NiCd": (12.0, 480.0, 200.0, 40, None),
                 "Li-ion LFP": (51.2, 512.0, 100.0, 10, 4.0), "Li-ion NMC": (29.6, 503.2, 67.0, 17, 5.45)}

    def _chemistry_changed(self) -> None:
        """Another battery type brings its usual voltage and size. Values the user typed stay."""
        new, old = self.vars["chemistry"].get(), self._chemistry
        self._chemistry = new
        if self.app.batch or new == old:
            return  # a wizard design brings its own values
        for key, before, after in zip(self.BATTERY_KEYS, self.BATTERIES[old], self.BATTERIES[new]):
            cur = str(self.vars[key].get()).strip()
            if (not cur if before is None else self.app._num(cur) == before):
                self.vars[key].set("" if after is None else after)

    def _cooling_type_changed(self) -> None:
        """Changing between chilled water and DX also changes the typical COP, the system of the yearly PUE and
        the failure data. Values the user typed stay."""
        dx = self.vars["unit_type"].get() == DX_ROW
        was, self._was_dx = self._was_dx, dx
        if self.app.batch or dx == was:
            return  # a wizard design brings its own values
        energy, uptime = self.app.tabs["energy"], self.app.tabs["uptime"]
        num = self.app._num
        t = num(energy.vars["ambient_c"].get())
        t = 40.0 if t is None else t

        def swap(tab: "CalcTab", key: str, old: float, new: float) -> None:
            if num(tab.vars[key].get()) == num(old):
                tab.vars[key].set(new)
        cops = (dx_cop(t), plant_cop(t))
        swap(self, "cop", cops[not was], cops[not dx])
        for key, dx_value in zip(("cool_mtbf", "cool_mttr"), DX_RELIABILITY):
            pair = (dx_value, next(f.default for f in uptime.spec.fields if f.key == key))
            swap(uptime, key, pair[not was], pair[not dx])
        system = energy.vars["system"]
        if dx or system.get() == DX:
            system.set(DX if dx else AIR)

    def share(self, src: "CalcTab", *keys: str) -> None:
        """Repeat inputs of another tab at the top of this one. Both show the same variable, so they cannot differ."""
        ttk.Label(self.shared, text=f"SAME SETTING AS IN THE {SHORT[src.spec.id].upper()} TAB", font=FONTS["group"],
                  foreground=C["accent"]).grid(row=0, column=0, columnspan=2, sticky="w", pady=(4, 2))
        self.shared.columnconfigure(1, weight=1)

        def changed(_e=None) -> None:
            src.calculate(quiet=True)  # passes its results on to this tab
            self.calculate(quiet=True)
        for row, key in enumerate(keys, 1):
            f, var = next(f for f in src.spec.fields if f.key == key), src.vars[key]
            lbl = ttk.Label(self.shared, text=f.label)
            lbl.grid(row=row, column=0, sticky="w", padx=(0, 8), pady=3)
            if f.kind == "bool":
                w = ttk.Checkbutton(self.shared, variable=var, command=changed)
            else:
                w = ttk.Combobox(self.shared, textvariable=var, values=f.choices, state="readonly", width=30)
                w.bind("<<ComboboxSelected>>", changed)
                wheel_scrolls_form(w)
            w.grid(row=row, column=1, sticky="we", pady=3)
            for wid in (lbl, w):
                tip(wid, explain(src.spec.id, key) or f.help)

    def _target(self) -> float | None:
        try:
            return float(str(self.vars["target_pct"].get()).replace(",", "").strip().rstrip("%"))
        except ValueError:
            return None

    def _tier_changed(self) -> None:
        """A Tier fills in its uptime."""
        pct = TIER_CHOICES.get(self.vars["tier"].get())
        if pct is not None and pct != self._target():
            self.vars["target_pct"].set(str(pct))

    def _target_typed(self) -> None:
        """A typed uptime selects the Tier with that value, or "Own value"."""
        pct = self._target()
        tier = next((t for t, p in TIER_CHOICES.items() if p == pct), OWN_TARGET)
        if tier != self.vars["tier"].get():
            self.vars["tier"].set(tier)

    MODE_KEY = {"convert": "unit", "load": "area_method", "ups": "scope", "cooling": "unit_type"}  # field that selects the mode, if not "mode"
    MODE_INPUTS = {
        "convert": lambda u: (set() if u in UNIT_GROUPS["Electrical power"] else {"voltage", "pf"})
        | (set() if u in UNIT_GROUPS["Air flow"] + UNIT_GROUPS["Water flow"] else {"dt_k"}),
        "ups": lambda m: {k for keys in SCOPE_INPUTS.values() for k in keys} - set(SCOPE_INPUTS[m]),
        "cooling": lambda m: {"chw_dt_c", "buffer_min"} if m == DX_ROW else set(),
        "psychro": lambda m: {"rh_pct"} if m.endswith("RH") else {"dew_point_c"},
        "load": lambda m: ({"area_per_rack"} if m.startswith("From") else
                           {"rows", "rack_w_mm", "rack_d_mm", "racks_per_row", "cold_aisle_mm", "hot_aisle_mm",
                            "end_aisle_mm", "perimeter_mm", "support_pct", "rack_weight_kg"}),
        "battery": lambda m: ({"dc_bus_v", "design_margin", "dc_min_v", "dc_max_v"}
                              if m.startswith(("Installed", "Check"))
                              else {"blocks_per_string", "strings"}),
    }

    def _mode_changed(self) -> None:
        """Enable the inputs the chosen mode uses; grey out the others."""
        if len(self.widgets) < len(self.spec.fields):
            return  # still building the form
        mode = str(self.vars[self.MODE_KEY.get(self.spec.id, "mode")].get())
        unused = self.MODE_INPUTS[self.spec.id](mode)
        if self.spec.id == "load" and self.widgets["rack_types"].rows:
            unused = unused | {"racks", "kw_per_rack"}  # total and average of the rack types
        if self.spec.id == "load" and str(self.vars["rows"].get()).strip():
            unused = unused | {"racks_per_row"}  # follows from the rows
        self.unused = unused
        for f in self.spec.fields:
            w = self.widgets[f.key]
            if type(w) is ttk.Entry:
                w.configure(state="readonly" if f.key in unused else "normal")

    def _datasheet_bar(self, master, kind: str) -> None:
        """Part-number field and datasheet buttons (e.g. battery cabinet on the Battery tab)."""
        box = ttk.LabelFrame(master, text="Battery cabinet / module datasheet", padding=6)
        box.pack(fill="x", pady=(8, 0))
        row = ttk.Frame(box)
        row.pack(fill="x")
        ttk.Label(row, text="Part number").pack(side="left")
        self.part_var = tk.StringVar()
        ent = ttk.Entry(row, textvariable=self.part_var, width=18)
        ent.pack(side="left", padx=6)
        tip(ent, "Manufacturer part number of the battery cabinet or module (e.g. APC SYBT5). "
                 "Look up reads chemistry, voltage and Ah from its datasheet.")

        def apply(vals, basis, spec):
            for k, v in vals.items():
                self.set_value(k, v)
            self.calculate(quiet=True)
        lk = PartLookup(self, self.app, kind, self.part_var.get, apply)
        self._part_entry, self._part_lookup = ent, lk
        lk.buttons(box).pack(fill="x", pady=(4, 0))

    # ---------------------------------------------------------------
    def bind_all_enter(self, widget):
        widget.bind("<Return>", lambda e: self.calculate())
        widget.bind("<KP_Enter>", lambda e: self.calculate())
        for child in widget.winfo_children():
            self.bind_all_enter(child)

    def _add_field(self, form, row: int, f: Field):
        if f.kind == "racktypes":
            self.vars[f.key] = var = tk.StringVar(value=f.default)
            self.widgets[f.key] = RackTypes(form, var, self.vars["racks"], self.vars["kw_per_rack"],
                                            lambda _mixed: self._mode_changed(), self.calculate)
            self.widgets[f.key].grid(row=row, column=0, columnspan=3, sticky="ew", pady=3)
            return
        cell = ttk.Frame(form)
        cell.grid(row=row, column=0, sticky="we", padx=(0, 8), pady=3)
        lbl = ttk.Label(cell, text=f.label)
        lbl.pack(side="left")
        if f.key in REQUIRED.get(self.spec.id, ()):
            ttk.Label(cell, text=" *", foreground=C["err"], font=FONTS["ui_b"]).pack(side="left")
        elif (self.spec.id, f.key) in LINKED:
            ttk.Label(cell, text=" auto", foreground=C["accent"], font=FONTS["small"]).pack(side="left")
        default = f.default_for(self.app.std.get())
        if f.kind == "choice":
            var = tk.StringVar(value=default)
            # width=1: let the grid column size it, so the ▼ button is never clipped.
            w = ttk.Combobox(form, textvariable=var, values=f.choices, state="readonly", width=1)
            # Widen the pop-up list so long choices are readable (postoffset = extra width).
            longest = max(FONTS["ui"].measure(c) for c in f.choices or [""]) + 40
            style = f"{self.spec.id}_{f.key}.TCombobox"
            w.configure(style=style, postcommand=lambda w=w, st=style, n=longest: ttk.Style(w).configure(
                st, postoffset=(0, 0, max(0, n - w.winfo_width()), 0)))
            wheel_scrolls_form(w)
        elif f.kind == "bool":
            var = tk.BooleanVar(value=bool(default))
            w = ttk.Checkbutton(form, variable=var)
        else:
            var = tk.StringVar(value="" if default is None else str(default))
            w = ttk.Entry(form, textvariable=var, width=14, justify="right")
        w.grid(row=row, column=1, sticky="we", pady=3)
        unit = ttk.Label(form, text=f.unit, foreground=C["muted"])
        unit.grid(row=row, column=2, sticky="w", padx=(5, 0))
        self.vars[f.key] = var
        self.widgets[f.key] = w
        self.cells[f.key] = cell
        text = explain(self.spec.id, f.key) or f.help
        status = text or (f"{f.label} ({f.unit})" if f.unit else f.label)
        for wid in (lbl, w):
            wid.bind("<Enter>", lambda e, t=status: self.app.status(t), add="+")
            tip(wid, text)

    def values(self, quiet: bool = False) -> dict:
        vals: dict = {}
        for f in self.spec.fields:
            w = self.widgets[f.key]
            if type(w) is ttk.Entry:
                w.configure(style=f"{self.marks[f.key]}.TEntry" if f.key in self.marks else "TEntry")
            raw = self.vars[f.key].get()
            try:
                if f.kind in ("choice", "racktypes"):
                    vals[f.key] = raw
                elif f.kind == "bool":
                    vals[f.key] = bool(raw)
                elif f.kind == "optfloat":
                    vals[f.key] = float(str(raw).replace(",", "").strip().rstrip("%")) if str(raw).strip() else None
                elif f.kind == "int":
                    vals[f.key] = int(float(str(raw).replace(",", "").strip().rstrip("%")))
                else:
                    vals[f.key] = float(str(raw).replace(",", "").strip().rstrip("%"))
            except ValueError:
                if type(w) is ttk.Entry:
                    w.configure(style="Error.TEntry")
                    if not quiet:  # don't move focus into a hidden tab during the chain
                        w.focus_set()
                raise ValueError(f"'{f.label}' must be a number (got '{raw}')." if str(raw).strip() else
                                 f"'{f.label}' is blank: enter a number.") from None
        return vals

    # ---------------------------------------------------------------
    def show_marks(self, text: str, need: list[str], also: str = "") -> None:
        """Colour the fields that solve a remark, and the example values that still have to be confirmed."""
        self.clear_marks()
        rv = self.app.result_tab.review
        todo = [v.field.key for v in rv.to_confirm if v.calc == self.spec.id] if rv else []
        self.marks = {**dict.fromkeys(todo, "open"), **dict.fromkeys(need, "need")}
        self.need_vars = [(self.vars[k], self.vars[k].trace_add("write", lambda *_, k=k: self._marked_changed(k))) for k in self.marks]
        for k in self.marks:
            self._paint(k)
        for w in self.note.winfo_children():
            w.destroy()
        bg = C["warn_bg"]
        top = tk.Frame(self.note, background=bg)
        top.pack(fill="x", padx=8, pady=(5, 0))
        ttk.Button(top, text="✕", width=2, style="Small.TButton", command=self.clear_marks).pack(side="right", anchor="n")
        ttk.Button(top, text="‹ Result", style="Small.TButton", command=lambda: self.app.nb.select(self.app.result_tab)).pack(
            side="right", anchor="n", padx=6)
        self.note_text = tk.Label(top, text=text, font=FONTS["ui"], background=bg, foreground=C["warn"], justify="left", anchor="w", width=1)
        self.note_text.pack(side="left", fill="x", expand=True)
        self.note_text.bind("<Configure>", lambda e: e.widget.configure(wraplength=max(e.width - 4, 60)))
        key = tk.Frame(self.note, background=bg)
        key.pack(fill="x", padx=8, pady=(3, 5))
        for kind, label in (("need", "change or enter one of these"), ("open", "example value: confirm or change")):
            if kind in self.marks.values():
                tk.Label(key, text="   ", background=C[kind], highlightthickness=1, highlightbackground=C["mark"]).pack(side="left")
                tk.Label(key, text=label, font=FONTS["small"], background=bg, foreground=C["muted"]).pack(side="left", padx=(4, 12))
        if also:
            tk.Label(self.note, text=f"Also coloured in: {also}", font=FONTS["small"], background=bg, foreground=C["muted"],
                     anchor="w").pack(fill="x", padx=8, pady=(0, 5))
        self.note.pack(fill="x", pady=(2, 6), before=self.shared)

    def _paint(self, key: str) -> None:
        """Show the colour of one field, or its normal look if it has none."""
        w, kind = self.widgets[key], self.marks.get(key)
        pre = f"{kind}." if kind else ""
        if type(w) is ttk.Entry:
            w.configure(style=pre + "TEntry")
        elif isinstance(w, ttk.Combobox):
            bg = [("readonly", C[kind] if kind else "#ffffff")]
            fg = [("readonly", C["text"])]  # the theme shows a focused one in white
            ttk.Style(w).map(str(w.cget("style")), fieldbackground=bg, selectbackground=bg, foreground=fg, selectforeground=fg)
        elif isinstance(w, ttk.Checkbutton):
            w.configure(style=pre + "TCheckbutton")
        if key in self.cells:
            self.cells[key].configure(style=pre + "TFrame")
            for lbl in self.cells[key].winfo_children():
                lbl.configure(style=pre + "TLabel")

    def _marked_changed(self, key: str) -> None:
        """An example value that was changed is no longer open. Fields of the remark stay until it is solved."""
        if self.marks.get(key) == "open":
            del self.marks[key]
            self._paint(key)

    def clear_marks(self) -> None:
        for var, trace in getattr(self, "need_vars", ()):
            var.trace_remove("write", trace)
        self.need_vars = []
        keys, self.marks = list(self.marks), {}
        for k in keys:
            self._paint(k)
        self.note.pack_forget()

    def keep_marks(self, need: list[str]) -> None:
        """Only these fields still have to be changed for the remark."""
        for k in [k for k, kind in self.marks.items() if kind == "need" and k not in need]:
            del self.marks[k]
            self._paint(k)

    def solved(self) -> None:
        """The remark is gone: say so, and leave only the values still to confirm coloured."""
        self.keep_marks([])
        self.note_text.configure(text="✔ Solved.", foreground=C["ok"])

    def set_value(self, key: str, value) -> None:
        if key not in self.vars:
            return
        if isinstance(value, float):
            value = link_round(value)
        if str(self.vars[key].get()) == str(value):
            return  # unchanged: don't trigger a live recalculation
        self.vars[key].set(value)

    def load_defaults(self) -> None:
        std = self.app.std.get()
        for k in [k for k in self.app._linked if k[0] == self.spec.id]:
            del self.app._linked[k]  # example values re-enable auto-link on this tab
        for f in self.spec.fields:
            d = f.default_for(std)
            if f.kind == "bool":
                self.vars[f.key].set(bool(d))
            else:
                self.vars[f.key].set("" if d is None else d)

    def apply_standard(self, old: str, new: str) -> None:
        """Swap defaults that differ between IEC and NEC if the user left them unchanged."""
        for f in self.spec.fields:
            if f.nec is None:
                continue
            cur = self.vars[f.key].get()
            try:
                unchanged = float(cur) == float(f.default_for(old))
            except (TypeError, ValueError):
                unchanged = False
            if unchanged:
                self.vars[f.key].set(f.default_for(new))

    LIVE_DELAY_MS = 350

    def schedule(self) -> None:
        """Recalculate after the user stops typing (inputs changed)."""
        if self._calculating or self.app.batch or not self.app.live.get():
            return
        if self._live_after:
            self.after_cancel(self._live_after)
        self._live_after = self.after(self.LIVE_DELAY_MS, self._live_calc)
        self.calcbar.pending(self.LIVE_DELAY_MS)

    def _live_calc(self) -> None:
        self._live_after = None
        self.calculate(quiet=True)

    def calculate(self, quiet: bool = False) -> Result | None:
        if self._live_after:  # an explicit calculation replaces a pending live one
            self.after_cancel(self._live_after)
            self._live_after = None
        if self.spec.id == "ups" and self.vars["scope"].get() in LOOP_SCOPES:
            self.app.pull_ups_loads()
        try:
            vals = self.values(quiet)
            res = self.spec.run(vals, self.app.std.get())
        except Exception as exc:  # noqa: BLE001 - report any input/calc error to the user
            self.error = str(exc)
            self.card.update_result(None, str(exc))
            self.calcbar.error(str(exc))
            self.app.status(f"⚠ {self.spec.title}: {exc}")
            self.app.result_tab.schedule()
            if not quiet:
                messagebox.showerror(self.spec.title, str(exc), parent=self)
            return None
        self.result, self.error, self.used = res, "", vals
        self._calculating = True  # writing the result back must not trigger another run
        try:
            if self.spec.id == "psychro":  # show the calculated value in the read-only field
                to_rh = str(self.vars["mode"].get()).endswith("RH")
                key, out = ("rh_pct", "rh") if to_rh else ("dew_point_c", "dew_point")
                self.set_value(key, round(float(res.value(out)), 1))
        finally:
            self._calculating = False
        self.render(res)
        self.app.on_result(self.spec.id, res)
        self.app.status(f"{self.spec.title}: calculated "
                        f"({len(res.warnings)} warning(s)).")
        return res

    def render(self, res: Result) -> None:
        self.calcbar.done(res, self.app.live.get())
        self.card.update_result(res)
        self.charts.show(res.charts)
        self.after_idle(self.panes.fit)
        self.out.configure(state="normal")
        self.out.delete("1.0", "end")
        for text, tag in res.segments():
            self.out.insert("end", text, tag)
        self.out.configure(state="disabled")

    def copy(self) -> None:
        if self.result:
            self.clipboard_clear()
            self.clipboard_append(self.result.to_text())
            self.app.status("Report copied to clipboard.")

    def save(self) -> None:
        if not self.result:
            self.calculate()
        if not self.result:
            return
        path = filedialog.asksaveasfilename(
            parent=self, defaultextension=".txt", initialfile=f"{self.spec.id}_calc.txt",
            filetypes=[("Text", "*.txt"), ("HTML", "*.html")])
        if not path:
            return
        if path.endswith(".html"):
            Path(path).write_text(HTML_HEAD.format(title=self.spec.title, subtitle="")
                                  + self.result.to_html() + "</body></html>", encoding="utf-8")
        else:
            Path(path).write_text(self.result.to_text(), encoding="utf-8")
        self.app.status(f"Saved {path}")


class BomTab(ttk.Frame):
    COLS = ("group", "item", "qty", "unit", "spec")

    def __init__(self, master, app: "App"):
        super().__init__(master, padding=8)
        self.app = app
        top = ttk.Frame(self)
        top.pack(fill="x")
        ttk.Label(top, text="Bill of Materials / Equipment Schedule",
                  font=FONTS["h1"]).pack(side="left")
        ttk.Button(top, text="Export CSV…", command=self.export_csv).pack(side="right")
        ttk.Button(top, text="Refresh", command=self.refresh).pack(side="right", padx=4)
        cb = ttk.Checkbutton(top, text="Include Capacity and Racks tabs", variable=app.extra_tabs,
                             command=self.refresh)
        cb.pack(side="right", padx=(0, 12))
        tip(cb, "The Capacity and Racks tabs are separate studies with their own example equipment. "
                "Tick this to add them to the material list and the exported report.")
        ttk.Label(self, text="Collected from the design tabs. Use 'Run full design' "
                             "to calculate all tabs in sequence.", foreground="#555").pack(anchor="w", pady=4)
        frame = ttk.Frame(self)
        frame.pack(fill="both", expand=True)
        self.tree = ttk.Treeview(frame, columns=self.COLS, show="headings")
        widths = (110, 330, 90, 60, 520)
        for c, w in zip(self.COLS, widths):
            self.tree.heading(c, text=c.capitalize())
            self.tree.column(c, width=w, anchor="e" if c == "qty" else "w", stretch=(c == "spec"))
        vsb = ttk.Scrollbar(frame, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=vsb.set)
        self.tree.pack(side="left", fill="both", expand=True)
        vsb.pack(side="right", fill="y")

    # where a product picked in the design wizard belongs in the list
    PRODUCT_ITEMS = {"ups": r"UPS modules", "battery": r"Battery (?!cabinets|monitoring)", "cooling": r"CRAH / CRAC",
                     "chiller": r"Chillers", "generator": r"Diesel generator set",
                     "transformer": r"Distribution transformer", "fire": r"Agent cylinders"}

    def rows(self, raw: bool = False):
        chosen = ([(self.PRODUCT_ITEMS[cat], p) for cat, p in self.app.design.products.items()]
                  if self.app.design and self.app._design_current() else [])
        for cid in CHAIN + [c.id for c in CALCS if c.id not in CHAIN] + (
                ["capacity"] if self.app.extra_tabs.get() else []):
            res = self.app.results.get(cid)
            if res:
                for b in res.bom:
                    model = next((p.label for item, p in chosen if re.match(item, b.item)), "")
                    yield (b.group, b.item, b.qty if raw else fmt(b.qty), b.unit,
                           f"{model}; {b.spec}" if model else b.spec)

    def refresh(self):
        self.tree.delete(*self.tree.get_children())
        for row in self.rows():
            self.tree.insert("", "end", values=row)

    def export_csv(self):
        path = filedialog.asksaveasfilename(parent=self, defaultextension=".csv",
                                            initialfile="datacenter_BOM.csv",
                                            filetypes=[("CSV", "*.csv")])
        if not path:
            return
        with open(path, "w", newline="", encoding="utf-8") as fh:
            w = csv.writer(fh)
            w.writerow([c.capitalize() for c in self.COLS])
            w.writerows(self.rows(raw=True))
        self.app.status(f"BOM exported to {path}")


class ResultPanes(ttk.PanedWindow):
    """Results column split into resizable panes: summary (head) | charts | full calculation.

    Drag the handles between them; "Expand" gives the full calculation the whole height
    and "Restore" puts the previous layout back.
    """

    def __init__(self, parent, chart_height: int = 270, extra_height: int = 0):
        from .charts import ChartPanel
        super().__init__(parent, orient="vertical")
        self.head = ttk.Frame(self)
        # Optional pane between the summary and the charts (the Capacity tab's diagram)
        self.extra = ttk.Frame(self, height=extra_height) if extra_height else None
        self.extra_height = extra_height
        self.chart_pane = ttk.Frame(self, height=chart_height)
        self.chart_pane.pack_propagate(False)  # keeps its size; drag the handle to change it
        ttk.Label(self.chart_pane, text="CHARTS  ·  hover for values", font=FONTS["group"],
                  foreground=C["muted"]).pack(anchor="w", pady=(4, 3))
        self.charts = ChartPanel(self.chart_pane)
        self.charts.pack(fill="both", expand=True, pady=(0, 4))
        self.calc = ttk.Frame(self)
        bar = ttk.Frame(self.calc)
        bar.pack(fill="x", pady=(4, 3))
        ttk.Label(bar, text="FULL CALCULATION", font=FONTS["group"],
                  foreground=C["muted"]).pack(side="left")
        self._saved: list[int] | None = None
        self.expand_btn = ttk.Button(bar, text="⤢ Expand", style="Small.TButton",
                                     command=self.toggle_expand)
        self.expand_btn.pack(side="right")
        tip(self.expand_btn, "Give the full calculation the whole height (click again to restore). "
                             "You can also drag the handles between the panes.")
        self.add(self.head, weight=0)
        if self.extra is not None:
            self.extra.pack_propagate(False)
            self.add(self.extra, weight=0)
        self.add(self.chart_pane, weight=0)
        self.add(self.calc, weight=1)
        self.chart_height = chart_height
        # set now, not in fit(): charts drawn before the first fit must already put their
        # ◀ ▶ page buttons in the CHARTS heading row instead of over a chart title
        self.charts.paned, self.charts.pane, self.charts.before = self, self.chart_pane, self.calc
        self.user_sized = False  # once a handle is dragged, keep the user's layout
        self.bind("<ButtonRelease-1>", lambda e: setattr(self, "user_sized", True), add="+")
        self.bind("<Configure>", lambda e: self.after_idle(self.fit), add="+")

    def fit(self) -> None:
        """Size the summary pane to its content and the charts to their default height,
        leaving the full calculation at least ~150 px. Skipped after the user drags a handle."""
        if self.user_sized or self._saved is not None:
            return
        total = self.winfo_height()
        if total < 50:
            return
        self.update_idletasks()
        sash = 10
        pos = min(self.head.winfo_reqheight(), int(total * 0.5))
        self.sashpos(0, pos)
        i = 1
        if self.extra is not None:
            pos += sash + self.extra_height
            self.sashpos(i, pos)
            i += 1
        if str(self.chart_pane) in self.panes():
            chart = max(130, min(self.chart_height, total - pos - sash - 160))
            self.sashpos(i, pos + sash + chart)
        self.charts.paned, self.charts.pane, self.charts.before = self, self.chart_pane, self.calc

    def toggle_expand(self) -> None:
        n = len(self.panes()) - 1
        if self._saved is None:
            self.user_sized = True
            self._saved = [self.sashpos(i) for i in range(n)]
            for i in range(n):
                self.sashpos(i, 0)
            self.expand_btn.configure(text="⤡ Restore")
        else:
            for i, pos in enumerate(self._saved[:n]):
                self.sashpos(i, pos)
            self.user_sized = True  # the restore button release is not a drag; keep this layout
            self._saved = None
            self.expand_btn.configure(text="⤢ Expand")


class App(tk.Tk):
    def __init__(self, splash: bool = False):
        super().__init__()
        from .splash import Splash, draw_logo, icon_image
        self._splash = None
        if splash:  # dark-blue DEC start-up screen while the tabs are built
            self.withdraw()
            self._splash = Splash(self, __version__)
        self.title(f"DEC — Datacenter Engineering Calculator v{__version__}")
        self._icon = icon_image(self)
        self.iconphoto(True, self._icon)
        self.geometry("1400x860")
        self.minsize(1240, 640)  # room for the input column, results and header
        self.std = tk.StringVar(value="IEC")
        self.autolink = tk.BooleanVar(value=True)
        self.live = tk.BooleanVar(value=True)  # recalculate as inputs change
        self.extra_tabs = tk.BooleanVar(value=False)  # Capacity / Racks in the BOM and report
        self.design = None  # last design applied from the wizard
        self._wizard = None
        self.wizard_state: dict = {}  # answers and picks, kept while the app runs
        self.batch = False  # True while many fields are set at once (full design, standard switch)
        self.results: dict[str, Result] = {}
        # Last value auto-link wrote into each (tab, field). A field whose value no longer
        # matches was typed by the user and is not overwritten until it is cleared.
        self._linked: dict[tuple[str, str], float] = {}
        self._check: tuple | None = None  # (remark clicked in the Result tab, tabs with coloured fields)
        init_fonts(self)
        self._style()
        self._progress("interface", 0.08)

        # ---- header bar
        bar = tk.Frame(self, background=C["header"], padx=16, pady=10)
        bar.pack(fill="x")
        titles = tk.Frame(bar, background=C["header"])
        titles.pack(side="left")
        logo = tk.Canvas(bar, width=42, height=42, background=C["header"], highlightthickness=0)
        logo.pack(side="left", padx=(0, 12), before=titles)
        draw_logo(logo, 1, 1, 40)
        tk.Label(titles, text="DEC", font=FONTS["app"],
                 foreground=C["header_fg"], background=C["header"]).pack(anchor="w")
        tk.Label(titles, text=f"Datacenter Engineering Calculator  ·  v{__version__}",
                 font=FONTS["small"], foreground=C["header_muted"],
                 background=C["header"]).pack(anchor="w")
        ttk.Button(bar, text="Export report…", style="Header.TButton",
                   command=self.export_html).pack(side="right")
        ttk.Button(bar, text="▶▶ Run full design", style="Accent.TButton",
                   command=self.run_chain).pack(side="right", padx=8)
        wb = ttk.Button(bar, text="Design wizard…", style="Accent.TButton", command=self.open_wizard)
        wb.pack(side="right")
        tip(wb, "Answer a few questions (racks, load, UPS runtime, N / N+1 / 2N) and get UPS, battery, "
                "cooling, generator and transformer options.")
        opts = tk.Frame(bar, background=C["header"])
        opts.pack(side="right", padx=(0, 18))
        row = tk.Frame(opts, background=C["header"])
        row.pack(anchor="e")
        tk.Label(row, text="STANDARD", font=FONTS["group"], foreground=C["header_muted"],
                 background=C["header"]).pack(side="left", padx=(0, 6))
        for s, txt in (("IEC", "IEC / metric"), ("NEC", "NEC / US")):
            rb = ttk.Radiobutton(row, text=txt, value=s, variable=self.std, style="Header.TRadiobutton",
                                 command=self._std_changed)
            rb.pack(side="left", padx=4)
            tip(rb, "IEC: 400/230 V, 50 Hz, mm²" if s == "IEC" else "NEC: 480/208 V, 60 Hz, AWG/kcmil")
        row2 = tk.Frame(opts, background=C["header"])
        row2.pack(anchor="e", pady=(4, 0))
        cb = ttk.Checkbutton(row2, text="Live calculation", variable=self.live,
                             style="Header.TCheckbutton")
        cb.pack(side="left", padx=(0, 12))
        tip(cb, "Recalculate as soon as an input changes, without pressing Calculate. "
                "Linked downstream tabs update too.")
        ttk.Checkbutton(row2, text="Auto-link results to downstream tabs",
                        variable=self.autolink, style="Header.TCheckbutton").pack(side="left")
        self._last_std = "IEC"

        # ---- status bar
        sb = tk.Frame(self, background=C["panel"], highlightthickness=1,
                      highlightbackground=C["border"])
        sb.pack(fill="x", side="bottom")
        self._status = tk.StringVar(value="Ready — each tab opens with example values and "
                                          "recalculates as you change any input.")
        tk.Label(sb, textvariable=self._status, anchor="w", font=FONTS["small"],
                 foreground=C["muted"], background=C["panel"], padx=10, pady=3).pack(
                     side="left", fill="x", expand=True)
        self._summary = tk.StringVar()
        tk.Label(sb, textvariable=self._summary, anchor="e", font=FONTS["small"],
                 foreground=C["text"], background=C["panel"], padx=10, pady=3).pack(side="right")

        # ---- tabs, grouped by discipline (group names are inactive tabs)
        bar = tk.Frame(self, background=C["bg"])  # filled below, once all tabs exist
        bar.pack(fill="x", padx=8, pady=(6, 0))
        self.nb = ttk.Notebook(self, style="Pages.TNotebook")
        self.nb.pack(fill="both", expand=True, padx=8, pady=(0, 6))
        self.tabs: dict[str, CalcTab] = {}
        for i, spec in enumerate(CALCS):
            self._progress(f"{spec.title.split(' —')[0]}", 0.10 + 0.60 * i / len(CALCS))
            self.tabs[spec.id] = CalcTab(self.nb, spec, self)
        self.tabs["battery"].share(self.tabs["ups"], "scope", "battery_basis")
        self.tabs["cooling"].share(self.tabs["liquid"], "use")
        self._progress("capacity planner", 0.72)
        from .capacity_tab import CapacityTab
        self.capacity = CapacityTab(self.nb, self)
        self._progress("racks & PDUs", 0.76)
        from .rack_tab import RackTab
        self.racktab = RackTab(self.nb, self)
        self.bom = BomTab(self.nb, self)
        from .result_tab import ResultTab
        self.result_tab = ResultTab(self.nb, self)
        ref = ttk.Frame(self.nb, padding=8)
        txt = make_output(ref)
        txt.insert("1.0", GLOSSARY + REFERENCE)
        txt.configure(state="disabled")
        txt.frame.pack(fill="both", expand=True)  # type: ignore[attr-defined]
        # row 1: the design inputs in calculation order; row 2: what comes out, then the stand-alone tools at the end
        layout = [("DESIGN", ["load", "ups", "battery", "cooling", "liquid", "lighting", "generator", "transformer", "cable",
                              "earthing", "fire"]),
                  ("RESULTS", [self.result_tab, "uptime", "energy", "genstep", "cost", self.bom]),
                  ("TOOLS", ["power", "convert", "psychro", self.racktab, self.capacity, ref])]
        names = {self.capacity: "Capacity", self.bom: "BOM", self.result_tab: "✔ Result", ref: "Formulas", self.racktab: "Racks"}
        self.tab_buttons: dict[str, tk.Button] = {}  # page → its button; two rows, by discipline
        rows = [tk.Frame(bar, background=C["bg"]) for _ in range(2)]
        for row in rows:
            row.pack(fill="x", pady=1)
        for group, items in layout:
            row = tk.Frame(rows[0 if group == "DESIGN" else 1], background=C["bg"])
            row.pack(side="right" if group == "TOOLS" else "left")
            name = tk.Label(row, text=group, font=FONTS["group"], background=C["bg"], foreground=C["muted"], anchor="w",
                            width=0 if group == "TOOLS" else 8)
            name.pack(side="left", padx=(2, 4))
            tip(name, {"DESIGN": "Enter your data here, from left to right. Each tab passes its result on to the next ones.",
                       "RESULTS": "What the design gives: checks, uptime, energy, cost and material list.",
                       "TOOLS": "Converters and separate studies. What you enter here does not change the design."}[group])
            for it in items:
                w = self.tabs[it] if isinstance(it, str) else it
                text = SHORT.get(it, it) if isinstance(it, str) else names[it]
                self.nb.add(w, text=text)
                b = tk.Button(row, text=text, font=FONTS["ui"], relief="flat", borderwidth=0, padx=8, pady=3,
                              highlightthickness=1, highlightbackground=C["border"], highlightcolor=C["accent"],
                              cursor="hand2", command=lambda w=w: self.nb.select(w))
                b.pack(side="left", padx=(0, 2))
                self.tab_buttons[str(w)] = b
        self.nb.bind("<<NotebookTabChanged>>", lambda _e: self._mark_tab())
        self.nb.enable_traversal()  # Ctrl+Tab still goes through all pages
        self._mark_tab()
        self.nb.select(self.tabs["load"])

        menu = tk.Menu(self)
        fm = tk.Menu(menu, tearoff=False)
        fm.add_command(label="Design wizard…", command=self.open_wizard)
        fm.add_command(label="Run full design", command=self.run_chain)
        fm.add_command(label="Export report (HTML)…", command=self.export_html)
        fm.add_command(label="Export BOM (CSV)…", command=self.bom.export_csv)
        fm.add_separator()
        fm.add_command(label="Quit", command=self.destroy)
        menu.add_cascade(label="File", menu=fm)
        hm = tk.Menu(menu, tearoff=False)
        hm.add_command(label="About", command=self.about)
        view = tk.Menu(menu, tearoff=0)
        view.add_command(label="Full screen", accelerator="F11", command=lambda: toggle_full_screen(self))
        menu.add_cascade(label="View", menu=view)
        self.bind("<F11>", lambda _e: toggle_full_screen(self))
        self.bind("<Escape>", lambda _e: escape(self, close=False))
        menu.add_cascade(label="Help", menu=hm)
        self.config(menu=menu)

        # Show worked examples immediately.
        if self._splash is not None:
            self._progress("worked examples", 0.80)
            self.run_chain(quiet=True, select=False)
            self._splash.finish(self._show)
        else:
            self.after(50, lambda: self.run_chain(quiet=True, select=False))

    def _progress(self, text: str, frac: float) -> None:
        if self._splash is not None:
            self._splash.step(text, frac)

    def _show(self) -> None:
        """Close the splash and open the main window."""
        self._splash = None
        self.deiconify()
        self.lift()
        self.focus_force()

    def _style(self):
        st = ttk.Style(self)
        if "clam" in st.theme_names():
            st.theme_use("clam")
        self.configure(background=C["bg"])
        st.configure(".", background=C["bg"], foreground=C["text"], font=FONTS["ui"],
                     bordercolor=C["border"], lightcolor=C["bg"], darkcolor=C["border"],
                     troughcolor=C["bg"], focuscolor=C["accent"])
        st.configure("TFrame", background=C["bg"])
        st.configure("TLabel", background=C["bg"], foreground=C["text"])
        st.configure("TLabelframe", background=C["bg"], bordercolor=C["border"])
        st.configure("TLabelframe.Label", background=C["bg"], foreground=C["accent"],
                     font=FONTS["ui_b"])
        st.configure("TButton", padding=(10, 4), background="#e9edf2", bordercolor=C["border"])
        st.map("TButton", background=[("active", "#dde3ea")])
        st.configure("Accent.TButton", font=FONTS["ui_b"], background=C["accent"],
                     foreground="#ffffff", bordercolor=C["accent_dark"], padding=(12, 5))
        st.map("Accent.TButton", background=[("active", C["accent_dark"]), ("pressed", C["accent_dark"])],
               foreground=[("disabled", "#cfd8e3")])
        st.configure("Header.TButton", background="#1d3d63", foreground="#ffffff",
                     bordercolor="#2b4f7a", padding=(10, 5))
        st.map("Header.TButton", background=[("active", "#28507f")])
        for w in ("Header.TRadiobutton", "Header.TCheckbutton"):
            st.configure(w, background=C["header"], foreground=C["header_fg"], font=FONTS["ui"],
                         indicatorbackground="#ffffff", indicatorforeground=C["header"])
            st.map(w, background=[("active", C["header"])], foreground=[("active", "#ffffff")])
        st.configure("TEntry", fieldbackground="#ffffff", bordercolor=C["border"], padding=(4, 2))
        st.map("TEntry", fieldbackground=[("readonly", C["readonly"])],
               foreground=[("readonly", C["muted"])])
        st.configure("Error.TEntry", fieldbackground="#ffcdd2")
        for kind in ("need", "open"):  # fields coloured from the Result tab
            for w in ("TFrame", "TLabel", "TCheckbutton"):
                st.configure(f"{kind}.{w}", background=C[kind])
            st.map(f"{kind}.TCheckbutton", background=[("active", C[kind])])
            st.configure(f"{kind}.TEntry", fieldbackground=C[kind], bordercolor=C["mark"], lightcolor=C["mark"])
            st.map(f"{kind}.TEntry", fieldbackground=[("readonly", C[kind])], foreground=[("readonly", C["text"])])
        st.configure("TCombobox", fieldbackground="#ffffff", padding=(4, 2))
        st.map("TCombobox", fieldbackground=[("readonly", "#ffffff")])
        st.configure("TCheckbutton", background=C["bg"])
        st.layout("Pages.TNotebook.Tab", [])  # the pages are chosen with the buttons above
        st.configure("Muted.TLabel", foreground=C["muted"], background=C["bg"], font=FONTS["small"])
        st.configure("Pages.TNotebook", background=C["bg"], borderwidth=0, tabmargins=(0, 0, 0, 0))
        st.configure("TNotebook", background=C["bg"], borderwidth=0, tabmargins=(0, 0, 0, 0))
        st.configure("TNotebook.Tab", padding=(9, 5), font=FONTS["ui"], background="#e4e8ee",
                     foreground=C["text"], bordercolor=C["border"])
        st.map("TNotebook.Tab",
               background=[("selected", C["panel"]), ("disabled", C["bg"]), ("active", "#eef2f7")],
               foreground=[("selected", C["accent"]), ("disabled", C["muted"])],
               expand=[("selected", (0, 2, 0, 0))])
        st.configure("Treeview", rowheight=24, background=C["panel"], fieldbackground=C["panel"])
        st.configure("Treeview.Heading", font=FONTS["ui_b"], background="#e9edf2",
                     foreground=C["text"], relief="flat")
        st.configure("TSeparator", background=C["border"])
        # Visible, easy-to-grab drag handles between resizable panes
        st.configure("Sash", sashthickness=10, gripcount=24, background="#dde3ea",
                     lightcolor="#f7f9fb", darkcolor="#b8c2cf", bordercolor="#c9d1db")
        st.configure("Small.TButton", padding=(6, 1), font=FONTS["small"])

    # ---------------------------------------------------------------
    def status(self, text: str) -> None:
        self._status.set(text)
        if hasattr(self, "_summary"):
            warns = sum(len(r.warnings) for r in self.results.values())
            self._summary.set(f"Standard: {self.std.get()}   ·   {len(self.results)} tabs calculated"
                              f"   ·   {warns} warning{'s' if warns != 1 else ''}")

    def _std_changed(self):
        new = self.std.get()
        self.batch = True
        try:
            for tab in self.tabs.values():
                tab.apply_standard(self._last_std, new)
            self.capacity.apply_standard(self._last_std, new)
            self.racktab.apply_standard(self._last_std, new)
        finally:
            self.batch = False
        self._last_std = new
        self.run_chain(quiet=True, select=False)
        self.status(f"Standard switched to {new}; all tabs recalculated.")

    def _mark_tab(self) -> None:
        current = self.nb.select()
        for page, b in self.tab_buttons.items():
            on = page == current
            b.configure(background=C["accent"] if on else "#e4e8ee", foreground="#ffffff" if on else C["text"],
                        activebackground=C["accent"] if on else C["panel"], activeforeground="#ffffff" if on else C["text"])

    def on_result(self, cid: str, res: Result) -> None:
        self.results[cid] = res
        if self.autolink.get():
            for (src, key), targets in LINKS.items():
                if src == cid and key in res.links:
                    for dst, fkey in targets:
                        self._push_link(dst, fkey, res.links[key])
        self._check_solved(cid)
        self.bom.refresh()
        self.result_tab.schedule()

    def open_check(self, check) -> None:
        """Open the tab where a remark of the Result tab can be solved, with the fields for it coloured."""
        self.clear_check()
        need: dict[str, list[str]] = {}
        for cid, key in check.fields:
            if key not in self.tabs[cid].unused:  # greyed out: it has no effect with the present choices
                need.setdefault(cid, []).append(key)
        first = next(iter(need), check.calc)
        if need:
            self._check = (check, list(need))
            names = {c: SHORT[c] for c in need}
            for cid, keys in need.items():
                self.tabs[cid].show_marks(("" if cid == check.calc else f"{SHORT[check.calc]}: ") + check.text, keys,
                                          ", ".join(n for c, n in names.items() if c != cid))
        self.open_field(first, need[first][0] if need else "")

    def clear_check(self) -> None:
        for tab in self.tabs.values():
            tab.clear_marks()
        self._check = None

    def _check_solved(self, cid: str) -> None:
        """After a calculation of ``cid``: is the remark that was clicked gone?"""
        if not self._check or self._check[0].calc != cid:
            return
        check, tabs = self._check
        now = ""
        if check.rule:
            now = "" if check.level == "error" else next((w for w in self.results[cid].warnings if re.search(check.rule, w)), "")
            gone = not now
        else:  # a value typed over a linked one: solved when it is the linked value again
            at = check.fields[0]
            gone = any(at in targets and src in self.results and self._num(self.tabs[cid].vars[at[1]].get()) == link_round(self.results[src].links[k])
                       for (src, k), targets in LINKS.items() if src in self.results and k in self.results[src].links)
        if gone:
            for c in tabs:
                self.tabs[c].solved()
            self._check = None
        elif now:  # still there, perhaps for fewer fields: a price that was entered is done
            left = hints.fields(cid, now)
            for c in tabs:
                self.tabs[c].keep_marks([k for t, k in left if t == c])
                self.tabs[c].note_text.configure(text=("" if c == cid else f"{SHORT[cid]}: ") + now)

    def open_field(self, cid: str, key: str = "") -> None:
        """Show a tab and, if given, the input ``key`` in it."""
        tab = self.tabs[cid]
        self.nb.select(tab)
        if key:
            self.update_idletasks()
            w = tab.widgets[key]
            y, height = w.winfo_rooty() - tab.scroll.inner.winfo_rooty(), max(1, tab.scroll.inner.winfo_height())
            tab.scroll.canvas.yview_moveto(max(0, y - 80) / height)
            w.focus_set()

    @staticmethod
    def _num(v):
        try:
            return link_round(float(str(v).replace(",", "")))
        except (TypeError, ValueError):
            return None

    def _push_link(self, dst: str, fkey: str, value) -> None:
        """Write a linked value unless the user has typed their own value into the field."""
        tab = self.tabs[dst]
        if fkey not in tab.vars:
            return
        cur = str(tab.vars[fkey].get()).strip()
        last = self._linked.get((dst, fkey))
        if last is not None and cur and self._num(cur) != last:
            return  # manual override: keep the user's number
        if isinstance(value, float) and any(f.key == fkey and f.kind == "int" for f in tab.spec.fields):
            value = int(value)
        tab.set_value(fkey, value)
        self._linked[(dst, fkey)] = self._num(tab.vars[fkey].get())

    def pull_ups_loads(self) -> None:
        """Bring the loads of later tabs to the UPS tab again: "Example values" there resets them to 0."""
        if self.autolink.get():
            for (src, key), targets in LINKS.items():
                for dst, fkey in targets:
                    if dst == "ups" and fkey in UPS_LOOP and src in self.results:
                        self._push_link(dst, fkey, self.results[src].links[key])

    def open_wizard(self) -> None:
        from .wizard import DesignWizard
        if self._wizard is not None and self._wizard.winfo_exists():
            self._wizard.deiconify()
            self._wizard.lift()
            return
        self._wizard = DesignWizard(self)

    def kept_inputs(self) -> dict:
        """The user's prices and failure data, for the wizard; empty or wrong entries keep the default."""
        out = {}
        for cid, key in USER_KEPT:
            if (cid, key) == ("uptime", "tier"):
                out[cid, key] = self.tabs[cid].vars[key].get()
                continue
            try:
                val = float(str(self.tabs[cid].vars[key].get()).replace(",", "").strip().rstrip("%"))
            except ValueError:
                continue
            whole = any(f.key == key and f.kind == "int" for f in self.tabs[cid].spec.fields)
            out[cid, key] = int(val) if whole else val
        return out

    def apply_design(self, d) -> None:
        """Fill the design tabs from a wizard design and calculate them."""
        if self.std.get() != d.std:
            self.std.set(d.std)
            self._std_changed()
        self.batch = True
        try:
            for cid, vals in d.values.items():
                for key, val in vals.items():
                    if (cid, key) in USER_KEPT:
                        continue
                    # not set_value(): it rounds to 2 decimals, and 0.285 L/kWh must stay 0.285
                    self.tabs[cid].vars[key].set("" if val is None else val)
        finally:
            self.batch = False
        # Forget earlier manual overrides. Inputs the design sets itself are marked with a value
        # that never matches, so auto-link leaves them alone.
        for targets in LINKS.values():
            for dst, fkey in targets:
                self._linked[(dst, fkey)] = (float("nan") if (dst, fkey) in d.fixed
                                             else self._num(self.tabs[dst].vars[fkey].get()))
        self.design = d
        self.run_chain()
        self.status(f"Design applied: {d.answers['racks']} racks, {d.answers['method']}. "
                    "Every tab shows its calculation; the material list is in the BOM tab.")

    def diagram(self):
        """(end-to-end diagram of the tabs, "") or (None, why there is none)."""
        from .. import diagram as dg
        if self._design_current():
            return dg.build(self.design), ""  # with the products picked in the wizard
        need = [*dg.NEEDED, "liquid"]
        missing = [SHORT[c] for c in need if self.tabs[c].error or self.tabs[c].result is None]
        if missing:
            return None, f"No diagram yet. Press Run full design, or correct: {', '.join(missing)}."
        results = {c: t.result for c, t in self.tabs.items() if t.result is not None and not t.error}
        return dg.build(dg.from_tabs({c: self.tabs[c].used for c in results}, results)), ""

    def _design_current(self) -> bool:
        """True while the tabs still hold the inputs of the wizard design."""
        if self.design is None or self.design.std != self.std.get():
            return False

        def same(cur, val) -> bool:
            if val is None:
                return not str(cur).strip()
            if isinstance(val, (int, float)) and not isinstance(val, bool):
                return self._num(cur) == self._num(val)
            return cur == val
        return all(same(self.tabs[cid].vars[k].get(), v)
                   for cid, vals in self.design.values.items() for k, v in vals.items()
                   if (cid, k) != ("psychro", "rh_pct") and (cid, k) not in USER_KEPT)  # that tab writes its result there

    def run_chain(self, quiet: bool = False, select: bool = True):
        failed = []
        self.batch = True  # linked values set below must not queue live recalculations
        ups = self.tabs["ups"].vars
        try:
            if ups["scope"].get() in LOOP_SCOPES and self.autolink.get():
                for _ in range(MAX_ROUNDS):  # the UPS load depends on later tabs: repeat until it is stable
                    before = [ups[k].get() for k in UPS_LOOP]
                    for cid in CHAIN[:CHAIN.index("generator") + 1]:
                        self.tabs[cid].calculate(quiet=True)
                    if before == [ups[k].get() for k in UPS_LOOP]:
                        break
            for cid in CHAIN + [c.id for c in CALCS if c.id not in CHAIN]:
                tab = self.tabs[cid]
                if tab.calculate(quiet=True) is None:
                    failed.append(f"• {BY_ID[cid].title}: {tab.error}")
                    self.results.pop(cid, None)  # don't report a stale result for a failed tab
        finally:
            self.batch = False
        if self.capacity.calculate(quiet=True) is None:
            failed.append("• Capacity: " + self._status.get().removeprefix("⚠ Capacity: "))
            self.results.pop("capacity", None)
        if self.racktab.calculate(quiet=True) is None:
            failed.append("• Racks: " + self._status.get().removeprefix("⚠ Racks: "))
            self.results.pop("racks", None)
        self.bom.refresh()
        if failed and not quiet:
            messagebox.showwarning("Run full design", "Could not calculate:\n\n" + "\n".join(failed),
                                   parent=self)
        warns = sum(len(r.warnings) for r in self.results.values())
        self.status(f"Full design calculated: {len(self.results)} tabs, {warns} warning(s). "
                    "The Result tab shows what to check; the material list is in BOM.")
        if select:
            self.nb.select(self.result_tab)
            self.result_tab.refresh()

    def export_html(self):
        if not self.results:
            self.run_chain(quiet=True, select=False)
        path = filedialog.asksaveasfilename(parent=self, defaultextension=".html",
                                            initialfile="datacenter_design_report.html",
                                            filetypes=[("HTML", "*.html"), ("Text", "*.txt")])
        if not path:
            return
        extra = ["capacity", "racks"] if self.extra_tabs.get() else []
        order = list(dict.fromkeys(c for c in CHAIN + [c.id for c in CALCS] + extra if c in self.results))
        results = [self.results[c] for c in order]
        svg = ""
        if self._design_current():  # not once the tabs were changed after the wizard
            # prices and failure data may have been changed since: show the values of the tabs
            self.design.results.update({c: self.results[c] for c in ("energy", "uptime", "cost") if c in self.results})
            results.insert(0, self.design.summary())
        dg = self.diagram()[0]
        if dg:
            from ..diagram import to_svg
            svg = f"<section><h2>End-to-end diagram</h2>{to_svg(dg)}</section>"
        stamp = _dt.datetime.now().strftime("%Y-%m-%d %H:%M")
        if path.endswith(".txt"):
            body = "\n\n".join(r.to_text() for r in results) + "\n\n" + REFERENCE
            Path(path).write_text(body, encoding="utf-8")
        else:
            import html as _h
            bom_rows = "".join(f"<tr>{''.join(f'<td>{_h.escape(str(v))}</td>' for v in row)}</tr>"
                               for row in self.bom.rows())
            bom = ("<section><h2>Bill of Materials</h2><table border=1 cellpadding=4 "
                   "style='border-collapse:collapse;font-size:13px'><tr><th>Group</th><th>Item</th>"
                   f"<th>Qty</th><th>Unit</th><th>Specification</th></tr>{bom_rows}</table></section>")
            doc = (HTML_HEAD.format(title="Datacenter Design Calculation Report",
                                    subtitle=f"Standard basis: {self.std.get()} — generated {stamp}")
                   + svg + "".join(r.to_html() for r in results) + bom
                   + f"<section><pre>{_h.escape(REFERENCE)}</pre></section></body></html>")
            Path(path).write_text(doc, encoding="utf-8")
            if messagebox.askyesno("Export", "Report saved. Open it in the browser?", parent=self):
                webbrowser.open(Path(path).as_uri())
        self.status(f"Report exported to {path}")

    def about(self):
        messagebox.showinfo(
            "About DEC", f"DEC — Datacenter Engineering Calculator v{__version__}\n\n"
            "Electrical, UPS, battery, generator, transformer, cable, cooling, psychrometrics, "
            "earthing, fire suppression and lighting calculations, plus liquid cooling, generator load steps, yearly PUE and "
            "water, uptime and cost, with full calculation base.\n\n"
            "Preliminary design tool. Verify results against current codes, local regulations "
            "and manufacturer data.", parent=self)


def main():
    app = App(splash=True)
    app.mainloop()


if __name__ == "__main__":
    main()
