"""The end-to-end diagram in its own window and as a file, for the design wizard and the Result tab."""

from __future__ import annotations

import tkinter as tk
from pathlib import Path
from tkinter import filedialog, ttk

from .. import diagram
from .app import C, FONTS
from .parts_ui import escape, toggle_full_screen


def draw_centred(c: tk.Canvas, dg: diagram.Diagram, width: int, height: int, largest: float = 9.0) -> None:
    """Fit the diagram into width × height."""
    scale = min(width / dg.width, height / dg.height, largest)
    diagram.draw(c, dg, scale, FONTS["ui"].actual("family"))
    c.move("all", (width - dg.width * scale) / 2, 0)


def save_diagram(parent: tk.Misc, dg: diagram.Diagram) -> str:
    """Ask for a file name and write the SVG. Returns the path, empty if cancelled."""
    path = filedialog.asksaveasfilename(parent=parent, defaultextension=".svg", initialfile="datacenter_diagram.svg",
                                        filetypes=[("SVG image", "*.svg")])
    if path:
        Path(path).write_text(diagram.to_svg(dg), encoding="utf-8")
    return path or ""


def open_diagram(parent: tk.Misc, dg: diagram.Diagram) -> tk.Toplevel:
    win = tk.Toplevel(parent)
    win.title(f"DEC — End-to-end diagram, {dg.title}")
    win.configure(background=C["panel"])
    scale = min((parent.winfo_screenwidth() - 60) / dg.width, (parent.winfo_screenheight() - 170) / dg.height, 1.6)
    win.geometry(f"{round(dg.width * scale)}x{round(dg.height * scale) + 50}")
    bar = tk.Frame(win, background=C["panel"], padx=8, pady=6)
    bar.pack(side="bottom", fill="x")
    ttk.Button(bar, text="Close", command=win.destroy).pack(side="right")
    ttk.Button(bar, text="Save as SVG…", command=lambda: save_diagram(win, win.dg)).pack(side="right", padx=8)
    c = tk.Canvas(win, background=C["panel"], highlightthickness=0)
    c.pack(fill="both", expand=True)
    c.bind("<Configure>", lambda e: draw_centred(c, win.dg, e.width, e.height))

    def show(new: diagram.Diagram) -> None:
        """Draw a changed design in the open window."""
        win.dg = new
        win.title(f"DEC — End-to-end diagram, {new.title}")
        draw_centred(c, new, c.winfo_width(), c.winfo_height())
    win.dg, win.show = dg, show
    win.bind("<Escape>", lambda _e: escape(win))
    win.bind("<F11>", lambda _e: toggle_full_screen(win))
    return win
