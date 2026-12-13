"""Charts drawn on a Tk canvas from the chart specs a calculator attaches to its Result.

Spec types (built with ``Result.chart``):

* bars     — items: [(label, value, role)], unit, limits: [(value, label)]
* line     — series: [(name, [(x, y), ...], role)], x_label, y_label,
             hlines / vlines: [(value, label)], marker: (x, y, label)
* triangle — kw, kvar, kva, pf, kvar_after (optional)
* psychro  — t, td, envelopes: [(name, [(t, td), ...], role)], rh_lines: {rh: [(t, td)]}

Colours: reference data-viz palette (categorical slots 1-3, status colours), light surface.
"""

from __future__ import annotations

import math
import tkinter as tk

from ..core.report import fmt

ROLE = {
    "s1": "#257de0",       # categorical 1 — blue
    "s2": "#f47230",       # categorical 2 — orange
    "s3": "#00b894",       # categorical 3 — aqua
    "good": "#0aac23", "warning": "#fbb315", "critical": "#dc3c3d",
    "neutral": "#9aa3ad",
}
INK, INK2, GRID, AXIS, SURFACE = "#191919", "#666666", "#e7e7e7", "#c2c2c2", "#ffffff"


def _nice_max(v: float) -> float:
    if v <= 0:
        return 1.0
    mag = 10 ** math.floor(math.log10(v))
    for m in (1, 1.2, 1.5, 2, 2.5, 3, 4, 5, 6, 8, 10):
        if m * mag >= v:
            return m * mag
    return 10 * mag


def _ticks(lo: float, hi: float, n: int = 5) -> list[float]:
    span = hi - lo
    if span <= 0:
        return [lo]
    raw = span / n
    mag = 10 ** math.floor(math.log10(raw))
    step = next(m * mag for m in (1, 2, 2.5, 5, 10) if m * mag >= raw)
    start = math.ceil(lo / step) * step
    out, v = [], start
    while v <= hi + step * 1e-6:
        out.append(round(v, 10))
        v += step
    return out


class Chart(tk.Canvas):
    """One chart. Redraws on resize; shows a tooltip on hover."""

    def __init__(self, master, spec: dict, height: int = 120):
        super().__init__(master, height=height, background=SURFACE, highlightthickness=0)
        self.spec = spec
        self.hits: list[tuple[tuple[float, float, float, float], str]] = []
        self.points: list[tuple[float, float, str]] = []
        self.bind("<Configure>", lambda e: self.draw())
        self.bind("<Motion>", self._hover)
        self.bind("<Leave>", lambda e: self.delete("tip"))

    # ------------------------------------------------------------ common
    def draw(self) -> None:
        self.delete("all")
        self.hits, self.points = [], []
        w, h = self.winfo_width(), self.winfo_height()
        if w < 50:
            return
        self.create_text(10, 8, text=self.spec["title"], anchor="nw", fill=INK,
                         font=("TkDefaultFont", 10, "bold"))
        rows = len(self.spec.get("items", [])) or 4
        if h < 70 + rows * 16:  # too small to read: say so instead of overlapping text
            self.create_text(w / 2, h / 2 + 6, text="Drag the handle below to enlarge the charts",
                             fill=INK2, font=("TkDefaultFont", 9))
            return
        getattr(self, "_draw_" + self.spec["type"])(w, h)

    def _tip(self, x: float, y: float, text: str) -> None:
        self.delete("tip")
        w = self.winfo_width()
        t = self.create_text(0, 0, text=text, anchor="nw", fill=INK, font=("TkDefaultFont", 9),
                             tags="tip")
        x0, y0, x1, y1 = self.bbox(t)
        tw, th = x1 - x0 + 12, y1 - y0 + 8
        tx = min(x + 12, w - tw - 4)
        ty = max(y - th - 8, 4)
        self.coords(t, tx + 6, ty + 4)
        r = self.create_rectangle(tx, ty, tx + tw, ty + th, fill="#ffffff", outline=AXIS, tags="tip")
        self.tag_lower(r, t)

    def _hover(self, e) -> None:
        for (x0, y0, x1, y1), text in self.hits:
            if x0 <= e.x <= x1 and y0 <= e.y <= y1:
                self._tip(e.x, e.y, text)
                return
        if self.points:
            px, py, text = min(self.points, key=lambda p: abs(p[0] - e.x))
            if abs(px - e.x) < 30:
                self.delete("tip")
                self.create_line(px, self._plot[1], px, self._plot[3], fill=AXIS, dash=(2, 2), tags="tip")
                self.create_oval(px - 4, py - 4, px + 4, py + 4, outline=SURFACE, width=2,
                                 fill=INK2, tags="tip")
                self._tip(px, py, text)
                return
        self.delete("tip")

    # ------------------------------------------------------------ bars
    def _draw_bars(self, w: int, h: int) -> None:
        items = self.spec["items"]
        unit = self.spec.get("unit", "")
        limits = self.spec.get("limits", [])
        label_w = max(self._text_w(lbl) for lbl, *_ in items) + 16
        left, right, top, bottom = 10 + label_w, w - 90, (52 if limits else 34), h - 26
        vmax = _nice_max(max([v for _, v, _ in items] + [v for v, _ in limits] + [0]) * 1.05)
        n = len(items)
        slot = (bottom - top) / max(n, 1)
        bar_h = min(22, slot * 0.62)
        sx = lambda v: left + (right - left) * max(v, 0) / vmax
        for t in _ticks(0, vmax, 4):
            x = sx(t)
            self.create_line(x, top, x, bottom, fill=GRID)
            self.create_text(x, bottom + 4, text=fmt(float(t)), anchor="n", fill=INK2,
                             font=("TkDefaultFont", 8))
        for i, (lbl, v, role) in enumerate(items):
            cy = top + slot * (i + 0.5)
            self.create_text(left - 8, cy, text=lbl, anchor="e", fill=INK, font=("TkDefaultFont", 9))
            x1 = sx(v)
            if x1 - left >= 1:
                self._round_bar(left, cy - bar_h / 2, x1, cy + bar_h / 2, ROLE.get(role, role))
            self.create_text(x1 + 6, cy, text=f"{fmt(v)} {unit}".strip(), anchor="w", fill=INK,
                             font=("TkDefaultFont", 9))
            self.hits.append(((left, cy - slot / 2, right + 60, cy + slot / 2), f"{lbl}: {fmt(v)} {unit}"))
        self.create_line(left, top, left, bottom, fill=AXIS)
        placed: list[tuple[float, float, int]] = []  # label extents, to stagger close labels
        for v, lbl in sorted(limits):
            x = sx(v)
            tw = self._text_w(lbl) * 0.9
            row = 0
            while any(a < x + tw / 2 + 4 and x - tw / 2 - 4 < b and r_ == row for a, b, r_ in
                      [(p[0], p[1], p[2]) for p in placed]):
                row += 1
            placed.append((x - tw / 2, x + tw / 2, row))
            ly = top - 4 - row * 12
            self.create_line(x, ly + 2, x, bottom, fill=INK, dash=(4, 3), width=1)
            self.create_text(x, ly, text=lbl, anchor="s", fill=INK, font=("TkDefaultFont", 8))

    def _round_bar(self, x0, y0, x1, y1, color) -> None:
        """Bar anchored square at the baseline, 4 px rounded data end."""
        r = min(4, (y1 - y0) / 2, max(x1 - x0, 0))
        self.create_rectangle(x0, y0, x1 - r, y1, fill=color, outline="")
        if r > 0:
            self.create_rectangle(x1 - r, y0 + r, x1, y1 - r, fill=color, outline="")
            self.create_oval(x1 - 2 * r, y0, x1, y0 + 2 * r, fill=color, outline="")
            self.create_oval(x1 - 2 * r, y1 - 2 * r, x1, y1, fill=color, outline="")
            self.create_rectangle(x1 - 2 * r, y0 + r, x1 - r, y1 - r, fill=color, outline="")

    def _text_w(self, text: str) -> int:
        t = self.create_text(-1000, -1000, text=text, font=("TkDefaultFont", 9))
        x0, _y0, x1, _y1 = self.bbox(t)
        self.delete(t)
        return x1 - x0

    # ------------------------------------------------------------ line
    def _axes(self, w, h, xlo, xhi, ylo, yhi, x_label, y_label, legend_w=0):
        left, right, top, bottom = 54, w - 16 - legend_w, 46, h - 40
        self._plot = (left, top, right, bottom)
        sx = lambda x: left + (right - left) * (x - xlo) / (xhi - xlo)
        sy = lambda y: bottom - (bottom - top) * (y - ylo) / (yhi - ylo)
        for t in _ticks(ylo, yhi, 4):
            self.create_line(left, sy(t), right, sy(t), fill=GRID)
            self.create_text(left - 6, sy(t), text=fmt(float(t)), anchor="e", fill=INK2,
                             font=("TkDefaultFont", 8))
        for t in _ticks(xlo, xhi, 6):
            self.create_text(sx(t), bottom + 4, text=fmt(float(t)), anchor="n", fill=INK2,
                             font=("TkDefaultFont", 8))
        self.create_line(left, bottom, right, bottom, fill=AXIS)
        self.create_text((left + right) / 2, h - 4, text=x_label, anchor="s", fill=INK2,
                         font=("TkDefaultFont", 8))
        self.create_text(10, top - 16, text=y_label, anchor="w", fill=INK2,
                         font=("TkDefaultFont", 8))
        return sx, sy

    def _draw_line(self, w: int, h: int) -> None:
        sp = self.spec
        series = sp["series"]
        xs = [x for _, pts, _ in series for x, _ in pts]
        ys = [y for _, pts, _ in series for _, y in pts] + [v for v, _ in sp.get("hlines", [])]
        if sp.get("marker"):
            ys.append(sp["marker"][1])
        xlo, xhi = min(xs), max(xs)
        ylo = sp.get("y_min", min(0.0, min(ys)))
        yhi = _nice_max(max(ys) * 1.08) if max(ys) > 0 else 1.0
        legend = len(series) >= 2
        lw = max(self._text_w(n) for n, *_ in series) + 30 if legend else 0
        sx, sy = self._axes(w, h, xlo, xhi, ylo, yhi, sp.get("x_label", ""), sp.get("y_label", ""), lw)
        left, top, right, bottom = self._plot
        for v, lbl in sp.get("hlines", []):
            if ylo <= v <= yhi:
                self.create_line(left, sy(v), right, sy(v), fill=INK, dash=(4, 3))
                self.create_text(right - 2, sy(v) - 3, text=lbl, anchor="se", fill=INK,
                                 font=("TkDefaultFont", 8))
        for v, lbl in sp.get("vlines", []):
            if xlo <= v <= xhi:
                self.create_line(sx(v), top, sx(v), bottom, fill=INK, dash=(4, 3))
                self.create_text(sx(v) + 3, top + 2, text=lbl, anchor="nw", fill=INK,
                                 font=("TkDefaultFont", 8))
        xu, yu = sp.get("x_unit", ""), sp.get("y_unit", "")
        for i, (name, pts, role) in enumerate(series):
            col = ROLE.get(role, role)
            coords = [c for x, y in pts for c in (sx(x), sy(min(max(y, ylo), yhi)))]
            if len(coords) >= 4:
                self.create_line(*coords, fill=col, width=2, smooth=False)
            for x, y in pts:
                self.points.append((sx(x), sy(min(max(y, ylo), yhi)),
                                    f"{name}\n{fmt(float(x))} {xu}  →  {fmt(float(y))} {yu}"))
            if legend:
                ly = top + 4 + i * 18
                self.create_line(right + 12, ly, right + 26, ly, fill=col, width=2)
                self.create_text(right + 30, ly, text=name, anchor="w", fill=INK,
                                 font=("TkDefaultFont", 8))
        if sp.get("marker"):
            mx, my, mlbl = sp["marker"]
            if xlo <= mx <= xhi:
                self.create_oval(sx(mx) - 5, sy(my) - 5, sx(mx) + 5, sy(my) + 5, fill=INK,
                                 outline=SURFACE, width=2)
                self.create_text(sx(mx) + 8, sy(my) - 8, text=mlbl, anchor="sw", fill=INK,
                                 font=("TkDefaultFont", 8, "bold"))

    # ------------------------------------------------------------ power triangle
    def _draw_triangle(self, w: int, h: int) -> None:
        sp = self.spec
        kw, kvar, kva, pf = sp["kw"], sp["kvar"], sp["kva"], sp["pf"]
        after = sp.get("kvar_after")
        info_w = 230
        top, bottom, x0 = 44, h - 22, 30
        scale = min((w - info_w - x0 - 40) / max(kw, 1e-9), (bottom - top) / max(kvar, 1e-9))
        x1, y0 = x0 + kw * scale, bottom
        y1 = bottom - kvar * scale
        phi = math.degrees(math.acos(max(min(pf, 1), 0)))
        f = ("TkDefaultFont", 9, "bold")
        if after is not None:
            ya = bottom - after * scale
            self.create_line(x0, y0, x1, ya, fill=INK2, width=1, dash=(5, 3))
        self.create_polygon(x0, y0, x1, y0, x1, y1, fill="#eef4fc", outline="")
        self.create_line(x0, y0, x1, y0, fill=ROLE["s1"], width=3)
        self.create_line(x1, y0, x1, y1, fill=ROLE["s2"], width=3)
        self.create_line(x0, y0, x1, y1, fill=ROLE["s3"], width=3)
        self.create_rectangle(x1 - 10, y0 - 10, x1, y0, outline=INK2)  # right angle
        self.create_arc(x0 - 40, y0 - 40, x0 + 40, y0 + 40, start=0, extent=phi, style="arc", outline=INK)
        self.create_text(x0 + 44, y0 - 8, text="φ", anchor="w", fill=INK, font=f)
        self.create_text((x0 + x1) / 2, y0 + 4, text="P", anchor="n", fill=INK, font=f)
        self.create_text(x1 + 6, (y0 + y1) / 2, text="Q", anchor="w", fill=INK, font=f)
        self.create_text((x0 + x1) / 2 - 6, (y0 + y1) / 2 - 6, text="S", anchor="se", fill=INK, font=f)
        # legend with values
        lx, ly = w - info_w, top
        rows = [(ROLE["s1"], "P  Real power", f"{fmt(kw)} kW"),
                (ROLE["s2"], "Q  Reactive power", f"{fmt(kvar)} kVAR"),
                (ROLE["s3"], "S  Apparent power", f"{fmt(kva)} kVA"),
                (None, "PF = cos φ = P / S", f"{pf:g}"),
                (None, "Angle φ", f"{phi:.1f}°")]
        if after is not None:
            rows += [(INK2, f"After correction to PF {sp['pf_after']:g}", ""),
                     (None, "   Q", f"{fmt(after)} kVAR"),
                     (None, "   S", f"{fmt(kw / sp['pf_after'])} kVA"),
                     (None, "   Capacitor bank", f"{fmt(kvar - after)} kVAR")]
        for i, (col, lbl, val) in enumerate(rows):
            y = ly + i * 18
            if col:
                self.create_line(lx, y, lx + 14, y, fill=col, width=3 if col != INK2 else 1,
                                 dash=(5, 3) if col == INK2 else None)
            self.create_text(lx + 20, y, text=lbl, anchor="w", fill=INK, font=("TkDefaultFont", 9))
            self.create_text(w - 10, y, text=val, anchor="e", fill=INK, font=("TkDefaultFont", 9, "bold"))
        self.hits.append(((x0, y1, x1, y0), f"P {fmt(kw)} kW · Q {fmt(kvar)} kVAR · S {fmt(kva)} kVA · PF {pf:g}"))

    # ------------------------------------------------------------ psychrometric (DP vs DB)
    def _draw_psychro(self, w: int, h: int) -> None:
        sp = self.spec
        sx, sy = self._axes(w, h, 0, 45, -15, 30, "Dry-bulb temperature, °C", "Dew point, °C", 150)
        left, top, right, bottom = self._plot
        placed: list[tuple[float, float]] = []
        for rh, pts in sorted(sp["rh_lines"].items()):
            coords = [c for t, td in pts if td >= -15 for c in (sx(t), sy(min(td, 30)))]
            if len(coords) >= 4:
                self.create_line(*coords, fill=GRID if rh != 100 else AXIS, width=1)
                t_end, td_end = [p for p in pts if p[1] <= 30][-1]
                lx, ly = sx(t_end) + 2, sy(td_end)
                if all(abs(lx - px) > 34 or abs(ly - py) > 12 for px, py in placed):  # no collisions
                    self.create_text(lx, ly + (6 if ly <= top + 2 else 0), text=f"{rh}% RH" if rh == 20 else f"{rh}%",
                                     anchor="w" if ly > top + 2 else "n", fill=INK2, font=("TkDefaultFont", 7))
                    placed.append((lx, ly))
        for i, (name, poly, role) in enumerate(sp["envelopes"]):
            col = ROLE.get(role, role)
            coords = [c for t, td in poly for c in (sx(t), sy(td))]
            if len(coords) >= 6:
                self.create_polygon(*coords, fill="", outline=col, width=2)
            ly = bottom - 30 + i * 18  # legend low on the right, clear of the RH labels
            self.create_line(right + 12, ly, right + 26, ly, fill=col, width=2)
            self.create_text(right + 30, ly, text=name, anchor="w", fill=INK, font=("TkDefaultFont", 8))
        t, td = sp["t"], sp["td"]
        x, y = sx(min(max(t, 0), 45)), sy(min(max(td, -15), 30))
        self.create_oval(x - 6, y - 6, x + 6, y + 6, fill=INK, outline=SURFACE, width=2)
        self.create_text(x + 9, y - 9, text=f"{fmt(t)} °C / DP {fmt(td)} °C", anchor="sw", fill=INK,
                         font=("TkDefaultFont", 8, "bold"))
        self.hits.append(((x - 8, y - 8, x + 8, y + 8), f"Air: {fmt(t)} °C, dew point {fmt(td)} °C, "
                          f"RH {fmt(sp.get('rh', 0))} %"))


COLD_FILL, HOT_FILL, RACK_FILL = "#d6e6fa", "#fde0cf", "#3b4a5c"
CONTAIN_LINE, CHIMNEY_FILL = "#1f2a36", "#e8742c"


def _draw_layout(self, w: int, h: int) -> None:
    """Plan of the hall: rows of racks with cold and hot aisles, to scale."""
    sp = self.spec
    L, B = sp["hall_l"], sp["hall_w"]
    rows, per_row, racks = sp["rows"], sp["per_row"], sp["racks"]
    rw, rd, wc, wh, we, wp = sp["w"], sp["d"], sp["wc"], sp["wh"], sp["we"], sp["wp"]
    rot = B > L  # draw the longer side horizontally
    top, bottom, left, right = 34, h - 40, 14, w - 70
    span_x, span_y = (B, L) if rot else (L, B)
    k = min((right - left) / span_x, (bottom - top) / span_y)
    ox = left + ((right - left) - span_x * k) / 2
    oy = top + ((bottom - top) - span_y * k) / 2

    def rect(u0, v0, u1, v1, **kw):  # u along the rows, v across them (metres)
        if rot:
            x0, y0, x1, y1 = ox + v0 * k, oy + u0 * k, ox + v1 * k, oy + u1 * k
        else:
            x0, y0, x1, y1 = ox + u0 * k, oy + v0 * k, ox + u1 * k, oy + v1 * k
        self.create_rectangle(x0, y0, x1, y1, **kw)
        return x0, y0, x1, y1

    contain = sp.get("containment", "")
    cac, hac, chim = contain.startswith("Cold"), contain.startswith("Hot"), contain.startswith("Chimney")

    def aisle(v0, aw, cold):
        enclosed = (cold and cac) or (not cold and hac)
        box = rect(we, v0, L - we, v0 + aw, fill=COLD_FILL if cold else HOT_FILL,
                   outline=CONTAIN_LINE if enclosed else "", width=2 if enclosed else 1)
        self.hits.append((box, f"{'Cold' if cold else 'Hot'} aisle: {fmt(aw * 1000)} mm wide"
                          + (" (contained)" if enclosed else "")))

    rect(0, 0, L, B, fill="#f7f9fb", outline=INK2, width=2)
    v = wp
    placed = 0
    for i in range(rows):
        if i > 0:  # aisle before this row: cold between fronts (odd gaps), hot between backs
            cold = i % 2 == 1
            aw = wc if cold else wh
            aisle(v, aw, cold)
            v += aw
        n_here = min(per_row, racks - placed)
        # even rows (0-based) have their back towards the previous wall/aisle, odd rows the next
        back_top = i % 2 == 0
        wall_side = i == 0 or (i == rows - 1 and rows % 2 == 0)
        ch = rd * 0.22  # chimney marker depth
        for j in range(per_row):
            u = we + j * rw
            if j < n_here:
                rect(u, v, u + rw, v + rd, fill=RACK_FILL, outline=SURFACE)
                if chim or (hac and wall_side):
                    v0 = v if back_top else v + rd - ch
                    rect(u + rw * 0.2, v0, u + rw * 0.8, v0 + ch, fill=CHIMNEY_FILL, outline="")
            else:
                rect(u, v, u + rw, v + rd, fill="", outline=INK2, dash=(2, 2))
        box = rect(we, v, we + per_row * rw, v + rd, fill="", outline="")
        tip = f"Row {i + 1}: {n_here} rack(s), {fmt(per_row * rw)} m long"
        if hac and wall_side:
            tip += " — back to the wall: chimneys or wall-side enclosure"
        self.hits.append((box, tip))
        placed += n_here
        v += rd
    if rows % 2 == 1:  # last row faces the wall: its cold aisle
        aisle(v, wc, True)
    # dimensions
    x1 = ox + span_x * k
    y1 = oy + span_y * k
    self.create_text((ox + x1) / 2, y1 + 6, text=f"{fmt(span_x)} m", anchor="n", fill=INK,
                     font=("TkDefaultFont", 9, "bold"))
    self.create_text(x1 + 6, (oy + y1) / 2, text=f"{fmt(span_y)} m", anchor="w", fill=INK,
                     font=("TkDefaultFont", 9, "bold"))
    # legend
    lx, ly = 14, h - 12
    legend = [(RACK_FILL, RACK_FILL, "Rack"), (COLD_FILL, COLD_FILL, "Cold aisle"),
              (HOT_FILL, HOT_FILL, "Hot aisle"), ("", INK2, "Free position")]
    if cac or hac:
        legend.append(("", CONTAIN_LINE, "Contained"))
    if chim or hac:
        legend.append((CHIMNEY_FILL, CHIMNEY_FILL, "Chimney"))
    for fill, outline, txt in legend:
        self.create_rectangle(lx, ly - 5, lx + 12, ly + 5, fill=fill, outline=outline,
                              dash=(2, 2) if txt == "Free position" else None,
                              width=2 if txt == "Contained" else 1)
        t = self.create_text(lx + 16, ly, text=txt, anchor="w", fill=INK, font=("TkDefaultFont", 8))
        lx = self.bbox(t)[2] + 12
    self.hits.append(((ox, oy, x1, y1), f"Hall {fmt(L)} × {fmt(B)} m = {fmt(L * B)} m² (rows + aisles)"))


STATUS_STYLE = {  # fill, label (icon + text: never colour alone)
    "OK": ("#0aac23", "✔ OK"), "Near limit": ("#fbb315", "⚠ Near limit"),
    "Oversized": ("#dc3c3d", "✖ OVERSIZED"), "PDU overload": ("#dc3c3d", "✖ PDU OVERLOAD"),
}


def _draw_racks(self, w: int, h: int) -> None:
    """Each rack as a cabinet filled to its load (% of its own capacity), coloured by status."""
    racks = self.spec["racks"]
    warn = self.spec.get("warn_pct", 80)
    n = len(racks)
    top, bottom = 76, h - 52
    full = 120.0  # cabinet height represents 120 % of capacity
    slot = (w - 20) / max(n, 1)
    cw = max(18, min(70, slot * 0.55))
    sy = lambda pct: bottom - (bottom - top) * min(pct, full) / full
    for i, s in enumerate(racks):
        cx = 10 + slot * (i + 0.5)
        x0, x1 = cx - cw / 2, cx + cw / 2
        fill, label = STATUS_STYLE[s["status"]]
        self.create_rectangle(x0, top, x1, bottom, fill="#f3f5f8", outline=INK2, width=2)
        y = sy(s["load_pct"])
        if s["load_pct"] > 0:
            self.create_rectangle(x0 + 3, y, x1 - 3, bottom - 3, fill=fill, outline="")
        for pct, dash, txt in ((100, None, "100 %"), (warn, (3, 2), f"{warn:g} %")):
            yy = sy(pct)
            self.create_line(x0 - 4, yy, x1 + 4, yy, fill=INK, dash=dash)
        if s["load_pct"] > full:  # overflow marker
            self.create_text(cx, top - 2, text="▲", anchor="s", fill=fill, font=("TkDefaultFont", 9))
        self.create_text(cx, top - 12, text=f"{fmt(s['load_pct'])} %", anchor="s", fill=INK,
                         font=("TkDefaultFont", 9, "bold"))
        self.create_text(cx, bottom + 4, text=s["name"], anchor="n", fill=INK, font=("TkDefaultFont", 9, "bold"))
        self.create_text(cx, bottom + 19, text=f"{fmt(s['kw'])} / {fmt(s['capacity_kw'])} kW", anchor="n",
                         fill=INK2, font=("TkDefaultFont", 8))
        self.create_text(cx, bottom + 33, text=label, anchor="n", fill=INK, font=("TkDefaultFont", 8, "bold"))
        tip = (f"Rack {s['name']}: {fmt(s['kw'])} kW of {fmt(s['capacity_kw'])} kW "
               f"({fmt(s['load_pct'])} %)\nU: {fmt(s['u_used'])} / {int(s['rack_u'])}\n"
               f"PDU {'failover' if s['dual'] else 'load'}: {fmt(s['i_fail'])} A "
               f"(limit {fmt(s['allowed'])} A)\nStatus: {label}"
               + (f"\n• " + "\n• ".join(s["reasons"]) if s["reasons"] else ""))
        self.hits.append(((x0 - 6, top - 26, x1 + 6, bottom + 46), tip))
    self.create_text(10, 28, text=f"% of each rack's capacity · dashed line {warn:g} % · solid 100 %",
                     anchor="nw", fill=INK2, font=("TkDefaultFont", 8))


Chart._draw_layout = _draw_layout
Chart._draw_racks = _draw_racks


class ChartPanel(tk.Frame):
    """Two charts side by side; ◀ ▶ pages through more. Hidden when the result has none."""

    PER_PAGE = 2

    def __init__(self, master):
        super().__init__(master, background=SURFACE, highlightthickness=1,
                         highlightbackground="#d9dee5")
        self.page = 0
        self.specs: list[dict] = []

    def show(self, charts: list[dict]) -> None:
        pw, pane = getattr(self, "paned", None), getattr(self, "pane", None)
        if pw is not None:
            shown = str(pane) in pw.panes()
            if not charts and shown:
                pw.forget(pane)
            elif charts and not shown:
                pw.insert(getattr(self, "before", 0), pane, weight=0)
        self.specs = charts
        pages = max(1, math.ceil(len(charts) / self.PER_PAGE))
        self.page = min(self.page, pages - 1)  # keep the page across recalculations
        self._draw_page()

    def _turn(self, step: int) -> None:
        pages = math.ceil(len(self.specs) / self.PER_PAGE)
        self.page = (self.page + step) % pages
        self._draw_page()

    def _draw_page(self) -> None:
        for w in self.winfo_children() + getattr(self, "_navs", []):
            w.destroy()
        self._navs = []
        for i in range(self.PER_PAGE):
            self.columnconfigure(i, weight=0, uniform="")
        if not self.specs:
            return
        start = self.page * self.PER_PAGE
        for i, spec in enumerate(self.specs[start:start + self.PER_PAGE]):
            c = Chart(self, spec)
            c.grid(row=0, column=i, sticky="nsew", pady=4)
            self.rowconfigure(0, weight=1)
            self.columnconfigure(i, weight=3 if spec["type"] in ("triangle", "psychro", "layout", "racks") else 2,
                                 uniform="chart")
        pages = math.ceil(len(self.specs) / self.PER_PAGE)
        if pages > 1:
            host = getattr(self, "pane", None) or self  # in the "CHARTS" heading row if possible
            bg = host.cget("background") if isinstance(host, tk.Frame) else "#f3f5f8"
            nav = tk.Frame(host, background=bg)
            nav.place(relx=1.0, x=-6, y=2, anchor="ne")
            self._navs = [nav]
            for txt, cmd in (("◀", lambda: self._turn(-1)), (f"{self.page + 1} / {pages}", None),
                             ("▶", lambda: self._turn(1))):
                lbl = tk.Label(nav, text=txt, background=bg, foreground=INK if cmd else INK2,
                               font=("TkDefaultFont", 9, "bold" if cmd else "normal"),
                               padx=5, cursor="hand2" if cmd else "")
                lbl.pack(side="left")
                if cmd:
                    lbl.bind("<Button-1>", lambda e, c=cmd: c())
            nav.lift()
