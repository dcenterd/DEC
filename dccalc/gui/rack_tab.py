"""'Racks' tab: equipment per rack → rack load vs capacity, and rack PDU current on loss of a feed."""

from __future__ import annotations

import copy
import json
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from ..core import rack as rk
from ..core.report import Result, fmt
from .parts_ui import tip

SETTINGS = [  # key, label, default, unit, help
    ("basis", "Power values entered as", rk.POWER_BASIS[0], "",
     "Typical / measured: the real draw (vendor power calculator or metering). Nameplate: the PSU "
     "rating, scaled by the expected draw % below."),
    ("nameplate_pct", "Expected draw (nameplate only)", 100.0, "% of nameplate",
     "Real draw as % of the PSU nameplate. 100 % is the most conservative; servers usually draw "
     "40-70 % of nameplate."),
    ("pf", "IT load power factor", 0.95, "", "0.95-0.99 for modern PSUs with active PFC."),
    ("pdu_max_pct", "PDU max continuous loading", 80.0, "% of rating",
     "NEC: 80 % of the breaker / plug rating for continuous (IT) load. IEC: common practice."),
    ("warn_pct", "Near-limit threshold", 80.0, "%",
     "Racks loaded at or above this % of their capacity (or PDUs at this % of their limit) are "
     "shown amber."),
    ("imbalance_pct", "Phase imbalance allowance", 0.0, "% (3-phase PDUs)",
     "Extra current on the most loaded phase of a 3-phase PDU. 0 % assumes the load is spread "
     "evenly over L1/L2/L3; 10-20 % is a prudent allowance."),
]
RACK_FIELDS = [  # key, label, unit, kind, help
    ("name", "Rack name / position", "", "str", "Label used in the charts and report."),
    ("capacity_kw", "Rack power capacity", "kW", "num",
     "Design power the rack (and its cooling) is rated for. Load at or above it = oversized."),
    ("rack_u", "Rack size", "U", "num", "Usable rack units (42U, 45U, 48U…)."),
    ("dual_feed", "A+B dual feed (2N)", "", "bool",
     "Two PDU feeds from separate sources; the load shares them and one must carry it all if the "
     "other fails."),
    ("pdus_per_feed", "PDUs per feed", "", "num",
     "Rack PDUs on each feed (A side and B side). With A+B, total PDUs = 2 × this."),
    ("pdu_phase", "PDU type", "", "choice", "1-phase or 3-phase rack PDU."),
    ("pdu_voltage", "PDU voltage", "V", "num",
     "1-phase: the voltage across the PDU (230 V, or 208 V L-L in the US). 3-phase: line-to-line."),
    ("pdu_amps", "PDU breaker / plug rating", "A", "num",
     "The PDU's input breaker or plug rating (e.g. 32 A, 30 A) — not the already derated value "
     "printed on some US PDUs (24 A for a 30 A plug)."),
    ("pdu_banks", "Outlet banks per PDU", "", "num",
     "Groups of outlets, each with its own breaker (PDU datasheet). Typical: 2 on a 1-phase PDU, 6 on "
     "a 3-phase PDU (2 per phase). 0 = don't check banks."),
    ("bank_amps", "Bank breaker rating", "A", "num",
     "Breaker rating of one outlet bank, e.g. 16 A (IEC) or 20 A (US). A bank can trip before the PDU "
     "itself is full, so the banks may set the rack limit."),
]
NEW_RACK_KEYS = ("pdu_banks", "bank_amps")  # may be missing in racks saved before banks were added
ITEM_COLS = [  # key, heading, entry width, help
    ("name", "Equipment", 18, "What it is, e.g. 1U compute server."),
    ("kind", "Type", 14, "Category, used for the load-by-type chart."),
    ("qty", "Qty", 4, "How many of this item are in the rack."),
    ("watts", "Watts each", 7, "Power of ONE unit, in W (typical draw, or nameplate — see Settings)."),
    ("u", "U each", 4, "Rack units ONE unit takes (1U, 2U…). 0 for PDUs or zero-U items."),
]
STATUS_COL = {"OK": ("#e8f5e9", "#2e7d32", "✔"), "Near limit": ("#fff4e5", "#b45309", "⚠"),
              "Oversized": ("#fdecea", "#b71c1c", "✖"), "PDU overload": ("#fdecea", "#b71c1c", "✖"),
              None: ("#eef1f5", "#5f6b7a", "·")}


class RackTab(ttk.Frame):
    def __init__(self, master, app):
        super().__init__(master)
        from .app import C, FONTS, CalcBar, ResultPanes, ScrollFrame, SummaryCard, make_output
        self.C, self.FONTS = C, FONTS
        self.app = app
        self.result: Result | None = None
        self.racks: list[dict] = rk.example_racks(app.std.get())
        self.sel = 0
        self._loading = False  # True while the editor is being filled: no write-back, no recalculation
        self._after: str | None = None

        paned = ttk.PanedWindow(self, orient="horizontal")
        paned.pack(fill="both", expand=True)
        left = ttk.Frame(paned, padding=(14, 12, 6, 10))
        ttk.Label(left, text="Racks & PDUs", font=FONTS["title"]).pack(anchor="w")
        ttk.Label(left, text="Enter the servers and other IT equipment in each rack. The tab checks "
                             "each rack against its power capacity and the current each PDU must "
                             "carry if one feed fails.",
                  wraplength=540, foreground=C["muted"], font=FONTS["small"]).pack(anchor="w", pady=(2, 8))
        sf = ScrollFrame(left)
        sf.canvas.configure(width=560)
        sf.pack(fill="both", expand=True)
        form = sf.inner

        # ---- settings (all racks)
        self.svars: dict[str, tk.Variable] = {}
        self.swidgets: dict[str, tk.Widget] = {}
        g = self._group(form, "Settings (all racks)")
        for row, (key, label, default, unit, hlp) in enumerate(SETTINGS):
            lbl = ttk.Label(g, text=label)
            lbl.grid(row=row, column=0, sticky="w", padx=(0, 8), pady=2)
            var = tk.StringVar(value=str(default))
            if key == "basis":
                w = ttk.Combobox(g, textvariable=var, values=rk.POWER_BASIS, state="readonly", width=24)
            else:
                w = ttk.Entry(g, textvariable=var, width=10, justify="right")
            w.grid(row=row, column=1, sticky="we", pady=2)
            ttk.Label(g, text=unit, foreground=C["muted"]).grid(row=row, column=2, sticky="w", padx=(5, 0))
            for wid in (lbl, w):
                tip(wid, hlp)
            var.trace_add("write", lambda *_: self._schedule())
            self.svars[key], self.swidgets[key] = var, w
        g.columnconfigure(1, weight=1)
        self.svars["basis"].trace_add("write", lambda *_: self._basis_changed())
        self._basis_changed()
        # collapsed by default: a one-line summary and a button to show the fields
        self.settings_body = g
        sumrow = ttk.Frame(g.master)
        self.settings_summary = ttk.Label(sumrow, foreground=C["muted"], font=FONTS["small"])
        self.settings_summary.pack(side="left")
        self.settings_btn = ttk.Button(sumrow, text="Change…", style="Small.TButton",
                                       command=self._toggle_settings)
        self.settings_btn.pack(side="right")
        sumrow.pack(fill="x", before=g)
        g.pack_forget()
        for var in self.svars.values():
            var.trace_add("write", lambda *_: self._update_settings_summary())
        self._update_settings_summary()

        # ---- rack chips
        g = self._group(form, "Racks — click one to edit it")
        self.chips = tk.Frame(g, background=C["bg"])
        self.chips.pack(fill="x")
        bar = ttk.Frame(g)
        bar.pack(fill="x", pady=(6, 0))
        ttk.Button(bar, text="+ Add rack", command=self.add_rack).pack(side="left")
        ttk.Button(bar, text="Duplicate", command=self.duplicate_rack).pack(side="left", padx=4)
        ttk.Button(bar, text="Delete", command=self.delete_rack).pack(side="left")

        # ---- selected rack
        self.rack_group = g = self._group(form, "Rack")
        self.rvars: dict[str, tk.Variable] = {}
        for row, (key, label, unit, kind, hlp) in enumerate(RACK_FIELDS):
            lbl = ttk.Label(g, text=label)
            lbl.grid(row=row, column=0, sticky="w", padx=(0, 8), pady=2)
            if kind == "bool":
                var = tk.BooleanVar()
                w = ttk.Checkbutton(g, variable=var)
            elif kind == "choice":
                var = tk.StringVar()
                w = ttk.Combobox(g, textvariable=var, values=rk.PDU_PHASES, state="readonly", width=10)
            else:
                var = tk.StringVar()
                w = ttk.Entry(g, textvariable=var, width=12, justify="left" if kind == "str" else "right")
            w.grid(row=row, column=1, sticky="we", pady=2)
            ttk.Label(g, text=unit, foreground=C["muted"]).grid(row=row, column=2, sticky="w", padx=(5, 0))
            for wid in (lbl, w):
                tip(wid, hlp)
            var.trace_add("write", lambda *_, k=key: self._rack_changed(k))
            self.rvars[key] = var
        g.columnconfigure(1, weight=1)

        # ---- PDU failover explanation for the selected rack (optional)
        f = ttk.Frame(form)
        f.pack(fill="x", pady=(8, 2), padx=(0, 8))
        self.explain_var = tk.BooleanVar(value=True)
        cb = ttk.Checkbutton(f, text="Explain PDU failover (A+B feeds)", variable=self.explain_var,
                             command=self._explain_toggled)
        cb.pack(anchor="w")
        tip(cb, "Shows, for the selected rack, the current on each PDU in normal operation and on the "
                "surviving PDU when one feed fails, against the PDU limit. Also added to the report.")
        self.explain_box = tk.Frame(f, background=C["panel"], highlightthickness=1,
                                    highlightbackground=C["border"])
        self.explain_title = tk.Label(self.explain_box, background=C["panel"], font=FONTS["ui_b"],
                                      anchor="w", justify="left")
        self.explain_title.pack(fill="x", padx=8, pady=(6, 2))
        self.explain_text = tk.Label(self.explain_box, background=C["panel"], foreground=C["text"],
                                     font=FONTS["small"], anchor="w", justify="left", wraplength=520)
        self.explain_text.pack(fill="x", padx=8, pady=(0, 6))
        self.explain_box.pack(fill="x", pady=(4, 0))

        self.split_var = tk.BooleanVar(value=False)
        cb = ttk.Checkbutton(f, text="Show load per PDU (each takes 50 % of the equipment load)",
                             variable=self.split_var, command=self._split_toggled)
        cb.pack(anchor="w", pady=(6, 0))
        tip(cb, "Dual-corded equipment draws half its power from PDU A and half from PDU B. This table "
                "shows each equipment line's share on each PDU, and what one PDU takes if a feed fails.")
        self.split_box = tk.Frame(f, background=C["panel"], highlightthickness=1,
                                  highlightbackground=C["border"])

        # ---- equipment rows (headings are row 0 of the same grid, so they line up)
        g = self._group(form, "Equipment in this rack")
        ttk.Label(g, text="One line per kind of equipment: how many, and the power and height of one "
                          "unit. The line total is calculated.",
                  foreground=C["muted"], font=FONTS["small"], wraplength=520).pack(anchor="w", pady=(0, 4))
        self.rows = ttk.Frame(g)
        self.rows.pack(fill="x")
        foot = ttk.Frame(g)
        foot.pack(fill="x", pady=(6, 0))
        ttk.Button(foot, text="+ Add equipment", command=self.add_item).pack(side="left")
        self.rack_total = ttk.Label(foot, text="", font=FONTS["ui_b"])
        self.rack_total.pack(side="right")

        btns = ttk.Frame(left)
        btns.pack(fill="x", pady=(10, 0))
        ttk.Button(btns, text="▶ Calculate", style="Accent.TButton", command=self.calculate).pack(side="left")
        ttk.Button(btns, text="Example values", command=self.load_examples).pack(side="left", padx=4)
        b = ttk.Button(btns, text="Use in IT Load tab", command=self.use_in_it_load)
        b.pack(side="left")
        tip(b, "Set the IT Load tab's number of racks and design load per rack (average of these "
               "racks). IT Load then applies its own diversity and growth margin.")
        ttk.Button(btns, text="Open…", command=self.open_file).pack(side="right")
        ttk.Button(btns, text="Save…", command=self.save_file).pack(side="right", padx=4)

        right = ttk.Frame(paned, padding=(6, 12, 12, 10))
        self.calcbar = CalcBar(right)
        self.calcbar.pack(fill="x", pady=(0, 6))
        self.panes = panes = ResultPanes(right, chart_height=280)
        panes.pack(fill="both", expand=True)
        self.card = SummaryCard(panes.head)
        self.card.pack(fill="both", expand=True, pady=(0, 4))
        self.charts = panes.charts
        self.out = make_output(panes.calc)
        self.out.frame.pack(fill="both", expand=True)  # type: ignore[attr-defined]
        paned.add(left, weight=0)
        paned.add(right, weight=1)

        self.select(0)

    # ------------------------------------------------------------ helpers
    def _group(self, parent, title: str) -> ttk.Frame:
        f = ttk.Frame(parent)
        f.pack(fill="x", pady=(8, 2), padx=(0, 8))
        lbl = ttk.Label(f, text=title.upper(), font=self.FONTS["group"], foreground=self.C["accent"])
        lbl.pack(anchor="w")
        f.title_label = lbl  # type: ignore[attr-defined]
        ttk.Separator(f).pack(fill="x", pady=(2, 6))
        body = ttk.Frame(f)
        body.pack(fill="x")
        body.title_label = lbl  # type: ignore[attr-defined]
        return body

    def _toggle_settings(self) -> None:
        if self.settings_body.winfo_ismapped():
            self.settings_body.pack_forget()
            self.settings_btn.configure(text="Change…")
        else:
            self.settings_body.pack(fill="x")
            self.settings_btn.configure(text="Hide")

    def _update_settings_summary(self) -> None:
        v = {k: var.get() for k, var in self.svars.items()}
        basis = (f"nameplate × {v['nameplate_pct']} %" if v["basis"] == rk.POWER_BASIS[1]
                 else "typical / measured draw")
        self.settings_summary.configure(
            text=f"Watts = {basis} · PF {v['pf']} · PDU limit {v['pdu_max_pct']} % · "
                 f"amber at {v['warn_pct']} %")

    def _basis_changed(self) -> None:
        nameplate = self.svars["basis"].get() == rk.POWER_BASIS[1]
        self.swidgets["nameplate_pct"].state(["!readonly"] if nameplate else ["readonly"])

    def _schedule(self) -> None:
        if self._loading or self.app.batch or not self.app.live.get():
            return
        if self._after:
            self.after_cancel(self._after)
        self._after = self.after(350, lambda: self.calculate(quiet=True))
        self.calcbar.pending(350)

    # ------------------------------------------------------------ rack selection / editing
    def select(self, i: int) -> None:
        self.sel = max(0, min(i, len(self.racks) - 1))
        rack = self.racks[self.sel]
        self._loading = True
        try:
            self._fill_bank_defaults(rack)
            for key, var in self.rvars.items():
                var.set(rack[key])
            self._build_rows()
        finally:
            self._loading = False
        self.rack_group.title_label.configure(text=f"RACK {rack['name']}".upper())  # type: ignore[attr-defined]
        self._update_totals()
        self._draw_chips()
        self._update_explanation()
        self._update_split()

    def _explain_toggled(self) -> None:
        if self.explain_var.get():
            self.explain_box.pack(fill="x", pady=(4, 0))
        else:
            self.explain_box.pack_forget()
        self._update_explanation()
        self._schedule()  # the report includes the explanation only when ticked

    def _split_toggled(self) -> None:
        if self.split_var.get():
            self.split_box.pack(fill="x", pady=(4, 0))
        else:
            self.split_box.pack_forget()
        self._update_split()
        self._schedule()

    def _update_split(self) -> None:
        if not hasattr(self, "split_box") or not self.split_var.get():
            return
        for w in self.split_box.winfo_children():
            w.destroy()
        C, F = self.C, self.FONTS
        name = self.racks[self.sel]["name"]
        s = next((x for x in getattr(self.result, "rack_status", []) if x["name"] == name), None)

        def cell(text, row, col, bold=False, muted=False, anchor="e"):
            tk.Label(self.split_box, text=text, background=C["panel"], anchor=anchor,
                     foreground=C["muted"] if muted else C["text"],
                     font=F["ui_b"] if bold else F["small"]).grid(
                row=row, column=col, sticky="we", padx=(8 if col == 0 else 4, 8), pady=1)
        if s is None:
            cell("Calculate to see the load on each PDU.", 0, 0, muted=True, anchor="w")
            return
        sp, dual, per_feed = s["split"], s["dual"], s["per_feed"]
        if dual:
            a = "PDU A" if per_feed == 1 else f"Each PDU on A ({per_feed})"
            b = "PDU B" if per_feed == 1 else f"Each PDU on B ({per_feed})"
            heads = ["Equipment", "Total", a, b]
        else:
            heads = ["Equipment", "Total", "PDU" if per_feed == 1 else f"Each PDU ({per_feed})"]
        for c, h in enumerate(heads):
            cell(h, 0, c, bold=True, anchor="w" if c == 0 else "e")
        for r_, row in enumerate(sp["rows"], 1):
            cell(f"{row['label']}", r_, 0, anchor="w")
            cell(f"{row['qty']} × {fmt(row['w_each'])} W = {fmt(row['kw'], 2)} kW", r_, 1)
            share = f"{fmt(row['per_pdu_kw'], 2)} kW ({row['qty']} × {fmt(row['per_pdu_w_each'])} W)"
            for c in range(2, len(heads)):
                cell(share, r_, c)
        n = len(sp["rows"]) + 1
        cell("Total", n, 0, bold=True, anchor="w")
        cell(f"{fmt(sp['total_kw'], 2)} kW", n, 1, bold=True)
        for c in range(2, len(heads)):
            cell(f"{fmt(sp['per_pdu_kw'], 2)} kW ({fmt(sp['share_pct'])} %)", n, c, bold=True)
        note = ((f"If one feed fails, the other PDU takes 100 % of the load: {fmt(sp['fail_kw'], 2)} kW."
                 if per_feed == 1 else
                 f"If one feed fails, each surviving PDU takes double its share: "
                 f"{fmt(sp['fail_kw'], 2)} kW.") if dual else
                "Single feed: the PDUs on it take 100 % of the load; no failover.")
        tk.Label(self.split_box, text=note, background=C["panel"], foreground=C["muted"],
                 font=F["small"], anchor="w", justify="left", wraplength=520).grid(
            row=n + 1, column=0, columnspan=len(heads), sticky="we", padx=8, pady=(2, 6))
        self.split_box.columnconfigure(0, weight=1)

    def _update_explanation(self) -> None:
        if not hasattr(self, "explain_box") or not self.explain_var.get():
            return
        name = self.racks[self.sel]["name"]
        s = next((x for x in getattr(self.result, "rack_status", []) if x["name"] == name), None)
        if s is None:
            self.explain_title.configure(text=f"PDU failover — rack {name}", foreground=self.C["muted"])
            self.explain_text.configure(text="Calculate to see how the PDUs share this rack's load.")
            return
        over = s["i_fail"] > s["allowed"]
        near = not over and s["i_fail"] > s["allowed"] * (self._f(self.svars["warn_pct"].get()) or 80.0) / 100
        col = self.C["warn"] if near else ("#b71c1c" if over else self.C["ok"])
        verdict = "PDU overload on failover" if over else ("PDU near limit" if near else "PDU failover OK")
        self.explain_title.configure(text=f"Rack {name}: {verdict}", foreground=col)
        self.explain_text.configure(text="\n".join(f"• {line}" for line in s["explain"]))

    def _fill_bank_defaults(self, rack: dict) -> None:
        if "pdu_banks" not in rack or "bank_amps" not in rack:
            nb, ba = rk.BANK_DEFAULTS[(self.app.std.get(), rack.get("pdu_phase", "1-phase"))]
            rack.setdefault("pdu_banks", nb)
            rack.setdefault("bank_amps", ba)

    def _rack_changed(self, key: str) -> None:
        if self._loading:
            return
        rack = self.racks[self.sel]
        new = self.rvars[key].get()
        if key == "pdu_phase" and new != rack["pdu_phase"]:  # switch to the new type's defaults
            std = self.app.std.get()
            old_def = rk.PDU_DEFAULTS[(std, rack["pdu_phase"])]
            rack_old_phase = rack["pdu_phase"]
            if (self._f(rack["pdu_voltage"]), self._f(rack["pdu_amps"])) == old_def:
                v, a = rk.PDU_DEFAULTS[(std, new)]
                nb, ba = rk.BANK_DEFAULTS[(std, new)]
                rack["pdu_phase"] = new
                self._loading = True
                try:
                    self.rvars["pdu_voltage"].set(v)
                    self.rvars["pdu_amps"].set(a)
                    if (self._f(rack.get("pdu_banks")), self._f(rack.get("bank_amps"))) == \
                            rk.BANK_DEFAULTS[(std, rack_old_phase)]:
                        self.rvars["pdu_banks"].set(nb)
                        self.rvars["bank_amps"].set(ba)
                        rack["pdu_banks"], rack["bank_amps"] = nb, ba
                finally:
                    self._loading = False
                rack["pdu_voltage"], rack["pdu_amps"] = v, a
        rack[key] = new
        if key == "name":
            self.rack_group.title_label.configure(text=f"RACK {new}".upper())  # type: ignore[attr-defined]
            self._draw_chips()
        self._schedule()

    @staticmethod
    def _f(v):
        try:
            return float(str(v).replace(",", ""))
        except (TypeError, ValueError):
            return None

    def _build_rows(self) -> None:
        for w in self.rows.winfo_children():
            w.destroy()
        self.row_totals: list[ttk.Label] = []
        heads = [(k, lbl, hlp) for k, lbl, _w, hlp in ITEM_COLS] + [
            ("total", "Total kW", "Qty × watts each ÷ 1000.")]
        for col, (key, label, hlp) in enumerate(heads):
            h = ttk.Label(self.rows, text=label, font=self.FONTS["group"], foreground=self.C["muted"])
            h.grid(row=0, column=col, sticky="w" if key in ("name", "kind") else "e", padx=2, pady=(0, 2))
            tip(h, hlp)
        for idx, item in enumerate(self.racks[self.sel]["items"]):
            r = idx + 1
            for col, (key, _label, width, hlp) in enumerate(ITEM_COLS):
                var = tk.StringVar(value=str(item.get(key, "")))
                if key == "kind":
                    w = ttk.Combobox(self.rows, textvariable=var, values=rk.ITEM_KINDS, width=width)
                else:
                    w = ttk.Entry(self.rows, textvariable=var, width=width,
                                  justify="left" if key == "name" else "right")
                w.grid(row=r, column=col, sticky="we", padx=1, pady=1)
                tip(w, hlp)
                var.trace_add("write", lambda *_, i=idx, k=key, v=var: self._item_changed(i, k, v))
            tot = ttk.Label(self.rows, text="", anchor="e")
            tot.grid(row=r, column=len(ITEM_COLS), sticky="e", padx=(2, 4))
            self.row_totals.append(tot)
            b = ttk.Button(self.rows, text="✕", width=2, style="Small.TButton",
                           command=lambda i=idx: self.remove_item(i))
            b.grid(row=r, column=len(ITEM_COLS) + 1, padx=(2, 0))
            tip(b, "Remove this line.")
        self.rows.columnconfigure(0, weight=1)

    def _item_changed(self, i: int, key: str, var: tk.StringVar) -> None:
        if self._loading:
            return
        self.racks[self.sel]["items"][i][key] = var.get()
        self._update_totals()
        self._schedule()

    def _update_totals(self) -> None:
        rack = self.racks[self.sel]
        total = 0.0
        for item, lbl in zip(rack["items"], getattr(self, "row_totals", [])):
            q, w = self._f(item.get("qty")), self._f(item.get("watts"))
            if q is None or w is None:
                lbl.configure(text="?")
                continue
            lbl.configure(text=fmt(q * w / 1000))
            total += q * w / 1000
        cap = self._f(rack.get("capacity_kw"))
        self.rack_total.configure(text=f"Total {fmt(total)} kW" + (f" of {fmt(cap)} kW" if cap else "")
                                  + (" (before nameplate %)" if self.svars["basis"].get() == rk.POWER_BASIS[1]
                                     else ""))

    def add_item(self) -> None:
        self.racks[self.sel]["items"].append({"name": "", "kind": "Server", "qty": 1, "watts": 0.0, "u": 1})
        self.select(self.sel)
        self._schedule()

    def remove_item(self, i: int) -> None:
        del self.racks[self.sel]["items"][i]
        self.select(self.sel)
        self._schedule()

    def _next_name(self) -> str:
        names = {r["name"] for r in self.racks}
        base = self.racks[-1]["name"] if self.racks else "A00"
        prefix = base.rstrip("0123456789") or "R"
        n = len(self.racks) + 1
        while f"{prefix}{n:02d}" in names:
            n += 1
        return f"{prefix}{n:02d}"

    def add_rack(self) -> None:
        std = self.app.std.get()
        v, a = rk.PDU_DEFAULTS[(std, "3-phase")]
        nb, ba = rk.BANK_DEFAULTS[(std, "3-phase")]
        self.racks.append({"name": self._next_name(), "capacity_kw": 10.0, "rack_u": 42, "pdus_per_feed": 1,
                           "dual_feed": True, "pdu_phase": "3-phase", "pdu_voltage": v, "pdu_amps": a,
                           "pdu_banks": nb, "bank_amps": ba,
                           "items": [{"name": "Server", "kind": "Server", "qty": 1, "watts": 500.0, "u": 1}]})
        self.select(len(self.racks) - 1)
        self._schedule()

    def duplicate_rack(self) -> None:
        new = copy.deepcopy(self.racks[self.sel])
        new["name"] = self._next_name()
        self.racks.insert(self.sel + 1, new)
        self.select(self.sel + 1)
        self._schedule()

    def delete_rack(self) -> None:
        if len(self.racks) == 1:
            messagebox.showinfo("Racks", "At least one rack is needed.", parent=self)
            return
        del self.racks[self.sel]
        self.select(self.sel)
        self._schedule()

    def _draw_chips(self) -> None:
        for w in self.chips.winfo_children():
            w.destroy()
        status = {s["name"]: s for s in getattr(self.result, "rack_status", [])} if self.result else {}
        per_row = 4
        for i, rack in enumerate(self.racks):
            s = status.get(rack["name"])
            bg, fg, icon = STATUS_COL[s["status"] if s else None]
            sel = i == self.sel
            chip = tk.Frame(self.chips, background=bg, highlightthickness=2 if sel else 1,
                            highlightbackground=self.C["accent"] if sel else fg, cursor="hand2")
            chip.grid(row=i // per_row, column=i % per_row, padx=3, pady=3, sticky="we")
            t1 = tk.Label(chip, text=f"{icon} {rack['name']}", background=bg, foreground=fg,
                          font=self.FONTS["ui_b"], padx=8)
            t1.pack(anchor="w")
            t2 = tk.Label(chip, text=(f"{s['load_pct']:.0f} % · {s['status']}" if s else "not calculated"),
                          background=bg, foreground=fg, font=self.FONTS["small"], padx=8)
            t2.pack(anchor="w", pady=(0, 3))
            for w in (chip, t1, t2):
                w.bind("<Button-1>", lambda e, i=i: self.select(i))
            if s:
                tip(t1, "; ".join(s["reasons"]) or "Within capacity and PDU limits.")
        for c in range(per_row):
            self.chips.columnconfigure(c, weight=1, uniform="chip")

    # ------------------------------------------------------------ calculation
    def settings(self) -> dict:
        out = {"power_basis": self.svars["basis"].get()}
        names = {k: lbl for k, lbl, *_ in SETTINGS}
        for key in ("nameplate_pct", "pf", "pdu_max_pct", "warn_pct", "imbalance_pct"):
            v = self._f(self.svars[key].get())
            if v is None:
                raise ValueError(f"'{names[key]}' must be a number (got '{self.svars[key].get()}').")
            out[key] = v
        return out

    def calculate(self, quiet: bool = False) -> Result | None:
        if self._after:
            self.after_cancel(self._after)
        self._after = None
        try:
            res = rk.rack_capacity(copy.deepcopy(self.racks), **self.settings(),
                                   explain_failover=self.explain_var.get(),
                                   show_pdu_split=self.split_var.get(), std=self.app.std.get())
        except Exception as exc:  # noqa: BLE001 - show any input/calc error
            self.card.update_result(None, str(exc))
            self.calcbar.error(str(exc))
            self.app.status(f"⚠ Racks: {exc}")
            if not quiet:
                messagebox.showerror("Racks", str(exc), parent=self)
            return None
        self.result = res
        self._update_explanation()
        self._update_split()
        self.calcbar.done(res, self.app.live.get())
        self.card.update_result(res)
        self.charts.show(res.charts)
        self.after_idle(self.panes.fit)
        self.out.configure(state="normal")
        self.out.delete("1.0", "end")
        for text, tag in res.segments():
            self.out.insert("end", text, tag)
        self.out.configure(state="disabled")
        self._draw_chips()
        self.app.on_result("racks", res)
        self.app.status(f"Racks: {len(self.racks)} racks, {fmt(res.value('total_kw'))} kW — "
                        f"{res.value('over')} oversized / PDU overload, {res.value('near')} near limit.")
        return res

    def load_examples(self) -> None:
        self.racks = rk.example_racks(self.app.std.get())
        self._loading = True
        try:
            for key, _l, default, *_ in SETTINGS:
                self.svars[key].set(str(default))
        finally:
            self._loading = False
        self.select(0)
        self.calculate(quiet=True)

    def apply_standard(self, old: str, new: str) -> None:
        for rack in self.racks:
            if (self._f(rack["pdu_voltage"]), self._f(rack["pdu_amps"])) == rk.PDU_DEFAULTS[(old, rack["pdu_phase"])]:
                rack["pdu_voltage"], rack["pdu_amps"] = rk.PDU_DEFAULTS[(new, rack["pdu_phase"])]
            if (self._f(rack.get("pdu_banks")), self._f(rack.get("bank_amps"))) == \
                    rk.BANK_DEFAULTS[(old, rack["pdu_phase"])]:
                rack["pdu_banks"], rack["bank_amps"] = rk.BANK_DEFAULTS[(new, rack["pdu_phase"])]
        self.select(self.sel)

    def use_in_it_load(self) -> None:
        res = self.result or self.calculate()
        if not res:
            return
        load = self.app.tabs["load"]
        load.set_value("rack_types", "")
        load.set_value("racks", len(self.racks))
        load.set_value("kw_per_rack", round(float(res.links["avg_kw"]), 2))
        self.app.status(f"IT Load tab set to {len(self.racks)} racks × {fmt(res.links['avg_kw'])} kW "
                        "(its diversity and growth margin still apply on top).")

    # ------------------------------------------------------------ files
    def save_file(self) -> None:
        path = filedialog.asksaveasfilename(parent=self, defaultextension=".json", initialfile="racks.json",
                                            filetypes=[("Rack list", "*.json"), ("Report (text)", "*.txt")])
        if not path:
            return
        if path.endswith(".txt"):
            res = self.result or self.calculate()
            if res:
                Path(path).write_text(res.to_text(), encoding="utf-8")
        else:
            data = {"settings": {k: self.svars[k].get() for k, *_ in SETTINGS}, "racks": self.racks}
            Path(path).write_text(json.dumps(data, indent=2), encoding="utf-8")
        self.app.status(f"Saved {path}")

    def open_file(self) -> None:
        path = filedialog.askopenfilename(parent=self, filetypes=[("Rack list", "*.json")])
        if not path:
            return
        try:
            data = json.loads(Path(path).read_text(encoding="utf-8"))
            racks = data["racks"]
            for r_ in racks:
                if "pdu_phase" in r_:
                    self._fill_bank_defaults(r_)
                for key, *_ in RACK_FIELDS:
                    r_[key]  # noqa: B018 - KeyError if a field is missing
                r_.setdefault("items", [])
        except (OSError, ValueError, KeyError, TypeError) as exc:
            messagebox.showerror("Racks", f"Could not open {path}:\n{exc}", parent=self)
            return
        self.racks = racks
        self._loading = True
        try:
            for k, v in data.get("settings", {}).items():
                if k in self.svars:
                    self.svars[k].set(v)
        finally:
            self._loading = False
        self.select(0)
        self.calculate(quiet=True)
