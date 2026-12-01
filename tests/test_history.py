"""Tests for 3-hour barometric and wind-bearing history buffer."""

from __future__ import annotations

import pytest

from slwf_pkg.history import PressureHistoryBuffer


def test_history_buffer_3h_trend_and_pruning() -> None:
    buf = PressureHistoryBuffer()
    t0 = 1_700_000_000.0
    buf.add_sample(t0 - 5 * 3600, 1025.0, 90.0)  # Will be pruned (> 4h)
    buf.add_sample(t0 - 3 * 3600, 1018.0, 180.0)
    buf.add_sample(t0 - 1 * 3600, 1015.0, 210.0)
    buf.add_sample(t0, 1013.0, 230.0)

    delta, span = buf.pressure_delta_3h(t0, 1013.0)
    assert delta == pytest.approx(-5.0, abs=0.05)
    assert span == pytest.approx(3.0, abs=0.05)
    assert buf.previous_wind_bearing(t0) == 180.0
    # Old 5h sample was pruned
    assert all((t0 - s.timestamp) <= 4 * 3600 for s in buf.samples)


def test_history_buffer_warmup_below_min_span() -> None:
    buf = PressureHistoryBuffer()
    t0 = 1_700_000_000.0
    buf.add_sample(t0 - 600, 1010.0)  # Only 10 min ago
    buf.add_sample(t0, 1015.0)
    delta, _ = buf.pressure_delta_3h(t0, 1015.0)
    assert delta == 0.0


def test_history_buffer_storage_roundtrip() -> None:
    buf = PressureHistoryBuffer()
    t0 = 1_700_000_000.0
    buf.add_sample(t0 - 3600, 1012.0, 45.0)
    buf.add_sample(t0, 1014.0, 60.0)

    serialized = buf.to_storage_list()
    buf2 = PressureHistoryBuffer()
    buf2.load_storage_list(serialized, t0)
    assert len(buf2.samples) == 2
    assert buf2.samples[0].wind_bearing == 45.0
