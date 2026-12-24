"""Design wizard: questions on the left, equipment offer on the right.

A guide strip at the top leads through the window step by step (GUIDE).
Every change recalculates the offer (dccalc.design).  Picking another option carries it through
to the later equipment.  "Use this design" (or "Finish" in the guide) fills the calculator tabs.
"Update sources" checks the web sources of the listed products in the background.
"""

from __future__ import annotations

import queue
import threading
import tkinter as tk
import webbrowser
from tkinter import messagebox, ttk

from .. import diagram, sources
from ..core.cooling import DX_ROW
from ..core.report import fmt
from ..design import (CATEGORIES, COMPARE_ROWS, METHOD_NOTE, METHODS, QUESTIONS, Design, compare_methods,
                      default_answers, design, racks_label)
from ..products import CHECK, DISCLAIMER, FAIL, NONE_FOUND, OK, Product, checks, suggest
from .app import C, FONTS, ScrollFrame, wheel_scrolls_form
from .diagram_ui import open_diagram, save_diagram
from .parts_ui import escape, tip, toggle_full_screen
from .rack_types import RackTypes

DELAY_MS = 350
COLS = 4  # options shown per row

# Guide steps: (title, what to do, heading it points to). The target is a question group or an offer heading.
METHODS_H, EQUIPMENT_H, CHECK_H = "Compare design methods", CATEGORIES["ups"], "Check these points"
ASSUME_H, DIAGRAM_H = "Assumptions", "End-to-end diagram"
GUIDE: list[tuple[str, str, str]] = [
    ("Enter your racks", "On the left, choose IEC or NEC, then type the number of racks, the rows they stand in and the kW per rack. If they differ, click \"Racks with different kW\". Keep the "
     "example value where you are not sure. Point at any field to see what it means.", "Rack load"),
    ("Choose the redundancy", "N has no spare, N+1 has one spare unit per group, 2N has two complete systems. "
     "Generators and cooling can use a different method.", "Design method"),
    ("Set the UPS runtime and battery", "Enter how many minutes the battery must carry the load; 5-15 min is usual "
     "with generators. Choose which loads the battery carries: IT only, IT with lighting, IT with cooling fans & pumps, or all. Leave the battery type at \"No preference\" to get a recommendation.", "UPS & battery"),
    ("Describe the site", "Enter the altitude, maximum outdoor temperature and utility voltage. Choose the nearest "
     "city for the yearly PUE. Fill in room length and width only if the racks must fit in an existing room.", "Site"),
    ("Set the fuel and cooling", "Enter the number of diesel generators, for example 2 or 4, or leave it blank "
     "for a recommendation; then the hours of fuel. Choose chilled water or DX. Tick liquid cooling if the servers use it "
     "(usual above about 30 kW per rack).", "Diesel & cooling"),
    ("Compare N, N+1 and 2N", "The offer on the right is already calculated from your answers. See what each method "
     "needs; click its name to switch to it.", METHODS_H),
    ("Choose the equipment", "Scroll down from UPS to fire suppression. The recommended option is already selected; "
     "click another card to change it. Choosing a product below the cards is optional.", EQUIPMENT_H),
    ("See the whole design", "From top to bottom: utility and each diesel generator, the distribution panels (DP) of your "
     "design method, UPS, racks and cooling. \"Open large\" shows it in its own window.", DIAGRAM_H),
    ("Check the warnings", "Read the points to check and the assumptions. If something does not fit your site, change "
     "the answer or option; the offer updates at once.", CHECK_H),
    ("Get your result", "Press \"Finish\" to fill the calculator tabs, the material list (BOM) and the report with this design "
     "(same as \"Use this design\"). Then enter your unit prices in the Cost tab. \"Copy offer\" copies the offer as text.", ""),
]


def _wrap(lbl: tk.Label) -> tk.Label:
    """Wrap the text to the width the layout gives the label (small windows).

    width=1 keeps the requested width constant. Otherwise the wrapping changes the requested width, the
    layout answers with another width, and the two can go on for ever."""
    lbl.configure(anchor="w", justify="left", width=1)

    def fit(e):
        wrap = max(e.width - 4, 60)
        if wrap != int(str(lbl.cget("wraplength"))):
            lbl.configure(wraplength=wrap)
    lbl.bind("<Configure>", fit, add="+")
    return lbl


# answers that depend on the project; the others hold a usual value or may stay blank
MUST_CHECK = {"racks", "kw_per_rack", "method", "runtime_min", "altitude_m", "ambient_c", "room_h", "location", "primary_kv", "fuel_h"}


class DesignWizard(tk.Toplevel):
    def __init__(self, app):
        super().__init__(app)
        self.app = app
        self.title("DEC — Design wizard")
        self.configure(background=C["bg"])
        self.geometry(f"{min(1280, self.winfo_screenwidth() - 40)}x{min(820, self.winfo_screenheight() - 80)}")
        self.minsize(980, 560)
        # not transient(app): GNOME and others do not let a dialog of another window be maximized
        self.vars: dict[str, tk.StringVar] = {}
        self.entries: dict[str, tk.Widget] = {}
        self.choices: dict[str, str] = {}   # category → option the user picked
        self.current: Design | None = None
        self._after: str | None = None
        self._poll: str | None = None       # waiting for "Update sources"
        self._source_q: queue.Queue = queue.Queue()
        self.source_data = sources.load()
        sources.apply(self.source_data)
        state = app.wizard_state
        self.choices.update(state.get("choices", {}))
        self.std = tk.StringVar(value=state.get("std", app.std.get()))
        self._last_std = self.std.get()

        # ---- buttons (packed first so they stay visible in a small window)
        foot = tk.Frame(self, background=C["panel"], padx=14, pady=10, highlightthickness=1,
                        highlightbackground=C["border"])
        foot.pack(side="bottom", fill="x")
        self.use = ttk.Button(foot, text="Use this design", style="Accent.TButton", command=self.apply)
        self.use.pack(side="right")
        ttk.Button(foot, text="Close", command=self.destroy).pack(side="right", padx=8)
        self.copy_b = ttk.Button(foot, text="Copy offer", command=self.copy)
        self.copy_b.pack(side="right")
        self.reset_b = ttk.Button(foot, text="Use all recommended", command=self.reset)
        self.reset_b.pack(side="right", padx=8)
        self.msg = _wrap(tk.Label(foot, text="", font=FONTS["small"], background=C["panel"],
                                  foreground=C["muted"], wraplength=360))
        self.msg.pack(side="left", fill="x", expand=True)

        self.step = min(max(state.get("step", 0), 0), len(GUIDE) - 1)
        self.guide_on = state.get("guide", True)
        self.q_heads: dict[str, ttk.Label] = {}      # question group → its heading
        self.offer_heads: dict[str, tk.Label] = {}   # offer section → its heading, rebuilt with the offer
        self.guide_b = ttk.Button(foot, command=self.toggle_guide)
        self.guide_b.pack(side="left", padx=(0, 12), before=self.msg)
        self._guide_strip()
        self._questions()
        for k, v in state.get("answers", {}).items():
            self.vars[k].set(v)
        self.choices.update(state.get("choices", {}))  # setting the cooling and battery type above cleared their picks
        right = ttk.Frame(self, padding=(4, 12, 12, 8))
        right.pack(side="left", fill="both", expand=True)
        self.head = tk.Frame(right, background=C["bg"])
        self.head.pack(fill="x", padx=(8, 0))
        sf = ScrollFrame(right)
        sf.pack(fill="both", expand=True)
        self.body, self._canvas = sf.inner, sf.canvas
        self.bind("<Escape>", lambda _e: escape(self))
        self.bind("<F11>", lambda _e: toggle_full_screen(self))
        self.recalc()
        if self.guide_on and self.step:  # reopened in the middle of the guide
            self.go(self.step)

    # ------------------------------------------------------------ guide
    def _guide_strip(self) -> None:
        bg = "#eaf1fb"
        self.strip_box = tk.Frame(self, background=bg)
        self.strip_box.pack(side="top", fill="x")
        self.strip = tk.Frame(self.strip_box, background=bg, padx=14, pady=8)
        nav = tk.Frame(self.strip, background=bg)
        nav.pack(side="right", padx=(12, 0))
        self.back_b = ttk.Button(nav, text="‹ Back", command=lambda: self.go(self.step - 1))
        self.back_b.pack(side="left", padx=(0, 6))
        self.next_b = ttk.Button(nav, text="Next ›", style="Accent.TButton", command=self.forward)
        self.next_b.pack(side="left")
        # room for two text lines, so the buttons stay in place from step to step
        tk.Frame(self.strip, background=bg, width=1, height=FONTS["ui_b"].metrics("linespace")
                 + 2 * FONTS["ui"].metrics("linespace") + 8).pack(side="left")
        self.g_title = tk.Label(self.strip, font=FONTS["ui_b"], background=bg, foreground=C["accent"], anchor="w")
        self.g_title.pack(fill="x")
        self.g_text = _wrap(tk.Label(self.strip, font=FONTS["ui"], background=bg, foreground=C["text"]))
        self.g_text.pack(fill="x")

    def toggle_guide(self) -> None:
        self.guide_on = not self.guide_on
        if self.guide_on:
            self.go(self.step)
        else:
            self._show_guide()

    def forward(self) -> None:
        """Next step; on the last step: finish and use the design."""
        if self.step < len(GUIDE) - 1:
            self.go(self.step + 1)
        else:
            self.apply()

    def _sync_next(self) -> None:
        last = self.step == len(GUIDE) - 1
        self.next_b.configure(text="Finish ✓" if last else "Next ›")
        self.next_b.state(["disabled" if last and (self.current is None or self._after) else "!disabled"])

    def go(self, step: int) -> None:
        """Show a guide step and scroll to the part of the window it is about."""
        self.step = min(max(step, 0), len(GUIDE) - 1)
        self._show_guide()
        self.update_idletasks()  # the headings need their final position
        target = self._target()
        if target is not None:
            canvas = self._q_canvas if target in self.q_heads.values() else self._canvas
            inner = target.master
            canvas.yview_moveto(max(target.winfo_y() - 6, 0) / max(inner.winfo_height(), 1))

    def _target(self) -> tk.Widget | None:
        key = GUIDE[self.step][2]
        if key == CHECK_H and key not in self.offer_heads:  # no warnings
            key = ASSUME_H
        return self.q_heads.get(key) or self.offer_heads.get(key)

    def _show_guide(self) -> None:
        """Texts, buttons and highlighted heading. Does not scroll, so it can follow every recalculation."""
        self.guide_b.configure(text="Hide guide" if self.guide_on else "Show guide")
        for h in (*self.q_heads.values(), *self.offer_heads.values()):
            h.configure(background=C["bg"], foreground=C["accent"])
        if not self.guide_on:
            self.strip.pack_forget()
            self.strip_box.configure(height=1)  # an emptied frame keeps its old height
            return
        self.strip.pack(fill="x")
        title, text, key = GUIDE[self.step]
        if self.current is None and key not in self.q_heads:
            text = "There is no offer yet. First correct the answer named in the red message below."
        self.g_title.configure(text=f"Step {self.step + 1} of {len(GUIDE)}:  {title}")
        self.g_text.configure(text=text)
        self.back_b.state(["!disabled" if self.step else "disabled"])
        self._sync_next()
        target = self._target()
        if target is not None:
            target.configure(background=C["accent"], foreground="#ffffff")  # type: ignore[call-arg]

    # ------------------------------------------------------------ questions
    def _questions(self) -> None:
        left = ttk.Frame(self, padding=(14, 12, 4, 8), width=370)
        left.pack(side="left", fill="y")
        left.pack_propagate(False)
        row = ttk.Frame(left)
        row.pack(fill="x", pady=(0, 4))
        ttk.Label(row, text="Your datacenter", font=FONTS["title"]).pack(side="left")
        for s in ("NEC", "IEC"):
            ttk.Radiobutton(row, text=s, value=s, variable=self.std, command=self._std_changed).pack(side="right")
        key = ttk.Frame(left)
        key.pack(fill="x", pady=(0, 2))
        ttk.Label(key, text="*", foreground=C["err"], font=FONTS["small"]).pack(side="left")
        ttk.Label(key, text=" required for your project; others: usual value", style="Muted.TLabel").pack(side="left")
        sf = ScrollFrame(left)
        sf.pack(fill="both", expand=True)
        form, self._q_canvas = sf.inner, sf.canvas
        form.columnconfigure(0, weight=1)
        defaults = default_answers(self.std.get())
        r = 0
        for group, fields in QUESTIONS:
            self.q_heads[group] = head = ttk.Label(form, text=group.upper(), font=FONTS["group"],
                                                   foreground=C["accent"], padding=(4, 1))
            head.grid(row=r, column=0, columnspan=3, sticky="w", pady=(10 if r else 0, 2))
            r += 1
            for f in fields:
                val = defaults[f.key]
                var = tk.StringVar(value="" if val is None else f"{val:g}" if isinstance(val, float) else val)
                if f.kind == "racktypes":
                    self.vars[f.key] = var
                    self.entries[f.key] = RackTypes(form, var, self.vars["racks"], self.vars["kw_per_rack"], self._lock_racks)
                    self.entries[f.key].grid(row=r, column=0, columnspan=3, sticky="ew", padx=(4, 0), pady=3)
                    var.trace_add("write", lambda *_: self.schedule())
                    r += 1
                    continue
                cell = ttk.Frame(form)
                lbl = ttk.Label(cell, text=f.label, wraplength=165, justify="left")
                lbl.pack(side="left")
                if f.key in MUST_CHECK:
                    ttk.Label(cell, text=" *", foreground=C["err"], font=FONTS["ui_b"]).pack(side="left")
                w: tk.Widget
                if f.kind == "choice":
                    w = ttk.Combobox(form, textvariable=var, values=f.choices, state="readonly", width=19)
                    wheel_scrolls_form(w)
                    cell.grid(row=r, column=0, sticky="w", pady=3)
                    w.grid(row=r, column=1, columnspan=2, sticky="e", pady=3)
                elif f.kind == "yesno":
                    w = ttk.Checkbutton(form, variable=var, onvalue="Yes", offvalue="No")
                    cell.grid(row=r, column=0, sticky="w", pady=3)
                    w.grid(row=r, column=1, columnspan=2, sticky="w", pady=3)
                else:
                    w = ttk.Entry(form, textvariable=var, width=9, justify="right")
                    cell.grid(row=r, column=0, sticky="w", pady=3)
                    w.grid(row=r, column=1, sticky="e", pady=3)
                    ttk.Label(form, text=f.unit, foreground=C["muted"], width=4).grid(
                        row=r, column=2, sticky="w", padx=(4, 0))
                tip(lbl, f.help)
                tip(w, f.help)
                var.trace_add("write", lambda *_: self.schedule())
                self.vars[f.key], self.entries[f.key] = var, w
                r += 1
        self.vars["liquid_use"].trace_add("write", lambda *_: self._lock_liquid())
        self.vars["cool_type"].trace_add("write", lambda *_: self._forget("cooling", "product:cooling", "product:chiller"))
        self.vars["battery_type"].trace_add("write", lambda *_: self._forget("battery", "product:battery"))
        self._lock_liquid()

    def _lock_liquid(self) -> None:
        on = self.vars["liquid_use"].get() == "Yes"
        self.entries["liquid_pct"].configure(state="normal" if on else "readonly")  # type: ignore[call-arg]

    def _forget(self, *picks: str) -> None:
        """A card or product picked before must not override a new cooling or battery type."""
        for k in picks:
            self.choices.pop(k, None)

    def _lock_racks(self, mixed: bool) -> None:
        """With several rack types the total and the average are calculated, not typed."""
        for k in ("racks", "kw_per_rack"):
            self.entries[k].configure(state="readonly" if mixed else "normal")  # type: ignore[call-arg]

    def _std_changed(self) -> None:
        old, new = default_answers(self._last_std), default_answers(self.std.get())
        for k in old:  # swap untouched defaults that differ between the standards
            if old[k] != new[k]:
                before, after = (v if isinstance(v, str) else f"{v:g}" for v in (old[k], new[k]))
                if self.vars[k].get() == before:
                    self.vars[k].set(after)
        self._last_std = self.std.get()
        self.recalc()

    def answers(self) -> dict:
        out: dict = {}
        for _g, fields in QUESTIONS:
            for f in fields:
                raw, w = self.vars[f.key].get().strip(), self.entries[f.key]
                if f.kind in ("choice", "racktypes", "yesno"):
                    out[f.key] = raw
                    continue
                w.configure(style="TEntry")  # type: ignore[call-arg]
                if f.kind == "optfloat" and not raw:
                    out[f.key] = None
                    continue
                try:
                    num = float(raw.replace(",", ""))
                    if f.kind == "int" and not num.is_integer():
                        raise ValueError
                    if num != num or abs(num) == float("inf"):
                        raise ValueError
                    out[f.key] = int(num) if f.kind == "int" else num
                except ValueError:
                    w.configure(style="Error.TEntry")  # type: ignore[call-arg]
                    kind = "a whole number" if f.kind == "int" else "a number"
                    raise ValueError(f"{f.label}: enter {kind}.") from None
        return out

    def destroy(self) -> None:
        if self._after:  # a pending recalculation must not touch destroyed widgets
            self.after_cancel(self._after)
            self._after = None
        if self._poll:  # the check goes on in its thread and saves its result
            self.after_cancel(self._poll)
            self._poll = None
        self.app.wizard_state = {"std": self.std.get(), "choices": dict(self.choices),
                                 "step": self.step, "guide": self.guide_on,
                                 "answers": {k: v.get() for k, v in self.vars.items()}}
        super().destroy()

    # ------------------------------------------------------------ calculation
    def schedule(self) -> None:
        if self._after:
            self.after_cancel(self._after)
        self.use.state(["disabled"])  # the offer on screen no longer matches the answers
        self._after = self.after(DELAY_MS, self.recalc)
        self._sync_next()

    def recalc(self) -> None:
        if self._after:
            self.after_cancel(self._after)
        self._after = None
        try:
            a = self.answers()
            user = self.app.kept_inputs()
            self.current = design(a, self.choices, self.std.get(), user)
            methods = compare_methods(a, self.std.get(), user)
        except (ValueError, ZeroDivisionError, OverflowError) as exc:
            self.current = None
            self._clear()
            tk.Label(self.head, text="No offer yet", font=FONTS["title"], background=C["bg"],
                     foreground=C["text"]).pack(anchor="w")
            tk.Label(self.head, text=str(exc), font=FONTS["ui"], background=C["bg"], foreground=C["err"],
                     wraplength=760, justify="left").pack(anchor="w", pady=6)
            self.msg.configure(text="")
            for b in (self.use, self.copy_b, self.reset_b):
                b.state(["disabled"])
            self._show_guide()
            return
        for b in (self.use, self.copy_b):
            b.state(["!disabled"])
        for k in [k for k in self.choices if k.startswith("product:")]:
            if k[8:] not in self.current.products:  # no longer belongs to the selected option
                del self.choices[k]
        changed = self.current.products or any(not o.recommended for o in self.current.chosen.values())
        self.reset_b.state(["!disabled" if changed else "disabled"])
        self.msg.configure(text="Ranked by oversizing, number of units and loading, not by price. Click a product to "
                                "calculate with its rating; \"not verified\" = datasheet not read.")
        self._show_offer(self.current, methods)
        self._show_guide()

    def pick(self, cat: str, key: str) -> None:
        if self.choices.get(cat) != key:
            self.choices.pop(f"product:{cat}", None)  # it was chosen for the other option
            if cat == "cooling":
                self.choices.pop("product:chiller", None)
        self.choices[cat] = key
        self._recalc_here()

    def pick_product(self, cat: str, key: str | None) -> None:
        """Calculate with a real product; None goes back to the generic size."""
        if key:
            self.choices[f"product:{cat}"] = key
        else:
            self.choices.pop(f"product:{cat}", None)
        self._recalc_here()

    def _recalc_here(self) -> None:
        top = self._canvas.yview()[0]
        self.recalc()
        self.update_idletasks()
        self._canvas.yview_moveto(top)  # stay at the equipment just picked

    def reset(self) -> None:
        self.choices.clear()
        self.recalc()

    # ------------------------------------------------------------ offer
    def _clear(self) -> None:
        for w in self.head.winfo_children() + self.body.winfo_children():
            w.destroy()
        self.offer_heads.clear()

    def _heading(self, text: str, extra: str = "") -> None:
        head = tk.Label(self.body, text=(text + extra).upper(), font=FONTS["group"], background=C["bg"],
                        foreground=C["accent"], padx=4)
        head.pack(anchor="w", padx=8, pady=(12, 3))
        self.offer_heads[text] = head

    def _show_offer(self, d: Design, methods: dict) -> None:
        self._clear()
        a = d.answers
        self.update_b = ttk.Button(self.head, text="Update sources", command=self.update_sources)
        self.update_b.pack(side="right", anchor="n", padx=(8, 8))
        tip(self.update_b, "Checks on the internet that the sources of the products listed for this design are still online and "
                           "unchanged, and reads the end-of-sale date from the Schneider datasheets. It does not search for new "
                           "models and does not change the kW ratings.")
        if self._poll:
            self.update_b.configure(text="Checking…")
            self.update_b.state(["disabled"])
        _wrap(tk.Label(self.head, text=f"{fmt(d.value('load', 'it_kw'))} kW design IT load   ·   "
                 f"{fmt(d.value('load', 'area_m2'))} m² white space   ·   {a['method']}",
                 font=FONTS["title"], background=C["bg"], foreground=C["text"])).pack(fill="x")
        _wrap(tk.Label(self.head, text=f"{f'({racks_label(a)})' if a['rack_types'] else racks_label(a)} × {fmt(a['diversity'])} diversity "
                       f"+ {fmt(a['growth_pct'])} % growth.  {METHOD_NOTE[a['method']]}", font=FONTS["small"],
                       background=C["bg"], foreground=C["muted"], wraplength=500)).pack(fill="x", pady=(2, 4))

        self._heading(METHODS_H)
        self._methods(methods, a["method"])
        products = suggest(d)
        for cat, name in CATEGORIES.items():
            self._heading(name)
            self._option_cards(cat, d)
            self._products(cat, d, products[cat])
            if cat == "cooling" and d.values["cooling"]["unit_type"] != DX_ROW:
                self._products("chiller", d, products["chiller"], "Choose a chiller")
        self._heading(DIAGRAM_H)
        self._diagram(d)
        if d.warnings:
            self._heading(CHECK_H, f" ({len(d.warnings)})")
            self._lines(d.warnings, "⚠ ", C["warn"], C["warn_bg"])
        self._heading(ASSUME_H)
        self._lines(d.assumptions, "• ", C["muted"], C["panel"])

    def _diagram(self, d: Design) -> None:
        dg = diagram.build(d)
        bar = tk.Frame(self.body, background=C["bg"])
        bar.pack(fill="x", padx=8, pady=(0, 4))
        ttk.Button(bar, text="Open large", style="Small.TButton", command=lambda: open_diagram(self, dg)).pack(side="left")
        ttk.Button(bar, text="Save as SVG…", style="Small.TButton", command=lambda: self.save_diagram(dg)).pack(
            side="left", padx=6)
        c = tk.Canvas(self.body, background=C["panel"], highlightthickness=1, highlightbackground=C["border"], width=1)
        c.pack(fill="x", padx=8)
        self._draw_to_width(c, dg)

    @staticmethod
    def _draw_to_width(c: tk.Canvas, dg: diagram.Diagram) -> None:
        """Scale the diagram to the canvas width and set the height to match."""
        drawn = [0]

        def fit(e) -> None:
            if e.width != drawn[0]:
                drawn[0] = e.width
                scale = min(e.width / dg.width, 1.1)
                diagram.draw(c, dg, scale, FONTS["ui"].actual("family"))
                c.move("all", (e.width - dg.width * scale) / 2, 0)  # centred
                c.configure(height=round(dg.height * scale))
        c.bind("<Configure>", fit)

    def save_diagram(self, dg: diagram.Diagram) -> None:
        path = save_diagram(self, dg)
        if path:
            self.msg.configure(text=f"Diagram saved to {path}")

    def _methods(self, methods: dict, current: str) -> None:
        box = tk.Frame(self.body, background=C["panel"], highlightthickness=1,
                       highlightbackground=C["border"], padx=10, pady=6)
        box.pack(fill="x", padx=8)
        for c, m in enumerate(METHODS, 1):
            box.columnconfigure(c, weight=1, uniform="m")
            on = m == current
            b = tk.Radiobutton(box, text=m, value=m, variable=self.vars["method"], font=FONTS["ui_b"],
                               background=C["panel"], activebackground=C["panel"], highlightthickness=0,
                               foreground=C["accent"] if on else C["text"], selectcolor=C["panel"])
            b.grid(row=0, column=c, sticky="w")
            tip(b, METHOD_NOTE[m])
            if "error" in methods[m]:
                tip(b, methods[m]["error"])
        for r, name in enumerate(COMPARE_ROWS, 1):
            tk.Label(box, text=name, font=FONTS["small"], background=C["panel"], foreground=C["muted"]).grid(
                row=r, column=0, sticky="nw", padx=(0, 14))
            for c, m in enumerate(METHODS, 1):
                _wrap(tk.Label(box, text=methods[m][name], font=FONTS["small"], background=C["panel"],
                               foreground=C["text"] if m == current else C["muted"], wraplength=130)).grid(
                                   row=r, column=c, sticky="new", padx=(4, 8))

    def _option_cards(self, cat: str, d: Design) -> None:
        grid = tk.Frame(self.body, background=C["bg"])
        grid.pack(fill="x", padx=4)
        for c in range(COLS):
            grid.columnconfigure(c, weight=1, uniform="o")
        for i, o in enumerate(d.options[cat]):
            on = o is d.chosen[cat]
            bg = "#eaf1fb" if on else C["panel"]
            card = tk.Frame(grid, background=bg, highlightthickness=2 if on else 1, padx=9, pady=7,
                            highlightbackground=C["accent"] if on else C["border"], cursor="hand2")
            card.grid(row=i // COLS, column=i % COLS, sticky="nsew", padx=4, pady=3)
            _wrap(tk.Label(card, text=("● " if on else "○ ") + o.label, font=FONTS["ui_b"], background=bg,
                           foreground=C["accent"] if on else C["text"], wraplength=120)).pack(fill="x")
            if o.recommended:
                tk.Label(card, text="Recommended", font=FONTS["small"], background=C["ok_bg"],
                         foreground=C["ok"], padx=5).pack(anchor="w", pady=(2, 0))
            for k, v in o.facts:
                _wrap(tk.Label(card, text=f"{k}: {v}", font=FONTS["small"], background=bg,
                               foreground=C["text"], wraplength=120)).pack(fill="x")
            _wrap(tk.Label(card, text=o.reason, font=FONTS["small"], background=bg, foreground=C["muted"],
                           wraplength=120)).pack(fill="x", pady=(3, 0))
            for w in (card, *card.winfo_children()):
                w.bind("<Button-1>", lambda _e, k=o.key: self.after_idle(self.pick, cat, k))

    def _products(self, cat: str, d: Design, items: list[Product], title: str = "Choose a product") -> None:
        """Real products that meet the selected option. Picking one calculates with its published rating."""
        box = tk.Frame(self.body, background=C["panel"], highlightthickness=1, highlightbackground=C["border"],
                       padx=10, pady=5)
        box.pack(fill="x", padx=8, pady=(3, 0))
        box.columnconfigure(1, weight=1)
        picked = d.products.get(cat)
        head = tk.Label(box, text=title, font=FONTS["group"], background=C["panel"], foreground=C["muted"])
        head.grid(row=0, column=0, columnspan=3, sticky="w")
        tip(head, DISCLAIMER)
        if not items:
            tk.Label(box, text=NONE_FOUND, font=FONTS["small"], background=C["panel"],
                     foreground=C["muted"]).grid(row=1, column=0, columnspan=3, sticky="w")
        shown = items if picked is None or picked.key in [p.key for p in items] else [*items, picked]
        r = 0
        for r, p in enumerate(shown, 1):
            on = picked is not None and p.key == picked.key
            name = tk.Label(box, text=("● " if on else "○ ") + p.key + (f"\n{p.status}" if p.status else ""), background=C["panel"],
                            font=FONTS["ui_b"] if on else FONTS["small"], cursor="hand2", wraplength=240,
                            foreground=C["err"] if p.status else C["accent"] if on else C["text"], justify="left")
            name.grid(row=r, column=0, sticky="nw", padx=(0, 14), pady=1)
            name.bind("<Button-1>", lambda _e, k=p.key, on=on: self.after_idle(self.pick_product, cat, None if on else k))
            tip(name, "Click to remove this product" if on else "Click to calculate with this product")
            text = p.rating + (f". {p.note}" if p.note else "") + ("" if p.checked else "  (not verified)")
            _wrap(tk.Label(box, text=text, font=FONTS["small"], background=C["panel"], foreground=C["text"],
                           wraplength=300)).grid(row=r, column=1, sticky="new", pady=1)
            seen = sources.result_for(p, self.source_data)
            src = tk.Label(box, text="Source" + (f" {sources.MARK[seen['state']]}" if seen else ""), font=FONTS["small"],
                           background=C["panel"], cursor="hand2",
                           foreground=C["err"] if seen and seen["state"] in (sources.BROKEN, sources.CHANGED) else C["accent"])
            src.grid(row=r, column=2, sticky="ne", padx=(8, 0), pady=1)
            src.bind("<Button-1>", lambda _e, u=p.url: webbrowser.open(u))
            tip(src, f"Open the source in your browser ({p.source}):\n{p.url}"
                + (f"\n\nChecked {seen['date']}: {seen['text']}" if seen else "\n\nPress \"Update sources\" to check it."))
        others = {p.label: p.key for p in d.models[cat] if p.key not in [q.key for q in shown]}
        if others:
            row = tk.Frame(box, background=C["panel"])
            row.grid(row=r + 2, column=0, columnspan=3, sticky="w", pady=(4, 1))
            tk.Label(row, text="Check another model", font=FONTS["small"], background=C["panel"],
                     foreground=C["muted"]).pack(side="left", padx=(0, 8))
            cb = ttk.Combobox(row, values=list(others), state="readonly", width=max(34, *map(len, others)))
            cb.pack(side="left")
            wheel_scrolls_form(cb)
            cb.bind("<<ComboboxSelected>>", lambda _e: self.after_idle(self.pick_product, cat, others[cb.get()]))
        if picked:
            self._checks(checks(cat, picked, d), picked)

    def _checks(self, rows: list[tuple[str, str, str]], p: Product) -> None:
        """Result of the calculation with the picked product."""
        states = [s for _n, _t, s in rows]
        fail, ask = states.count(FAIL), states.count(CHECK)
        fg, bg = (C["err"], C["err_bg"]) if fail else (C["warn"], C["warn_bg"]) if ask else (C["ok"], C["ok_bg"])
        text = ("Too small for this design" if fail else "Meets the design, but confirm the points marked CHECK" if ask
                else "Meets the design")
        box = tk.Frame(self.body, background=bg, highlightthickness=1, highlightbackground=C["border"], padx=10, pady=5)
        box.pack(fill="x", padx=8, pady=(3, 0))
        box.columnconfigure(2, weight=1)
        _wrap(tk.Label(box, text=f"{p.key}: {text}", font=FONTS["ui_b"], background=bg, foreground=fg,
                       wraplength=500)).grid(row=0, column=0, columnspan=3, sticky="ew", pady=(0, 2))
        colour = {OK: C["ok"], CHECK: C["warn"], FAIL: C["err"]}
        for r, (name, numbers, state) in enumerate(rows, 1):
            tk.Label(box, text=state, font=FONTS["small"], background=bg, foreground=colour[state]).grid(
                row=r, column=0, sticky="nw", padx=(0, 10))
            tk.Label(box, text=name, font=FONTS["small"], background=bg, foreground=C["text"], wraplength=230,
                     justify="left").grid(row=r, column=1, sticky="nw", padx=(0, 14))
            _wrap(tk.Label(box, text=numbers, font=FONTS["small"], background=bg, foreground=C["text"],
                           wraplength=300)).grid(row=r, column=2, sticky="new")

    def _lines(self, lines: list[str], mark: str, fg: str, bg: str) -> None:
        box = tk.Frame(self.body, background=bg, padx=10, pady=6)
        box.pack(fill="x", padx=8, pady=(0, 6))
        for t in lines:
            _wrap(tk.Label(box, text=mark + t, font=FONTS["small"], background=bg, foreground=fg,
                           wraplength=500)).pack(fill="x", pady=1)

    # ------------------------------------------------------------ sources
    def update_sources(self) -> None:
        """Check the sources of all products listed for this design, in a thread. Tk is only used in _wait."""
        if self._poll or not self.current:
            return
        items = [p for group in self.current.models.values() for p in group]
        q = self._source_q = queue.Queue()

        def work() -> None:
            try:
                q.put(("done", sources.update(items, progress=lambda n, total: q.put(("step", (n, total))))))
            except Exception as exc:  # e.g. the cache folder cannot be written
                q.put(("error", str(exc)))
        threading.Thread(target=work, daemon=True).start()
        self._poll = self.after(100, self._wait)
        self.update_b.configure(text="Checking…")
        self.update_b.state(["disabled"])
        self.msg.configure(text="Checking the sources on the internet. You can go on working.")

    def _wait(self) -> None:
        self._poll = self.after(100, self._wait)
        try:
            while True:
                kind, value = self._source_q.get_nowait()
                if kind == "step":
                    self.msg.configure(text=f"Checking the sources: {value[0]} of {value[1]}")
                    continue
                self.after_cancel(self._poll)
                self._poll = None
                if kind == "done":
                    self.source_data = sources.load()
                    sources.apply(self.source_data)
                self._recalc_here()
                self.msg.configure(text=sources.summary(value) if kind == "done" else f"The sources were not updated: {value}")
                return
        except queue.Empty:
            pass

    # ------------------------------------------------------------ actions
    def copy(self) -> None:
        if self.current:
            self.clipboard_clear()
            self.clipboard_append(self.current.summary().to_text())
            self.msg.configure(text="Offer copied to the clipboard.")

    def apply(self) -> None:
        if not self.current or self._after:
            return
        if not messagebox.askokcancel(
                "Use this design", "This replaces the inputs on the design tabs (IT Load, UPS, Battery, Cooling, "
                "Generator, Transformer, Cable, Earthing, Fire, …) with this design.", parent=self):
            return
        d = self.current
        self.step = 0  # the guide is finished: start again next time
        self.destroy()
        self.app.apply_design(d)
