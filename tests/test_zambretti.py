"""Tests for Zambretti Forecaster."""

from __future__ import annotations

from slwf_pkg.const import (
    TREND_FALLING,
    TREND_FALLING_RAPIDLY,
    TREND_RISING,
    TREND_RISING_RAPIDLY,
    TREND_STEADY,
)
from slwf_pkg.zambretti import ZAMBRETTI_TABLE, calculate_zambretti


def test_zambretti_high_pressure_fine() -> None:
    res = calculate_zambretti(
        sea_level_pressure_hpa=1035.0,
        trend_state=TREND_STEADY,
        month=7,
        northern_hemisphere=True,
    )
    assert res.letter in ("A", "B")
    assert res.condition == "sunny"
    assert res.precipitation_probability <= 15


def test_zambretti_low_pressure_falling_rapidly_stormy() -> None:
    res = calculate_zambretti(
        sea_level_pressure_hpa=965.0,
        trend_state=TREND_FALLING_RAPIDLY,
        month=1,
        northern_hemisphere=True,
    )
    assert res.letter in ("X", "Y", "Z")
    assert res.condition in ("pouring", "lightning-rainy")
    assert res.precipitation_probability >= 85


def test_zambretti_hemisphere_season_symmetry() -> None:
    # Northern Hemisphere July (summer) should match Southern Hemisphere January (summer)
    nh = calculate_zambretti(1012.0, TREND_RISING, month=7, northern_hemisphere=True)
    sh = calculate_zambretti(1012.0, TREND_RISING, month=1, northern_hemisphere=False)
    assert nh.number == sh.number


def test_zambretti_wind_direction_correction() -> None:
    # In NH, North wind (0°) improves forecast relative to South wind (180°)
    north_wind = calculate_zambretti(
        1005.0, TREND_STEADY, month=5, northern_hemisphere=True, wind_bearing_deg=0.0
    )
    south_wind = calculate_zambretti(
        1005.0, TREND_STEADY, month=5, northern_hemisphere=True, wind_bearing_deg=180.0
    )
    assert north_wind.number <= south_wind.number


def test_zambretti_valid_range_for_all_inputs() -> None:
    for p in (930.0, 980.0, 1013.0, 1045.0, 1070.0):
        for trend in (
            TREND_RISING_RAPIDLY,
            TREND_RISING,
            TREND_STEADY,
            TREND_FALLING,
            TREND_FALLING_RAPIDLY,
        ):
            res = calculate_zambretti(p, trend, month=6, northern_hemisphere=False)
            assert res.number in ZAMBRETTI_TABLE
            assert res.letter == ZAMBRETTI_TABLE[res.number][0]
