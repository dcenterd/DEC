"""Datasheet / part-number lookup UI shared by the Capacity and Battery tabs,
plus a small hover tooltip used for the plain-language explanations."""

from __future__ import annotations

import queue
import threading
import tkinter as tk
import webbrowser
from tkinter import filedialog, messagebox, ttk
from typing import Callable

from ..core import parts


class Tooltip:
    """Show ``text`` in a small pop-up while the mouse rests on ``widget``."""

    def __init__(self, widget: tk.Widget, text: str, delay_ms: int = 450, wrap: int = 360):
        self.widget, self.text, self.delay, self.wrap = widget, text, delay_ms, wrap
        self.tip: tk.Toplevel | None = None
        self._job = None
        widget.bind("<Enter>", self._schedule, add="+")
        widget.bind("<Leave>", self._hide, add="+")
        widget.bind("<ButtonPress>", self._hide, add="+")

    def _schedule(self, _e=None):
        self._cancel()
        self._job = self.widget.after(self.delay, self._show)

    def _cancel(self):
        if self._job:
            self.widget.after_cancel(self._job)
            self._job = None

    def _show(self):
        if self.tip or not self.text:
            return
        x = self.widget.winfo_rootx() + 12
        y = self.widget.winfo_rooty() + self.widget.winfo_height() + 4
        self.tip = tw = tk.Toplevel(self.widget)
        tw.wm_overrideredirect(True)
        tw.wm_geometry(f"+{x}+{y}")
        tk.Label(tw, text=self.text, justify="left", wraplength=self.wrap, background="#fffde7",
                 foreground="#333", relief="solid", borderwidth=1, padx=6, pady=4,
                 font=("TkDefaultFont", 9)).pack()

    def _hide(self, _e=None):
        self._cancel()
        if self.tip:
            self.tip.destroy()
            self.tip = None


def toggle_full_screen(win: tk.Misc) -> None:
    win.attributes("-fullscreen", not win.attributes("-fullscreen"))


def escape(win: tk.Misc, close: bool = True) -> str:
    """Escape leaves full screen first; pressed again it closes the window."""
    if win.attributes("-fullscreen"):
        win.attributes("-fullscreen", False)
    elif close:
        win.destroy()
    return "break"


def tip(widget: tk.Widget, text: str) -> None:
    if text:
        Tooltip(widget, text)


class PartLookup:
    """Look up / import / hand-enter an equipment datasheet and apply it.

    ``get_part`` returns the part number typed by the user; ``on_apply(values,
    basis, spec)`` receives the calculator inputs produced by the kind's mapper.
    """

    def __init__(self, owner: tk.Widget, app, kind: str, get_part: Callable[[], str],
                 on_apply: Callable[[dict, str, "parts.PartSpec"], None],
                 on_forget: Callable[[str], None] | None = None):
        self.owner, self.app, self.kind = owner, app, kind
        self.get_part, self.on_apply, self.on_forget = get_part, on_apply, on_forget
        self.name = parts.KIND_NAMES[kind]
        self._q: queue.Queue = queue.Queue()
        self.button: ttk.Button | None = None

    # ------------------------------------------------------------ buttons
    def buttons(self, master) -> ttk.Frame:
        bar = ttk.Frame(master)
        self.button = ttk.Button(bar, text="🔍 Look up", command=self.lookup)
        self.button.pack(side="left")
        ttk.Button(bar, text="Import datasheet…", command=self.import_datasheet).pack(side="left", padx=3)
        ttk.Button(bar, text="Enter by hand…", command=self.manual).pack(side="left")
        if parts.SOURCES.get(self.kind):
            ttk.Button(bar, text="Product page", command=self.open_page).pack(side="left", padx=3)
        ttk.Button(bar, text="Forget", command=self.forget).pack(side="left")
        tip(self.button, f"Download the {self.name.lower()} datasheet for the part number and read its "
                         "ratings. You check every value before it is used."
                         if parts.SOURCES.get(self.kind) else
                         parts.NO_SOURCE.get(self.kind, ""))
        return bar

    def _part(self, ask: bool = True) -> str:
        p = self.get_part().strip().upper()
        if not p and ask:
            messagebox.showinfo(self.name, "Enter the part number first.", parent=self.owner)
        return p

    def open_page(self):
        part = self._part()
        if part and parts.product_page(self.kind, part):
            webbrowser.open(parts.product_page(self.kind, part))

    def lookup(self, use_cache: bool = True):
        part = self._part()
        if not part:
            return
        if self.button:
            self.button.configure(state="disabled", text="Looking up…")
        self.app.status(f"Looking up {self.name.lower()} {part} …")

        def work():  # network in a thread so the window never freezes
            try:
                self._q.put(("ok", parts.lookup(self.kind, part, use_cache=use_cache)))
            except Exception as exc:  # noqa: BLE001 - reported in the GUI
                self._q.put(("err", exc))
        threading.Thread(target=work, daemon=True).start()
        self.owner.after(100, self._poll)

    def _poll(self):
        try:
            kind, payload = self._q.get_nowait()
        except queue.Empty:
            self.owner.after(100, self._poll)
            return
        if self.button:
            self.button.configure(state="normal", text="🔍 Look up")
        if kind == "ok":
            spec, from_cache = payload
            self.app.status(f"{spec.part}: {'from local cache' if from_cache else 'read from ' + spec.source}.")
            self.review(spec, from_cache)
        else:
            self._failed(payload)

    def _failed(self, exc: Exception):
        self.app.status(f"⚠ Lookup: {exc}")
        url = getattr(exc, "url", "") or ""
        top = tk.Toplevel(self.owner)
        top.title(f"{self.name} lookup")
        top.transient(self.owner.winfo_toplevel())
        ttk.Label(top, text=str(exc), wraplength=480, padding=12).pack()
        b = ttk.Frame(top, padding=(12, 0, 12, 12))
        b.pack(fill="x")
        if url:
            ttk.Button(b, text="Open product page", command=lambda: webbrowser.open(url)).pack(side="left")
        ttk.Button(b, text="Import datasheet…",
                   command=lambda: (top.destroy(), self.import_datasheet())).pack(side="left", padx=4)
        ttk.Button(b, text="Enter by hand…", command=lambda: (top.destroy(), self.manual())).pack(side="left")
        ttk.Button(b, text="Close", command=top.destroy).pack(side="right")

    def import_datasheet(self):
        part = self._part()
        if not part:
            return
        path = filedialog.askopenfilename(
            parent=self.owner, title=f"Datasheet for {part}",
            filetypes=[("Datasheet", "*.pdf *.html *.htm *.txt"), ("All files", "*")])
        if not path:
            return
        try:
            spec = parts.import_file(self.kind, part, path)
        except Exception as exc:  # noqa: BLE001
            messagebox.showerror("Import datasheet", str(exc), parent=self.owner)
            return
        self.review(spec)

    def manual(self):
        part = self._part(ask=False) or "CUSTOM"
        self.review(parts.cached(self.kind, part) or parts.PartSpec(self.kind, part, source="manual entry"))

    def forget(self):
        part = self._part()
        if part and parts.cached(self.kind, part):
            parts.forget(self.kind, part)
            if self.on_forget:
                self.on_forget(part)
            self.app.status(f"{part} removed from the local parts cache.")

    # ------------------------------------------------------------ review
    def review(self, spec: "parts.PartSpec", from_cache: bool = False):
        """Show what was found, with its source, before anything is applied."""
        top = tk.Toplevel(self.owner)
        top.title(f"{self.name} {spec.part} — check before applying")
        top.transient(self.owner.winfo_toplevel())
        frm = ttk.Frame(top, padding=12)
        frm.pack(fill="both", expand=True)
        ttk.Label(frm, text=spec.title or spec.part, font=("TkDefaultFont", 11, "bold"),
                  wraplength=660).grid(row=0, column=0, columnspan=4, sticky="w")
        src = (spec.source or "manual entry") + (f" (retrieved {spec.retrieved})" if spec.retrieved else "")
        ttk.Label(frm, text=f"Source: {src}" + ("  — from local cache" if from_cache else ""),
                  foreground="#555", wraplength=660).grid(row=1, column=0, columnspan=4, sticky="w", pady=(0, 8))
        colors = {parts.FOUND: "#2e7d32", parts.MISSING: "#b71c1c", parts.CONFLICT: "#e65100",
                  parts.USER: "#1565c0"}
        style = ttk.Style(top)
        for name, bg in (("Missing", "#ffcdd2"), ("Conflict", "#ffe0b2"), ("Filled", "#e8f5e9")):
            style.configure(f"{name}.TEntry", fieldbackground=bg)
            style.configure(f"{name}.TCombobox", fieldbackground=bg)
        required = parts.required_keys(self.kind)
        summary = ttk.Label(frm, font=("TkDefaultFont", 10, "bold"), wraplength=660)
        summary.grid(row=2, column=0, columnspan=4, sticky="w", pady=(0, 6))
        entries: dict[str, tk.StringVar] = {}
        widgets: dict[str, ttk.Widget] = {}
        badges: dict[str, ttk.Label] = {}
        edited: set[str] = set()
        fields = parts.FIELDS[self.kind]
        for i, (key, (label, unit)) in enumerate(fields.items(), start=3):
            v = spec.values.get(key)
            var = tk.StringVar(value="" if v is None else (f"{v:g}" if isinstance(v, float) else str(v)))
            entries[key] = var
            ttk.Label(frm, text=label + (" *" if key in required else ""),
                      font=("TkDefaultFont", 9, "bold") if key in required else None).grid(
                row=i, column=0, sticky="w", padx=(0, 6), pady=1)
            if key in parts.CHOICES:
                w = ttk.Combobox(frm, textvariable=var, values=parts.CHOICES[key], width=24)
            else:
                w = ttk.Entry(frm, textvariable=var, width=26)
            w.grid(row=i, column=1, sticky="w")
            widgets[key] = w
            st = spec.status.get(key, parts.MISSING)
            badges[key] = ttk.Label(frm, text=f"{unit}  {st}", foreground=colors.get(st, "#333"))
            badges[key].grid(row=i, column=2, sticky="w", padx=6)
            ttk.Label(frm, text=spec.raw.get(key, ""), foreground="#777", wraplength=330,
                      font=("TkDefaultFont", 8)).grid(row=i, column=3, sticky="w")
        row = 3 + len(fields)

        def current() -> tuple[dict, dict]:
            vals, stat = {}, {}
            for key, var in entries.items():
                txt = var.get().strip()
                vals[key] = txt or None
                stat[key] = parts.USER if key in edited else spec.status.get(key, parts.MISSING)
            return vals, stat

        def refresh(*_):
            """Colour required values: red = missing, orange = conflict, green = filled."""
            vals, stat = current()
            unmet = parts.unmet_required(self.kind, vals, stat)
            unmet_keys = {k for g in unmet for k in g}
            for key, w in widgets.items():
                suffix = "TCombobox" if isinstance(w, ttk.Combobox) else "TEntry"
                filled = vals[key] is not None
                if stat[key] == parts.CONFLICT and key not in edited:
                    w.configure(style=f"Conflict.{suffix}")
                elif key in required and key in unmet_keys and not filled:
                    w.configure(style=f"Missing.{suffix}")
                elif key in required and filled:
                    w.configure(style=f"Filled.{suffix}")
                else:
                    w.configure(style=suffix)
                if key in edited:
                    badges[key].configure(text=f"{fields[key][1]}  {parts.USER}", foreground=colors[parts.USER])
                elif key in required and key in unmet_keys and not filled:
                    badges[key].configure(text=f"{fields[key][1]}  missing — required",
                                          foreground=colors[parts.MISSING])
            conflicts = [fields[k][0] for k in widgets if stat[k] == parts.CONFLICT and k not in edited]
            msgs = []
            if unmet:
                msgs.append(f"{len(unmet)} required value(s) missing or to confirm: " +
                            "; ".join(" or ".join(fields[k][0] for k in g) for g in unmet) +
                            ". Fill them in from the datasheet.")
            if conflicts:
                msgs.append(f"Check (orange): {', '.join(conflicts)}.")
            summary.configure(text="  ".join(msgs) or "✔ All required values are present.",
                              foreground="#b71c1c" if unmet else "#e65100" if conflicts else "#2e7d32")

        def on_edit(key):
            edited.add(key)
            refresh()
        for key, var in entries.items():
            var.trace_add("write", lambda *_a, k=key: on_edit(k))
        refresh()

        if spec.notes:
            ttk.Label(frm, text="\n".join("• " + n for n in spec.notes), foreground="#e65100",
                      wraplength=660, justify="left").grid(row=row, column=0, columnspan=4, sticky="w", pady=(8, 0))
        ttk.Label(frm, text="* = needed for the calculation. Missing or conflicting values are never "
                            "guessed: fill in or correct them from the datasheet. Edited values are "
                            "marked user-entered.",
                  foreground="#555", wraplength=660).grid(row=row + 1, column=0, columnspan=4, sticky="w", pady=(6, 0))

        def apply():
            for key, var in entries.items():
                txt = var.get().strip()
                old = spec.values.get(key)
                if key in parts.NUMERIC:
                    try:
                        new = float(txt.replace(",", "")) if txt else None
                    except ValueError:
                        messagebox.showerror(self.name, f"{fields[key][0]} must be a number.", parent=top)
                        return
                else:
                    new = txt or None
                if new != old and not (isinstance(old, (int, float)) and new is not None
                                       and isinstance(new, float) and abs(new - old) < 1e-9):
                    spec.values[key] = new
                    spec.status[key] = parts.USER if new is not None else parts.MISSING
            unmet = parts.unmet_required(self.kind, spec.values, spec.status)
            try:
                vals, basis = parts.calc_values(spec)
            except ValueError as exc:
                messagebox.showerror(self.name, str(exc), parent=top)
                return
            if unmet and not messagebox.askyesno(
                    self.name, "Some required values are still missing or unconfirmed (red/orange):\n" +
                    "\n".join(" or ".join(fields[k][0] for k in g) for g in unmet) +
                    "\n\nApply the values that are present and keep the current ones for the rest?",
                    parent=top):
                return
            if not spec.source:
                spec.source = "manual entry"
            parts.save(spec)
            top.destroy()
            self.on_apply(vals, basis, spec)
            self.app.status(f"{spec.part} applied. {basis}")

        b = ttk.Frame(frm)
        b.grid(row=row + 2, column=0, columnspan=4, sticky="ew", pady=(10, 0))
        ttk.Button(b, text="Apply to calculation", style="Accent.TButton", command=apply).pack(side="left")
        if from_cache and parts.SOURCES.get(self.kind):
            ttk.Button(b, text="Fetch again", command=lambda: (top.destroy(), self.lookup(False))).pack(
                side="left", padx=4)
        ttk.Button(b, text="Cancel", command=top.destroy).pack(side="right")
