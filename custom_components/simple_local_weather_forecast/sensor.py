"""Sensor entities for Simple Local Weather Forecast."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import UnitOfLength, UnitOfPressure, UnitOfTemperature
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import COMFORT_LEVELS, DOMAIN, TREND_STATES
from .coordinator import LocalWeatherCoordinator, LocalWeatherData
from .sager import SAGER_KEYS
from .zambretti import ZAMBRETTI_KEYS

ALL_FORECAST_KEYS = list(dict.fromkeys(ZAMBRETTI_KEYS + SAGER_KEYS))


@dataclass(frozen=True, kw_only=True)
class LocalWeatherSensorDescription(SensorEntityDescription):
    """Describes a Simple Local Weather Forecast sensor."""

    value_fn: Callable[[LocalWeatherData], Any]
    attrs_fn: Callable[[LocalWeatherData], dict[str, Any]] | None = None


SENSORS: tuple[LocalWeatherSensorDescription, ...] = (
    LocalWeatherSensorDescription(
        key="forecast",
        translation_key="forecast",
        device_class=SensorDeviceClass.ENUM,
        options=ALL_FORECAST_KEYS,
        icon="mdi:weather-partly-cloudy",
        value_fn=lambda d: d.active_forecast_key,
        attrs_fn=lambda d: {
            "engine": d.active_engine,
            "condition": d.active_forecast_condition,
            "precipitation_probability": d.active_precipitation_probability,
        },
    ),
    LocalWeatherSensorDescription(
        key="zambretti_forecast",
        translation_key="zambretti_forecast",
        device_class=SensorDeviceClass.ENUM,
        options=ZAMBRETTI_KEYS,
        icon="mdi:gauge",
        value_fn=lambda d: d.zambretti.key,
        attrs_fn=lambda d: {
            "letter": d.zambretti.letter,
            "number": d.zambretti.number,
            "condition": d.zambretti.condition,
            "precipitation_probability": d.zambretti.precipitation_probability,
            "trend_bucket": d.zambretti.trend_bucket,
        },
    ),
    LocalWeatherSensorDescription(
        key="zambretti_code",
        translation_key="zambretti_code",
        icon="mdi:alpha-z-circle-outline",
        value_fn=lambda d: d.zambretti.letter,
        attrs_fn=lambda d: {"number": d.zambretti.number},
    ),
    LocalWeatherSensorDescription(
        key="sager_forecast",
        translation_key="sager_forecast",
        device_class=SensorDeviceClass.ENUM,
        options=SAGER_KEYS,
        icon="mdi:compass-outline",
        value_fn=lambda d: d.sager.key if d.sager else None,
        attrs_fn=lambda d: (
            {
                "condition": d.sager.condition,
                "precipitation_probability": d.sager.precipitation_probability,
                "wind_shift": d.sager.wind_shift,
                "score": d.sager.score,
            }
            if d.sager
            else {}
        ),
    ),
    LocalWeatherSensorDescription(
        key="sea_level_pressure",
        translation_key="sea_level_pressure",
        device_class=SensorDeviceClass.ATMOSPHERIC_PRESSURE,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfPressure.HPA,
        suggested_display_precision=1,
        value_fn=lambda d: d.sea_level_pressure_hpa,
        attrs_fn=lambda d: {"station_pressure_hpa": d.station_pressure_hpa},
    ),
    LocalWeatherSensorDescription(
        key="pressure_trend",
        translation_key="pressure_trend",
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement="hPa/3h",
        icon="mdi:trending-up",
        suggested_display_precision=2,
        value_fn=lambda d: d.pressure_trend_3h,
        attrs_fn=lambda d: {
            "trend_state": d.pressure_trend_state,
            "history_span_hours": d.history_span_hours,
        },
    ),
    LocalWeatherSensorDescription(
        key="pressure_trend_state",
        translation_key="pressure_trend_state",
        device_class=SensorDeviceClass.ENUM,
        options=TREND_STATES,
        icon="mdi:chart-line",
        value_fn=lambda d: d.pressure_trend_state,
    ),
    LocalWeatherSensorDescription(
        key="dew_point",
        translation_key="dew_point",
        device_class=SensorDeviceClass.TEMPERATURE,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        suggested_display_precision=1,
        icon="mdi:water-thermometer",
        value_fn=lambda d: d.dew_point_c,
    ),
    LocalWeatherSensorDescription(
        key="apparent_temperature",
        translation_key="apparent_temperature",
        device_class=SensorDeviceClass.TEMPERATURE,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        suggested_display_precision=1,
        icon="mdi:thermometer-lines",
        value_fn=lambda d: d.apparent_temperature_c,
    ),
    LocalWeatherSensorDescription(
        key="wet_bulb_temperature",
        translation_key="wet_bulb_temperature",
        device_class=SensorDeviceClass.TEMPERATURE,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        suggested_display_precision=1,
        icon="mdi:thermometer-water",
        value_fn=lambda d: d.wet_bulb_c,
    ),
    LocalWeatherSensorDescription(
        key="absolute_humidity",
        translation_key="absolute_humidity",
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement="g/m³",
        suggested_display_precision=1,
        icon="mdi:water-percent",
        value_fn=lambda d: d.absolute_humidity_gm3,
    ),
    LocalWeatherSensorDescription(
        key="cloud_base",
        translation_key="cloud_base",
        device_class=SensorDeviceClass.DISTANCE,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfLength.METERS,
        suggested_display_precision=0,
        icon="mdi:cloud-arrow-up",
        value_fn=lambda d: d.cloud_base_m,
    ),
    LocalWeatherSensorDescription(
        key="comfort_level",
        translation_key="comfort_level",
        device_class=SensorDeviceClass.ENUM,
        options=COMFORT_LEVELS,
        icon="mdi:emoticon-outline",
        value_fn=lambda d: d.comfort_level,
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up local weather sensor entities."""
    coordinator: LocalWeatherCoordinator = hass.data[DOMAIN][entry.entry_id]
    async_add_entities(
        SimpleLocalWeatherSensor(coordinator, entry, desc) for desc in SENSORS
    )


class SimpleLocalWeatherSensor(
    CoordinatorEntity[LocalWeatherCoordinator], SensorEntity
):
    """Sensor representing a derived local weather metric or forecast."""

    _attr_has_entity_name = True
    entity_description: LocalWeatherSensorDescription

    def __init__(
        self,
        coordinator: LocalWeatherCoordinator,
        entry: ConfigEntry,
        description: LocalWeatherSensorDescription,
    ) -> None:
        super().__init__(coordinator)
        self.entity_description = description
        self._attr_unique_id = f"{entry.entry_id}_{description.key}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.entry_id)},
            name=entry.title,
            manufacturer="Simple Local Weather Forecast",
            model="Local Barometric Station",
            entry_type=DeviceEntryType.SERVICE,
        )

    @property
    def available(self) -> bool:
        return super().available and self.coordinator.data is not None

    @property
    def native_value(self) -> Any:
        if self.coordinator.data is None:
            return None
        return self.entity_description.value_fn(self.coordinator.data)

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        if self.coordinator.data is None or self.entity_description.attrs_fn is None:
            return None
        return self.entity_description.attrs_fn(self.coordinator.data)
