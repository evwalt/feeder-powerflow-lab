# Feeder study results

## IEEE snapshot comparison

| Validation case | Bus-phases | Max magnitude error (pu) | Mean magnitude error (pu) | Max angle error (°) |
| --- | ---: | ---: | ---: | ---: |
| Fixed published taps | 35 | 0.001317 | 0.000431 | 0.05588 |
| Active regulator controls | 35 | 0.013554 | 0.010158 | 0.07746 |

## Daily scenarios

The 0.95 to 1.05 pu voltage limits apply to Load and PVSystem buses.

| Scenario | Min load-bus voltage (pu) | Max load-bus voltage (pu) | Undervoltage bus-phase-hours | Overvoltage bus-phase-hours | Losses (kWh) |
| --- | ---: | ---: | ---: | ---: | ---: |
| No PV | 0.9608 | 1.0465 | 0 | 0 | 1449.4 |
| PV at 30% of peak load | 0.9614 | 1.0465 | 0 | 0 | 1181.8 |

Both scenarios had zero voltage violations.

![Hourly voltage bands](daily_voltage_band.png)
