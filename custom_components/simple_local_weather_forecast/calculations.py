"""Pure-Python atmospheric physics calculations and condition inference."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
import math
from typing import Any

from .const import (
    COMFORT_COLD,
    COMFORT_COMFORTABLE,
    COMFORT_COOL,
    COMFORT_EXTREME_HEAT,
    COMFORT_FREEZING,
    COMFORT_HOT,
    COMFORT_WARM,
    TREND_FALLING,
    TREND_FALLING_RAPIDLY,
    TREND_RISING,
    TREND_RISING_RAPIDLY,
    TREND_STEADY,
)

# Cardinal compass directions (English + Spanish/Portuguese aliases)
CARDINAL_TO_DEGREES: dict[str, float] = {
    "N": 0.0,
    "NNE": 22.5,
    "NE": 45.0,
    "ENE": 67.5,
    "E": 90.0,
    "ESE": 112.5,
    "SE": 135.0,
    "SSE": 157.5,
    "S": 180.0,
    "SSW": 202.5,
    "SSO": 202.5,
    "SW": 225.0,
    "SO": 225.0,
    "WSW": 247.5,
    "OSO": 247.5,
    "W": 270.0,
    "O": 270.0,
    "WNW": 292.5,
    "ONO": 292.5,
    "NW": 315.0,
    "NO": 315.0,
    "NNW": 337.5,
    "NNO": 337.5,
}


def normalize_pressure_hpa(value: float, unit: str | None) -> float:
    """Convert pressure to hPa (mbar)."""
    if not unit:
        # Heuristic fallback: values > 2000 are likely Pa, values < 50 are likely inHg
        if value > 2000.0:
            return value / 100.0
        if value < 50.0:
            return value * 33.8638866667
        if value < 200.0:
            return value * 10.0
        return value

    u = unit.strip().lower()
    if u in ("hpa", "mbar", "mb"):
        return value
    if u == "pa":
        return value / 100.0
    if u == "kpa":
        return value * 10.0
    if u == "inhg":
        return value * 33.8638866667
    if u == "mmhg":
        return value * 1.33322387415
    if u == "bar":
        return value * 1000.0
    if u == "psi":
        return value * 68.9475729317
    return value


def normalize_temperature_c(value: float, unit: str | None) -> float:
    """Convert temperature to Celsius."""
    if not unit:
        return value
    u = unit.strip().lower().replace("°", "")
    if u in ("f", "fahrenheit"):
        return (value - 32.0) * 5.0 / 9.0
    if u in ("k", "kelvin"):
        return value - 273.15
    return value


def normalize_wind_speed_kmh(value: float, unit: str | None) -> float:
    """Convert wind speed to km/h."""
    if not unit:
        return value
    u = unit.strip().lower()
    if u in ("km/h", "kmh", "kph"):
        return value
    if u in ("m/s", "mps"):
        return value * 3.6
    if u in ("mph", "mi/h"):
        return value * 1.609344
    if u in ("kn", "kt", "kts", "knots"):
        return value * 1.852
    if u in ("ft/s", "fps"):
        return value * 1.09728
    return value


def parse_wind_bearing(raw: Any) -> float | None:
    """Parse wind bearing from numeric degrees or cardinal string."""
    if raw is None:
        return None
    if isinstance(raw, (int, float)):
        if math.isnan(raw) or math.isinf(raw):
            return None
        return float(raw) % 360.0
    text = str(raw).strip().upper()
    if not text or text in ("UNKNOWN", "UNAVAILABLE", "NONE"):
        return None
    if text in CARDINAL_TO_DEGREES:
        return CARDINAL_TO_DEGREES[text]
    try:
        val = float(text.replace("°", ""))
        if math.isnan(val) or math.isinf(val):
            return None
        return val % 360.0
    except ValueError:
        return None


def sea_level_pressure_hpa(
    station_pressure_hpa: float,
    temperature_c: float,
    elevation_m: float,
) -> float:
    """Reduce station atmospheric pressure to sea level (QFF hypsometric formula)."""
    if elevation_m == 0:
        return round(station_pressure_hpa, 2)
    # Standard tropospheric lapse rate: 0.0065 K/m
    temp_k = temperature_c + 273.15
    denom = temp_k + 0.0065 * elevation_m
    if denom <= 0:
        return round(station_pressure_hpa, 2)
    factor = 1.0 - (0.0065 * elevation_m) / denom
    if factor <= 0:
        return round(station_pressure_hpa, 2)
    return round(station_pressure_hpa * (factor ** -5.257), 2)


def dew_point_c(temperature_c: float, humidity_pct: float) -> float:
    """Calculate dew point (°C) using the Magnus-Tetens approximation."""
    rh = max(1.0, min(100.0, humidity_pct))
    a = 17.625
    b = 243.04
    gamma = math.log(rh / 100.0) + (a * temperature_c) / (b + temperature_c)
    return round((b * gamma) / (a - gamma), 2)


def wet_bulb_c(temperature_c: float, humidity_pct: float) -> float:
    """Calculate wet-bulb temperature (°C) using Stull's (2011) empirical formula."""
    rh = max(1.0, min(100.0, humidity_pct))
    t = temperature_c
    tw = (
        t * math.atan(0.151977 * math.sqrt(rh + 8.313659))
        + math.atan(t + rh)
        - math.atan(rh - 1.676331)
        + 0.00391838 * (rh ** 1.5) * math.atan(0.023101 * rh)
        - 4.686035
    )
    return round(tw, 2)


def apparent_temperature_c(
    temperature_c: float,
    humidity_pct: float,
    wind_speed_kmh: float | None = None,
) -> float:
    """Calculate apparent temperature (°C) using Steadman's formula (BOM standard)."""
    rh = max(0.0, min(100.0, humidity_pct))
    wind_ms = max(0.0, (wind_speed_kmh or 0.0) / 3.6)
    # Water vapour pressure (hPa)
    e = (rh / 100.0) * 6.105 * math.exp((17.27 * temperature_c) / (237.7 + temperature_c))
    at = temperature_c + 0.33 * e - 0.70 * wind_ms - 4.00
    return round(at, 2)


def absolute_humidity_gm3(temperature_c: float, humidity_pct: float) -> float:
    """Calculate absolute humidity in g/m³."""
    rh = max(0.0, min(100.0, humidity_pct))
    # Saturation vapor pressure in hPa
    es = 6.112 * math.exp((17.67 * temperature_c) / (temperature_c + 243.5))
    ah = (es * rh * 2.1674) / (273.15 + temperature_c)
    return round(ah, 2)


def cloud_base_m(temperature_c: float, dew_point_val_c: float) -> float:
    """Estimate Lifting Condensation Level (cloud base height) in meters."""
    spread = max(0.0, temperature_c - dew_point_val_c)
    # Espy's equation: ~125 m per °C of dew-point depression
    return round(spread * 125.0, 0)


def classify_pressure_trend(delta_3h_hpa: float) -> str:
    """Classify 3-hour barometric tendency into 5 standard meteorological categories."""
    if delta_3h_hpa >= 3.0:
        return TREND_RISING_RAPIDLY
    if delta_3h_hpa >= 1.6:
        return TREND_RISING
    if delta_3h_hpa <= -3.0:
        return TREND_FALLING_RAPIDLY
    if delta_3h_hpa <= -1.6:
        return TREND_FALLING
    return TREND_STEADY


def classify_comfort_level(apparent_temp_c: float) -> str:
    """Classify thermal comfort level from apparent temperature (°C)."""
    if apparent_temp_c <= 0.0:
        return COMFORT_FREEZING
    if apparent_temp_c < 10.0:
        return COMFORT_COLD
    if apparent_temp_c < 18.0:
        return COMFORT_COOL
    if apparent_temp_c <= 26.0:
        return COMFORT_COMFORTABLE
    if apparent_temp_c <= 31.0:
        return COMFORT_WARM
    if apparent_temp_c <= 38.0:
        return COMFORT_HOT
    return COMFORT_EXTREME_HEAT


def detect_frost_risk(temperature_c: float, dew_point_val_c: float) -> bool:
    """Detect local frost risk."""
    return temperature_c <= 0.0 or (temperature_c <= 2.0 and dew_point_val_c <= 0.5)


def detect_fog_risk(
    temperature_c: float,
    dew_point_val_c: float,
    humidity_pct: float,
) -> bool:
    """Detect local fog risk from dew-point spread and relative humidity."""
    spread = temperature_c - dew_point_val_c
    return spread <= 2.0 and humidity_pct >= 90.0


def detect_storm_alert(delta_3h_hpa: float, threshold_hpa: float = 3.0) -> bool:
    """Detect rapid barometric drop indicating approaching storm or front."""
    return delta_3h_hpa <= -abs(threshold_hpa)


def infer_current_condition(
    *,
    forecast_condition: str,
    temperature_c: float,
    humidity_pct: float,
    dew_point_val_c: float,
    is_daytime: bool,
    sun_elevation: float | None,
    storm_alert: bool,
    is_raining: bool | None = None,
    rain_rate_mmh: float | None = None,
    illuminance_lux: float | None = None,
    uv_index: float | None = None,
    lux_sunny_threshold: float = 25000.0,
) -> str:
    """Infer Home Assistant weather condition using physical sensor hierarchy.

    Hierarchy:
      1. Active precipitation sensor (rain / snow / lightning-rainy)
      2. Dense fog conditions (spread <= 1.5°C and RH >= 93%)
      3. Daytime optical sensors (lux / UV) crossed with solar elevation
      4. Active forecast model condition adjusted for day/night & temperature
    """
    # 1. Precipitation detected directly
    raining_now = bool(is_raining) or (rain_rate_mmh is not None and rain_rate_mmh > 0.05)
    if raining_now:
        if temperature_c <= 0.5:
            return "snowy"
        if temperature_c <= 2.0:
            return "snowy-rainy"
        if storm_alert:
            return "lightning-rainy"
        if rain_rate_mmh is not None and rain_rate_mmh >= 7.5:
            return "pouring"
        return "rainy"

    # 2. Fog detection
    spread = temperature_c - dew_point_val_c
    if spread <= 1.5 and humidity_pct >= 93.0:
        return "fog"

    # 3. Daytime optical inference (illuminance or UV) when sun is sufficiently above horizon
    if is_daytime and (sun_elevation is None or sun_elevation >= 10.0):
        # Scale expected clear-sky lux roughly by sin(elevation)
        if illuminance_lux is not None and illuminance_lux >= 0:
            elev_factor = (
                max(0.25, math.sin(math.radians(min(90.0, sun_elevation))))
                if sun_elevation is not None
                else 0.7
            )
            adjusted_sunny = max(3000.0, lux_sunny_threshold * elev_factor)
            if illuminance_lux >= adjusted_sunny:
                return "sunny"
            if illuminance_lux >= adjusted_sunny * 0.35:
                return "partlycloudy"
            return "cloudy"

        if uv_index is not None and uv_index >= 0 and (sun_elevation is None or sun_elevation >= 15.0):
            if uv_index >= 5.0:
                return "sunny"
            if uv_index >= 2.0:
                return "partlycloudy"
            return "cloudy"

    # 4. Fallback to barometric forecast condition adjusted for day/night & freezing
    cond = forecast_condition
    if cond in ("rainy", "pouring") and temperature_c <= 0.5:
        cond = "snowy"
    elif cond == "sunny" and not is_daytime:
        cond = "clear-night"
    elif cond == "clear-night" and is_daytime:
        cond = "sunny"

    if storm_alert and cond in ("rainy", "pouring"):
        return "lightning-rainy"

    return cond


@dataclass(frozen=True)
class ShortTermForecastBlock:
    """A single short-term forecast entry strictly within the local 6-24h horizon."""

    dt: datetime
    condition: str
    temperature: float
    templow: float | None
    precipitation_probability: int
    pressure: float
    humidity: float | None = None
    wind_speed: float | None = None
    wind_bearing: float | None = None
    is_daytime: bool | None = None


def _estimate_diurnal_temp(
    current_temp_c: float,
    now_local: datetime,
    target_local: datetime,
    pressure_trend_3h: float,
) -> float:
    """Estimate short-term temperature using a gentle diurnal sine curve + front trend.

    Uses a conservative ±3.5°C diurnal half-amplitude peaking around 15:00 local time
    and a small barometric-front adjustment so predictions stay physically plausible
    over the next 3-24 hours.
    """
    def _diurnal_phase(dt: datetime) -> float:
        hour = dt.hour + dt.minute / 60.0
        # Minimum near 05:00, maximum near 15:00 -> approximated by cos peaking at 15:00
        return math.cos(2.0 * math.pi * (hour - 15.0) / 24.0)

    delta_phase = _diurnal_phase(target_local) - _diurnal_phase(now_local)
    diurnal_shift = 3.5 * delta_phase
    # Subtle advection nudge from strong barometric trend (bounded to ±1.5°C)
    hours_ahead = max(0.0, (target_local - now_local).total_seconds() / 3600.0)
    trend_shift = max(-1.5, min(1.5, (pressure_trend_3h * 0.15) * (hours_ahead / 12.0)))
    return round(current_temp_c + diurnal_shift + trend_shift, 1)


def _condition_for_hour(base_condition: str, dt_local: datetime, temp_c: float) -> str:
    """Adjust condition for day/night and freezing temperatures."""
    is_day = 6 <= dt_local.hour < 20
    cond = base_condition
    if cond in ("rainy", "pouring") and temp_c <= 0.5:
        cond = "snowy"
    elif cond == "sunny" and not is_day:
        cond = "clear-night"
    elif cond == "clear-night" and is_day:
        cond = "sunny"
    return cond


def build_short_term_hourly_forecast(
    *,
    now_local: datetime,
    current_temp_c: float,
    current_humidity_pct: float,
    sea_level_pressure: float,
    pressure_trend_3h: float,
    forecast_condition: str,
    precip_probability: int,
    wind_speed_kmh: float | None = None,
    wind_bearing: float | None = None,
) -> list[ShortTermForecastBlock]:
    """Build 3-hour interval forecast blocks strictly up to +12 hours (4 blocks)."""
    blocks: list[ShortTermForecastBlock] = []
    # Align to next full hour + 3h steps (+3h, +6h, +9h, +12h)
    base_hour = now_local.replace(minute=0, second=0, microsecond=0)
    for step_hours in (3, 6, 9, 12):
        target = base_hour + timedelta(hours=step_hours)
        est_temp = _estimate_diurnal_temp(current_temp_c, now_local, target, pressure_trend_3h)
        # Extrapolate pressure gently with damping over 12h
        damped_factor = step_hours / 3.0 * 0.6
        est_pressure = round(
            max(920.0, min(1065.0, sea_level_pressure + pressure_trend_3h * damped_factor)),
            1,
        )
        cond = _condition_for_hour(forecast_condition, target, est_temp)
        blocks.append(
            ShortTermForecastBlock(
                dt=target,
                condition=cond,
                temperature=est_temp,
                templow=None,
                precipitation_probability=max(0, min(100, int(precip_probability))),
                pressure=est_pressure,
                humidity=round(current_humidity_pct, 0),
                wind_speed=round(wind_speed_kmh, 1) if wind_speed_kmh is not None else None,
                wind_bearing=round(wind_bearing, 0) if wind_bearing is not None else None,
                is_daytime=6 <= target.hour < 20,
            )
        )
    return blocks


def build_short_term_twice_daily_forecast(
    *,
    now_local: datetime,
    current_temp_c: float,
    current_humidity_pct: float,
    sea_level_pressure: float,
    pressure_trend_3h: float,
    forecast_condition: str,
    precip_probability: int,
    wind_speed_kmh: float | None = None,
    wind_bearing: float | None = None,
) -> list[ShortTermForecastBlock]:
    """Build 2 short-term blocks strictly covering the next 24h (0-12h and 12-24h)."""
    blocks: list[ShortTermForecastBlock] = []
    base_hour = now_local.replace(minute=0, second=0, microsecond=0)
    for idx, (start_h, end_h) in enumerate(((0, 12), (12, 24))):
        target = base_hour + timedelta(hours=start_h if start_h > 0 else 1)
        sample_temps = [
            _estimate_diurnal_temp(
                current_temp_c,
                now_local,
                base_hour + timedelta(hours=h),
                pressure_trend_3h,
            )
            for h in range(start_h, end_h + 1, 3)
        ]
        high_t = max(sample_temps)
        low_t = min(sample_temps)
        mid_dt = base_hour + timedelta(hours=(start_h + end_h) // 2)
        is_day = 6 <= mid_dt.hour < 20
        est_pressure = round(
            max(920.0, min(1065.0, sea_level_pressure + pressure_trend_3h * (0.5 if idx == 0 else 0.8))),
            1,
        )
        cond = _condition_for_hour(forecast_condition, mid_dt, low_t)
        blocks.append(
            ShortTermForecastBlock(
                dt=target,
                condition=cond,
                temperature=high_t,
                templow=low_t,
                precipitation_probability=max(0, min(100, int(precip_probability))),
                pressure=est_pressure,
                humidity=round(current_humidity_pct, 0),
                wind_speed=round(wind_speed_kmh, 1) if wind_speed_kmh is not None else None,
                wind_bearing=round(wind_bearing, 0) if wind_bearing is not None else None,
                is_daytime=is_day,
            )
        )
    return blocks
