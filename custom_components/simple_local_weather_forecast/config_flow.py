"""Config flow and Options flow for Simple Local Weather Forecast."""

from __future__ import annotations

from typing import Any

import voluptuous as vol

from homeassistant import config_entries
from homeassistant.core import callback
from homeassistant.data_entry_flow import FlowResult
from homeassistant.helpers import selector

from .const import (
    CONF_ELEVATION,
    CONF_FORECAST_ENGINE,
    CONF_HUMIDITY_ENTITY,
    CONF_ILLUMINANCE_ENTITY,
    CONF_LUX_SUNNY_THRESHOLD,
    CONF_NAME,
    CONF_PRESSURE_ENTITY,
    CONF_PRESSURE_MAX,
    CONF_PRESSURE_MIN,
    CONF_PRESSURE_TYPE,
    CONF_RAIN_ENTITY,
    CONF_STORM_DROP_THRESHOLD,
    CONF_TEMPERATURE_ENTITY,
    CONF_UV_ENTITY,
    CONF_WIND_BEARING_ENTITY,
    CONF_WIND_SPEED_ENTITY,
    DEFAULT_FORECAST_ENGINE,
    DEFAULT_LUX_SUNNY_THRESHOLD,
    DEFAULT_NAME,
    DEFAULT_PRESSURE_MAX,
    DEFAULT_PRESSURE_MIN,
    DEFAULT_PRESSURE_TYPE,
    DEFAULT_STORM_DROP_THRESHOLD,
    DOMAIN,
    FORECAST_ENGINES,
    PRESSURE_TYPES,
)
from .coordinator import get_config_value

OPTIONAL_ENTITY_KEYS = (
    CONF_WIND_SPEED_ENTITY,
    CONF_WIND_BEARING_ENTITY,
    CONF_RAIN_ENTITY,
    CONF_ILLUMINANCE_ENTITY,
    CONF_UV_ENTITY,
)


def _entity_selector(domains: list[str] | str, device_classes: list[str] | None = None) -> selector.EntitySelector:
    cfg: dict[str, Any] = {"domain": domains}
    if device_classes:
        cfg["device_class"] = device_classes
    return selector.EntitySelector(selector.EntitySelectorConfig(**cfg))


def _build_optional_entity_fields(current: dict[str, Any]) -> dict[Any, Any]:
    """Build clearable optional entity selector fields using suggested_value."""
    fields: dict[Any, Any] = {}
    specs: list[tuple[str, list[str] | str, list[str] | None]] = [
        (CONF_WIND_SPEED_ENTITY, "sensor", None),
        (CONF_WIND_BEARING_ENTITY, "sensor", None),
        (CONF_RAIN_ENTITY, ["binary_sensor", "sensor"], None),
        (CONF_ILLUMINANCE_ENTITY, "sensor", ["illuminance"]),
        (CONF_UV_ENTITY, "sensor", None),
    ]
    for key, domains, dev_classes in specs:
        val = current.get(key)
        desc = {"suggested_value": val} if val else None
        fields[vol.Optional(key, description=desc)] = _entity_selector(domains, dev_classes)
    return fields


class SimpleLocalWeatherConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    """Handle a config flow for Simple Local Weather Forecast."""

    VERSION = 1

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> FlowResult:
        """Handle the initial configuration step."""
        errors: dict[str, str] = {}

        if user_input is not None:
            name = (user_input.get(CONF_NAME) or DEFAULT_NAME).strip() or DEFAULT_NAME
            data: dict[str, Any] = {
                CONF_NAME: name,
                CONF_PRESSURE_ENTITY: user_input[CONF_PRESSURE_ENTITY],
                CONF_PRESSURE_TYPE: user_input.get(
                    CONF_PRESSURE_TYPE, DEFAULT_PRESSURE_TYPE
                ),
                CONF_TEMPERATURE_ENTITY: user_input[CONF_TEMPERATURE_ENTITY],
                CONF_HUMIDITY_ENTITY: user_input[CONF_HUMIDITY_ENTITY],
                CONF_FORECAST_ENGINE: user_input.get(
                    CONF_FORECAST_ENGINE, DEFAULT_FORECAST_ENGINE
                ),
            }
            for opt_key in OPTIONAL_ENTITY_KEYS:
                data[opt_key] = user_input.get(opt_key) or None

            return self.async_create_entry(title=name, data=data)

        schema_dict: dict[Any, Any] = {
            vol.Required(CONF_NAME, default=DEFAULT_NAME): selector.TextSelector(),
            vol.Required(CONF_PRESSURE_ENTITY): _entity_selector(
                "sensor", ["pressure", "atmospheric_pressure"]
            ),
            vol.Required(
                CONF_PRESSURE_TYPE, default=DEFAULT_PRESSURE_TYPE
            ): selector.SelectSelector(
                selector.SelectSelectorConfig(
                    options=PRESSURE_TYPES,
                    mode=selector.SelectSelectorMode.DROPDOWN,
                    translation_key="pressure_type",
                )
            ),
            vol.Required(CONF_TEMPERATURE_ENTITY): _entity_selector(
                "sensor", ["temperature"]
            ),
            vol.Required(CONF_HUMIDITY_ENTITY): _entity_selector(
                "sensor", ["humidity"]
            ),
            vol.Required(
                CONF_FORECAST_ENGINE, default=DEFAULT_FORECAST_ENGINE
            ): selector.SelectSelector(
                selector.SelectSelectorConfig(
                    options=FORECAST_ENGINES,
                    mode=selector.SelectSelectorMode.DROPDOWN,
                    translation_key="forecast_engine",
                )
            ),
        }
        schema_dict.update(_build_optional_entity_fields({}))

        return self.async_show_form(
            step_id="user",
            data_schema=vol.Schema(schema_dict),
            errors=errors,
        )

    @staticmethod
    @callback
    def async_get_options_flow(
        config_entry: config_entries.ConfigEntry,
    ) -> SimpleLocalWeatherOptionsFlow:
        """Get the options flow for this handler."""
        return SimpleLocalWeatherOptionsFlow(config_entry)


class SimpleLocalWeatherOptionsFlow(config_entries.OptionsFlow):
    """Handle options flow safely across HA 2024.1 - 2025.12+."""

    def __init__(self, config_entry: config_entries.ConfigEntry) -> None:
        if not hasattr(config_entries.OptionsFlow, "config_entry"):
            self.config_entry = config_entry
        self._entry = config_entry

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> FlowResult:
        """Manage the integration options and calibration."""
        entry = getattr(self, "config_entry", self._entry)
        errors: dict[str, str] = {}

        if user_input is not None:
            p_min = float(user_input.get(CONF_PRESSURE_MIN, DEFAULT_PRESSURE_MIN))
            p_max = float(user_input.get(CONF_PRESSURE_MAX, DEFAULT_PRESSURE_MAX))
            if p_max - p_min < 20.0:
                errors["base"] = "invalid_pressure_range"
            else:
                options: dict[str, Any] = {
                    CONF_PRESSURE_TYPE: user_input.get(
                        CONF_PRESSURE_TYPE, DEFAULT_PRESSURE_TYPE
                    ),
                    CONF_FORECAST_ENGINE: user_input.get(
                        CONF_FORECAST_ENGINE, DEFAULT_FORECAST_ENGINE
                    ),
                    CONF_PRESSURE_MIN: p_min,
                    CONF_PRESSURE_MAX: p_max,
                    CONF_LUX_SUNNY_THRESHOLD: float(
                        user_input.get(
                            CONF_LUX_SUNNY_THRESHOLD, DEFAULT_LUX_SUNNY_THRESHOLD
                        )
                    ),
                    CONF_STORM_DROP_THRESHOLD: float(
                        user_input.get(
                            CONF_STORM_DROP_THRESHOLD, DEFAULT_STORM_DROP_THRESHOLD
                        )
                    ),
                    CONF_ELEVATION: user_input.get(CONF_ELEVATION),
                }
                # Persist explicit None when optional entities are cleared
                for opt_key in OPTIONAL_ENTITY_KEYS:
                    options[opt_key] = user_input.get(opt_key) or None

                return self.async_create_entry(title="", data=options)

        current_opt_entities = {
            k: get_config_value(entry, k) for k in OPTIONAL_ENTITY_KEYS
        }
        current_elev = get_config_value(entry, CONF_ELEVATION)

        schema_dict: dict[Any, Any] = {
            vol.Required(
                CONF_PRESSURE_TYPE,
                default=get_config_value(
                    entry, CONF_PRESSURE_TYPE, DEFAULT_PRESSURE_TYPE
                ),
            ): selector.SelectSelector(
                selector.SelectSelectorConfig(
                    options=PRESSURE_TYPES,
                    mode=selector.SelectSelectorMode.DROPDOWN,
                    translation_key="pressure_type",
                )
            ),
            vol.Required(
                CONF_FORECAST_ENGINE,
                default=get_config_value(
                    entry, CONF_FORECAST_ENGINE, DEFAULT_FORECAST_ENGINE
                ),
            ): selector.SelectSelector(
                selector.SelectSelectorConfig(
                    options=FORECAST_ENGINES,
                    mode=selector.SelectSelectorMode.DROPDOWN,
                    translation_key="forecast_engine",
                )
            ),
        }
        schema_dict.update(_build_optional_entity_fields(current_opt_entities))

        elev_desc = {"suggested_value": current_elev} if current_elev is not None else None
        schema_dict.update(
            {
                vol.Optional(CONF_ELEVATION, description=elev_desc): selector.NumberSelector(
                    selector.NumberSelectorConfig(
                        min=-500,
                        max=6000,
                        step=1,
                        unit_of_measurement="m",
                        mode=selector.NumberSelectorMode.BOX,
                    )
                ),
                vol.Required(
                    CONF_PRESSURE_MIN,
                    default=get_config_value(
                        entry, CONF_PRESSURE_MIN, DEFAULT_PRESSURE_MIN
                    ),
                ): selector.NumberSelector(
                    selector.NumberSelectorConfig(
                        min=870,
                        max=1010,
                        step=1,
                        unit_of_measurement="hPa",
                        mode=selector.NumberSelectorMode.BOX,
                    )
                ),
                vol.Required(
                    CONF_PRESSURE_MAX,
                    default=get_config_value(
                        entry, CONF_PRESSURE_MAX, DEFAULT_PRESSURE_MAX
                    ),
                ): selector.NumberSelector(
                    selector.NumberSelectorConfig(
                        min=1010,
                        max=1085,
                        step=1,
                        unit_of_measurement="hPa",
                        mode=selector.NumberSelectorMode.BOX,
                    )
                ),
                vol.Required(
                    CONF_LUX_SUNNY_THRESHOLD,
                    default=get_config_value(
                        entry, CONF_LUX_SUNNY_THRESHOLD, DEFAULT_LUX_SUNNY_THRESHOLD
                    ),
                ): selector.NumberSelector(
                    selector.NumberSelectorConfig(
                        min=1000,
                        max=100000,
                        step=500,
                        unit_of_measurement="lx",
                        mode=selector.NumberSelectorMode.BOX,
                    )
                ),
                vol.Required(
                    CONF_STORM_DROP_THRESHOLD,
                    default=get_config_value(
                        entry, CONF_STORM_DROP_THRESHOLD, DEFAULT_STORM_DROP_THRESHOLD
                    ),
                ): selector.NumberSelector(
                    selector.NumberSelectorConfig(
                        min=1.0,
                        max=10.0,
                        step=0.5,
                        unit_of_measurement="hPa",
                        mode=selector.NumberSelectorMode.BOX,
                    )
                ),
            }
        )

        return self.async_show_form(
            step_id="init",
            data_schema=vol.Schema(schema_dict),
            errors=errors,
        )
