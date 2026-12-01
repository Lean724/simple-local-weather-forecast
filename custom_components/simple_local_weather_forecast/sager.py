"""Sager Weathercaster pure-Python implementation.

Uses sea-level pressure, 3-hour barometric tendency, wind direction,
wind-direction shift (veering/backing/steady), and wind speed to produce
a short-term local forecast (6-24h).
"""

from __future__ import annotations

from dataclasses import dataclass

from .const import (
    TREND_FALLING,
    TREND_FALLING_RAPIDLY,
    TREND_RISING,
    TREND_RISING_RAPIDLY,
    TREND_STEADY,
)

# Canonical Sager forecast categories (ordered from fairest to stormiest)
# Tuple: (code, translation_key, ha_condition, precipitation_probability)
SAGER_FORECASTS: dict[str, tuple[str, str, int]] = {
    "fair_cool": ("fair_cool", "sunny", 5),
    "fair_warm": ("fair_warm", "sunny", 10),
    "fair_improving": ("fair_improving", "partlycloudy", 15),
    "fair_becoming_warmer": ("fair_becoming_warmer", "partlycloudy", 20),
    "fair_clouds_increasing": ("fair_clouds_increasing", "partlycloudy", 30),
    "cloudy_cool": ("cloudy_cool", "cloudy", 35),
    "unsettled_clearing": ("unsettled_clearing", "partlycloudy", 40),
    "unsettled_showers": ("unsettled_showers", "rainy", 60),
    "rain_likely": ("rain_likely", "rainy", 75),
    "rain_and_wind": ("rain_and_wind", "pouring", 85),
    "storm_approaching": ("storm_approaching", "lightning-rainy", 95),
    "gale_storm": ("gale_storm", "lightning-rainy", 95),
}

SAGER_KEYS: list[str] = list(SAGER_FORECASTS.keys())


@dataclass(frozen=True)
class SagerResult:
    """Result of a Sager Weathercaster calculation."""

    key: str
    condition: str
    precipitation_probability: int
    wind_shift: str  # "veering", "backing", "steady"
    score: int


def classify_wind_shift(
    previous_bearing_deg: float | None,
    current_bearing_deg: float | None,
    northern_hemisphere: bool = True,
) -> str:
    """Determine if wind is veering (favorable/clockwise in NH) or backing.

    Returns 'veering', 'backing', or 'steady'.
    """
    if previous_bearing_deg is None or current_bearing_deg is None:
        return "steady"

    # Shortest signed angular difference in (-180, +180]
    diff = (current_bearing_deg - previous_bearing_deg + 180.0) % 360.0 - 180.0
    if abs(diff) < 22.5:
        return "steady"

    # Clockwise rotation (+) is veering in NH and backing in SH
    is_clockwise = diff > 0
    if northern_hemisphere:
        return "veering" if is_clockwise else "backing"
    return "backing" if is_clockwise else "veering"


def _wind_sector_wetness(bearing_deg: float, northern_hemisphere: bool) -> int:
    """Estimate synoptic wetness bias (-2 dry .. +2 wet) from wind quadrant.

    In mid-latitudes:
      - NH: S/SW/SE/E bring warmer/moister air (+); N/NW/W bring drier/cooler air (-).
      - SH: N/NW/NE/E bring warmer/moister air (+); S/SW/SE bring drier/cooler air (-).
    """
    b = bearing_deg % 360.0
    if northern_hemisphere:
        if 135.0 <= b <= 247.5:  # SE to WSW
            return 2
        if 67.5 <= b < 135.0:  # E to SE
            return 1
        if 292.5 <= b or b <= 45.0:  # WNW to NE
            return -2
        return 0
    # Southern Hemisphere mirrored north/south
    if b <= 67.5 or b >= 292.5:  # WNW through N to ENE
        return 2
    if 67.5 < b <= 112.5:  # E
        return 1
    if 157.5 <= b <= 247.5:  # SSE through S to WSW
        return -2
    return 0


def calculate_sager(
    sea_level_pressure_hpa: float,
    trend_state: str,
    wind_speed_kmh: float,
    wind_bearing_deg: float,
    previous_wind_bearing_deg: float | None = None,
    northern_hemisphere: bool = True,
) -> SagerResult:
    """Calculate short-term forecast using Sager Weathercaster principles.

    Combines 5 synoptic factors into a composite instability score:
      1. Sea-level pressure level (0..6)
      2. 3-hour barometric tendency (-3..+4)
      3. Wind direction sector (-2..+2)
      4. Wind direction shift: veering (-1) vs backing (+1)
      5. Wind speed / Beaufort strength (0..3)
    """
    # 1. Pressure score
    if sea_level_pressure_hpa >= 1025.0:
        p_score = 0
    elif sea_level_pressure_hpa >= 1018.0:
        p_score = 1
    elif sea_level_pressure_hpa >= 1012.0:
        p_score = 2
    elif sea_level_pressure_hpa >= 1005.0:
        p_score = 3
    elif sea_level_pressure_hpa >= 998.0:
        p_score = 4
    elif sea_level_pressure_hpa >= 990.0:
        p_score = 5
    else:
        p_score = 6

    # 2. Barometric tendency score
    trend_scores = {
        TREND_RISING_RAPIDLY: -3,
        TREND_RISING: -2,
        TREND_STEADY: 0,
        TREND_FALLING: 2,
        TREND_FALLING_RAPIDLY: 4,
    }
    t_score = trend_scores.get(trend_state, 0)

    # 3. Wind sector wetness
    sector_score = _wind_sector_wetness(wind_bearing_deg, northern_hemisphere)

    # 4. Wind shift (veering vs backing)
    wind_shift = classify_wind_shift(
        previous_wind_bearing_deg, wind_bearing_deg, northern_hemisphere
    )
    shift_score = -1 if wind_shift == "veering" else (1 if wind_shift == "backing" else 0)

    # 5. Wind speed (Beaufort influence)
    if wind_speed_kmh >= 50.0:  # Beaufort 7+ (near gale / gale)
        w_score = 3
    elif wind_speed_kmh >= 30.0:  # Beaufort 5-6 (fresh/strong breeze)
        w_score = 2
    elif wind_speed_kmh >= 15.0:  # Beaufort 3-4 (gentle/moderate breeze)
        w_score = 1
    else:
        w_score = 0

    total = p_score + t_score + sector_score + shift_score + w_score

    # Map composite score + strong wind/rapid drop overrides to Sager forecast key
    if total >= 11 or (wind_speed_kmh >= 55.0 and trend_state == TREND_FALLING_RAPIDLY):
        key = "gale_storm"
    elif total >= 9 or (trend_state == TREND_FALLING_RAPIDLY and sea_level_pressure_hpa < 1008.0):
        key = "storm_approaching"
    elif total >= 7:
        key = "rain_and_wind" if wind_speed_kmh >= 25.0 else "rain_likely"
    elif total >= 5:
        key = "rain_likely" if trend_state in (TREND_FALLING, TREND_FALLING_RAPIDLY) else "unsettled_showers"
    elif total >= 3:
        key = "unsettled_clearing" if trend_state in (TREND_RISING, TREND_RISING_RAPIDLY) else "unsettled_showers"
    elif total >= 2:
        key = "cloudy_cool" if sector_score < 0 else "fair_clouds_increasing"
    elif total >= 1:
        key = "fair_improving" if trend_state in (TREND_RISING, TREND_RISING_RAPIDLY) else "fair_becoming_warmer"
    elif total >= -1:
        key = "fair_warm" if sector_score >= 0 else "fair_cool"
    else:
        key = "fair_cool"

    _, condition, precip_prob = SAGER_FORECASTS[key]
    return SagerResult(
        key=key,
        condition=condition,
        precipitation_probability=precip_prob,
        wind_shift=wind_shift,
        score=total,
    )
