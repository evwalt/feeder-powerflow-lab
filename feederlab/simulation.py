"""Load the feeder and collect snapshot and hourly OpenDSS results."""

from dataclasses import dataclass
from pathlib import Path
import re

import pandas as pd
from opendssdirect import dss

ROOT = Path(__file__).resolve().parent.parent
FEEDER = ROOT / "feeders/ieee13/IEEE13Nodeckt.dss"
PROFILES = ROOT / "data/profiles/daily.csv"
REFERENCE = ROOT / "data/reference/ieee13_published_voltage_profile.txt"
PV_BUSES = ("675", "680")
PUBLISHED_TAPS = ("1.0625", "1.0500", "1.06875")
PHASES = {1: "A", 2: "B", 3: "C"}


@dataclass(frozen=True)
class DailyResult:
    voltages: pd.DataFrame
    lines: pd.DataFrame
    load_buses: frozenset[str]


def compile_feeder():
    circuit = dss.NewContext()
    circuit.Basic.AllowChangeDir(False)
    # The upstream file includes its own snapshot Solve with regulator controls.
    circuit.Text.Command(f'Compile "{FEEDER}"')
    check_solution(circuit, "snapshot")
    return circuit


def check_solution(circuit, step):
    if not circuit.Solution.Converged() or not circuit.Solution.ControlActionsDone():
        raise RuntimeError(f"OpenDSS did not converge and settle its controls at {step}")


def bus_voltages(circuit):
    rows = []
    for bus in circuit.Circuit.AllBusNames():
        circuit.Circuit.SetActiveBus(bus)
        values = circuit.Bus.puVmagAngle()
        for index, node in enumerate(circuit.Bus.Nodes()):
            if node in PHASES:
                rows.append((bus, PHASES[node], values[2 * index], values[2 * index + 1]))
    return pd.DataFrame(rows, columns=["bus", "phase", "voltage_pu", "angle_deg"])


def published_reference():
    """Read each populated phase cell from the published voltage profile."""
    rows = []
    for line in REFERENCE.read_text().splitlines():
        cells = line.split("|")
        name = cells[0].strip()
        if not re.fullmatch(r"\d+|RG60|XFXFM1", name):
            continue
        for phase, cell in zip(PHASES.values(), cells[1:4], strict=True):
            if cell.strip():
                magnitude, angle = cell.split("at")
                rows.append((name.lower(), phase, float(magnitude), float(angle)))
    return pd.DataFrame(rows, columns=["bus", "phase", "ieee_voltage_pu", "ieee_angle_deg"])


def compare_base(reference, *, fixed_taps=True):
    circuit = compile_feeder()
    if fixed_taps:
        circuit.Text.Command("Set ControlMode=Off")
        for regulator, tap in enumerate(PUBLISHED_TAPS, start=1):
            circuit.Text.Command(f"Edit Transformer.Reg{regulator} Taps=[1.0 {tap}]")
        circuit.Solution.Solve()
        check_solution(circuit, "fixed-tap snapshot")
    comparison = bus_voltages(circuit).merge(
        reference, on=["bus", "phase"], validate="one_to_one"
    )
    comparison["abs_voltage_error_pu"] = (
        comparison.voltage_pu - comparison.ieee_voltage_pu
    ).abs()
    angle_difference = comparison.angle_deg - comparison.ieee_angle_deg
    comparison["abs_angle_error_deg"] = ((angle_difference + 180) % 360 - 180).abs()
    return comparison.sort_values(["bus", "phase"]).reset_index(drop=True)


def line_currents(circuit, hour):
    rows = []
    for line in circuit.Lines.AllNames():
        circuit.Lines.Name(line)
        element = circuit.CktElement
        magnitudes = element.CurrentsMagAng()[::2]
        phases = element.NumPhases()
        conductors = element.NumConductors()
        # At each terminal, the phase conductors precede any neutral conductors.
        peak = max(
            current
            for start in range(0, len(magnitudes), conductors)
            for current in magnitudes[start:start + phases]
        )
        rows.append((hour, line, peak))
    return rows


def load_buses(circuit):
    buses = set()
    for elements in (circuit.Loads, circuit.PVsystems):
        for name in elements.AllNames():
            elements.Name(name)
            buses.update(bus.split(".", 1)[0].lower() for bus in circuit.CktElement.BusNames())
    return frozenset(buses)


def simulate_daily(pv_penetration=0.0):
    circuit = compile_feeder()
    profile = pd.read_csv(PROFILES)
    if profile.hour.tolist() != list(range(1, 25)):
        raise ValueError("Daily profile must contain hours 1 through 24 in order")
    load_values = " ".join(map(str, profile.load_multiplier))
    solar_values = " ".join(map(str, profile.irradiance_pu))
    circuit.Text.Command(f"New LoadShape.Demand npts=24 interval=1 mult=({load_values})")
    circuit.Text.Command(f"New LoadShape.Solar npts=24 interval=1 mult=({solar_values})")

    peak_kw = 0.0
    for name in circuit.Loads.AllNames():
        circuit.Loads.Name(name)
        peak_kw += circuit.Loads.kW()
        circuit.Loads.Daily("Demand")
    peak_kw *= profile.load_multiplier.max()

    if pv_penetration > 0:
        array_kw = peak_kw * pv_penetration / len(PV_BUSES)
        for bus in PV_BUSES:
            circuit.Text.Command(
                f"New PVSystem.PV{bus} bus1={bus}.1.2.3 phases=3 conn=wye kV=4.16 "
                f"Pmpp={array_kw} kVA={array_kw} pf=1 irradiance=1 daily=Solar "
                "%cutin=0 %cutout=0"
            )

    service_buses = load_buses(circuit)
    circuit.Text.Command("Set Mode=Daily Stepsize=1h Number=1 ControlMode=Time")
    voltages = []
    lines = []
    for hour in profile.hour:
        circuit.Solution.Solve()
        check_solution(circuit, f"hour {hour}")
        if circuit.Solution.DblHour() != hour:
            raise RuntimeError(f"Unexpected OpenDSS clock at hour {hour}")
        voltage = bus_voltages(circuit)
        loss_w, loss_var = circuit.Circuit.Losses()
        pv_kw = 0.0
        if pv_penetration > 0:
            for bus in PV_BUSES:
                circuit.Circuit.SetActiveElement(f"PVSystem.PV{bus}")
                pv_kw -= circuit.CktElement.TotalPowers()[0]
        voltages.append(voltage.assign(
            hour=hour, loss_kw=loss_w / 1000, loss_kvar=loss_var / 1000, pv_kw=pv_kw
        ))
        lines.extend(line_currents(circuit, hour))

    hourly = pd.concat(voltages, ignore_index=True)
    return DailyResult(
        hourly[["hour", "bus", "phase", "voltage_pu", "angle_deg", "loss_kw", "loss_kvar", "pv_kw"]],
        pd.DataFrame(lines, columns=["hour", "line", "current_a"]),
        service_buses,
    )
