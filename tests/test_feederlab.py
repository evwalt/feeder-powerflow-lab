import pandas as pd
import pytest

from feederlab.reporting import Limits, find_violations
from feederlab.simulation import (
    PV_BUSES, DailyResult, compare_base, published_reference, simulate_daily,
)


def test_base_matches_published_voltages():
    reference = published_reference()
    comparison = compare_base(reference)
    expected = set(reference.loc[reference.bus != "xfxfm1", ["bus", "phase"]].itertuples(
        index=False, name=None
    ))
    assert set(zip(comparison.bus, comparison.phase)) == expected
    # With the published taps, the observed maxima are 0.001317 pu and 0.05588 degrees.
    assert comparison.abs_voltage_error_pu.max() <= 0.0015
    assert comparison.abs_angle_error_deg.max() <= 0.065

    controlled = compare_base(reference, fixed_taps=False)
    assert set(zip(controlled.bus, controlled.phase)) == expected
    assert controlled.abs_voltage_error_pu.max() > comparison.abs_voltage_error_pu.max()


def test_violation_thresholds():
    voltages = pd.DataFrame({
        "hour": [1, 2, 3, 4, 4], "bus": ["675"] * 4 + ["rg60"], "phase": ["A"] * 5,
        "voltage_pu": [0.95, 1.05, 0.949, 1.051, 1.06],
    })
    result = DailyResult(voltages, pd.DataFrame(), frozenset({"675"}))
    violations = find_violations(result)
    assert list(zip(violations.hour, violations.kind)) == [
        (3, "undervoltage"), (4, "overvoltage"),
    ]
    assert find_violations(result, Limits(0.94, 1.06)).empty
    override = Limits(voltage_buses=frozenset({"rg60"}))
    assert find_violations(result, override).bus.tolist() == ["rg60"]


@pytest.fixture(scope="module")
def daily_scenarios():
    return simulate_daily(), simulate_daily(0.3)


def test_daily_covers_every_bus_phase_and_hour(daily_scenarios):
    for result in daily_scenarios:
        assert result.voltages[["bus", "phase"]].drop_duplicates().shape[0] == 41
        for _, readings in result.voltages.groupby(["bus", "phase"]):
            assert readings.hour.tolist() == list(range(1, 25))
        assert list(result.lines.columns) == ["hour", "line", "current_a"]
        for _, readings in result.lines.groupby("line"):
            assert readings.hour.tolist() == list(range(1, 25))
        assert (result.lines.current_a > 0).any()


def test_daily_screens_only_load_and_pv_buses(daily_scenarios):
    baseline, solar = daily_scenarios
    assert baseline.load_buses == {"611", "634", "645", "646", "652", "670", "671", "675", "692"}
    assert solar.load_buses == baseline.load_buses | {"680"}
    assert find_violations(baseline).empty
    assert find_violations(solar).empty


def test_pv_raises_midday_voltage_at_both_pv_buses(daily_scenarios):
    baseline, solar = daily_scenarios
    baseline_voltage, solar_voltage = [
        result.voltages.loc[
            (result.voltages.hour == 13) & result.voltages.bus.isin(PV_BUSES)
        ].set_index(["bus", "phase"]).voltage_pu.sort_index()
        for result in (baseline, solar)
    ]
    assert len(solar_voltage) == 6
    assert (solar_voltage > baseline_voltage).all()
    assert solar.voltages.loc[solar.voltages.hour == 13, "pv_kw"].min() > 0
