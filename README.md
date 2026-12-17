# Feeder power flow lab

Feeder power flow lab tests whether an unbalanced distribution feeder stays within voltage limits over a day and how rooftop solar changes those voltages. It compares OpenDSS snapshots of the IEEE 13-node feeder with the published IEEE results, and then runs the feeder with and without solar to quantify voltage excursions and losses and record line currents.

## Overview

The snapshot comparison reports phase-to-neutral voltage magnitude and angle for the bus-phases shared with the IEEE reference. The daily study uses the same feeder, with active regulator controls, to evaluate 24 hourly operating points.

The model comes from EPRI's OpenDSS test cases in `Version8/Distrib/IEEETestCases/13Bus`. The reference is the voltage profile from IEEE PES's *IEEE 13 Node Test Feeder*, distributed in `feeder13.zip`, with results dated 2004-06-24. [OpenDSS test case repository](https://github.com/dss-extensions/electricdss-tst) · [IEEE PES published voltage profile](data/reference/ieee13_published_voltage_profile.txt)

## Architecture

OpenDSS solves the feeder in a fresh engine context for each scenario. The Python simulation layer reads bus voltages, line currents, and circuit losses from the solved network. The reporting layer applies service-voltage limits, writes CSVs, and plots the daily load-bus voltage bands with Matplotlib. The CLI runs either study or both.

## Design decisions

- **Snapshot validation.** The primary comparison disables regulator controls and sets Reg1, Reg2, and Reg3 to the published tap positions of 10, 8, and 11 (1.0625, 1.0500, and 1.06875 pu), following the EPRI script's alternate solve. The secondary comparison uses the script's active controls, which settle at different taps and produce larger voltage errors against the fixed-tap reference. IEEE's `RG60` maps directly to OpenDSS bus `rg60`. The comparison skips `XFXFM1` because it has no corresponding OpenDSS bus. Angle errors use the shortest angular distance. The regression limits of 0.0015 pu and 0.065° leave margin above the measured fixed-tap errors. The included parent line-code file satisfies the upstream relative redirect. The feeder defines the line codes it uses in the main script.
- **Daily inputs.** The mixed residential/commercial demand and clear-sky irradiance curves are representative shapes written for this project. Demand scales the existing loads together. The solar case splits the configured PV capacity evenly between two three-phase, unity-power-factor systems at buses 675 and 680. Capacity is measured against the peak of the scaled nominal load. OpenDSS advances the clock in daily mode with time-based regulator control.
- **Operating limits.** The study screens the modeled phases at buses connected to a Load or PVSystem against the ANSI C84.1 Range A service-voltage band of 0.95 to 1.05 pu. Both endpoints are within range. The feeder's Load and PVSystem buses exclude the substation source, bus 650, and the regulator output RG60. Each line's hourly peak current is the highest phase current at either terminal. The EPRI model leaves normal ampacities unspecified, so its default ratings do not support a thermal assessment. Hourly losses come from OpenDSS circuit losses and appear on every bus-phase row for that hour. Daily loss energy counts each hour once.

## Getting started

### Prerequisites

Python 3.12 or newer. Use the pinned dependencies in `requirements.txt`.

```sh
./scripts/dev_up.sh
source .venv/bin/activate
```

### Run

```sh
python -m feederlab base
python -m feederlab daily --pv-penetration 0.3
python -m feederlab all
```

`daily` and `all` accept `--min-voltage-pu` and `--max-voltage-pu`. Use `--load-buses 634 675` to override the default screening buses for both scenarios. Daily runs write `daily_<scenario>.csv`, `daily_lines_<scenario>.csv`, `violations_<scenario>.csv`, and `daily_voltage_band.png` to `results/`. The `all` command also writes `results/summary.md` and runs through `./scripts/run_all.sh` with the same options.

### Test

```sh
pytest -q
```

GitHub Actions runs the tests and both studies on Ubuntu with Python 3.12.

## Results

Measured on macOS 13.7.8 with Python 3.13.7 and DSS C-API 0.14.5.

| Validation case | Bus-phases | Max magnitude error (pu) | Mean magnitude error (pu) | Max angle error (°) |
| --- | ---: | ---: | ---: | ---: |
| Fixed published taps | 35 | 0.001317 | 0.000431 | 0.05588 |
| Active regulator controls | 35 | 0.013554 | 0.010158 | 0.07746 |

| Scenario | Min load-bus voltage (pu) | Max load-bus voltage (pu) | Undervoltage bus-phase-hours | Overvoltage bus-phase-hours | Losses (kWh) |
| --- | ---: | ---: | ---: | ---: | ---: |
| No PV | 0.9608 | 1.0465 | 0 | 0 | 1449.4 |
| PV at 30% of peak load | 0.9614 | 1.0465 | 0 | 0 | 1181.8 |

Both scenarios had zero load-bus voltage violations. At the hour ending 13:00, the two PV systems delivered 1,039.8 kW in total and raised all six phase voltages at their connection buses. The daily voltage CSVs include hourly loss and PV output, and the daily line CSVs include hourly peak phase currents for each line. [Generated study summary](results/summary.md)

![Hourly minimum and maximum load-bus voltages with and without PV, with dashed operating limits](results/daily_voltage_band.png)

## Roadmap

- Implement a from-scratch NumPy solver for unbalanced three-phase power flow using backward/forward sweep. Validate it against OpenDSS and the published IEEE results.
- Add line thermal checks using conductor ampacities from the IEEE configuration data.
- Estimate PV hosting capacity at each bus under voltage and line thermal constraints.
- Expose the studies through a FastAPI service and build a React/TypeScript front end that colors the feeder by voltage.

## Repository structure

| Path | Contents |
| --- | --- |
| `feederlab/` | Snapshot and daily simulation, operating-limit checks, reports, and CLI |
| `feeders/ieee13/` | OpenDSS feeder model and bus coordinates |
| `data/reference/` | Published IEEE voltage profile and parsed CSV |
| `data/profiles/` | Hourly demand and irradiance inputs |
| `results/` | Scenario CSVs, voltage-band plot, and study summary |
| `tests/` | IEEE comparison, violation boundary, hourly coverage, and PV response tests |
| `scripts/` | Environment setup and study runner |
