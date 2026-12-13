"""Pure parsing and deduplication logic for Tapo S200D/S200B trigger logs."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from .const import (
    EVENT_DOUBLE_CLICK,
    EVENT_ROTATE_CLOCKWISE,
    EVENT_ROTATE_COUNTERCLOCKWISE,
    EVENT_SINGLE_CLICK,
    RAW_DOUBLE_CLICK,
    RAW_ROTATION,
    RAW_SINGLE_CLICK,
)


@dataclass(frozen=True, slots=True)
class S200DEvent:
    """Normalized event emitted by a Tapo S200D/S200B device."""

    log_id: int
    event_id: str
    event_type: str
    raw_event: str
    timestamp: int
    rotate_deg: int = 0

    @property
    def abs_degrees(self) -> int:
        """Absolute rotation angle in degrees (0 for click events)."""
        return abs(self.rotate_deg)

    @property
    def direction(self) -> str:
        """Rotation direction ('clockwise', 'counterclockwise', or 'none')."""
        if self.event_type == EVENT_ROTATE_CLOCKWISE:
            return "clockwise"
        if self.event_type == EVENT_ROTATE_COUNTERCLOCKWISE:
            return "counterclockwise"
        return "none"

    def as_event_data(self) -> dict[str, Any]:
        """Return dictionary of attributes for HA EventEntity and event bus."""
        return {
            "log_id": self.log_id,
            "event_id": self.event_id,
            "raw_event": self.raw_event,
            "timestamp": self.timestamp,
            "rotate_deg": self.rotate_deg,
            "abs_degrees": self.abs_degrees,
            "direction": self.direction,
        }


def extract_trigger_logs(response: dict[str, Any]) -> tuple[int | None, list[dict[str, Any]]]:
    """Extract (start_id, logs) from a raw H100/H200 control_child response."""
    if not isinstance(response, dict):
        return None, []

    control = response.get("control_child", response)
    if not isinstance(control, dict):
        return None, []

    resp_data = control.get("responseData", control)
    if not isinstance(resp_data, dict):
        return None, []

    result = resp_data.get("result", resp_data)
    if not isinstance(result, dict):
        return None, []

    start_id = result.get("start_id")
    logs = result.get("logs")
    if not isinstance(logs, list):
        return (int(start_id) if isinstance(start_id, int) else None), []

    return (int(start_id) if isinstance(start_id, int) else None), logs


def parse_raw_log(entry: dict[str, Any]) -> S200DEvent | None:
    """Convert a single Tapo trigger log dictionary into a normalized S200DEvent."""
    if not isinstance(entry, dict):
        return None

    log_id = entry.get("id")
    raw_event = entry.get("event")
    if not isinstance(log_id, int) or not isinstance(raw_event, str):
        return None

    event_id = str(entry.get("eventId") or entry.get("event_id") or "")
    timestamp = int(entry.get("timestamp") or 0)
    params = entry.get("params") if isinstance(entry.get("params"), dict) else {}

    normalized = raw_event.strip()
    lower = normalized.lower()

    if normalized == RAW_SINGLE_CLICK or lower in ("singleclick", "single_click"):
        return S200DEvent(
            log_id=log_id,
            event_id=event_id,
            event_type=EVENT_SINGLE_CLICK,
            raw_event=raw_event,
            timestamp=timestamp,
            rotate_deg=0,
        )

    if normalized == RAW_DOUBLE_CLICK or lower in ("doubleclick", "double_click"):
        return S200DEvent(
            log_id=log_id,
            event_id=event_id,
            event_type=EVENT_DOUBLE_CLICK,
            raw_event=raw_event,
            timestamp=timestamp,
            rotate_deg=0,
        )

    if normalized == RAW_ROTATION or lower in (
        "rotation",
        "rotateclockwise",
        "rotate_clockwise",
        "rotateanticlockwise",
        "rotate_anticlockwise",
        "rotatecounterclockwise",
        "rotate_counterclockwise",
    ):
        raw_deg = params.get("rotate_deg", params.get("rotation_degrees", 0))
        try:
            rotate_deg = int(raw_deg)
        except (TypeError, ValueError):
            rotate_deg = 0

        if lower in ("rotateanticlockwise", "rotate_anticlockwise", "rotatecounterclockwise", "rotate_counterclockwise"):
            if rotate_deg > 0:
                rotate_deg = -rotate_deg
            event_type = EVENT_ROTATE_COUNTERCLOCKWISE
        elif lower in ("rotateclockwise", "rotate_clockwise"):
            if rotate_deg < 0:
                rotate_deg = abs(rotate_deg)
            event_type = EVENT_ROTATE_CLOCKWISE
        else:
            if rotate_deg < 0:
                event_type = EVENT_ROTATE_COUNTERCLOCKWISE
            elif rotate_deg > 0:
                event_type = EVENT_ROTATE_CLOCKWISE
            else:
                # Zero-degree rotation has no direction; skip noise
                return None

        return S200DEvent(
            log_id=log_id,
            event_id=event_id,
            event_type=event_type,
            raw_event=raw_event,
            timestamp=timestamp,
            rotate_deg=rotate_deg,
        )

    return None


class TriggerLogTracker:
    """Tracks per-device trigger log cursors to emit only new events in order."""

    def __init__(self) -> None:
        self._last_seen_id: dict[str, int] = {}

    def is_seeded(self, device_id: str) -> bool:
        """Return True if the cursor for device_id has been initialized."""
        return device_id in self._last_seen_id

    def last_seen_id(self, device_id: str) -> int | None:
        """Return the highest processed log ID for device_id, if seeded."""
        return self._last_seen_id.get(device_id)

    def process(
        self,
        device_id: str,
        logs: list[dict[str, Any]],
        start_id: int | None = None,
    ) -> list[S200DEvent]:
        """Process a batch of trigger logs and return only brand-new events in ascending order.

        On the first call for a given device_id, the tracker seeds its cursor to the
        highest log ID present and returns an empty list so historical events are not
        replayed on startup.
        """
        valid_ids = [
            entry["id"]
            for entry in logs
            if isinstance(entry, dict) and isinstance(entry.get("id"), int)
        ]
        max_id = max(valid_ids) if valid_ids else start_id

        # Initial seed: never replay historical logs
        if device_id not in self._last_seen_id:
            if max_id is not None:
                self._last_seen_id[device_id] = max_id
            else:
                self._last_seen_id[device_id] = 0
            return []

        if max_id is None:
            return []

        prev_id = self._last_seen_id[device_id]

        # Handle hub reset / ID wrap-around defensively without replaying old logs
        if max_id < prev_id and (prev_id - max_id) > 1000:
            self._last_seen_id[device_id] = max_id
            return []

        new_entries = [
            entry
            for entry in logs
            if isinstance(entry, dict)
            and isinstance(entry.get("id"), int)
            and entry["id"] > prev_id
        ]

        if not new_entries:
            return []

        # Chronological order (oldest new event -> newest)
        new_entries.sort(key=lambda e: e["id"])
        self._last_seen_id[device_id] = max(prev_id, max_id)

        events: list[S200DEvent] = []
        for entry in new_entries:
            parsed = parse_raw_log(entry)
            if parsed is not None:
                events.append(parsed)

        return events
