"""DEC logo, window icon and the start-up splash screen."""

from __future__ import annotations

import math
import time
import tkinter as tk

NAVY = "#0f2a4a"
NAVY_DARK = "#0a1d35"
BLUE = "#1f5fbf"
BLUE_LIGHT = "#5b9bf0"
SPARK = "#f2a600"
MUTED = "#a9bbd1"


def _rounded(c: tk.Canvas, x0, y0, x1, y1, r, **kw):
    pts = [x0 + r, y0, x1 - r, y0, x1, y0, x1, y0 + r, x1, y1 - r, x1, y1, x1 - r, y1,
           x0 + r, y1, x0, y1, x0, y1 - r, x0, y0 + r, x0, y0]
    return c.create_polygon(pts, smooth=True, **kw)


def draw_logo(c: tk.Canvas, x: float, y: float, size: float) -> None:
    """DEC mark: blue rounded tile, white D, amber spark (power) in the corner."""
    s = size
    _rounded(c, x, y, x + s, y + s, s * 0.22, fill=BLUE, outline=BLUE_LIGHT, width=max(1, s / 40))
    # D as one thick closed stroke: stem and half circle
    arc = [(0.50 + 0.21 * math.sin(math.radians(a)), 0.50 - 0.21 * math.cos(math.radians(a))) for a in range(0, 181, 10)]
    pts = [(0.32, 0.29), *arc, (0.32, 0.71)]
    c.create_polygon([v for px, py in pts for v in (x + s * px, y + s * py)],
                     fill="", outline="#ffffff", width=s * 0.11, joinstyle="miter")
    # spark / lightning bolt (electrical) at the top-right corner
    bx, by, k = x + s * 0.80, y + s * 0.06, s * 0.16
    c.create_polygon(bx + 0.55 * k, by, bx, by + 0.62 * k, bx + 0.42 * k, by + 0.62 * k,
                     bx + 0.25 * k, by + 1.25 * k, bx + 0.95 * k, by + 0.48 * k,
                     bx + 0.52 * k, by + 0.48 * k, bx + 0.75 * k, by,
                     fill=SPARK, outline=NAVY, width=max(1, s / 60))


def icon_image(master: tk.Misc, n: int = 64) -> tk.PhotoImage:
    """Window icon drawn pixel by pixel (no image files needed)."""
    img = tk.PhotoImage(master=master, width=n, height=n)
    r, t = n * 0.2, n * 0.12  # corner radius, stroke thickness

    def inside_tile(px, py):
        cx = min(max(px, r), n - 1 - r)
        cy = min(max(py, r), n - 1 - r)
        return (px - cx) ** 2 + (py - cy) ** 2 <= r * r

    x0, xc, yc, ro = n * 0.27, n * 0.48, n * 0.5, n * 0.27  # D: stem, centre and outer radius of the bow

    def in_d(px, py, inset):
        """Inside the D shape, made smaller by ``inset`` on every side."""
        if px < x0 + inset or abs(py - yc) > ro - inset:
            return False
        return px <= xc or (px - xc) ** 2 + (py - yc) ** 2 <= (ro - inset) ** 2
    rows = []
    for py in range(n):
        row = []
        for px in range(n):
            if not inside_tile(px, py):
                row.append("")  # transparent
                continue
            col = BLUE
            if in_d(px, py, 0) and not in_d(px, py, t):
                col = "#ffffff"
            row.append(col)
        rows.append(row)
    for py, row in enumerate(rows):
        for px, col in enumerate(row):
            if col:
                img.put(col, (px, py))
    return img


class Splash(tk.Toplevel):
    """Borderless dark-blue start-up window with the logo and a loading bar."""

    W, H = 560, 330
    MIN_SECONDS = 1.6  # long enough to be seen, even on a fast machine

    def __init__(self, master: tk.Tk, version: str):
        super().__init__(master)
        self.overrideredirect(True)
        self.configure(background=NAVY)
        sw, sh = self.winfo_screenwidth(), self.winfo_screenheight()
        self.geometry(f"{self.W}x{self.H}+{(sw - self.W) // 2}+{(sh - self.H) // 3}")
        try:
            self.attributes("-topmost", True)
        except tk.TclError:
            pass
        c = self.c = tk.Canvas(self, width=self.W, height=self.H, background=NAVY,
                               highlightthickness=1, highlightbackground="#1d3d63")
        c.pack(fill="both", expand=True)
        # subtle darker band at the bottom
        c.create_rectangle(0, self.H - 70, self.W, self.H, fill=NAVY_DARK, outline="")
        draw_logo(c, 48, 62, 112)
        c.create_text(190, 92, text="DEC", anchor="w", fill="#ffffff",
                      font=("TkDefaultFont", 40, "bold"))
        c.create_text(193, 140, text="Datacenter Engineering Calculator", anchor="w",
                      fill=MUTED, font=("TkDefaultFont", 13))
        c.create_text(193, 164, text="Electrical · Mechanical · Safety · Capacity", anchor="w",
                      fill="#6f88a8", font=("TkDefaultFont", 10))
        # loading bar
        self.bx0, self.bx1, self.by = 48, self.W - 48, 226
        c.create_rectangle(self.bx0, self.by, self.bx1, self.by + 6, fill="#1d3d63", outline="")
        self.bar = c.create_rectangle(self.bx0, self.by, self.bx0, self.by + 6, fill=BLUE_LIGHT,
                                      outline="")
        self.msg = c.create_text(self.bx0, self.by + 22, text="Loading…", anchor="w",
                                 fill=MUTED, font=("TkDefaultFont", 10))
        self.pct = c.create_text(self.bx1, self.by + 22, text="0 %", anchor="e",
                                 fill=MUTED, font=("TkDefaultFont", 10))
        c.create_text(self.bx0, self.H - 22, text=f"v{version}", anchor="w", fill="#6f88a8",
                      font=("TkDefaultFont", 9))
        c.create_text(self.bx1, self.H - 22, text="IEC · NEC", anchor="e", fill="#6f88a8",
                      font=("TkDefaultFont", 9))
        self.t0 = time.time()
        self.frac = 0.0
        self.update()

    def step(self, text: str, frac: float) -> None:
        """Show progress (0-1) with a short message, animating the bar to the new value."""
        start, frac = self.frac, max(self.frac, min(frac, 1.0))
        for i in range(1, 6):
            f = start + (frac - start) * i / 5
            self.c.coords(self.bar, self.bx0, self.by, self.bx0 + (self.bx1 - self.bx0) * f, self.by + 6)
            self.c.itemconfigure(self.pct, text=f"{f * 100:.0f} %")
            self.c.itemconfigure(self.msg, text=f"Loading {text}…" if frac < 1 else text)
            self.update()
            time.sleep(0.012)
        self.frac = frac

    def finish(self, on_done) -> None:
        """Complete the bar, keep the splash up for MIN_SECONDS in total, then close it."""
        self.step("Ready", 1.0)
        wait = max(0.0, self.MIN_SECONDS - (time.time() - self.t0))

        def close():
            self.destroy()
            on_done()
        self.after(int(wait * 1000), close)
