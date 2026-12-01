"""Weather entity for Simple Local Weather Forecast."""

from __future__ import annotations

from typing import Any

from homeassistant.components.weather import (
    Forecast,
    WeatherEntity,
    WeatherEntityFeature,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import UnitOfPressure, UnitOfSpeed, UnitOfTemperature
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .calculations import ShortTermForecastBlock
from .const import DOMAIN
from .coordinator import LocalWeatherCoordinator, LocalWeatherData


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up the local weather entity."""
    coordinator: LocalWeatherCoordinator = hass.data[DOMAIN][entry.entry_id]
    async_add_entities([SimpleLocalWeatherEntity(coordinator, entry)])


def _block_to_forecast(block: ShortTermForecastBlock) -> Forecast:
    item: Forecast = {
        "datetime": block.dt.isoformat(),
        "condition": block.condition,
        "native_temperature": block.temperature,
        "precipitation_probability": block.precipitation_probability,
        "native_pressure": block.pressure,
    }
    if block.templow is not None:
        item["native_templow"] = block.templow
    if block.humidity is not None:
        item["humidity"] = block.humidity
    if block.wind_speed is not None:
        item["native_wind_speed"] = block.wind_speed
    if block.wind_bearing is not None:
        item["wind_bearing"] = block.wind_bearing
    if block.is_daytime is not None:
        item["is_daytime"] = block.is_daytime
    return item


class SimpleLocalWeatherEntity(
    CoordinatorEntity[LocalWeatherCoordinator], WeatherEntity
):
    """Representation of a local weather station with short-term forecast."""

    _attr_has_entity_name = True
    _attr_name = None
    _attr_native_temperature_unit = UnitOfTemperature.CELSIUS
    _attr_native_pressure_unit = UnitOfPressure.HPA
    _attr_native_wind_speed_unit = UnitOfSpeed.KILOMETERS_PER_HOUR
    _attr_supported_features = (
        WeatherEntityFeature.FORECAST_HOURLY
        | WeatherEntityFeature.FORECAST_TWICE_DAILY
    )

    def __init__(
        self, coordinator: LocalWeatherCoordinator, entry: ConfigEntry
    ) -> None:
        super().__init__(coordinator)
        self._entry = entry
        self._attr_unique_id = f"{entry.entry_id}_weather"
        self._attr_attribution = "Calculated locally from Home Assistant sensors"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.entry_id)},
            name=entry.title,
            manufacturer="Simple Local Weather Forecast",
            model="Local Barometric Station",
            entry_type=DeviceEntryType.SERVICE,
        )

    @property
    def _weather_data(self) -> LocalWeatherData | None:
        return self.coordinator.data

    @property
    def available(self) -> bool:
        return super().available and self._weather_data is not None

    @property
    def condition(self) -> str | None:
        return self._weather_data.current_condition if self._weather_data else None

    @property
    def native_temperature(self) -> float | None:
        return self._weather_data.temperature_c if self._weather_data else None

    @property
    def native_apparent_temperature(self) -> float | None:
        return self._weather_data.apparent_temperature_c if self._weather_data else None

    @property
    def native_dew_point(self) -> float | None:
        return self._weather_data.dew_point_c if self._weather_data else None

    @property
    def humidity(self) -> float | None:
        return self._weather_data.humidity_pct if self._weather_data else None

    @property
    def native_pressure(self) -> float | None:
        return self._weather_data.sea_level_pressure_hpa if self._weather_data else None

    @property
    def native_wind_speed(self) -> float | None:
        return self._weather_data.wind_speed_kmh if self._weather_data else None

    @property
    def wind_bearing(self) -> float | None:
        return self._weather_data.wind_bearing if self._weather_data else None

    @property
    def uv_index(self) -> float | None:
        return self._weather_data.uv_index if self._weather_data else None

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        data = self._weather_data
        if data is None:
            return {}
        return {
            "active_engine": data.active_engine,
            "active_forecast": data.active_forecast_key,
            "zambretti_code": data.zambretti.letter,
            "zambretti_number": data.zambretti.number,
            "zambretti_forecast": data.zambretti.key,
            "sager_forecast": data.sager.key if data.sager else None,
            "sager_wind_shift": data.sager.wind_shift if data.sager else None,
            "station_pressure_hpa": data.station_pressure_hpa,
            "pressure_trend_3h_hpa": data.pressure_trend_3h,
            "pressure_trend_state": data.pressure_trend_state,
            "history_span_hours": data.history_span_hours,
            "wet_bulb_c": data.wet_bulb_c,
            "absolute_humidity_gm3": data.absolute_humidity_gm3,
            "cloud_base_m": data.cloud_base_m,
            "comfort_level": data.comfort_level,
            "storm_alert": data.storm_alert,
            "frost_risk": data.frost_risk,
            "fog_risk": data.fog_risk,
        }

    async def async_forecast_hourly(self) -> list[Forecast] | None:
        """Return short-term 3-hour interval forecast (strictly up to +12h)."""
        if self._weather_data is None:
            return None
        return [_block_to_forecast(b) for b in self._weather_data.hourly_forecast]

    async def async_forecast_twice_daily(self) -> list[Forecast] | None:
        """Return short-term 12-hour interval forecast (strictly up to +24h)."""
        if self._weather_data is None:
            return None
        return [_block_to_forecast(b) for b in self._weather_data.twice_daily_forecast]
