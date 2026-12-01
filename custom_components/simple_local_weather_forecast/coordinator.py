"""DataUpdateCoordinator for Simple Local Weather Forecast."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import timedelta
import logging
import time
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import STATE_ON, STATE_UNAVAILABLE, STATE_UNKNOWN
from homeassistant.core import CALLBACK_TYPE, Event, HomeAssistant, callback
from homeassistant.helpers.event import async_track_state_change_event
from homeassistant.helpers.storage import Store
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator
from homeassistant.util import dt as dt_util

from .calculations import (
    ShortTermForecastBlock,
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
from .const import (
    CONF_ELEVATION,
    CONF_FORECAST_ENGINE,
    CONF_HUMIDITY_ENTITY,
    CONF_ILLUMINANCE_ENTITY,
    CONF_LUX_SUNNY_THRESHOLD,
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
    DEFAULT_PRESSURE_MAX,
    DEFAULT_PRESSURE_MIN,
    DEFAULT_PRESSURE_TYPE,
    DEFAULT_STORM_DROP_THRESHOLD,
    DOMAIN,
    ENGINE_AUTO,
    ENGINE_SAGER,
    ENGINE_ZAMBRETTI,
    PRESSURE_TYPE_ABSOLUTE,
    STORAGE_SAVE_INTERVAL_SECONDS,
    STORAGE_VERSION,
    UPDATE_INTERVAL_SECONDS,
)
from .history import PressureHistoryBuffer, async_hydrate_from_recorder
from .sager import SagerResult, calculate_sager
from .zambretti import ZambrettiResult, calculate_zambretti

_LOGGER = logging.getLogger(__name__)


@dataclass
class LocalWeatherData:
    """Computed local weather snapshot exposed to entities."""

    # Core measurements (normalized metric)
    temperature_c: float
    humidity_pct: float
    station_pressure_hpa: float
    sea_level_pressure_hpa: float
    pressure_trend_3h: float
    pressure_trend_state: str
    history_span_hours: float

    # Optional measurements
    wind_speed_kmh: float | None
    wind_bearing: float | None
    is_raining: bool | None
    rain_rate_mmh: float | None
    illuminance_lux: float | None
    uv_index: float | None

    # Derived indices
    dew_point_c: float
    wet_bulb_c: float
    apparent_temperature_c: float
    absolute_humidity_gm3: float
    cloud_base_m: float
    comfort_level: str

    # Alerts
    storm_alert: bool
    frost_risk: bool
    fog_risk: bool

    # Forecast models
    zambretti: ZambrettiResult
    sager: SagerResult | None
    active_engine: str
    active_forecast_key: str
    active_forecast_condition: str
    active_precipitation_probability: int

    # Weather entity state & strictly short-term forecasts (<= 24h)
    current_condition: str
    hourly_forecast: list[ShortTermForecastBlock]
    twice_daily_forecast: list[ShortTermForecastBlock]


def get_config_value(entry: ConfigEntry, key: str, default: Any = None) -> Any:
    """Resolve effective config value honoring explicit None in entry.options."""
    if key in entry.options:
        return entry.options[key]
    return entry.data.get(key, default)


class LocalWeatherCoordinator(DataUpdateCoordinator[LocalWeatherData | None]):
    """Coordinator that tracks local sensors and computes weather forecasts."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        super().__init__(
            hass,
            _LOGGER,
            name=f"{DOMAIN}_{entry.entry_id}",
            update_interval=timedelta(seconds=UPDATE_INTERVAL_SECONDS),
        )
        self.entry = entry
        self._buffer = PressureHistoryBuffer()
        self._store: Store[dict[str, Any]] = Store(
            hass, STORAGE_VERSION, f"{DOMAIN}.{entry.entry_id}.history"
        )
        self._last_save_ts: float = 0.0
        self._hydrated: bool = False
        self._unsub_listeners: list[CALLBACK_TYPE] = []

    def _tracked_entity_ids(self) -> list[str]:
        keys = (
            CONF_PRESSURE_ENTITY,
            CONF_TEMPERATURE_ENTITY,
            CONF_HUMIDITY_ENTITY,
            CONF_WIND_SPEED_ENTITY,
            CONF_WIND_BEARING_ENTITY,
            CONF_RAIN_ENTITY,
            CONF_ILLUMINANCE_ENTITY,
            CONF_UV_ENTITY,
        )
        entities: list[str] = []
        for k in keys:
            ent = get_config_value(self.entry, k)
            if ent:
                entities.append(ent)
        return entities

    async def async_start_listeners(self) -> None:
        """Subscribe to state changes of configured local sensors."""
        entity_ids = self._tracked_entity_ids()
        if not entity_ids:
            return

        @callback
        def _handle_state_change(_event: Event) -> None:
            self.hass.async_create_task(self.async_request_refresh())

        unsub = async_track_state_change_event(self.hass, entity_ids, _handle_state_change)
        self._unsub_listeners.append(unsub)

    async def async_shutdown_coordinator(self) -> None:
        """Unsubscribe listeners and persist history buffer."""
        while self._unsub_listeners:
            unsub = self._unsub_listeners.pop()
            unsub()
        await self._async_save_storage(force=True)

    def _effective_elevation(self) -> float:
        custom = get_config_value(self.entry, CONF_ELEVATION)
        if custom is not None and custom != "":
            try:
                return float(custom)
            except (TypeError, ValueError):
                pass
        return float(getattr(self.hass.config, "elevation", 0.0) or 0.0)

    def _is_northern_hemisphere(self) -> bool:
        lat = float(getattr(self.hass.config, "latitude", 0.0) or 0.0)
        return lat >= 0.0

    def _convert_pressure_to_sea_level(
        self, raw_value: float, unit: str | None, temp_c: float
    ) -> float:
        p_hpa = normalize_pressure_hpa(raw_value, unit)
        pressure_type = get_config_value(
            self.entry, CONF_PRESSURE_TYPE, DEFAULT_PRESSURE_TYPE
        )
        if pressure_type == PRESSURE_TYPE_ABSOLUTE:
            return sea_level_pressure_hpa(p_hpa, temp_c, self._effective_elevation())
        return round(p_hpa, 2)

    async def _async_hydrate_history(self, current_temp_c: float) -> None:
        """Load persisted history from Store and enrich with HA Recorder on first run."""
        if self._hydrated:
            return
        self._hydrated = True
        now_ts = time.time()

        # 1. Load local persistent backup
        try:
            stored = await self._store.async_load()
            if isinstance(stored, dict) and isinstance(stored.get("samples"), list):
                self._buffer.load_storage_list(stored["samples"], now_ts)
        except Exception as err:  # pragma: no cover
            _LOGGER.debug("Could not load persisted pressure history: %s", err)

        # 2. Enrich from HA Recorder
        pressure_entity = get_config_value(self.entry, CONF_PRESSURE_ENTITY)
        wind_bearing_entity = get_config_value(self.entry, CONF_WIND_BEARING_ENTITY)
        if pressure_entity:
            rec_samples = await async_hydrate_from_recorder(
                self.hass,
                pressure_entity,
                wind_bearing_entity,
                lambda val, unit: self._convert_pressure_to_sea_level(val, unit, current_temp_c),
                parse_wind_bearing,
            )
            if rec_samples:
                self._buffer.merge_samples(rec_samples, now_ts)

    async def _async_save_storage(self, force: bool = False) -> None:
        now_ts = time.time()
        if not force and (now_ts - self._last_save_ts) < STORAGE_SAVE_INTERVAL_SECONDS:
            return
        self._last_save_ts = now_ts
        try:
            await self._store.async_save({"samples": self._buffer.to_storage_list()})
        except Exception as err:  # pragma: no cover
            _LOGGER.debug("Could not save pressure history: %s", err)

    def _read_float_state(self, entity_id: str | None) -> tuple[float | None, str | None]:
        if not entity_id:
            return None, None
        st = self.hass.states.get(entity_id)
        if st is None or st.state in (STATE_UNKNOWN, STATE_UNAVAILABLE, "", None):
            return None, None
        try:
            val = float(st.state)
        except (TypeError, ValueError):
            return None, None
        unit = st.attributes.get("unit_of_measurement") if st.attributes else None
        return val, unit

    def _read_rain(self, entity_id: str | None) -> tuple[bool | None, float | None]:
        if not entity_id:
            return None, None
        st = self.hass.states.get(entity_id)
        if st is None or st.state in (STATE_UNKNOWN, STATE_UNAVAILABLE, "", None):
            return None, None
        if entity_id.startswith("binary_sensor."):
            return st.state == STATE_ON, None
        try:
            val = float(st.state)
            return val > 0.05, val
        except (TypeError, ValueError):
            return st.state.lower() in ("on", "true", "wet", "rain", "raining"), None

    def _read_sun_info(self) -> tuple[bool, float | None]:
        st = self.hass.states.get("sun.sun")
        if st is not None and st.state not in (STATE_UNKNOWN, STATE_UNAVAILABLE):
            elev = st.attributes.get("elevation") if st.attributes else None
            try:
                elev_f = float(elev) if elev is not None else None
            except (TypeError, ValueError):
                elev_f = None
            return st.state == "above_horizon", elev_f
        now_local = dt_util.now()
        return 6 <= now_local.hour < 20, None

    async def _async_update_data(self) -> LocalWeatherData | None:
        """Read local sensors and recompute all indices and short-term forecasts."""
        pressure_entity = get_config_value(self.entry, CONF_PRESSURE_ENTITY)
        temp_entity = get_config_value(self.entry, CONF_TEMPERATURE_ENTITY)
        hum_entity = get_config_value(self.entry, CONF_HUMIDITY_ENTITY)

        raw_p, p_unit = self._read_float_state(pressure_entity)
        raw_t, t_unit = self._read_float_state(temp_entity)
        raw_h, _ = self._read_float_state(hum_entity)

        if raw_p is None or raw_t is None or raw_h is None:
            _LOGGER.debug(
                "Waiting for required local sensors (pressure=%s, temp=%s, humidity=%s)",
                raw_p,
                raw_t,
                raw_h,
            )
            return self.data

        temp_c = round(normalize_temperature_c(raw_t, t_unit), 2)
        humidity_pct = round(max(0.0, min(100.0, raw_h)), 1)
        station_p_hpa = round(normalize_pressure_hpa(raw_p, p_unit), 2)
        slp_hpa = self._convert_pressure_to_sea_level(raw_p, p_unit, temp_c)

        await self._async_hydrate_history(temp_c)

        # Optional sensors
        raw_ws, ws_unit = self._read_float_state(
            get_config_value(self.entry, CONF_WIND_SPEED_ENTITY)
        )
        wind_speed_kmh = (
            round(normalize_wind_speed_kmh(raw_ws, ws_unit), 1)
            if raw_ws is not None
            else None
        )

        wb_entity = get_config_value(self.entry, CONF_WIND_BEARING_ENTITY)
        wind_bearing: float | None = None
        if wb_entity:
            wb_st = self.hass.states.get(wb_entity)
            if wb_st is not None:
                wind_bearing = parse_wind_bearing(wb_st.state)

        is_raining, rain_rate = self._read_rain(
            get_config_value(self.entry, CONF_RAIN_ENTITY)
        )
        lux_val, _ = self._read_float_state(
            get_config_value(self.entry, CONF_ILLUMINANCE_ENTITY)
        )
        uv_val, _ = self._read_float_state(get_config_value(self.entry, CONF_UV_ENTITY))

        # Update 3-hour history buffer
        now_ts = time.time()
        self._buffer.add_sample(now_ts, slp_hpa, wind_bearing)
        delta_3h, span_hours = self._buffer.pressure_delta_3h(now_ts, slp_hpa)
        trend_state = classify_pressure_trend(delta_3h)
        prev_wind_bearing = self._buffer.previous_wind_bearing(now_ts)
        await self._async_save_storage()

        # Derived atmospheric indices
        dp_c = dew_point_c(temp_c, humidity_pct)
        wb_c = wet_bulb_c(temp_c, humidity_pct)
        app_t = apparent_temperature_c(temp_c, humidity_pct, wind_speed_kmh)
        abs_hum = absolute_humidity_gm3(temp_c, humidity_pct)
        cb_m = cloud_base_m(temp_c, dp_c)
        comfort = classify_comfort_level(app_t)

        # Alerts
        storm_threshold = float(
            get_config_value(
                self.entry, CONF_STORM_DROP_THRESHOLD, DEFAULT_STORM_DROP_THRESHOLD
            )
            or DEFAULT_STORM_DROP_THRESHOLD
        )
        storm_alert = detect_storm_alert(delta_3h, storm_threshold)
        frost_risk = detect_frost_risk(temp_c, dp_c)
        fog_risk = detect_fog_risk(temp_c, dp_c, humidity_pct)

        # Forecast models
        now_local = dt_util.now()
        northern = self._is_northern_hemisphere()
        p_min = float(
            get_config_value(self.entry, CONF_PRESSURE_MIN, DEFAULT_PRESSURE_MIN)
            or DEFAULT_PRESSURE_MIN
        )
        p_max = float(
            get_config_value(self.entry, CONF_PRESSURE_MAX, DEFAULT_PRESSURE_MAX)
            or DEFAULT_PRESSURE_MAX
        )

        zambretti_res = calculate_zambretti(
            sea_level_pressure_hpa=slp_hpa,
            trend_state=trend_state,
            month=now_local.month,
            northern_hemisphere=northern,
            wind_bearing_deg=wind_bearing,
            pressure_min=p_min,
            pressure_max=p_max,
        )

        sager_res: SagerResult | None = None
        if wind_speed_kmh is not None and wind_bearing is not None:
            sager_res = calculate_sager(
                sea_level_pressure_hpa=slp_hpa,
                trend_state=trend_state,
                wind_speed_kmh=wind_speed_kmh,
                wind_bearing_deg=wind_bearing,
                previous_wind_bearing_deg=prev_wind_bearing,
                northern_hemisphere=northern,
            )

        # Engine selection
        preferred_engine = get_config_value(
            self.entry, CONF_FORECAST_ENGINE, DEFAULT_FORECAST_ENGINE
        )
        if preferred_engine == ENGINE_SAGER and sager_res is not None:
            active_engine = ENGINE_SAGER
        elif preferred_engine == ENGINE_AUTO and sager_res is not None:
            active_engine = ENGINE_SAGER
        else:
            active_engine = ENGINE_ZAMBRETTI

        if active_engine == ENGINE_SAGER and sager_res is not None:
            active_key = sager_res.key
            active_cond = sager_res.condition
            active_precip_prob = sager_res.precipitation_probability
        else:
            active_key = zambretti_res.key
            active_cond = zambretti_res.condition
            active_precip_prob = zambretti_res.precipitation_probability

        # Infer current condition
        is_daytime, sun_elev = self._read_sun_info()
        lux_threshold = float(
            get_config_value(
                self.entry, CONF_LUX_SUNNY_THRESHOLD, DEFAULT_LUX_SUNNY_THRESHOLD
            )
            or DEFAULT_LUX_SUNNY_THRESHOLD
        )
        current_condition = infer_current_condition(
            forecast_condition=active_cond,
            temperature_c=temp_c,
            humidity_pct=humidity_pct,
            dew_point_val_c=dp_c,
            is_daytime=is_daytime,
            sun_elevation=sun_elev,
            storm_alert=storm_alert,
            is_raining=is_raining,
            rain_rate_mmh=rain_rate,
            illuminance_lux=lux_val,
            uv_index=uv_val,
            lux_sunny_threshold=lux_threshold,
        )

        # Short-term forecasts strictly bounded to <= 24h
        hourly = build_short_term_hourly_forecast(
            now_local=now_local,
            current_temp_c=temp_c,
            current_humidity_pct=humidity_pct,
            sea_level_pressure=slp_hpa,
            pressure_trend_3h=delta_3h,
            forecast_condition=active_cond,
            precip_probability=active_precip_prob,
            wind_speed_kmh=wind_speed_kmh,
            wind_bearing=wind_bearing,
        )
        twice_daily = build_short_term_twice_daily_forecast(
            now_local=now_local,
            current_temp_c=temp_c,
            current_humidity_pct=humidity_pct,
            sea_level_pressure=slp_hpa,
            pressure_trend_3h=delta_3h,
            forecast_condition=active_cond,
            precip_probability=active_precip_prob,
            wind_speed_kmh=wind_speed_kmh,
            wind_bearing=wind_bearing,
        )

        return LocalWeatherData(
            temperature_c=temp_c,
            humidity_pct=humidity_pct,
            station_pressure_hpa=station_p_hpa,
            sea_level_pressure_hpa=slp_hpa,
            pressure_trend_3h=delta_3h,
            pressure_trend_state=trend_state,
            history_span_hours=span_hours,
            wind_speed_kmh=wind_speed_kmh,
            wind_bearing=wind_bearing,
            is_raining=is_raining,
            rain_rate_mmh=rain_rate,
            illuminance_lux=lux_val,
            uv_index=uv_val,
            dew_point_c=dp_c,
            wet_bulb_c=wb_c,
            apparent_temperature_c=app_t,
            absolute_humidity_gm3=abs_hum,
            cloud_base_m=cb_m,
            comfort_level=comfort,
            storm_alert=storm_alert,
            frost_risk=frost_risk,
            fog_risk=fog_risk,
            zambretti=zambretti_res,
            sager=sager_res,
            active_engine=active_engine,
            active_forecast_key=active_key,
            active_forecast_condition=active_cond,
            active_precipitation_probability=active_precip_prob,
            current_condition=current_condition,
            hourly_forecast=hourly,
            twice_daily_forecast=twice_daily,
        )
