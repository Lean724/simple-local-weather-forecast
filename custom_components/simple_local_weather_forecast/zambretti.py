"""Zambretti Forecaster (Negretti & Zambra) pure-Python implementation.

Supports both Northern and Southern hemispheres, seasonal adjustment,
configurable local pressure range, and optional wind-direction correction.
"""

from __future__ import annotations

from dataclasses import dataclass

from .const import (
    DEFAULT_PRESSURE_MAX,
    DEFAULT_PRESSURE_MIN,
    TREND_FALLING,
    TREND_FALLING_RAPIDLY,
    TREND_RISING,
    TREND_RISING_RAPIDLY,
    TREND_STEADY,
)

# 26 canonical Zambretti forecast states (1..26 -> A..Z)
# Tuple: (letter, translation_key, ha_condition, precipitation_probability)
ZAMBRETTI_TABLE: dict[int, tuple[str, str, str, int]] = {
    1: ("A", "settled_fine", "sunny", 5),
    2: ("B", "fine_weather", "sunny", 10),
    3: ("C", "becoming_fine", "partlycloudy", 15),
    4: ("D", "fine_becoming_less_settled", "partlycloudy", 25),
    5: ("E", "fine_possible_showers", "partlycloudy", 35),
    6: ("F", "fairly_fine_improving", "partlycloudy", 20),
    7: ("G", "fairly_fine_possible_showers_early", "partlycloudy", 35),
    8: ("H", "fairly_fine_showers_later", "rainy", 50),
    9: ("I", "showery_early_improving", "partlycloudy", 40),
    10: ("J", "changeable_mending", "partlycloudy", 45),
    11: ("K", "fairly_fine_showers_likely", "rainy", 55),
    12: ("L", "rather_unsettled_clearing_later", "cloudy", 50),
    13: ("M", "unsettled_probably_improving", "cloudy", 55),
    14: ("N", "showery_bright_intervals", "rainy", 60),
    15: ("O", "showery_becoming_more_unsettled", "rainy", 65),
    16: ("P", "changeable_some_rain", "rainy", 65),
    17: ("Q", "unsettled_short_fine_intervals", "rainy", 70),
    18: ("R", "unsettled_rain_later", "rainy", 75),
    19: ("S", "unsettled_some_rain", "rainy", 75),
    20: ("T", "mostly_very_unsettled", "rainy", 80),
    21: ("U", "occasional_rain_worsening", "rainy", 80),
    22: ("V", "rain_at_times_very_unsettled", "rainy", 85),
    23: ("W", "rain_at_frequent_intervals", "pouring", 90),
    24: ("X", "very_unsettled_rain", "pouring", 90),
    25: ("Y", "stormy_may_improve", "lightning-rainy", 95),
    26: ("Z", "stormy_much_rain", "lightning-rainy", 95),
}

ZAMBRETTI_KEYS: list[str] = [entry[1] for entry in ZAMBRETTI_TABLE.values()]

# Official lookup arrays indexed by Z offset (clamped)
_FALLING_NUMBERS = [1, 2, 4, 8, 15, 18, 21, 22, 24, 26]
_STEADY_NUMBERS = [1, 2, 5, 11, 14, 16, 19, 23, 24, 26]
_RISING_NUMBERS = [1, 2, 3, 6, 7, 9, 10, 12, 13, 17, 20, 25, 26]


@dataclass(frozen=True)
class ZambrettiResult:
    """Result of a Zambretti forecast calculation."""

    number: int
    letter: str
    key: str
    condition: str
    precipitation_probability: int
    trend_bucket: str


def _is_summer(month: int, northern_hemisphere: bool) -> bool:
    """Return True if month is in the warm/summer half of the year."""
    north_summer = 4 <= month <= 9
    return north_summer if northern_hemisphere else not north_summer


def _wind_pressure_correction_hpa(
    wind_bearing_deg: float | None,
    northern_hemisphere: bool,
    pressure_range: float,
) -> float:
    """Apply Negretti & Zambra wind-direction adjustment (in hPa).

    In the Northern Hemisphere, northerly winds generally correlate with drier/higher
    effective pressure conditions (+), while southerly winds correlate with wetter (-).
    In the Southern Hemisphere, the meridian effect is reversed.
    """
    if wind_bearing_deg is None:
        return 0.0
    bearing = wind_bearing_deg % 360.0
    # cos(0°) = +1 (North), cos(180°) = -1 (South)
    import math

    meridian = math.cos(math.radians(bearing))
    if not northern_hemisphere:
        meridian = -meridian
    # Classic adjustment is up to ±5–6% of the pressure range (~±5 hPa)
    return meridian * (pressure_range * 0.05)


def calculate_zambretti(
    sea_level_pressure_hpa: float,
    trend_state: str,
    month: int,
    northern_hemisphere: bool = True,
    wind_bearing_deg: float | None = None,
    pressure_min: float = DEFAULT_PRESSURE_MIN,
    pressure_max: float = DEFAULT_PRESSURE_MAX,
) -> ZambrettiResult:
    """Calculate the Zambretti forecast from sea-level pressure and 3h tendency."""
    p_min = min(pressure_min, pressure_max - 10.0)
    p_max = max(pressure_max, p_min + 10.0)
    p_range = p_max - p_min

    # Apply optional wind direction adjustment
    adjusted_p = sea_level_pressure_hpa + _wind_pressure_correction_hpa(
        wind_bearing_deg, northern_hemisphere, p_range
    )

    # Normalize pressure into [0.0, 1.0] where 0 = highest pressure (fine), 1 = lowest (stormy)
    clamped_p = max(p_min, min(p_max, adjusted_p))
    normalized = (p_max - clamped_p) / p_range

    summer = _is_summer(month, northern_hemisphere)

    if trend_state in (TREND_FALLING, TREND_FALLING_RAPIDLY):
        bucket = TREND_FALLING
        table = _FALLING_NUMBERS
        idx = int(round(normalized * (len(table) - 1)))
        # Winter makes falling pressure slightly more severe (+1 step)
        if not summer:
            idx += 1
        if trend_state == TREND_FALLING_RAPIDLY:
            idx += 1
    elif trend_state in (TREND_RISING, TREND_RISING_RAPIDLY):
        bucket = TREND_RISING
        table = _RISING_NUMBERS
        idx = int(round(normalized * (len(table) - 1)))
        # Summer makes rising pressure slightly finer (-1 step)
        if summer:
            idx -= 1
        if trend_state == TREND_RISING_RAPIDLY:
            idx -= 1
    else:
        bucket = TREND_STEADY
        table = _STEADY_NUMBERS
        idx = int(round(normalized * (len(table) - 1)))

    idx = max(0, min(len(table) - 1, idx))
    z_num = table[idx]
    letter, key, condition, precip_prob = ZAMBRETTI_TABLE[z_num]

    return ZambrettiResult(
        number=z_num,
        letter=letter,
        key=key,
        condition=condition,
        precipitation_probability=precip_prob,
        trend_bucket=bucket,
    )
