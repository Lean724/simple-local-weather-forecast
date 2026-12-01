# Simple Local Weather Forecast

[![HACS Custom](https://img.shields.io/badge/HACS-Custom-41BDF5.svg)](https://hacs.xyz/)
[![Validate](https://github.com/Lean724/simple-local-weather-forecast/actions/workflows/validate.yaml/badge.svg)](https://github.com/Lean724/simple-local-weather-forecast/actions/workflows/validate.yaml)

**Simple Local Weather Forecast** is a 100% local, offline Home Assistant custom integration that turns your own environmental sensors (ESPHome, Zigbee, BME280/BMP280, personal weather stations, etc.) into a full `weather.*` entity plus detailed atmospheric sensors and local hazard alerts — with zero cloud dependencies.

## Features

- **100% Local & Offline (`iot_class: calculated`)**: No API keys, no rate limits, no internet required.
- **Full `weather.*` Entity**: Works with standard Home Assistant Weather Forecast cards and custom weather cards.
- **Honest Short-Term Forecast Horizon (6–24 h)**:
  - Exposes `hourly` (3-hour steps up to +12 h) and `twice_daily` (0–12 h and 12–24 h).
  - Intentionally does **not** fabricate multi-day forecasts beyond the physical validity of local barometric models.
- **Dual Forecast Engines**:
  - **Zambretti Forecaster** (26 canonical states, Northern & Southern Hemisphere support, seasonal adjustment, configurable pressure range, optional wind-direction correction).
  - **Sager Weathercaster** (automatically activates when wind speed & wind bearing sensors are configured, combining pressure, 3-hour tendency, wind sector, veering/backing shift, and wind speed).
  - Choose **Automatic** (Sager when wind is available, Zambretti otherwise) or force either model in Options.
- **Absolute or Relative Pressure Support**:
  - Supports both station (absolute) pressure — automatically reduced to sea level (QFF) using Home Assistant's elevation or a custom elevation — and already sea-level-corrected (relative) pressure.
- **Restart-Resilient 3-Hour Barometric Trend**:
  - Hydrates the 3-hour sliding window from Home Assistant's **Recorder** on startup and maintains a persistent local backup (`Store`).
- **Graceful Degradation with Optional Sensors**:
  - Required: Pressure, Temperature, Humidity.
  - Optional: Wind Speed, Wind Bearing (degrees or cardinal), Rain (`binary_sensor` or numeric `mm/h`), Illuminance (`lx`), UV Index.
- **Derived Atmospheric Sensors & Local Alerts**:
  - Sea-level pressure (`hPa`), 3-hour barometric trend (`hPa/3h` and 5-level enum), Dew Point (`°C`), Apparent Temperature (`°C`), Wet-Bulb Temperature (`°C`), Absolute Humidity (`g/m³`), Estimated Cloud Base / LCL (`m`), and Thermal Comfort Level.
  - Binary alerts: **Storm Alert** (rapid pressure drop), **Frost Risk**, and **Fog Risk**.
- **10 Languages Included**: English (`en`), Spanish (`es`), Simplified Chinese (`zh-Hans`), German (`de`), Italian (`it`), French (`fr`), Portuguese (`pt`), Russian (`ru`), Polish (`pl`), and Dutch (`nl`).

## Installation

### HACS (Recommended)

1. Open **HACS** in Home Assistant.
2. Open the menu (three dots in the top-right corner) and select **Custom repositories**.
3. Add `https://github.com/Lean724/simple-local-weather-forecast` with category **Integration**.
4. Search for **Simple Local Weather Forecast** and install it.
5. Restart Home Assistant.

### Manual Installation

Copy `custom_components/simple_local_weather_forecast` into your Home Assistant `config/custom_components/` directory and restart Home Assistant.

## Configuration

1. Go to **Settings → Devices & Services → Add Integration**.
2. Search for **Simple Local Weather Forecast**.
3. Select your local **Pressure**, **Temperature**, and **Humidity** sensors, choose whether your pressure sensor reports **Absolute (station)** or **Relative (sea level)** pressure, and optionally add Wind, Rain, Illuminance, and UV sensors.
4. You can add multiple independent stations (e.g., *Backyard*, *Cabin*) and fine-tune calibration parameters (elevation override, local min/max pressure range for Zambretti, sunny lux threshold, and storm drop threshold) anytime via **Configure**.

## Entities Created

| Platform | Entity | Description |
|---|---|---|
| `weather` | `<Station Name>` | Main weather entity with inferred current condition and short-term forecast (`<= 24 h`). |
| `sensor` | `Forecast` | Active short-term forecast from the selected engine (Auto / Sager / Zambretti). |
| `sensor` | `Zambretti Forecast` | Canonical Zambretti text state (26 levels). |
| `sensor` | `Zambretti Code` | Canonical Zambretti letter (`A`–`Z`). |
| `sensor` | `Sager Forecast` | Sager Weathercaster state (available when wind speed & bearing are configured). |
| `sensor` | `Sea-Level Pressure` | Reduced sea-level pressure (QFF) in `hPa`. |
| `sensor` | `Pressure Trend` | 3-hour barometric change in `hPa/3h`. |
| `sensor` | `Pressure Trend State` | `rising_rapidly`, `rising`, `steady`, `falling`, or `falling_rapidly`. |
| `sensor` | `Dew Point` | Magnus-Tetens dew point (`°C`). |
| `sensor` | `Apparent Temperature` | Steadman apparent temperature (`°C`). |
| `sensor` | `Wet-Bulb Temperature` | Stull wet-bulb temperature (`°C`). |
| `sensor` | `Absolute Humidity` | Water vapor mass density (`g/m³`). |
| `sensor` | `Estimated Cloud Base` | Lifting Condensation Level (`m`). |
| `sensor` | `Thermal Comfort` | 7-level comfort classification (`freezing` to `extreme_heat`). |
| `binary_sensor` | `Storm Alert` | Triggers on rapid barometric drop (default `>= 3.0 hPa / 3 h`). |
| `binary_sensor` | `Frost Risk` | Triggers when freezing / frost conditions are met locally. |
| `binary_sensor` | `Fog Risk` | Triggers when dew-point spread is narrow and humidity is high. |

## License

MIT License — see [LICENSE](LICENSE).
