"""Barometric pressure and wind-bearing 3-hour history buffer with HA Recorder + Store support."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
import logging
from typing import Any

from .const import (
    HISTORY_RETENTION_SECONDS,
    HISTORY_WINDOW_SECONDS,
    MIN_TREND_SPAN_SECONDS,
)

_LOGGER = logging.getLogger(__name__)


@dataclass(frozen=True)
class HistorySample:
    """Single timestamped observation of sea-level pressure and optional wind bearing."""

    timestamp: float  # POSIX UTC seconds
    pressure_hpa: float
    wind_bearing: float | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "ts": self.timestamp,
            "p": self.pressure_hpa,
            "wb": self.wind_bearing,
        }

    @classmethod
    def from_dict(cls, raw: dict[str, Any]) -> HistorySample | None:
        try:
            ts = float(raw["ts"])
            p = float(raw["p"])
            wb = raw.get("wb")
            wb_val = float(wb) if wb is not None else None
            return cls(timestamp=ts, pressure_hpa=p, wind_bearing=wb_val)
        except (KeyError, TypeError, ValueError):
            return None


class PressureHistoryBuffer:
    """Pure-Python sliding window buffer for 3-hour pressure & wind trend."""

    def __init__(
        self,
        window_seconds: int = HISTORY_WINDOW_SECONDS,
        retention_seconds: int = HISTORY_RETENTION_SECONDS,
        min_span_seconds: int = MIN_TREND_SPAN_SECONDS,
    ) -> None:
        self._window_seconds = window_seconds
        self._retention_seconds = retention_seconds
        self._min_span_seconds = min_span_seconds
        self._samples: list[HistorySample] = []

    @property
    def samples(self) -> list[HistorySample]:
        """Return ordered samples."""
        return list(self._samples)

    def add_sample(
        self,
        timestamp: float,
        pressure_hpa: float,
        wind_bearing: float | None = None,
    ) -> None:
        """Add or merge a sample and prune entries older than retention window."""
        # Deduplicate samples within 60 seconds to avoid bloating storage
        if self._samples and abs(timestamp - self._samples[-1].timestamp) < 60.0:
            self._samples[-1] = HistorySample(
                timestamp=timestamp,
                pressure_hpa=round(pressure_hpa, 2),
                wind_bearing=wind_bearing if wind_bearing is not None else self._samples[-1].wind_bearing,
            )
        else:
            self._samples.append(
                HistorySample(
                    timestamp=timestamp,
                    pressure_hpa=round(pressure_hpa, 2),
                    wind_bearing=wind_bearing,
                )
            )
            self._samples.sort(key=lambda s: s.timestamp)

        self.prune(timestamp)

    def merge_samples(self, samples: list[HistorySample], now_ts: float) -> None:
        """Merge external samples (e.g. from Recorder or Store) sorted by timestamp."""
        combined = self._samples + samples
        combined.sort(key=lambda s: s.timestamp)

        deduped: list[HistorySample] = []
        for sample in combined:
            if sample.timestamp < now_ts - self._retention_seconds:
                continue
            if deduped and abs(sample.timestamp - deduped[-1].timestamp) < 60.0:
                # Keep the later one, preserving wind bearing if present
                wb = sample.wind_bearing if sample.wind_bearing is not None else deduped[-1].wind_bearing
                deduped[-1] = HistorySample(
                    timestamp=sample.timestamp,
                    pressure_hpa=round(sample.pressure_hpa, 2),
                    wind_bearing=wb,
                )
            else:
                deduped.append(sample)
        self._samples = deduped

    def prune(self, now_ts: float) -> None:
        """Drop samples older than retention window."""
        cutoff = now_ts - self._retention_seconds
        self._samples = [s for s in self._samples if s.timestamp >= cutoff]

    def pressure_delta_3h(self, now_ts: float, current_pressure_hpa: float) -> tuple[float, float]:
        """Return (delta_hpa_per_3h, span_hours).

        If at least 30 minutes of history exist, compares current pressure against
        the sample closest to (now - 3h). When span is between 30m and 3h, scales
        proportionally to a 3h rate (clamped conservatively). Below 30m returns 0.0.
        """
        if not self._samples:
            return 0.0, 0.0

        target_ts = now_ts - self._window_seconds
        # Pick the sample closest to now - 3h (that is at least min_span old if available)
        older = [s for s in self._samples if (now_ts - s.timestamp) >= self._min_span_seconds]
        if not older:
            oldest_span = max(0.0, (now_ts - self._samples[0].timestamp) / 3600.0)
            return 0.0, round(oldest_span, 2)

        ref = min(older, key=lambda s: abs(s.timestamp - target_ts))
        span_seconds = max(1.0, now_ts - ref.timestamp)
        raw_delta = current_pressure_hpa - ref.pressure_hpa

        if span_seconds >= self._window_seconds * 0.85:
            delta_3h = raw_delta
        else:
            # Extrapolate to 3h rate when still warming up (0.5h..2.55h)
            scale = min(3.0, self._window_seconds / span_seconds)
            delta_3h = raw_delta * scale

        return round(delta_3h, 2), round(span_seconds / 3600.0, 2)

    def previous_wind_bearing(self, now_ts: float) -> float | None:
        """Return the wind bearing sample closest to 3 hours ago (or oldest >= 30m)."""
        candidates = [
            s
            for s in self._samples
            if s.wind_bearing is not None and (now_ts - s.timestamp) >= self._min_span_seconds
        ]
        if not candidates:
            return None
        target_ts = now_ts - self._window_seconds
        ref = min(candidates, key=lambda s: abs(s.timestamp - target_ts))
        return ref.wind_bearing

    def to_storage_list(self) -> list[dict[str, Any]]:
        return [s.to_dict() for s in self._samples]

    def load_storage_list(self, items: list[dict[str, Any]], now_ts: float) -> None:
        parsed = [s for item in items if (s := HistorySample.from_dict(item)) is not None]
        self.merge_samples(parsed, now_ts)


async def async_hydrate_from_recorder(
    hass: Any,
    pressure_entity_id: str,
    wind_bearing_entity_id: str | None,
    pressure_converter: Any,
    wind_parser: Any,
) -> list[HistorySample]:
    """Read the last 3.5 hours of pressure/wind states from HA Recorder if available."""
    try:
        from homeassistant.components.recorder import get_instance
        from homeassistant.components.recorder.history import get_significant_states
    except ImportError:
        return []

    try:
        recorder = get_instance(hass)
    except Exception:  # pragma: no cover - recorder not loaded
        return []

    end_time = datetime.now(timezone.utc)
    start_time = end_time - timedelta(seconds=HISTORY_WINDOW_SECONDS + 1800)
    entity_ids = [pressure_entity_id]
    if wind_bearing_entity_id:
        entity_ids.append(wind_bearing_entity_id)

    try:
        states_map = await recorder.async_add_executor_job(
            get_significant_states,
            hass,
            start_time,
            end_time,
            entity_ids,
            None,
            True,
            True,
        )
    except Exception as err:  # pragma: no cover - recorder DB transient errors
        _LOGGER.debug("Recorder hydration skipped due to error: %s", err)
        return []

    if not states_map:
        return []

    # Build quick lookup for wind bearings by timestamp
    wind_points: list[tuple[float, float]] = []
    if wind_bearing_entity_id and wind_bearing_entity_id in states_map:
        for st in states_map[wind_bearing_entity_id]:
            wb = wind_parser(st.state)
            if wb is not None and st.last_updated is not None:
                wind_points.append((st.last_updated.timestamp(), wb))

    samples: list[HistorySample] = []
    for st in states_map.get(pressure_entity_id, []):
        if st.state in ("unknown", "unavailable", "", None):
            continue
        try:
            raw_val = float(st.state)
        except (TypeError, ValueError):
            continue
        unit = st.attributes.get("unit_of_measurement") if st.attributes else None
        p_hpa = pressure_converter(raw_val, unit)
        if p_hpa is None or st.last_updated is None:
            continue
        ts = st.last_updated.timestamp()

        # Match nearest wind bearing within 20 minutes
        matched_wb: float | None = None
        if wind_points:
            nearest = min(wind_points, key=lambda wp: abs(wp[0] - ts))
            if abs(nearest[0] - ts) <= 1200:
                matched_wb = nearest[1]

        samples.append(HistorySample(timestamp=ts, pressure_hpa=p_hpa, wind_bearing=matched_wb))

    return samples
