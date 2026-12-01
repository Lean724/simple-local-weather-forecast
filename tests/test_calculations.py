"""Tests for atmospheric physics calculations, condition inference, and short-term forecast bounds."""

from __future__ import annotations

from datetime import datetime, timezone

import pytest

from slwf_pkg.calculations import (
    absolute_humidity_gm3,
    apparent_temperature_c,
    build_short_term_hourly_forecast,
    build_short_term_twice_daily_forecast,
    classify_comfort_level,
    classify_pressure_trend,
    cloud_base_m,
    detect_fog_risk,
    detect_frost_risk,
    detect_storm_alert,
    dew_point_c,
    infer_current_condition,
    normalize_pressure_hpa,
    normalize_temperature_c,
    normalize_wind_speed_kmh,
    parse_wind_bearing,
    sea_level_pressure_hpa,
    wet_bulb_c,
)
from slwf_pkg.const import (
    COMFORT_COMFORTABLE,
    COMFORT_EXTREME_HEAT,
    COMFORT_FREEZING,
    TREND_FALLING,
    TREND_FALLING_RAPIDLY,
    TREND_RISING,
    TREND_RISING_RAPIDLY,
    TREND_STEADY,
)


def test_unit_normalizations() -> None:
    assert normalize_pressure_hpa(101325.0, "Pa") == pytest.approx(1013.25, abs=0.01)
    assert normalize_pressure_hpa(101.325, "kPa") == pytest.approx(1013.25, abs=0.01)
    assert normalize_pressure_hpa(29.92, "inHg") == pytest.approx(1013.2, abs=0.2)
    assert normalize_pressure_hpa(760.0, "mmHg") == pytest.approx(1013.25, abs=0.1)

    assert normalize_temperature_c(68.0, "°F") == pytest.approx(20.0, abs=0.01)
    assert normalize_temperature_c(293.15, "K") == pytest.approx(20.0, abs=0.01)
    assert normalize_temperature_c(22.5, "°C") == pytest.approx(22.5, abs=0.01)

    assert normalize_wind_speed_kmh(10.0, "m/s") == pytest.approx(36.0, abs=0.01)
    assert normalize_wind_speed_kmh(10.0, "mph") == pytest.approx(16.09, abs=0.02)
    assert normalize_wind_speed_kmh(10.0, "kn") == pytest.approx(18.52, abs=0.02)


def test_parse_wind_bearing() -> None:
    assert parse_wind_bearing(180) == 180.0
    assert parse_wind_bearing(370) == 10.0
    assert parse_wind_bearing("NE") == 45.0
    assert parse_wind_bearing("SSO") == 202.5
    assert parse_wind_bearing("O") == 270.0
    assert parse_wind_bearing("unavailable") is None


def test_sea_level_pressure_qff() -> None:
    # At sea level, pressure is unchanged
    assert sea_level_pressure_hpa(1013.25, 15.0, 0.0) == 1013.25
    # At 500m elevation and 15°C, ~955 hPa station pressure reduces near ~1013 hPa
    slp = sea_level_pressure_hpa(955.0, 15.0, 500.0)
    assert 1010.0 <= slp <= 1018.0


def test_psychrometric_and_derived_indices() -> None:
    dp = dew_point_c(20.0, 50.0)
    assert 9.0 <= dp <= 9.6

    wb = wet_bulb_c(20.0, 50.0)
    assert 13.0 <= wb <= 14.5

    at_calm = apparent_temperature_c(25.0, 60.0, 0.0)
    at_windy = apparent_temperature_c(25.0, 60.0, 30.0)
    assert at_windy < at_calm

    ah = absolute_humidity_gm3(20.0, 50.0)
    assert 8.0 <= ah <= 9.0

    cb = cloud_base_m(20.0, 10.0)
    assert cb == 1250.0


def test_trend_comfort_and_alerts() -> None:
    assert classify_pressure_trend(3.5) == TREND_RISING_RAPIDLY
    assert classify_pressure_trend(2.0) == TREND_RISING
    assert classify_pressure_trend(0.5) == TREND_STEADY
    assert classify_pressure_trend(-2.0) == TREND_FALLING
    assert classify_pressure_trend(-4.0) == TREND_FALLING_RAPIDLY

    assert classify_comfort_level(-2.0) == COMFORT_FREEZING
    assert classify_comfort_level(22.0) == COMFORT_COMFORTABLE
    assert classify_comfort_level(40.0) == COMFORT_EXTREME_HEAT

    assert detect_storm_alert(-3.5, 3.0) is True
    assert detect_storm_alert(-2.0, 3.0) is False
    assert detect_frost_risk(1.0, 0.0) is True
    assert detect_frost_risk(10.0, 5.0) is False
    assert detect_fog_risk(10.0, 9.0, 95.0) is True
    assert detect_fog_risk(20.0, 10.0, 50.0) is False


def test_infer_current_condition_hierarchy() -> None:
    # 1. Active rain + storm alert -> lightning-rainy
    assert (
        infer_current_condition(
            forecast_condition="cloudy",
            temperature_c=15.0,
            humidity_pct=90.0,
            dew_point_val_c=13.0,
            is_daytime=True,
            sun_elevation=35.0,
            storm_alert=True,
            is_raining=True,
        )
        == "lightning-rainy"
    )
    # 2. Dense fog
    assert (
        infer_current_condition(
            forecast_condition="sunny",
            temperature_c=8.0,
            humidity_pct=96.0,
            dew_point_val_c=7.2,
            is_daytime=True,
            sun_elevation=25.0,
            storm_alert=False,
            is_raining=False,
        )
        == "fog"
    )
    # 3. Daytime high illuminance -> sunny
    assert (
        infer_current_condition(
            forecast_condition="cloudy",
            temperature_c=22.0,
            humidity_pct=45.0,
            dew_point_val_c=9.5,
            is_daytime=True,
            sun_elevation=45.0,
            storm_alert=False,
            illuminance_lux=40000.0,
        )
        == "sunny"
    )
    # 4. Nighttime sunny forecast -> clear-night
    assert (
        infer_current_condition(
            forecast_condition="sunny",
            temperature_c=16.0,
            humidity_pct=55.0,
            dew_point_val_c=7.0,
            is_daytime=False,
            sun_elevation=-15.0,
            storm_alert=False,
        )
        == "clear-night"
    )


def test_short_term_forecasts_strictly_bounded() -> None:
    now = datetime(2026, 5, 10, 12, 30, tzinfo=timezone.utc)
    hourly = build_short_term_hourly_forecast(
        now_local=now,
        current_temp_c=20.0,
        current_humidity_pct=55.0,
        sea_level_pressure=1016.0,
        pressure_trend_3h=1.2,
        forecast_condition="partlycloudy",
        precip_probability=25,
    )
    assert len(hourly) == 4
    # Last block must not exceed +12h from current hour
    assert (hourly[-1].dt - now).total_seconds() <= 12 * 3600

    twice = build_short_term_twice_daily_forecast(
        now_local=now,
        current_temp_c=20.0,
        current_humidity_pct=55.0,
        sea_level_pressure=1016.0,
        pressure_trend_3h=1.2,
        forecast_condition="partlycloudy",
        precip_probability=25,
    )
    assert len(twice) == 2
    assert (twice[-1].dt - now).total_seconds() <= 24 * 3600
