"""Tests for Sager Weathercaster."""

from __future__ import annotations

from slwf_pkg.const import (
    TREND_FALLING_RAPIDLY,
    TREND_RISING,
    TREND_STEADY,
)
from slwf_pkg.sager import SAGER_FORECASTS, calculate_sager, classify_wind_shift


def test_wind_shift_hemispheres() -> None:
    # Clockwise 180 -> 240 is veering in NH, backing in SH
    assert classify_wind_shift(180.0, 240.0, northern_hemisphere=True) == "veering"
    assert classify_wind_shift(180.0, 240.0, northern_hemisphere=False) == "backing"
    # Small variation < 22.5° is steady
    assert classify_wind_shift(180.0, 190.0, northern_hemisphere=True) == "steady"


def test_sager_high_pressure_rising_fair() -> None:
    res = calculate_sager(
        sea_level_pressure_hpa=1028.0,
        trend_state=TREND_RISING,
        wind_speed_kmh=8.0,
        wind_bearing_deg=350.0,
        previous_wind_bearing_deg=310.0,
        northern_hemisphere=True,
    )
    assert res.key in ("fair_cool", "fair_warm", "fair_improving")
    assert res.condition in ("sunny", "partlycloudy")
    assert res.wind_shift == "veering"


def test_sager_low_pressure_falling_gale() -> None:
    res = calculate_sager(
        sea_level_pressure_hpa=988.0,
        trend_state=TREND_FALLING_RAPIDLY,
        wind_speed_kmh=60.0,
        wind_bearing_deg=200.0,
        previous_wind_bearing_deg=250.0,
        northern_hemisphere=True,
    )
    assert res.key in ("storm_approaching", "gale_storm")
    assert res.condition == "lightning-rainy"
    assert res.wind_shift == "backing"


def test_sager_southern_hemisphere_wet_north_wind() -> None:
    res = calculate_sager(
        sea_level_pressure_hpa=1004.0,
        trend_state=TREND_STEADY,
        wind_speed_kmh=25.0,
        wind_bearing_deg=10.0,
        northern_hemisphere=False,
    )
    assert res.key in SAGER_FORECASTS
    assert res.precipitation_probability >= 50
