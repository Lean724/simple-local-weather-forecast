"""Binary sensor alert entities for Simple Local Weather Forecast."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
    BinarySensorEntityDescription,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN
from .coordinator import LocalWeatherCoordinator, LocalWeatherData


@dataclass(frozen=True, kw_only=True)
class LocalWeatherBinarySensorDescription(BinarySensorEntityDescription):
    """Describes a local weather risk alert binary sensor."""

    value_fn: Callable[[LocalWeatherData], bool]


BINARY_SENSORS: tuple[LocalWeatherBinarySensorDescription, ...] = (
    LocalWeatherBinarySensorDescription(
        key="storm_alert",
        translation_key="storm_alert",
        device_class=BinarySensorDeviceClass.SAFETY,
        icon="mdi:weather-lightning-rainy",
        value_fn=lambda d: d.storm_alert,
    ),
    LocalWeatherBinarySensorDescription(
        key="frost_risk",
        translation_key="frost_risk",
        device_class=BinarySensorDeviceClass.COLD,
        icon="mdi:snowflake-alert",
        value_fn=lambda d: d.frost_risk,
    ),
    LocalWeatherBinarySensorDescription(
        key="fog_risk",
        translation_key="fog_risk",
        device_class=BinarySensorDeviceClass.MOISTURE,
        icon="mdi:weather-fog",
        value_fn=lambda d: d.fog_risk,
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up binary sensor alert entities."""
    coordinator: LocalWeatherCoordinator = hass.data[DOMAIN][entry.entry_id]
    async_add_entities(
        SimpleLocalWeatherBinarySensor(coordinator, entry, desc)
        for desc in BINARY_SENSORS
    )


class SimpleLocalWeatherBinarySensor(
    CoordinatorEntity[LocalWeatherCoordinator], BinarySensorEntity
):
    """Binary sensor representing a local weather hazard alert."""

    _attr_has_entity_name = True
    entity_description: LocalWeatherBinarySensorDescription

    def __init__(
        self,
        coordinator: LocalWeatherCoordinator,
        entry: ConfigEntry,
        description: LocalWeatherBinarySensorDescription,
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
    def is_on(self) -> bool | None:
        if self.coordinator.data is None:
            return None
        return self.entity_description.value_fn(self.coordinator.data)
