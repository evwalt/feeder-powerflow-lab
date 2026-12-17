"""Apply operating limits and write study outputs."""

from dataclasses import dataclass

import pandas as pd


@dataclass(frozen=True)
class Limits:
    min_voltage_pu: float = 0.95
    max_voltage_pu: float = 1.05
    voltage_buses: frozenset[str] | None = None


def load_bus_voltages(result, limits):
    buses = result.load_buses if limits.voltage_buses is None else limits.voltage_buses
    return result.voltages.loc[result.voltages.bus.isin(buses)]


def find_violations(result, limits=Limits()):
    voltages = load_bus_voltages(result, limits)[["hour", "bus", "phase", "voltage_pu"]]
    low = voltages.loc[voltages.voltage_pu < limits.min_voltage_pu].assign(
        kind="undervoltage", limit=limits.min_voltage_pu, units="pu"
    )
    high = voltages.loc[voltages.voltage_pu > limits.max_voltage_pu].assign(
        kind="overvoltage", limit=limits.max_voltage_pu, units="pu"
    )
    violations = pd.concat([low, high], ignore_index=True).rename(columns={"voltage_pu": "value"})
    return violations[["hour", "kind", "bus", "phase", "value", "limit", "units"]].sort_values(
        ["hour", "kind", "bus", "phase"], ignore_index=True
    )


def base_summary(comparisons):
    lines = [
        "| Validation case | Bus-phases | Max magnitude error (pu) | Mean magnitude error (pu) | "
        "Max angle error (°) |",
        "| --- | ---: | ---: | ---: | ---: |",
    ]
    for label, comparison in comparisons.items():
        lines.append(
            f"| {label} | {len(comparison)} | {comparison.abs_voltage_error_pu.max():.6f} | "
            f"{comparison.abs_voltage_error_pu.mean():.6f} | "
            f"{comparison.abs_angle_error_deg.max():.5f} |"
        )
    return "\n".join(lines)


def scenario_row(label, result, violations, limits):
    voltage = load_bus_voltages(result, limits).voltage_pu
    counts = violations.kind.value_counts()
    energy_loss_kwh = result.voltages.groupby("hour").loss_kw.first().sum()
    return (
        f"| {label} | {voltage.min():.4f} | {voltage.max():.4f} | "
        f"{counts.get('undervoltage', 0)} | {counts.get('overvoltage', 0)} | "
        f"{energy_loss_kwh:.1f} |"
    )


def plot_daily(scenarios, limits, path):
    from matplotlib.backends.backend_agg import FigureCanvasAgg
    from matplotlib.figure import Figure

    figure = Figure(figsize=(9, 4.6), layout="constrained")
    FigureCanvasAgg(figure)
    ax = figure.subplots()
    for (label, result), color, style in zip(scenarios, ("#24557d", "#bd571e"), ("-", "--")):
        band = load_bus_voltages(result, limits).groupby("hour").voltage_pu.agg(["min", "max"])
        ax.fill_between(band.index, band["min"], band["max"], color=color, alpha=0.12)
        ax.plot(band.index, band["min"], color=color, linestyle=style, linewidth=1.8, label=label)
        ax.plot(band.index, band["max"], color=color, linestyle=style, linewidth=1.8)
    ax.axhline(limits.min_voltage_pu, color="#565d63", linestyle=":", label="Voltage limits")
    ax.axhline(limits.max_voltage_pu, color="#565d63", linestyle=":")
    ax.set(
        title="IEEE 13-node feeder load-bus voltage band",
        xlabel="Hour ending",
        ylabel="Phase-to-neutral voltage (pu)",
        xlim=(1, 24),
        xticks=[1, 3, 6, 9, 12, 15, 18, 21, 24],
    )
    ax.grid(axis="y", alpha=0.2)
    ax.legend(loc="lower center", bbox_to_anchor=(0.5, 1.08), ncols=3, frameon=False)
    figure.savefig(path, dpi=150)


def write_daily(scenarios, limits, output):
    output.mkdir(parents=True, exist_ok=True)
    bus_scope = "Load and PVSystem buses"
    if limits.voltage_buses is not None:
        bus_scope = ", ".join(sorted(limits.voltage_buses))
    lines = [
        f"The {limits.min_voltage_pu:g} to {limits.max_voltage_pu:g} pu voltage limits apply to {bus_scope}.",
        "",
        "| Scenario | Min load-bus voltage (pu) | Max load-bus voltage (pu) | Undervoltage bus-phase-hours | "
        "Overvoltage bus-phase-hours | Losses (kWh) |",
        "| --- | ---: | ---: | ---: | ---: | ---: |",
    ]
    zero_violation_labels = []
    for name, (label, result) in scenarios.items():
        violations = find_violations(result, limits)
        result.voltages.to_csv(output / f"daily_{name}.csv", index=False, float_format="%.8f")
        result.lines.to_csv(output / f"daily_lines_{name}.csv", index=False, float_format="%.8f")
        violations.to_csv(output / f"violations_{name}.csv", index=False, float_format="%.8f")
        lines.append(scenario_row(label, result, violations, limits))
        if violations.empty:
            zero_violation_labels.append(label)
    if len(zero_violation_labels) == len(scenarios):
        lines.extend(["", "Both scenarios had zero voltage violations."])
    elif zero_violation_labels:
        lines.extend(["", f"The **{zero_violation_labels[0]}** scenario had zero voltage violations."])
    plot_daily(list(scenarios.values()), limits, output / "daily_voltage_band.png")
    return "\n".join(lines)
