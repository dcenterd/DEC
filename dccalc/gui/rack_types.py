"""Small table for racks with different loads, e.g. 48 racks of 7 kW and 12 racks of 6 kW."""

from __future__ import annotations

import tkinter as tk
from tkinter import ttk
from typing import Callable

from ..core.electrical import parse_rack_types, rack_totals
from ..core.report import fmt
from .parts_ui import tip

HINT = ("Use this when the racks do not all have the same load: one line per rack type, for example 48 racks of 7 kW and "
        "12 racks of 6 kW. The number of racks and the average load are then filled in for you.")


class RackTypes(ttk.Frame):
    """Edits ``var`` ("48 x 7; 12 x 6", empty = all racks equal) and fills in the total racks and average kW."""

    def __init__(self, master, var: tk.StringVar, racks: tk.StringVar, kw: tk.StringVar,
                 lock: Callable[[bool], None], enter: Callable[[], object] = lambda: None):
        super().__init__(master)
        self.var, self.racks, self.kw, self.lock, self.enter = var, racks, kw, lock, enter
        self.rows: list[tuple[tk.StringVar, tk.StringVar]] = []
        self.entries: list[tuple[ttk.Entry, ttk.Entry]] = []
        self._storing = False
        self.table = ttk.Frame(self)
        self.table.pack(fill="x")
        self.total = ttk.Label(self, style="Muted.TLabel", wraplength=300, justify="left")
        self.add_b = ttk.Button(self, command=self.add)
        self.add_b.pack(anchor="w", pady=(2, 2))
        tip(self.add_b, HINT)
        var.trace_add("write", lambda *_: self._storing or self._load())
        self._load()

    # ------------------------------------------------------------ rows
    def add(self) -> None:
        if not self.rows:  # keep what is already entered as the first type
            self.rows.append((tk.StringVar(value=self.racks.get()), tk.StringVar(value=self.kw.get())))
        self.rows.append((tk.StringVar(), tk.StringVar()))
        self._build()
        self._store()
        self.entries[-1][0].focus_set()

    def remove(self, i: int) -> None:
        del self.rows[i]
        if not any(n.get().strip() or p.get().strip() for n, p in self.rows):
            self.rows.clear()
        self._build()
        self._store()

    def _load(self) -> None:
        """Show the text set from outside (example values, wizard design)."""
        parts = [p.replace("×", "x").partition("x") for p in self.var.get().split(";") if p.strip()]
        self.rows = [(tk.StringVar(value=n.strip()), tk.StringVar(value=p.strip())) for n, _x, p in parts]
        self._build()
        self._refresh()

    def _build(self) -> None:
        for w in self.table.winfo_children():
            w.destroy()
        self.entries = []
        if self.rows:
            for col, text in ((0, "Racks"), (2, "kW per rack")):
                ttk.Label(self.table, text=text, style="Muted.TLabel").grid(row=0, column=col, sticky="w")
        for i, (n, p) in enumerate(self.rows):
            pair = []
            for col, v in ((0, n), (2, p)):
                for t in v.trace_info():
                    v.trace_remove(*t)
                e = ttk.Entry(self.table, textvariable=v, width=9, justify="right")
                e.grid(row=i + 1, column=col, sticky="w", pady=2)
                e.bind("<Return>", lambda _e: self.enter())
                e.bind("<KP_Enter>", lambda _e: self.enter())
                v.trace_add("write", lambda *_: self._store())
                pair.append(e)
            ttk.Label(self.table, text="×").grid(row=i + 1, column=1, padx=5)
            b = ttk.Button(self.table, text="✕", width=2, command=lambda i=i: self.remove(i))
            b.grid(row=i + 1, column=3, padx=(6, 0))
            tip(b, "Remove this rack type")
            self.entries.append((pair[0], pair[1]))
        self.add_b.configure(text="＋ Add rack type" if self.rows else "＋ Racks with different kW")

    # ------------------------------------------------------------ values
    def _store(self) -> None:
        text = "; ".join(f"{n.get().strip()} x {p.get().strip()}" for n, p in self.rows
                         if n.get().strip() or p.get().strip())
        self._storing = True
        try:
            if text != self.var.get():
                self.var.set(text)
        finally:
            self._storing = False
        self._refresh()

    def _refresh(self) -> None:
        for (n, p), pair in zip(self.rows, self.entries):
            for v, other, e, whole in ((n, p, pair[0], True), (p, n, pair[1], False)):
                raw = v.get().strip()
                ok = not raw and not other.get().strip()
                try:
                    ok = ok or float(raw) > 0 and (not whole or float(raw).is_integer())
                except ValueError:
                    pass
                e.configure(style="TEntry" if ok or not raw else "Error.TEntry")
        self.lock(bool(self.rows))
        if not self.rows:
            self.total.pack_forget()
            return
        self.total.pack(anchor="w", pady=(2, 0), before=self.add_b)
        try:
            types = parse_rack_types(self.var.get())
        except ValueError as exc:
            self.total.configure(text=str(exc))
            return
        if types:
            count, load = rack_totals(types)
            self.total.configure(text=f"Total {count:,} racks, {fmt(load)} kW, average {fmt(load / count)} kW per rack")
            for var, new in ((self.racks, str(count)), (self.kw, f"{load / count:.4g}" if load / count < 1 else str(round(load / count, 2)))):
                if var.get() != new:
                    var.set(new)
