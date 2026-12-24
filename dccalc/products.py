"""Example products for the options of the design engine.

Every entry was found on the internet in December 2026 and carries its source.  ``checked`` is True
when the maker's datasheet or product page (or a distributor's copy of it) was read, and False when only a search-engine extract of
it was seen.  These are examples to start a tender, not a complete market list and not a purchase
recommendation: models, ratings and regional availability change, so confirm them with the supplier.

A product is suggested only when its published rating covers what the design needs.  Choosing one
puts its own rating into the calculation (:func:`inputs`) and checks it (:func:`checks`).
"""

from __future__ import annotations

import datetime as _dt
import math
from dataclasses import dataclass, field, replace

from .core.cooling import DX_ROW, FAN_SHARE
from .core.report import fmt

CATALOGUE_DATE = "December 2026"
BOTH = ("IEC", "NEC")


@dataclass(frozen=True)
class Product:
    brand: str
    model: str
    rating: str        # published rating that makes it fit
    url: str
    checked: bool      # datasheet read (True) or search extract only (False)
    note: str = ""     # what to confirm
    data: dict = field(default_factory=dict, compare=False)  # exact ratings used by the calculation
    ends: str = ""     # ISO date the maker stops selling it
    part: str = ""     # maker's part number, to read its datasheet again (dccalc.sources)

    @property
    def key(self) -> str:
        return f"{self.brand} {self.model}"

    @property
    def status(self) -> str:
        """Empty for a current product."""
        if not self.ends:
            return ""
        day = _dt.date.fromisoformat(self.ends)
        text = f"{day.day} {day:%b %Y}"
        return f"DISCONTINUED since {text}" if day <= _dt.date.today() else f"TO BE DISCONTINUED on {text}"

    @property
    def label(self) -> str:
        return self.key + (f" [{self.status}]" if self.status else "")

    @property
    def source(self) -> str:
        return "datasheet or maker's page read" if self.checked else "search extract only"

    def line(self) -> str:
        return f"{self.label}: {self.rating}" + (f". {self.note}" if self.note else "")


# ---------------------------------------------------------------------------- UPS
_SE = "https://www.productinfo.schneider-electric.com/"
_VL = _SE + "galaxyvl_iec/990-91377_galaxy-vl-technical-specifications-for-iec/English/990-91377K_EN.pdf"
_VL_UL = _SE + "galaxyvl_ul/990-91399-galaxy-vl-technical-specifications-for-ul/English/990-91399L_EN.pdf"
_DPM = ("https://www.deltapowersolutions.com/media/download/"
        "Leaflet_UPS_DPM-G2-250-1750kVA-400V_en-gb_EMAOCI-04-JYr.pdf")
_DPH = ("https://www.deltapowersolutions.com/media/download/"
        "Leaflet_UPS_DPH-Gen3-125-2000-kVA_en-gb_EMAOAG-02-JYr.pdf")
_HW = "https://digitalpower.huawei.com/"
# (brand, model, standards, block sizes kW, smallest system kW, largest cabinet kW (0 = not found), "module"/"unit", url, checked)
UPS = [
    ("ABB", "DPA UPScale ST", ("IEC",), (10, 20), 0, 0, "module",
     "https://www.abb.com/global/en/areas/electrification/ups/ups-systems/three-phase-ups/dpa-upscale-st", False),
    ("Legrand", "Keor MOD", ("IEC",), (25,), 0, 250, "module", "https://ups.legrand.com/en/products/keor-mod", True),
    ("Schneider Electric", "Galaxy VL", ("IEC",), (50,), 200, 500, "module", _VL, False),
    ("Schneider Electric", "Galaxy VL", ("NEC",), (50,), 200, 500, "module", _VL_UL, False),
    ("ABB", "DPA 250 S4", ("IEC",), (50,), 0, 300, "module",
     "https://new.abb.com/ups/systems/three-phase-ups/dpa-250-s4/technical-data", False),
    ("Huawei", "UPS5000-E", ("IEC",), (50,), 0, 800, "module", _HW + "ke/data-center-facility/ups5000e.html", True),
    ("Huawei", "UPS5000-H", ("IEC",), (100,), 0, 1600, "module", _HW + "eg/data-center-facility/ups5000h.html", True),
    ("Huawei", "UPS5000-H (480 V)", ("NEC",), (100,), 0, 800, "module",
     _HW + "eg/data-center-facility/ups5000h.html", True),
    ("ABB", "Conceptpower DPA 500", ("IEC",), (100,), 0, 500, "module",
     "https://new.abb.com/ups/systems/three-phase-ups/conceptpower-dpa-500/technical-data", False),
    ("ABB", "Conceptpower DPA 500 UL", ("NEC",), (100,), 0, 500, "module",
     "https://library.e.abb.com/public/453beae558e84be884851a01554cd24d/UL%20DPA%20500%20Technical%20Specification.pdf",
     True),
    ("Schneider Electric", "Galaxy VXL", ("IEC",), (125,), 500, 1250, "module",
     "https://www.se.com/in/en/product/GVPM125KH/galaxy-vxl-ups-125-kw-power-module-400v", False),
    ("Delta", "DPH Gen3", ("IEC",), (125,), 0, 2000, "module", _DPH, False),
    ("Socomec", "MODULYS XL", ("IEC",), (200,), 0, 1200, "module",
     "https://www.socomec.co.in/en-in/modulys-xl", False),
    ("ABB", "MegaFlex DPA", ("IEC",), (250,), 0, 1500, "module",
     "https://new.abb.com/ups/systems/high-power-ups/technical-data", False),
    ("Schneider Electric", "Galaxy VL", ("IEC",), (200, 250, 500), 0, 500, "unit", _VL, False),
    ("Delta", "DPM G2", ("IEC",), (250, 500), 0, 1750, "unit", _DPM, True),
]


def _ups(d) -> list[Product]:
    v = d.values["ups"]
    size = v["module_kva"]
    system = d.value("ups", "ups_modules") / d.value("ups", "ups_systems") * size
    out = []
    for brand, model, stds, sizes, lo, hi, kind, url, ok in UPS:
        if d.std not in stds or size not in sizes or system < lo:
            continue
        if kind == "module":
            rating = f"{fmt(size)} kW power modules" + (f", up to {fmt(hi)} kW per cabinet" if hi else "")
            note = (f"Confirm that {fmt(system)} kW fits in one cabinet" if not hi else
                    f"{fmt(system)} kW needs {math.ceil(system / hi)} cabinets in parallel" if system > hi else "")
        else:
            rating, note = f"complete {fmt(size)} kW UPS, used in parallel", "Not a plug-in module"
        out.append(Product(brand, model, rating, url, ok, note, {"cabinet_kw": hi if kind == "module" else 0}))
    return out


# ---------------------------------------------------------------------------- batteries
_ENERSYS = ("https://enersys.com/48dc3d/globalassets/documents/product-documentation/datasafe/hx/emea/"
            "emea-en-pd-ds-hx-hx-plus.pdf")
_CSB = "https://csb-battery.com/wp-content/uploads/2026/03/"
_T_ES, _T_CSB = (5, 10, 15, 20, 30, 45, 60), (2, 4, 5, 6, 8, 10, 15, 20, 30, 45, 60, 90)


def _per_cell(*watts: float) -> tuple[float, ...]:
    return tuple(w / 6 for w in watts)


# 12 V blocks: constant power in W/cell to 1.75 V/cell at 25 °C, from the makers' tables.
VRLA_BLOCKS = [("EnerSys", "DataSafe " + m, _T_ES, w, _ENERSYS) for m, w in (
    ("12HX105", (192.2, 133.7, 102.1, 83.8, 61.8, 45.0, 35.7)),
    ("12HX135", (244.1, 171.4, 134.0, 110.1, 81.8, 59.6, 47.5)),
    ("12HX150", (270.1, 195.3, 152.1, 126.9, 96.0, 71.2, 57.0)),
    ("12HX205", (373.1, 257.9, 197.2, 160.3, 117.6, 85.1, 66.6)),
    ("12HX300", (513.3, 356.7, 276.9, 227.2, 173.3, 127.8, 102.1)),
    ("12HX330", (590.4, 417.9, 328.4, 272.1, 204.3, 149.9, 119.5)),
    ("12HX385+", (625.1, 466.9, 369.8, 305.7, 228.2, 168.0, 132.7)),
    ("12HX400", (671.2, 478.5, 371.2, 308.2, 230.0, 170.0, 136.1)),
    ("12HX450+", (729.9, 544.9, 431.5, 356.7, 266.2, 195.9, 154.7)),
    ("12HX505", (782.8, 600.2, 479.4, 398.4, 298.1, 218.1, 172.9)),
    ("12HX540", (834.9, 637.7, 511.0, 424.5, 317.8, 233.8, 185.5)),
    ("12HX600+", (899.1, 698.7, 568.1, 477.1, 362.2, 269.1, 214.5)),
    ("12HX650F-FR+", (990.8, 772.9, 627.5, 526.7, 400.5, 298.9, 239.6)),
    ("12HX700F-FR+", (1024, 809.0, 664.3, 557.9, 424.6, 316.0, 251.3)))] + [
    ("CSB", "HRL12110W", _T_CSB, _per_cell(1358, 1190, 1093, 1020, 900, 796, 636, 510, 361, 280, 234, 170),
     _CSB + "CSB-Datasheet-HRL12110W-01312026.pdf"),
    ("CSB", "HRL12390W", _T_CSB, _per_cell(4583, 3970, 3736, 3555, 3190, 2861, 2348, 1943, 1488, 1098, 885, 653),
     _CSB + "CSB-Datasheet-HRL12390W-01312026.pdf"),
    ("CSB", "HRL12540W", _T_CSB, _per_cell(5225, 4639, 4390, 4196, 3766, 3472, 2951, 2454, 1925, 1441, 1174, 849),
     "https://irp.cdn-website.com/0354de10/files/uploaded/CSB-Datasheet-HRL12540W-importadora-amg.pdf")]


def block_power(times: tuple, watts: tuple, minutes: float) -> float | None:
    """W/cell for a runtime, log-log between table points; None outside the table."""
    if not times[0] <= minutes <= times[-1]:
        return None
    for (t0, w0), (t1, w1) in zip(zip(times, watts), zip(times[1:], watts[1:])):
        if t0 <= minutes <= t1:
            f = math.log(minutes / t0) / math.log(t1 / t0)
            return math.exp(math.log(w0) + f * math.log(w1 / w0))
    return None


_GALAXY = _SE + ("galaxyliion/990-91430-master-galaxy-li-ion-battery-cabinet-installation-and-operation/English/"
                 "990-91430E_EN.pdf")
# Schneider Galaxy lithium-ion cabinets: (modules of 2.04 kWh, nominal V, kW for a full discharge)
GALAXY_LI = [(17, 517, 184), (16, 486, 173), (13, 395, 140), (10, 304, 108)]


def _battery(d) -> list[Product]:
    v = d.values["battery"]
    t, strings = v["autonomy_min"], d.card["battery"]
    if v["chemistry"] == "Li-ion NMC":
        end = "UL" if d.std == "NEC" else "IEC"
        return [Product("Schneider Electric", f"Galaxy Lithium-ion LIBSESMG{n}{end}",
                        f"cabinet with {n} modules, {volts} V, 67 Ah, {n * 2.04:.1f} kWh, {kw} kW for a full discharge",
                        _GALAXY, True, "For Galaxy V-series UPSs: confirm the cabinet for your UPS model",
                        {"kw": kw, "kwh_new": n * 2.04, "galaxy": True}, part=f"LIBSESMG{n}{end}")
                for n, volts, kw in GALAXY_LI]
    if v["chemistry"].startswith("Li"):
        kw = d.value("ups", "battery_load_kw") / (v["inverter_eff_pct"] / 100)
        out = []
        if v["block_ah"] == 100 and strings * 210 >= kw:
            out = [Product("Vertiv", "HPL P1", "LFP cabinet, 512 V, 100 Ah, 51.2 kWh, 210 kW",
                           "https://www.vertiv.com/49fbc2/globalassets/shared/vertiv-hpl-p1-lithium-ion-battery-"
                           "energy-storage-system-data-sheet-en-mka4l0ukhplp1lib.pdf", True,
                           data={"kw": 210, "kwh_new": 210 * 13.5 / 60}),
                   Product("Vision", "REVO TP100 (listed by Vertiv)", "LFP cabinet, 512 V, 100 Ah, 51.2 kWh",
                           "https://www.vertiv.com/en-emea/products-catalog/critical-power/"
                           "uninterruptible-power-supplies-ups/vision-lithium-ion-batteries/", False,
                           "Confirm the discharge power")]
        elif v["block_ah"] == 55 and strings * 263 >= kw and t <= 10:
            out = [Product("Vertiv", "EnergyCore Li5", "LFP cabinet, 518 V, 60 Ah, 31.1 kWh, 263 kW",
                           "https://www.vertiv.com/49f5c2/globalassets/shared/"
                           "vertiv-energycore-battery-storage-system-data-sheet-sl-71271.pdf", True,
                           "Made for short runtimes: confirm the end-of-life runtime",
                           {"kw": 263, "kwh_aged": 263 * 5 / 60})]
        return out
    need = _wpc_total(d) / strings
    out = []
    for brand, model, times, watts, url in VRLA_BLOCKS:
        w = block_power(times, watts, t)
        if w is not None:
            out.append(Product(
                brand, model, f"{fmt(w, 0)} W/cell for {fmt(t)} min to 1.75 V/cell"
                + ("" if t in times else " (interpolated)")
                + f"; {fmt(need, 0)} W/cell needed with {strings} string(s)",
                url, True, "Little reserve" if need <= w < 1.05 * need else "",
                {"size": w, "need": need, "over": 2.0, "times": times, "watts": watts}))
    return out


def _wpc_total(d) -> float:
    """W/cell of one string if it had to carry the whole load (with ageing and margin)."""
    return d.value("battery", "battery_w_per_cell") * d.value("battery", "battery_strings")


# ---------------------------------------------------------------------------- cooling
_PH = ("https://vertiv.com/494237/globalassets/products/thermal-management/room-cooling/"
       "vertiv-liebert-pcw-ph-models-chilled-water-floor-mount-cooling-unit/liebert-pcw-ph-models-br-en-emea-rev.6-06-2017.pdf")
_PWM = ("https://vertiv.com/4af974/globalassets/products/thermal-management/room-cooling/"
        "vertiv-liebert--pcw-chilled-water-floor-mount-cooling-unit/vertiv-liebert-pcw-pwm-model-flyer-en-emea_rev.1_10-2023.pdf")
_ROW = "https://www.deltapowersolutions.com/media/download/Leaflet_InfraSuite_RowCool-CW-29-95kW_en_EIASEG-00-JY.pdf"
CFM = 1.699
# exact models: (brand, model, in-row, net sensible kW, max m³/h, url)
COOLERS = [
    ("Vertiv", "Liebert PCW PH100", False, 105.8, 36400, _PH),
    ("Vertiv", "Liebert PCW PH145", False, 145.8, 37400, _PH),
    ("Vertiv", "Liebert PCW PH170", False, 172.9, 45800, _PH),
    ("Vertiv", "Liebert PCW PH201", False, 204.0, 52700, _PH),
    ("Vertiv", "Liebert PCW PWM 250 (slab floor)", False, 250.0, 71000, _PWM),
    ("Vertiv", "Liebert CRV CR040", True, 46.3, 6150,
     "https://www.vertiv.com/4a8493/globalassets/shared/liebert-crv-ds-en-na-sl-71133-web.pdf"),
    ("Delta", "RowCool CW-29", True, 30.2, 2902 * CFM, _ROW),
    ("Delta", "RowCool CW-43", True, 43.0, 4415 * CFM, _ROW),
    ("Delta", "RowCool CW-70", True, 69.3, 6700 * CFM, _ROW),
    ("Delta", "RowCool CW-95", True, 91.6, 8200 * CFM, _ROW),
]

# Schneider (APC) InRow units, from the technical specifications 990-5792A (chilled water), 990-91356A and
# 990-5801B (DX). The net sensible kW is the table value nearest to this design: 35 °C return air with
# 15 °C water and 6.6 K, or 35 °C outdoor for DX. "Up to" values in brochures are much higher.
_RC = "https://www.criticalpowersupplies.co.uk/downloads/apc/1636405347-8511-download10.pdf"
_DDS = "https://media.distributordatasolutions.com/schneider2/2020q3/documents/"
_DX300, _DX600 = _DDS + "3052b194eb1931e98464a78212d4393cc068f5fb.pdf", _DDS + "f4f20404ffdf36493b4b03583aa4e43bdec2025b.pdf"
_PDF = "https://www.se.com/us/en/product/download-pdf/"
_W15, _O35 = "35 °C return air and 15 °C water", "35 °C return air and 35 °C outdoor"
# (model, DX, net sensible kW, at, max m³/h, url, end of sale, note)
INROW = [
    ("ACRC301S", False, 17.3, _W15, 3200 * CFM, _RC, "", "300 mm, chilled water (CRAH). 23.5 kW with 10 °C water"),
    ("ACRC301H", False, 28.7, _W15, 4200 * CFM, _RC, "2026-07-20", "300 mm, chilled water (CRAH). Replaced by the ACRC331 series"),
    ("ACRC600P", False, 40.6, "35 °C return air and 15.5 °C water (5.5 K)", 6000 * CFM, _RC, "",
     "600 mm, chilled water (CRAH); ACRC602P for 380-415 V, minus 7 % at 380 V"),
    ("ACRD301S", True, 27.0, _O35, 3200 * CFM, _DX300, "2026-12-31", "300 mm, DX (CRAC), R410A"),
    ("ACRD301P", True, 27.0, _O35, 3200 * CFM, _DX300, "2026-12-31", "300 mm, DX (CRAC), R410A, with humidifier and reheat"),
    ("ACRD600P", True, 33.97, _O35, 4000 * CFM, _DX600, "2026-10-15",
     "600 mm, DX (CRAC), R410A, with humidifier and reheat"),
    ("ACRD600", True, 33.97, _O35, 4000 * CFM, _DX600, "2026-10-15", "600 mm, DX (CRAC), R410A, 200-240 V"),
    ("ACRD601P", True, 33.97, _O35, 4000 * CFM, _DX600, "2026-10-15",
     "600 mm, DX (CRAC), R410A, 460-480 V 60 Hz, with humidifier and reheat; kW of the ACRD600P"),
]
# Models whose datasheet gives the airflow but no kW: the kW is a distributor's figure.
# (model, DX, kW "up to", max m³/h, end of sale, note)
INROW_NEW = [
    ("ACRC331S2B", False, 40, 4318 * CFM, "", "300 mm, chilled water (CRAH), successor of the ACRC301H"),
    ("ACRC331P2B", False, 40, 4318 * CFM, "", "300 mm, chilled water (CRAH), with humidifier and reheat"),
    ("ACRD101S", True, 11, 1970 * CFM, "", "300 mm, DX (CRAC), R32"),
    ("ACRD101P", True, 11, 1970 * CFM, "", "300 mm, DX (CRAC), R32, with humidifier and reheat"),
    ("ACRH301S", True, 30, 2912 * CFM, "2026-10-15", "300 mm, DX (CRAC), R410A"),
]


def _inrow(d, dx: bool, kw: float, flow: float) -> list[Product]:
    out = [Product("Schneider Electric", f"InRow {m}", f"{fmt(q)} kW net sensible at {at}, up to {fmt(air, 0)} m³/h", url, True,
                   note, {"size": min(q / 1.05, kw * air / flow), "need": kw, "over": 3.0, "kw": q, "air": air, "dx": is_dx},
                   ends, m)
           for m, is_dx, q, at, air, url, ends, note in INROW if is_dx == dx]
    return out + [Product("Schneider Electric", f"InRow {m}", f"up to {q} kW (distributor's figure), up to {fmt(air, 0)} m³/h",
                          _PDF + m, True, f"{note}. The datasheet gives no kW: ask for {fmt(kw, 0)} kW net sensible at your temperatures",
                          {"dx": is_dx}, ends, m)
                  for m, is_dx, q, air, ends, note in INROW_NEW if is_dx == dx and kw <= q and flow <= air]


def _duty(d) -> tuple[float, float]:
    """kW and m³/h one cooling unit must deliver with only N units running."""
    n = d.card["cooling"]
    return d.value("cooling", "cool_kw") / n, d.value("cooling", "airflow_m3h") / n


def _cooling(d) -> list[Product]:
    kw, flow = _duty(d)
    kind = d.chosen["cooling"].key.split("|")[0]
    in_row = kind == "in-row"
    if kind == "in-row DX":
        return _inrow(d, True, kw, flow)
    out = []
    for brand, model, row, q, air, url in COOLERS:
        if row == in_row:
            out.append(Product(brand, model, f"{fmt(q)} kW net sensible, up to {fmt(air, 0)} m³/h", url, True,
                               f"Confirm {fmt(kw, 0)} kW and {fmt(flow, 0)} m³/h at your water and air temperatures",
                               {"size": min(q / 1.05, kw * air / flow), "need": kw, "over": 3.0, "kw": q, "air": air}))
    if in_row:
        return out + _inrow(d, False, kw, flow)
    if 15 <= kw <= 260 and flow <= 46200:
        out.append(Product("Stulz", "CyberAir 3PRO CW", "series 22-260 kW, up to 46,200 m³/h",
                           "https://www.stulz.com/products/detail/cyberair-3pro-cw/", True,
                           f"Ask for the size with {fmt(kw, 0)} kW and {fmt(flow, 0)} m³/h"))
    if 15 <= kw <= 170:
        out.append(Product("Schneider Electric", "Uniflair LDCV", "series 20-170 kW",
                           "https://www.se.com/uk/en/product/LDCV/uniflair-chilled-water-unit-ec-fans-downflow-20170-kw/",
                           True, f"Confirm {fmt(flow, 0)} m³/h"))
    return out


def _chiller(d) -> list[Product]:
    if d.values["cooling"]["unit_type"] == DX_ROW:
        return []
    total = d.value("cooling", "cool_kw") * (1 + FAN_SHARE)
    q = total / math.ceil(total / 1000)
    ask = f"Ask for {fmt(q, 0)} kW at your hottest day, the total input power and the restart time"
    out = []
    if 350 <= q <= 2200:
        out.append(Product("Vertiv", "CoolLoop air-cooled chiller", "series 350-2,200 kW, water up to 25 °C",
                           "https://www.vertiv.com/48ec8a/globalassets/shared/"
                           "vertiv-coolloop-chiller-air-cooled-br-en-apac-sl-80292-web.pdf", True, ask))
    if 250 <= q <= 507:
        out.append(Product("Carrier", "AquaForce 30XFZ, size 0550",
                           "550 kW at 35 °C and 507 kW at 45 °C outdoor, with 30/20 °C water",
                           "https://www.carrier.com/commercial/en/vn/media/"
                           "Carrier%2030XF%20Data%20Center%20Chillers%20301225_tcm193-244180.pdf", True, ask))
    elif 507 < q <= 1000:
        out.append(Product("Carrier", "AquaForce 30XFZ, larger than size 0550",
                           "data-centre range; size 0550 gives 507 kW at 45 °C",
                           "https://www.carrier.com/commercial/en/vn/media/"
                           "Carrier%2030XF%20Data%20Center%20Chillers%20301225_tcm193-244180.pdf", True, ask))
    if 600 <= q <= 2100:
        out.append(Product("Trane", "RTAG XSE", "series 200-600 tons (703-2,110 kW), rapid restart",
                           "https://www.trane.com/commercial/asia-pacific/id/en/products-systems/chillers/"
                           "air-cooled-chillers.html", False, ask))
    return out


# ---------------------------------------------------------------------------- generators, 50 Hz
_CARD = ("https://www.cummins.com/sites/default/files/2025-03/diesel-gen-set-rating-cards-europe-50hz-2025.pdf")
# Cummins Europe 50 Hz rating card, March 2025: model → (prime kWe, data-centre continuous kWe)
CUMMINS = [("C28D5", 20, 0), ("C44D5e", 32, 0), ("C55D5e", 40, 0), ("C66D5e", 48, 0), ("C90D5", 65, 0),
           ("C110D5", 80, 0), ("C150D5", 109, 0), ("C170D5", 124, 0), ("C200D5E", 146, 0), ("C220D5e", 160, 0),
           ("C275D5", 200, 0), ("C300D5", 220, 0), ("C330D5", 240, 0), ("C400D5", 288, 0), ("C450D5", 327, 0),
           ("C500D5", 364, 0), ("C550D5", 400, 0), ("C700D5", 512, 512), ("C825D5", 600, 600),
           ("C900D5", 656, 656), ("C1000D5B", 720, 720), ("C1100D5B", 823, 823), ("C1400D5", 1000, 1000),
           ("C1675D5A", 1200, 1200), ("C1760D5", 1280, 1280), ("C1875D5", 1360, 1360), ("C2000D5B", 1440, 1440),
           ("C2000D5", 1500, 1500), ("C2250D5", 1600, 1600), ("C2500D5A", 1800, 1800), ("C2750D5BE", 2000, 2000),
           ("C3000D5", 2200, 2200), ("C3500D5", 2500, 2500), ("C3750D5", 2680, 2680)]
_CAT = "https://www.avesco.ch/fileadmin/user_upload/1-switzerland/landing-pages/notstrom/PDFs/"
_FGW = "https://cdn.shopify.com/s/files/1/0723/8608/5160/files/FG_Wilson_Ratings_Guide.pdf"
# other makers: (brand, model, prime kWe, url)
PRIME_SETS = [
    ("Caterpillar", "DE300E3 (C9)", 220, _CAT + "Cat_DE300_-_300_kVA_-_Haube.pdf"),
    ("Caterpillar", "DE330E0 (C9)", 240,
     "https://www.cat.com/en_US/products/new/power-systems/electric-power/diesel-generator-sets/116934.html"),
    ("Caterpillar", "C32, 1100 kVA standby", 800, _CAT + "Cat_DE1100_-_1100_kVA_-_Haube.pdf"),
    ("Caterpillar", "C32, 1250 kVA standby", 880, _CAT + "Cat_DE1100_-_1100_kVA_-_Haube.pdf"),
    ("FG Wilson", "P275-5", 200, _FGW), ("FG Wilson", "P330-5", 240, _FGW),
    ("FG Wilson", "P1000-1", 728, _FGW), ("FG Wilson", "P1375-1", 1000, _FGW),
]
MAX_OVER = 1.4   # do not suggest a set more than 40 % larger than needed
_LETTER = "Prime rating: get a written unlimited-hours rating for your site"


def _generator(d) -> list[Product]:
    need = d.value("generator", "gen_required_kva") * 0.8 / int(d.chosen["generator"].key)
    want = f"{fmt(need, 0)} kWe needed"
    need = max(need, d.values["generator"]["unit_kva"] * 0.8)  # as large as the option on the card
    if d.std == "NEC":
        out = []
        for model, kwe in (("C1250D6E Centum (60 Hz)", 1136), ("C1500D6E Centum (60 Hz)", 1364)):
            out.append(Product("Cummins", model, f"data-centre continuous {fmt(kwe)} kWe; {want}",
                               "https://www.cummins.com/generators/c1250d6e-c1500d6e-centum-series", False, "",
                               {"size": kwe, "need": need, "over": MAX_OVER, "dcc": True}))
        if 900 <= need <= 2600:
            out.append(Product("mtu (Rolls-Royce)", "Series 4000 (60 Hz)", f"series 1,125-3,250 kWe; {want}",
                               "https://mtu-solutions.com/eu/en/applications/power-generation/power-generation-products/"
                               "diesel-generator-sets/series/4000.html", True,
                               "Ask for the data-centre continuous rating"))
        return out
    out = [Product("Cummins", m, f"data-centre continuous (DCC) {fmt(dcc)} kWe; {want}" if dcc else
                   f"prime {fmt(prime)} kWe, no DCC rating listed; {want}", _CARD, True,
                   "Confirm at your site temperature and altitude" if dcc else _LETTER,
                   {"size": dcc or prime, "need": need, "over": MAX_OVER, "dcc": bool(dcc)})
           for m, prime, dcc in CUMMINS]
    out += [Product(brand, model, f"prime {fmt(kwe)} kWe; {want}", url, True, _LETTER,
                    {"size": kwe, "need": need, "over": MAX_OVER, "dcc": False}) for brand, model, kwe, url in PRIME_SETS]
    out.append(Product("Kohler (Rehlko)", "KD1100-E", f"data centre / mission critical 880 kWe; {want}",
                       "https://powersystems.rehlko.com/in-en/manuals/generators/KD1100.pdf", False,
                       "Confirm that this rating has no hour limit",
                       {"size": 880, "need": need, "over": MAX_OVER, "dcc": False}))
    if 1300 <= need <= 2800:
        out.append(Product("mtu (Rolls-Royce)", "Series 4000", f"series 1,600-4,000 kVA; {want}",
                           "https://mtu-solutions.com/eu/en/applications/power-generation/power-generation-products/"
                           "diesel-generator-sets/series/4000.html", True, "Ask for the data-centre continuous rating"))
    return out


# ---------------------------------------------------------------------------- transformers
def _transformer(d) -> list[Product]:
    kva, kv = d.values["transformer"]["unit_kva"], d.values["transformer"]["primary_kv"]
    ask = f"Ask for {fmt(kva)} kVA, {fmt(kv)} kV, with impedance and losses"
    if d.std == "NEC":
        if not 112.5 <= kva <= 5000 or not 2.4 <= kv <= 38:
            return []
        return [Product("Eaton", "medium-voltage dry-type transformer", "range 112.5-32,000 kVA",
                        "https://www.eaton.com/us/en-us/catalog/medium-voltage-power-distribution-control-systems/"
                        "medium-voltage-dry-type-transformers.html", False, ask),
                Product("Hitachi Energy", "vacuum cast coil or RESIBLOC", "dry-type, primary up to 72.5 kV",
                        "https://www.hitachienergy.com/products-and-solutions/transformers/distribution-transformers/"
                        "dry-type-transformers", True, ask)]
    if not 160 <= kva <= 3150 or not 1 < kv <= 36:
        return []
    return [Product("Schneider Electric", "Trihal", "cast resin, EcoDesign range up to 3,150 kVA",
                    "https://www.se.com/ie/en/product-range/977", False, ask + " (6 % on a published datasheet)"),
            Product("Siemens Energy", "GEAFOL", "cast resin, range 100-3,600 kVA",
                    "https://www.siemens-energy.com/global/en/home/products-services/product/"
                    "geafol-dry-type-distribution-transformers.html", False, ask),
            Product("Legrand", "GreenT.HE", "cast resin, Ecodesign range up to 3,150 kVA",
                    "https://stg11-www.bticino.com/sites/default/files/2024-02/Brochure%20GreenT%20GB%202022.pdf",
                    False, ask + " (6 % listed for 1,250 kVA)"),
            Product("Hitachi Energy", "vacuum cast coil or RESIBLOC", "dry-type, primary up to 72.5 kV",
                    "https://www.hitachienergy.com/products-and-solutions/transformers/distribution-transformers/"
                    "dry-type-transformers", True, ask)]


# ---------------------------------------------------------------------------- fire suppression
_ANSUL = "https://www.ansul.com/gaseous-suppression-agent-releasing/inert-gas-fire-suppression-systems/"
_SIN = "https://www.siemens.com/en-us/products/sinorix/inert-gas-fire-suppression-system/"
_KDATA = "https://kidde.com/fire-safety/en/au/industries-protected/data-processing"
FIRE = {
    "IG-541": [
        Product("ANSUL", "INERGEN 200 bar / iFLOW 300 bar", "IG-541 systems, 200 and 300 bar",
                _ANSUL + "inergen_200_bar_system_fsp/", False),
        Product("Siemens", "Sinorix inert gas", "IG-541 and IG-55 systems", _SIN, True),
        Product("Fike", "IG-541 system", "IG-541",
                "https://my.fike.com/_fike_new_docs/00734137-1467-4c25-875c-9aa71715e18c.pdf", True)],
    "IG-55": [
        Product("Kidde", "Argonite", "IG-55, 80 L at 200 or 300 bar and 140 L at 300 bar",
                "https://kidde.com/fire-suppression/en/uk/media/Industrial-469-Inert-Gas-System_tcm1137-190057.pdf", False),
        Product("Siemens", "Sinorix inert gas", "IG-541 and IG-55 systems", _SIN, True),
        Product("Fike", "ProInert IG-55", "80 L cylinders at 200 or 300 bar",
                "https://fire-protection.com.au/product/proinert-ig-55/", False)],
    "FK-5-1-12": [
        Product("Honeywell", "FK-5-1-12, 42 bar", "34 to 180 L cylinders",
                "https://www.honeywellbuildings.in/assets/images/fk-5-1-12-42-bar.pdf", True, "Indian datasheet"),
        Product("Kidde", "ECS engineered system for FK-5-1-12", "total flooding for data centres", _KDATA, False)],
    "HFC-227ea": [
        Product("Kidde", "ECS FM-200", "total flooding for data centres", _KDATA, False,
                "Check that HFC-227ea is still allowed in your country")],
}


def _fire(d) -> list[Product]:
    return next((p for k, p in FIRE.items() if d.chosen["fire"].key.startswith(k)), [])


NONE_FOUND = "No product in the built-in list meets this option. Ask suppliers, or pick another option."
DISCLAIMER = (f"Example products found on the internet in {CATALOGUE_DATE}, in no order of preference and without "
              "prices. Confirm the model, rating and local availability with the supplier.")


OK, CHECK, FAIL = "OK", "CHECK", "FAIL"
_FINDERS = {"ups": _ups, "battery": _battery, "cooling": _cooling, "chiller": _chiller, "generator": _generator,
            "transformer": _transformer, "fire": _fire}


# End-of-sale dates read from the makers' datasheets by "Update sources": part number → ISO date ("" = on sale)
UPDATED_ENDS: dict[str, str] = {}


def models(cat: str, d) -> list[Product]:
    """Everything in the list that can be checked for a category, also models that are too small."""
    return [replace(p, ends=UPDATED_ENDS[p.part]) if p.part in UPDATED_ENDS else p for p in _FINDERS[cat](d)]


def _rank(cat: str, p: Product, d) -> tuple:
    states = [s for _n, _t, s in checks(cat, p, d)]
    return (states.count(FAIL), bool(p.ends), not p.checked, "size" not in p.data, states.count(CHECK), "reserve" in p.note,
            p.data["size"] / p.data["need"] if "size" in p.data else 1)


def offer(cat: str, listed: list[Product], d) -> list[Product]:
    """Products that meet the selected option, the best match first.

    Of the models with an exact rating, the best one of each brand is offered; models listed by part
    number are all offered, so that discontinued ones and their successors are both seen."""
    fits = [p for p in listed
            if (1 <= p.data["size"] / p.data["need"] + 1e-9 <= p.data["over"] if "size" in p.data
                else not any(s == FAIL for _n, _t, s in checks(cat, p, d)))]
    best, brands = [], set()
    for p in sorted(fits, key=lambda p: _rank(cat, p, d)):
        if "size" in p.data and not p.part and p.brand in brands:
            continue
        brands.add(p.brand)
        best.append(p)
    return best


def suggest(d) -> dict[str, list[Product]]:
    """The offer of every category, made before a picked product changed the calculation."""
    return d.offers


def _needed(cat: str, p: Product, d) -> int:
    """Units (per system or side, without spares) the design needs of an exact model."""
    if cat == "battery":
        return math.ceil(_wpc_total(d) / p.data["size"] - 1e-9)
    if cat == "generator":
        return math.ceil(d.value("generator", "gen_required_kva") * 0.8 / p.data["size"] - 1e-9)
    return max(math.ceil(d.value("cooling", "cool_kw") / p.data["kw"] - 1e-9),
               math.ceil(d.value("cooling", "airflow_m3h") / p.data["air"] - 1e-9))


def inputs(cat: str, p: Product, d) -> dict:
    """Calculator inputs that replace the generic size by the published rating of the product."""
    if "size" not in p.data:
        return {}
    if cat == "generator":
        # keep the number of sets on the selected card, also when a bigger model would need fewer
        return {"unit_kva": round(p.data["size"] / 0.8, 2), "units_min": d.card["generator"],
                "rating_type": "DCP / DCC (data centre)" if p.data["dcc"] else "PRP (prime)"}
    if cat == "cooling":
        return {"unit_kw": p.data["kw"], "unit_airflow_m3h": round(p.data["air"], 0)}
    # Battery: the calculator sizes strings by Ah. Give the block the share of its Ah that delivers
    # the maker's W/cell for this runtime: I = W / 1.75 V, Ah = I × t.
    v = d.values["battery"]
    return {"rate_availability_pct": p.data["size"] / 1.75 * v["autonomy_min"] / 60 / v["block_ah"] * 100}


def checks(cat: str, p: Product, d) -> list[tuple[str, str, str]]:
    """(what, numbers, OK / CHECK / FAIL) for a product in a design."""
    out = []

    def limit(name: str, need: float, have: float, unit: str) -> None:
        out.append((name, f"{fmt(need, 0)} {unit} needed, {fmt(have, 0)} {unit} published "
                    f"({(have / need - 1) * 100:+.1f} %)", OK if have >= need else FAIL))

    def count(name: str) -> None:
        n, card = _needed(cat, p, d), d.card[cat]
        out.append((name, f"{n} needed, {card} on the selected card"
                    + (f"; calculated with {n}" if n > card or (n < card and cat != "generator") else ""), OK if n <= card else FAIL))
    side = "per side" if d.values["generator" if cat == "generator" else "cooling"]["redundancy"] == "2N" else "without spares"
    if cat == "ups":
        two = d.values["ups"]["redundancy"] == "2N"
        n = d.value("ups", "ups_modules") // d.value("ups", "ups_systems")
        load = d.value("ups", "ups_loading_pct") * (2 if two else 1)
        if two:
            out.append(("One side lost", f"{load:.0f} % loading", OK if load <= 100 else FAIL))
        if n > 1:
            out.append(("One side and one module lost" if two else "One module lost",
                        f"{load * n / (n - 1):.0f} % loading", OK if load * n / (n - 1) <= 100 else CHECK))
        elif not two:
            out.append(("One module lost", "no other module carries the load", CHECK))
        cab = p.data["cabinet_kw"]
        size = n * d.values["ups"]["module_kva"]
        if cab:
            out.append(("Cabinets", f"{fmt(size)} kW needs {math.ceil(size / cab)} of up to {fmt(cab)} kW", OK))
        else:
            out.append(("Parallel units", f"{n} per system: confirm the limit with the supplier", CHECK))
    elif cat == "battery" and "size" in p.data:
        limit("Power per cell, with ageing and margin", p.data["need"], p.data["size"], "W/cell")
        count("Strings per system")
        v, n = d.values["battery"], max(_needed(cat, p, d), 1)
        for name, extra in (("Runtime at end of life", v["aging"]), ("Runtime when new", 1.0)):
            w = _wpc_total(d) / (v["aging"] * v["design_margin"]) * extra / n
            t = _runtime(p.data["times"], p.data["watts"], w)
            out.append((name, f"{t} min, {fmt(v['autonomy_min'])} min needed", OK))
    elif cat == "battery":
        v, n = d.values["battery"], d.card["battery"]
        kw = d.value("ups", "battery_load_kw") / (v["inverter_eff_pct"] / 100)
        if "kw" in p.data:
            limit("Discharge power per cabinet", kw / n, p.data["kw"], "kW")
            aged = p.data.get("kwh_aged") or p.data["kwh_new"] / v["aging"]
            limit("Energy per cabinet at end of life", kw * v["autonomy_min"] / 60 / n, aged, "kWh")
            if p.data.get("galaxy"):
                ups = d.products.get("ups")
                fits = ups is not None and ups.brand == "Schneider Electric" and "Galaxy" in ups.model
                out.append(("UPS", f"{ups.key}: confirm the number of modules it accepts" if fits else
                            "made for Schneider Galaxy V-series UPSs only: pick one of them", CHECK))
                out.append(("Runtime table", "not published in the manual: ask Schneider for the end-of-life runtime", CHECK))
        else:
            out.append(("Discharge power per cabinet", f"{fmt(kw / n, 0)} kW needed, not published", CHECK))
    elif cat == "cooling" and "size" in p.data:
        kw, flow = _duty(d)
        limit("Net sensible cooling per unit", kw, p.data["kw"], "kW")
        limit("Airflow per unit", flow, p.data["air"], "m³/h")
        count(f"Units {side}")
        if p.data.get("dx") and d.answers["ambient_c"] > 35:
            out.append(("Outdoor temperature", "rated at 35 °C outdoor, your site is hotter: ask for the reduced capacity", CHECK))
        out.append(("Capacity at your temperatures", "ask the supplier for a selection sheet", CHECK))
    elif cat == "generator" and "size" in p.data:
        need = d.value("generator", "gen_required_kva") * 0.8
        n = d.card["generator"]
        margin = 1 + d.values["generator"]["margin_pct"] / 100
        limit(f"Power per set with {(margin - 1) * 100:.0f} % margin", need / n, p.data["size"], "kWe")
        count(f"Sets {side}")
        n = max(_needed(cat, p, d), n)
        load = need / margin / (n * p.data["size"]) * 100
        out.append((f"Loading, {n} set(s) running", f"{load:.0f} %", OK if load <= 100 else FAIL))
        if n > 1:
            more = load * n / (n - 1)
            out.append(("Loading with one more set out", f"{more:.0f} %", OK if more <= 100 else CHECK))
        out.append(("Hours limit", "data-centre continuous rating, no hour limit: confirm at your site" if p.data["dcc"]
                    else ("average load is within the 70 % prime limit" if load <= 70 else
                          "average load is above the 70 % prime limit") + ": get a written unlimited-hours rating",
                    OK if p.data["dcc"] else CHECK))
    else:
        out.append(("Published range covers this size", p.note or "yes", CHECK))
    if p.ends:
        out.append(("Availability", f"{p.status}: ask the maker for the successor", CHECK))
    if not p.checked:
        out.append(("Source", "datasheet not read, only a search extract: confirm the rating", CHECK))
    return out


def _runtime(times: tuple, watts: tuple, w: float) -> str:
    """Minutes a block holds ``w`` W/cell (log-log), as text because the table has limits."""
    if w >= watts[0]:
        return f"under {times[0]}"
    for (t0, w0), (t1, w1) in zip(zip(times, watts), zip(times[1:], watts[1:])):
        if w1 <= w <= w0:
            return f"{math.exp(math.log(t0) + math.log(w / w0) / math.log(w1 / w0) * math.log(t1 / t0)):.1f}"
    return f"over {times[-1]}"
