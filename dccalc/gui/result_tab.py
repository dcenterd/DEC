"""Result tab: is the design fine, and which values is it based on?"""

from __future__ import annotations

import tkinter as tk
from tkinter import ttk

from .. import review as rv
from .app import C, FONTS, SHORT
from .diagram_ui import draw_centred, open_diagram, save_diagram
from .parts_ui import tip

MARK = {rv.ERROR: ("✖", "err"), rv.WARN: ("⚠", "warn"), rv.INFO: ("ℹ", "accent"), rv.OK: ("✔", "ok")}
SHOW = {"Required and entered values": lambda v: v.required or v.source in (rv.USER, rv.TYPED_OVER, rv.CONFIRMED),
        "Entered by you": lambda v: v.source in (rv.USER, rv.TYPED_OVER, rv.CONFIRMED),
        "Still to confirm": lambda v: v.required and v.source in rv.TO_CONFIRM,
        "All values": lambda v: True}


class ResultTab(ttk.Frame):
    COLS = (("tab", "Tab", 80), ("field", "Field", 230), ("value", "Value", 130), ("unit", "Unit", 75),
            ("need", "Needed", 80), ("source", "Where it comes from", 170))

    def __init__(self, master, app):
        super().__init__(master, padding=10)
        self.app = app
        self.review: rv.Review | None = None
        self.confirmed: dict[tuple[str, str], str] = {}
        self._job: str | None = None
        self.banner = tk.Frame(self, padx=14, pady=8)
        self.banner.pack(fill="x")
        self.head = tk.Label(self.banner, font=FONTS["title"], anchor="w", justify="left")
        self.head.pack(fill="x")
        self.sub = tk.Label(self.banner, font=FONTS["small"], anchor="w", justify="left", foreground=C["muted"])
        self.sub.pack(fill="x")

        split = ttk.PanedWindow(self, orient="horizontal")
        split.pack(fill="both", expand=True, pady=(8, 0))
        panes = ttk.PanedWindow(split, orient="vertical")
        top = ttk.Frame(panes)
        ttk.Label(top, text="CHECKS  ·  click a line to see the fields to change", font=FONTS["group"], foreground=C["accent"]).pack(anchor="w", pady=(0, 3))
        self.text = tk.Text(top, wrap="word", height=9, font=FONTS["ui"], background=C["panel"], foreground=C["text"], relief="flat",
                            padx=12, pady=8, highlightthickness=1, highlightbackground=C["border"], cursor="arrow", tabs=(26, 130))
        sb = ttk.Scrollbar(top, orient="vertical", command=self.text.yview)
        self.text.configure(yscrollcommand=sb.set, state="disabled")
        sb.pack(side="right", fill="y")
        self.text.pack(side="left", fill="both", expand=True)
        self.text.tag_configure("line", lmargin2=130, spacing3=4)
        self.text.tag_configure("tab", font=FONTS["ui_b"])
        for _sign, colour in MARK.values():
            self.text.tag_configure(colour, foreground=C[colour], font=FONTS["ui_b"])

        low = ttk.Frame(panes)
        bar = ttk.Frame(low)
        bar.pack(fill="x", pady=(6, 4))
        ttk.Label(bar, text="VALUES", font=FONTS["group"], foreground=C["accent"]).pack(side="left", padx=(0, 10))
        self.show = tk.StringVar(value=next(iter(SHOW)))
        box = ttk.Combobox(bar, textvariable=self.show, values=list(SHOW), state="readonly", width=28)
        box.pack(side="left")
        box.bind("<<ComboboxSelected>>", lambda _e: self._fill())
        ttk.Label(bar, text="Double-click a line to change it", style="Muted.TLabel").pack(side="left", padx=10)
        self.all_b = ttk.Button(bar, text="Confirm all", command=lambda: self.confirm(self.tree.get_children()))
        self.all_b.pack(side="right")
        self.one_b = ttk.Button(bar, text="Confirm selected", command=lambda: self.confirm(self.tree.selection()))
        self.one_b.pack(side="right", padx=6)
        tip(self.one_b, "The example value in the selected lines is right for your site.")
        tip(self.all_b, "Every required value shown in the list is right for your site. Read them first.")
        frame = ttk.Frame(low)
        frame.pack(fill="both", expand=True)
        self.tree = ttk.Treeview(frame, columns=[c for c, *_ in self.COLS], show="headings", selectmode="extended")
        for c, name, w in self.COLS:
            self.tree.heading(c, text=name, anchor="w")
            self.tree.column(c, width=w, anchor="w", stretch=c in ("field", "source"))
        vsb = ttk.Scrollbar(frame, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=vsb.set)
        vsb.pack(side="right", fill="y")
        self.tree.pack(side="left", fill="both", expand=True)
        self.tree.tag_configure("open", background=C["warn_bg"])
        self.tree.tag_configure("mine", background=C["ok_bg"])
        self.tree.bind("<Double-1>", self._open_row)
        self.tree.bind("<Return>", self._open_row)
        panes.add(top, weight=1)
        panes.add(low, weight=1)
        split.add(panes, weight=3)
        split.add(self._diagram_pane(split), weight=2)
        self.bind("<Map>", lambda e: e.widget is self and self.schedule())

    def _diagram_pane(self, master) -> ttk.Frame:
        pane = ttk.Frame(master, padding=(4, 0, 0, 0))
        bar = ttk.Frame(pane)
        bar.pack(fill="x", pady=(0, 3))
        ttk.Label(bar, text="END-TO-END DIAGRAM  ·  click to enlarge", font=FONTS["group"], foreground=C["accent"]).pack(side="left")
        self.save_b = ttk.Button(bar, text="Save as SVG…", style="Small.TButton", command=self._save)
        self.save_b.pack(side="right")
        self.large_b = ttk.Button(bar, text="Open large", style="Small.TButton", command=self._open_large)
        self.large_b.pack(side="right", padx=6)
        self.dg = None
        self.no_dg = ""
        self.large: tk.Toplevel | None = None  # the last large window, follows the tabs
        self.canvas = tk.Canvas(pane, background=C["panel"], highlightthickness=1, highlightbackground=C["border"], width=480, height=1)
        self.canvas.pack(fill="both", expand=True)
        self.canvas.bind("<Configure>", lambda _e: self._draw())
        self.canvas.bind("<Button-1>", lambda _e: self.dg and self._open_large())
        return pane

    def _open_large(self) -> None:
        self.large = open_diagram(self, self.dg)

    def _save(self) -> None:
        path = save_diagram(self, self.dg)
        if path:
            self.app.status(f"Diagram saved to {path}")

    def _draw(self) -> None:
        c = self.canvas
        w, h = c.winfo_width(), c.winfo_height()
        if self.dg is not None and min(w, h) > 50:
            draw_centred(c, self.dg, w, h, 1.3)
        else:
            c.delete("all")
            c.create_text(16, 16, text=self.no_dg, anchor="nw", width=max(w - 32, 50), font=FONTS["ui"], fill=C["muted"])

    # ------------------------------------------------------------ content
    def schedule(self) -> None:
        """Refresh once after a series of calculations, and only while the tab is visible."""
        if self._job is None and self.winfo_ismapped():
            self._job = self.after(60, self.refresh)

    def refresh(self) -> None:
        if self._job:
            self.after_cancel(self._job)
            self._job = None
        tabs = self.app.tabs
        ids = [*rv.DESIGN_TABS, "power"]
        self.review = r = rv.review({c: {k: v.get() for k, v in tabs[c].vars.items()} for c in ids}, self.app.results,
                                    {c: tabs[c].error for c in ids}, self.app.std.get(), unused={c: tabs[c].unused for c in ids},
                                    design=self.app.design, confirmed=self.confirmed)
        level, text = r.verdict()
        sign, colour = MARK[level]
        bg = {rv.ERROR: C["err_bg"], rv.WARN: C["warn_bg"], rv.OK: C["ok_bg"]}[level]
        for w in (self.banner, self.head, self.sub):
            w.configure(background=bg)
        self.head.configure(text=f"{sign}  {text}", foreground=C[colour])
        self.sub.configure(text=f"{r.count(rv.OK)} of {len(rv.DESIGN_TABS)} design tabs have no remarks. "
                           + ("" if self.app.live.get() else "Live calculation is off: press Run full design after a change. ")
                           + "This checks the calculations; a qualified engineer must still review the design.")
        t = self.text
        t.configure(state="normal")
        t.delete("1.0", "end")
        for i, c in enumerate(r.checks):
            sign, colour = MARK[c.level]
            tag = f"go{i}"
            t.insert("end", f"{sign}\t", ("line", colour, tag))
            t.insert("end", f"{SHORT[c.calc]}\t", ("line", "tab", tag))
            t.insert("end", c.text + "\n", ("line", tag))
            t.tag_bind(tag, "<Button-1>", lambda _e, c=c: self.app.open_check(c))
        t.configure(state="disabled")
        self._fill()
        self.dg, self.no_dg = self.app.diagram()
        for b in (self.large_b, self.save_b):
            b.state(["!disabled" if self.dg else "disabled"])
        self._draw()
        if self.dg and self.large and self.large.winfo_exists():
            self.large.show(self.dg)

    def _fill(self) -> None:
        self.tree.delete(*self.tree.get_children())
        if not self.review:
            return
        for v in filter(SHOW[self.show.get()], self.review.values):
            to_do = v.required and v.source in rv.TO_CONFIRM or v.source == rv.TYPED_OVER
            need = "Required" if v.required else "Automatic" if v.source in (rv.AUTO, rv.TYPED_OVER) else "Optional"
            self.tree.insert("", "end", iid=f"{v.calc}|{v.field.key}", tags=("open",) if to_do else ("mine",) if v.source in (
                rv.USER, rv.CONFIRMED) else (), values=(SHORT[v.calc], v.field.label, v.text, v.field.unit, need, v.source))

    # ------------------------------------------------------------ actions
    def confirm(self, rows) -> None:
        ids = set(rows)
        for v in self.review.to_confirm if self.review else ():
            if f"{v.calc}|{v.field.key}" in ids:
                self.confirmed[v.calc, v.field.key] = v.text
        self.refresh()

    def _open_row(self, _e=None) -> None:
        row = self.tree.focus()
        if row:
            cid, key = row.split("|")
            self.app.open_field(cid, key)
