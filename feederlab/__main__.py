"""Command-line entry point for the feeder studies."""

import argparse
import math

from .reporting import Limits, base_summary, write_daily
from .simulation import ROOT, compare_base, published_reference, simulate_daily


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("base", help="compare the feeder snapshot with IEEE results")
    for name in ("daily", "all"):
        help_text = {
            "daily": "run the daily scenarios",
            "all": "run both studies and write a summary",
        }
        command = commands.add_parser(name, help=help_text[name])
        command.add_argument("--pv-penetration", type=float, default=0.3,
                             help="PV capacity as a fraction of peak load (default: 0.3)")
        command.add_argument("--min-voltage-pu", type=float, default=0.95,
                             help="inclusive lower voltage limit (default: 0.95)")
        command.add_argument("--max-voltage-pu", type=float, default=1.05,
                             help="inclusive upper voltage limit (default: 1.05)")
        command.add_argument("--load-buses", nargs="+", metavar="BUS",
                             help="buses to screen (default: Load and PVSystem buses)")

    args = parser.parse_args()
    if args.command != "base":
        if not math.isfinite(args.pv_penetration) or args.pv_penetration < 0:
            parser.error("--pv-penetration must be finite and nonnegative")
        if not 0 < args.min_voltage_pu < args.max_voltage_pu < math.inf:
            parser.error("voltage limits must be finite, positive, and increasing")

    if args.command in ("base", "all"):
        reference = published_reference()
        reference.to_csv(ROOT / "data/reference/ieee13_published_voltage_profile.csv", index=False)
        comparisons = {
            "Fixed published taps": compare_base(reference),
            "Active regulator controls": compare_base(reference, fixed_taps=False),
        }
        snapshot_summary = base_summary(comparisons)
        for label, comparison in comparisons.items():
            print(f"\n{label}\n")
            print(comparison.to_string(index=False, float_format=lambda value: f"{value:.6f}"))
        print(f"\n{snapshot_summary}")

    if args.command in ("daily", "all"):
        output = ROOT / "results"
        voltage_buses = frozenset(bus.lower() for bus in args.load_buses) if args.load_buses else None
        limits = Limits(args.min_voltage_pu, args.max_voltage_pu, voltage_buses)
        solar_label = f"PV at {100 * args.pv_penetration:.6g}% of peak load"
        scenarios = {
            "no_pv": ("No PV", simulate_daily()),
            "with_pv": (solar_label, simulate_daily(args.pv_penetration)),
        }
        if voltage_buses is not None:
            unknown = voltage_buses.difference(scenarios["no_pv"][1].voltages.bus)
            if unknown:
                parser.error(f"unknown load buses: {', '.join(sorted(unknown))}")
        daily_summary = write_daily(scenarios, limits, output)
        print(f"\n{daily_summary}")
        if args.command == "all":
            (output / "summary.md").write_text(
                f"# Feeder study results\n\n## IEEE snapshot comparison\n\n{snapshot_summary}\n\n"
                f"## Daily scenarios\n\n{daily_summary}\n\n"
                "![Hourly voltage bands](daily_voltage_band.png)\n"
            )


if __name__ == "__main__":
    main()
