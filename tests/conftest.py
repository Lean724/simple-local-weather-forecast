"""Pytest configuration allowing pure-Python component modules to be tested without HA core."""

from __future__ import annotations

from pathlib import Path
import sys
import types

COMPONENT_DIR = (
    Path(__file__).resolve().parent.parent
    / "custom_components"
    / "simple_local_weather_forecast"
)

# Register a lightweight namespace package for pure-Python submodules so tests
# do not trigger Home Assistant core imports from __init__.py.
PKG_NAME = "slwf_pkg"
if PKG_NAME not in sys.modules:
    pkg = types.ModuleType(PKG_NAME)
    pkg.__path__ = [str(COMPONENT_DIR)]  # type: ignore[attr-defined]
    sys.modules[PKG_NAME] = pkg
