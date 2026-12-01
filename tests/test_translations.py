"""Tests verifying 100% translation key parity across strings.json and all 10 required languages."""

from __future__ import annotations

import json
from pathlib import Path

from slwf_pkg.const import COMFORT_LEVELS, TREND_STATES
from slwf_pkg.sager import SAGER_KEYS
from slwf_pkg.zambretti import ZAMBRETTI_KEYS

COMPONENT_DIR = (
    Path(__file__).resolve().parent.parent
    / "custom_components"
    / "simple_local_weather_forecast"
)
REQUIRED_LANGUAGES = [
    "en",
    "es",
    "zh-Hans",
    "de",
    "it",
    "fr",
    "pt",
    "ru",
    "pl",
    "nl",
]


def _collect_keys(obj: dict, prefix: str = "") -> list[str]:
    keys: list[str] = []
    for k, v in obj.items():
        path = f"{prefix}.{k}" if prefix else k
        if isinstance(v, dict):
            keys.extend(_collect_keys(v, path))
        else:
            keys.append(path)
    return sorted(keys)


def _get_nested(obj: dict, path: str) -> str:
    cur: object = obj
    for part in path.split("."):
        assert isinstance(cur, dict)
        cur = cur[part]
    assert isinstance(cur, str)
    return cur


def test_all_10_languages_exist_and_match_strings_json() -> None:
    strings_data = json.loads((COMPONENT_DIR / "strings.json").read_text(encoding="utf-8"))
    base_keys = _collect_keys(strings_data)

    for lang in REQUIRED_LANGUAGES:
        lang_file = COMPONENT_DIR / "translations" / f"{lang}.json"
        assert lang_file.exists(), f"Missing translation file: {lang_file}"
        data = json.loads(lang_file.read_text(encoding="utf-8"))
        assert _collect_keys(data) == base_keys, f"Key mismatch in {lang}.json"
        for key in base_keys:
            val = _get_nested(data, key)
            assert val.strip(), f"Empty translation value: {lang}.{key}"


def test_enum_states_covered_in_strings() -> None:
    strings_data = json.loads((COMPONENT_DIR / "strings.json").read_text(encoding="utf-8"))
    sensors = strings_data["entity"]["sensor"]

    assert set(sensors["zambretti_forecast"]["state"].keys()) == set(ZAMBRETTI_KEYS)
    assert set(sensors["sager_forecast"]["state"].keys()) == set(SAGER_KEYS)
    assert set(sensors["forecast"]["state"].keys()) == set(ZAMBRETTI_KEYS + SAGER_KEYS)
    assert set(sensors["pressure_trend_state"]["state"].keys()) == set(TREND_STATES)
    assert set(sensors["comfort_level"]["state"].keys()) == set(COMFORT_LEVELS)


def test_brand_assets_and_manifest_valid() -> None:
    manifest = json.loads((COMPONENT_DIR / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["domain"] == "simple_local_weather_forecast"
    assert manifest["config_flow"] is True
    assert manifest["iot_class"] == "calculated"
    assert (COMPONENT_DIR / "brand" / "icon.png").exists()
    assert (COMPONENT_DIR / "brand" / "icon@2x.png").exists()
