"""Registry of calculators: input fields, defaults (IEC / NEC) and cross-tab links.

The GUI is generated from these specs, so adding a calculator only needs a core
function plus a ``CalcSpec`` here.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable

from .core import cable, cooling, earthing, electrical, misc
from .core.report import Result
from .core.tables import K_FACTORS


@dataclass
class Field:
    key: str
    label: str
    default: Any
    unit: str = ""
    kind: str = "float"          # float | int | choice | optfloat | bool
    choices: list[str] | None = None
    nec: Any = None              # default when the NEC standard is selected
    help: str = ""

    def default_for(self, std: str) -> Any:
        return self.nec if (std == "NEC" and self.nec is not None) else self.default


@dataclass
class CalcSpec:
    id: str
    title: str
    description: str
    fields: list[Field]
    func: Callable[..., Result]
    extra: dict = field(default_factory=dict)

    def run(self, values: dict, std: str) -> Result:
        return self.func(**values, std=std)


F = Field

CALCS: list[CalcSpec] = [
    CalcSpec("power", "Power kW/kVA/A",
             "Convert between kW, kVA, kVAR and current for 1-phase, 3-phase or DC; "
             "power-factor correction.",
             [F("known", "Known quantity", "kW", kind="choice", choices=["kW", "kVA", "A", "HP"]),
              F("value", "Value", 100.0),
              F("phase", "System", "3-phase", kind="choice", choices=electrical.PHASES),
              F("voltage", "Voltage (L-L for 3φ, L-N for 1φ)", 400.0, "V", nec=480.0),
              F("pf", "Power factor (cos φ)", 0.9),
              F("target_pf", "Target PF for correction", 0.98),
              F("frequency", "Frequency", 50.0, "Hz", nec=60.0),
              F("motor_eff", "Motor efficiency (HP input)", 0.93)],
             electrical.power_basics),

    CalcSpec("load", "IT Load & PUE",
             "Rack count × density → design IT load, facility load, PUE, area, rack PDUs, "
             "annual energy, cost and CO₂.",
             [F("racks", "Number of racks", 100, kind="int"),
              F("kw_per_rack", "Design load per rack", 8.0, "kW"),
              F("diversity", "Diversity factor", 0.9, help="0.8-1.0 typical"),
              F("growth_pct", "Growth margin", 20.0, "%"),
              F("pue", "Target PUE", 1.4),
              F("area_method", "Area method", electrical.AREA_METHODS[0], kind="choice",
                choices=electrical.AREA_METHODS),
              F("containment", "Aisle containment", electrical.CONTAINMENT[0], kind="choice",
                choices=electrical.CONTAINMENT),
              F("rack_w_mm", "Rack width", 600.0, "mm", nec=610.0),
              F("rack_d_mm", "Rack depth", 1200.0, "mm", nec=1070.0),
              F("racks_per_row", "Racks per row (max.)", 10, kind="int"),
              F("cold_aisle_mm", "Cold aisle width", 1200.0, "mm", nec=1220.0),
              F("hot_aisle_mm", "Hot aisle width", 1000.0, "mm", nec=915.0),
              F("end_aisle_mm", "End-of-row aisle", 1200.0, "mm", nec=1220.0),
              F("perimeter_mm", "Clearance to walls", 1000.0, "mm", nec=1220.0),
              F("support_pct", "Support equipment space", 20.0, "% of rows"),
              F("rack_weight_kg", "Loaded rack weight", 1000.0, "kg"),
              F("area_per_rack", "Area per rack incl. aisles (fixed method)", 2.5, "m²"),
              F("tariff", "Energy tariff", 0.12, "per kWh"),
              F("co2_factor", "Grid emission factor", 0.4, "kg/kWh"),
              F("pdu_phase", "Rack PDU type", "3-phase", kind="choice", choices=["3-phase", "1-phase"]),
              F("pdu_voltage", "Rack PDU voltage", 400.0, "V", nec=208.0),
              F("pf", "IT load power factor", 0.95),
              F("avg_util_pct", "Average IT load (annual energy)", 60.0, "% of design"),
              F("pdu_util_pct", "Rack PDU max loading (IEC)", 80.0, "%")],
             electrical.it_load),

    CalcSpec("ups", "UPS",
             "UPS capacity, modules and redundancy, loading, losses and input current.",
             [F("load_kw", "Critical IT load", 864.0, "kW"),
              F("load_pf", "Load power factor", 0.95),
              F("ups_pf", "UPS rated output PF (kW/kVA)", 1.0),
              F("max_loading_pct", "Max design loading", 80.0, "%"),
              F("redundancy", "Redundancy", "N+1", kind="choice", choices=electrical.REDUNDANCY),
              F("module_kva", "Module / unit rating", 250.0, "kVA"),
              F("efficiency_pct", "Efficiency", 96.0, "%"),
              F("input_voltage", "Input voltage (L-L)", 400.0, "V", nec=480.0),
              F("input_pf", "Input power factor", 0.99),
              F("recharge_pct", "Battery charger power", 10.0, "% of rating"),
              F("output_voltage", "Output voltage (L-L)", 400.0, "V", nec=480.0),
              F("input_tol_pct", "Input voltage tolerance (low line)", 10.0, "%"),
              F("battery_basis", "Battery sized for", "UPS rating (N modules)", kind="choice",
                choices=["UPS rating (N modules)", "Design load"])],
             electrical.ups_sizing),

    CalcSpec("battery", "Battery",
             "Size the battery (number of batteries, strings, Ah, W/cell, ventilation) for a load "
             "and autonomy, or get the autonomy (runtime) of an installed battery: number × V × Ah.",
             [F("mode", "Calculate", electrical.BATTERY_MODES[0], kind="choice",
                choices=electrical.BATTERY_MODES),
              F("load_kw", "Load on UPS (per system)", 864.0, "kW"),
              F("autonomy_min", "Required autonomy (optional for runtime)", 10.0, "min",
                kind="optfloat"),
              F("inverter_eff_pct", "Inverter efficiency", 97.0, "%"),
              F("chemistry", "Chemistry", "VRLA (lead-acid)", kind="choice",
                choices=list(electrical.CHEMISTRY)),
              F("dc_bus_v", "Nominal DC bus voltage", 480.0, "V"),
              F("aging", "Aging factor", 1.25),
              F("temp_factor", "Temperature correction", 1.0, help="1.0 at 25 °C"),
              F("design_margin", "Design margin", 1.1),
              F("rate_availability_pct", "Capacity at rate (blank = auto)", None, "%", kind="optfloat"),
              F("block_ah", "Block / module capacity (C10)", 200.0, "Ah"),
              F("blocks_per_string", "Batteries per string", 40, kind="int"),
              F("block_v", "Voltage per battery", 12.0, "V"),
              F("strings", "Parallel strings", 2, kind="int"),
              F("eodv_cell", "End-of-discharge voltage (blank = auto)", None, "V/cell", kind="optfloat"),
              F("dc_min_v", "UPS DC window minimum (optional)", None, "V", kind="optfloat"),
              F("dc_max_v", "UPS DC window maximum (optional)", None, "V", kind="optfloat"),
              F("boost_charge", "Charger can boost (ventilation)", True, kind="bool")],
             electrical.battery_sizing),

    CalcSpec("cooling", "Heat & Cooling",
             "Heat load, kW/BTU/TR, CRAH count, airflow (m³/h, CFM), chilled water and plant power.",
             [F("it_kw", "IT load", 864.0, "kW"),
              F("ups_loss_kw", "UPS losses", 36.0, "kW"),
              F("dist_loss_pct", "Distribution losses", 2.0, "% of IT"),
              F("area_m2", "White-space area", 250.0, "m²"),
              F("lighting_w_m2", "Lighting density", 10.0, "W/m²"),
              F("people", "Occupants", 4, kind="int"),
              F("envelope_kw", "Envelope / solar / fresh air", 10.0, "kW"),
              F("margin_pct", "Safety margin", 10.0, "%"),
              F("supply_dt_c", "Air ΔT across IT", 12.0, "K"),
              F("unit_kw", "CRAH unit net sensible capacity", 150.0, "kW"),
              F("redundant_units", "Redundant units (N+x)", 1, kind="int"),
              F("chw_dt_c", "Chilled-water ΔT", 6.0, "K"),
              F("cop", "Whole-plant COP (incl. fans, pumps)", 4.0),
              F("racks", "Racks", 100, kind="int"),
              F("altitude_m", "Site altitude", 0.0, "m")],
             cooling.heat_load),

    CalcSpec("psychro", "RH / Dew Point",
             "Relative humidity from dew point (or the reverse), humidity ratio, enthalpy, "
             "wet bulb; ASHRAE envelope and condensation check.",
             [F("mode", "Calculate", "Temperature + dew point → RH", kind="choice",
                choices=["Temperature + dew point → RH", "Temperature + RH → dew point"]),
              F("dry_bulb_c", "Dry-bulb temperature", 24.0, "°C"),
              F("dew_point_c", "Dew point", 12.0, "°C"),
              F("rh_pct", "Relative humidity", 50.0, "%"),
              F("altitude_m", "Altitude", 0.0, "m"),
              F("surface_c", "Coldest surface temperature", 15.0, "°C"),
              F("ashrae_class", "ASHRAE equipment class", "A1", kind="choice",
                choices=list(cooling.ASHRAE_CLASSES)),
              F("corrosion", "Gaseous contamination", "Not measured (2015 limit)", kind="choice",
                choices=list(cooling.RH_LIMITS))],
             cooling.psychrometrics),

    CalcSpec("lighting", "Lighting",
             "Lumen method: luminaires and lighting load.",
             [F("area_m2", "Area", 250.0, "m²"),
              F("lux", "Maintained illuminance", 500.0, "lux"),
              F("lumens_per_fixture", "Luminaire output", 4000.0, "lm"),
              F("uf", "Utilisation factor", 0.6),
              F("mf", "Maintenance factor", 0.8),
              F("watts_per_fixture", "Luminaire power", 30.0, "W")],
             misc.lighting),

    CalcSpec("generator", "Generator",
             "Genset kVA from UPS, mechanical and other loads, motor starting, derating, "
             "redundancy and fuel storage.",
             [F("ups_input_kva", "UPS input kVA", 1004.0, "kVA"),
              F("ups_input_pf", "UPS input PF", 0.99),
              F("rectifier_factor", "UPS rectifier oversizing factor", 1.1,
                help="IGBT rectifier 1.0-1.1; 6-pulse 1.5-2.0"),
              F("mech_kw", "Mechanical / cooling load", 250.0, "kW"),
              F("mech_pf", "Mechanical PF", 0.85),
              F("other_kw", "Other loads (lighting, BMS, aux.)", 40.0, "kW"),
              F("other_pf", "Other PF", 0.9),
              F("largest_motor_kw", "Largest motor", 55.0, "kW"),
              F("motor_start", "Motor starting", "VFD (1.2×)", kind="choice", choices=list(electrical.MOTOR_START)),
              F("transient_capability", "Genset transient capability (× rating)", 1.5),
              F("margin_pct", "Design margin", 15.0, "%"),
              F("altitude_m", "Altitude", 300.0, "m"),
              F("ambient_c", "Max ambient", 40.0, "°C"),
              F("alt_derate_pct_per_100m", "Altitude derate per 100 m > 1000 m", 1.0, "%"),
              F("temp_derate_pct_per_c", "Temperature derate per °C > 40 °C", 0.5, "%"),
              F("units_redundant", "Redundant gensets (N+x)", 1, kind="int"),
              F("unit_kva", "Genset unit size (0 = auto)", 0.0, "kVA"),
              F("voltage", "Genset voltage", 400.0, "V", nec=480.0),
              F("sfc_l_per_kwh", "Specific fuel consumption (full load)", 0.25, "L/kWh"),
              F("runtime_h", "Required fuel autonomy (NFPA 110 class)", 48.0, "h"),
              F("rating_type", "Genset rating (ISO 8528-1)", "DCP / DCC (data centre)", kind="choice",
                choices=["DCP / DCC (data centre)", "COP (continuous)", "PRP (prime)", "ESP (standby)"]),
              F("bulk_tanks", "Bulk fuel tanks", 2, kind="int"),
              F("day_tank_h", "Day tank autonomy", 8.0, "h")],
             electrical.generator_sizing),

    CalcSpec("transformer", "Transformer & Isc",
             "Transformer kVA, full-load currents, LV short-circuit level, peak fault current.",
             [F("load_kva", "Facility load", 1400.0, "kVA"),
              F("growth_pct", "Growth margin", 10.0, "%"),
              F("max_loading_pct", "Max loading", 80.0, "%"),
              F("primary_kv", "Primary voltage", 11.0, "kV", nec=13.8),
              F("secondary_v", "Secondary voltage", 400.0, "V", nec=480.0),
              F("z_pct", "Impedance Uk", 6.0, "%", nec=5.75),
              F("source_mva", "Upstream fault level (0 = infinite)", 500.0, "MVA"),
              F("k_factor", "K-factor", 4.0),
              F("x_r", "X/R ratio at LV terminals", 8.0),
              F("z_tol_pct", "Impedance tolerance (NEC/ANSI only)", 7.5, "%")],
             electrical.transformer_sizing),

    CalcSpec("cable", "Cable & Breaker",
             "Cable size by ampacity with derating, voltage drop and short-circuit; breaker "
             "and earth conductor.",
             [F("load_kw", "Load", 940.0, "kW"),
              F("pf", "Power factor", 0.99),
              F("voltage", "Voltage (L-L)", 400.0, "V", nec=480.0),
              F("phase", "System", "3-phase", kind="choice", choices=electrical.PHASES),
              F("length_m", "Route length (one way)", 60.0, "m"),
              F("method", "Installation method (IEC)", "E", kind="choice", choices=["E", "C"],
                help="E = perforated tray / free air, C = clipped direct"),
              F("ambient_c", "Ambient temperature", 35.0, "°C"),
              F("grouped", "Circuits sharing tray (incl. this one)", 3, kind="int", nec=1,
                help="Count this feeder once and every OTHER cable on the tray (a neighbour run "
                     "as 3 parallel cables counts 3); IEC adds this feeder's extra parallel "
                     "cables automatically. NEC: parallel sets normally run in separate raceways → 1"),
              F("max_vd_pct", "Max voltage drop", 3.0, "%"),
              F("parallel_runs", "Parallel runs (0 = auto)", 0, kind="int"),
              F("fault_ka", "Fault current at origin", 50.0, "kA"),
              F("clear_time_s", "Breaker clearing time", 0.1, "s"),
              F("continuous", "Continuous load (NEC 125%)", True, kind="bool"),
              F("raceway", "Raceway (NEC voltage drop)", "Steel conduit", kind="choice",
                choices=cable.NEC_RACEWAYS),
              F("neutral_loaded", "Neutral carries harmonics (NEC CCC)", False, kind="bool"),
              F("terminal_c", "Termination rating (NEC)", "Auto (NEC 110.14(C))", kind="choice",
                choices=["Auto (NEC 110.14(C))", "60 °C", "75 °C"])],
             cable.cable_sizing),

    CalcSpec("earthing", "Earthing",
             "Earth electrode resistance (rod, ring, grid), conductor sizes, signal reference "
             "grid and the full earthing/bonding material list.",
             [F("soil_rho", "Soil resistivity ρ", 100.0, "Ω·m"),
              F("target_ohm", "Target resistance", 1.0, "Ω"),
              F("rod_len_m", "Rod length", 3.0, "m"),
              F("rod_dia_mm", "Rod diameter", 16.0, "mm", nec=15.9),
              F("rod_spacing_m", "Rod spacing", 6.0, "m"),
              F("bldg_len_m", "Building length", 60.0, "m"),
              F("bldg_wid_m", "Building width", 40.0, "m"),
              F("ring_offset_m", "Ring offset from building", 1.0, "m"),
              F("depth_m", "Burial depth", 0.6, "m", nec=0.76,
                help="NEC 250.53(F): ground ring at least 30 in (0.76 m) deep"),
              F("slab_mesh_m", "Under-slab mesh spacing (0 = ring only)", 6.0, "m"),
              F("fault_ka", "Earth-fault current", 50.0, "kA"),
              F("fault_time_s", "Fault duration", 0.2, "s"),
              F("conductor_type", "Earthing-conductor type", "Cu, PVC insulated, separate (k=143)",
                kind="choice", choices=list(K_FACTORS)),
              F("main_cond_len_m", "MET → ring conductor length", 15.0, "m"),
              F("service_area_mm2", "Service conductor area / phase (NEC 250.66)", 1000.0, "mm²"),
              F("tbb_len_m", "Telecom bonding backbone length", 30.0, "m"),
              F("ws_len_m", "White space length", 25.0, "m"),
              F("ws_wid_m", "White space width", 10.0, "m"),
              F("mesh_spacing_m", "SRG mesh spacing", 0.6, "m"),
              F("mesh_mm2", "SRG conductor size", 25.0, "mm²"),
              F("racks", "Racks", 100, kind="int"),
              F("tgb_count", "TGBs (rows / telecom rooms)", 6, kind="int"),
              F("equipment_items", "Other bonded equipment items", 40, kind="int"),
              F("tray_len_m", "Cable-tray length", 400.0, "m"),
              F("pedestal_every", "Bond every Nth pedestal (each direction)", 2, kind="int",
                help="2 = every 2nd pedestal along both axes (25 % of pedestals); 1 = all"),
              F("rod_section_m", "Rod section length", 1.5, "m", nec=1.22)],
             earthing.earthing_design),

    CalcSpec("fire", "Fire Suppression",
             "Clean-agent / inert-gas quantity, cylinders and nozzles.",
             [F("agent", "Agent", "HFC-227ea (FM-200)", kind="choice", choices=list(misc.AGENTS)),
              F("room_l", "Room length", 25.0, "m"),
              F("room_w", "Room width", 10.0, "m"),
              F("room_h", "Room height (floor to ceiling)", 3.5, "m"),
              F("floor_void_h", "Raised-floor void", 0.6, "m"),
              F("ceiling_void_h", "Ceiling void", 0.8, "m"),
              F("design_conc", "Design concentration (blank = auto)", None, "%", kind="optfloat"),
              F("min_temp_c", "Minimum temperature", 20.0, "°C"),
              F("altitude_m", "Altitude", 0.0, "m"),
              F("per_cylinder", "Agent per cylinder (blank = auto)", None, "kg or m³", kind="optfloat"),
              F("nozzle_area_m2", "Nozzle coverage (listed)", 50.0, "m²")],
             misc.fire_suppression),

    CalcSpec("convert", "Unit Converter",
             "kW ↔ kVA ↔ kVAR ↔ A, BTU/h ↔ TR, energy and diesel, air and water flow with "
             "cooling capacity, temperature and ΔT, rack U, floor loading, cable sizes, "
             "pressure, volume, data and PUE.",
             [F("value", "Value", 100.0),
              F("unit", "From unit", "kW", kind="choice", choices=misc.UNITS),
              F("voltage", "Voltage (electrical units)", 400.0, "V", nec=480.0),
              F("pf", "Power factor (electrical units)", 0.9),
              F("phase", "System (electrical units)", "3-phase", kind="choice",
                choices=electrical.PHASES),
              F("dt_k", "ΔT for air / water capacity", 12.0, "K")],
             misc.convert),
]

BY_ID = {c.id: c for c in CALCS}

# (source calc, output key) -> [(target calc, field key)]
LINKS: dict[tuple[str, str], list[tuple[str, str]]] = {
    ("load", "it_kw"): [("ups", "load_kw"), ("cooling", "it_kw")],
    ("load", "area_m2"): [("cooling", "area_m2"), ("lighting", "area_m2")],
    ("load", "racks"): [("cooling", "racks"), ("earthing", "racks")],
    ("ups", "battery_load_kw"): [("battery", "load_kw")],
    ("ups", "ups_losses_kw"): [("cooling", "ups_loss_kw")],
    ("ups", "ups_input_kva"): [("generator", "ups_input_kva")],
    ("ups", "ups_feeder_kw"): [("cable", "load_kw")],
    ("cooling", "cooling_elec_kw"): [("generator", "mech_kw")],
    ("generator", "facility_kva"): [("transformer", "load_kva")],
    ("transformer", "isc_ka"): [("cable", "fault_ka"), ("earthing", "fault_ka")],
}

# Order used by "Run full design chain"
CHAIN = ["load", "ups", "battery", "cooling", "lighting", "generator", "transformer",
         "cable", "earthing", "fire", "psychro"]


def default_values(spec: CalcSpec, std: str = "IEC") -> dict:
    return {f.key: f.default_for(std) for f in spec.fields}
