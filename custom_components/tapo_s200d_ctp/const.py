"""Constants for the TP-Link Tapo S200D Button (CTP) integration."""

from __future__ import annotations

DOMAIN = "tapo_s200d_ctp"
MANUFACTURER = "TP-Link"

# Config / options keys
CONF_HOST = "host"
CONF_USERNAME = "username"
CONF_PASSWORD = "password"
CONF_POLL_INTERVAL = "poll_interval"
CONF_METADATA_INTERVAL = "metadata_interval"
CONF_PAGE_SIZE = "page_size"

# Defaults & bounds
DEFAULT_POLL_INTERVAL = 0.5  # seconds between trigger-log polls
MIN_POLL_INTERVAL = 0.2
MAX_POLL_INTERVAL = 5.0
DEFAULT_METADATA_INTERVAL = 60  # seconds between hub metadata refreshes
DEFAULT_PAGE_SIZE = 10  # number of trigger log entries fetched per poll

# Supported child models (S200D dimmer switch and S200B smart button share the exact same protocol)
SUPPORTED_MODELS = ("S200D", "S200B")

# Canonical event types exposed via EventEntity, Device Triggers, and HA Event Bus
EVENT_SINGLE_CLICK = "single_click"
EVENT_DOUBLE_CLICK = "double_click"
EVENT_ROTATE_CLOCKWISE = "rotate_clockwise"
EVENT_ROTATE_COUNTERCLOCKWISE = "rotate_counterclockwise"
EVENT_ROTATION_ANY = "rotation"

ALL_EVENT_TYPES: list[str] = [
    EVENT_SINGLE_CLICK,
    EVENT_DOUBLE_CLICK,
    EVENT_ROTATE_CLOCKWISE,
    EVENT_ROTATE_COUNTERCLOCKWISE,
]

DEVICE_TRIGGER_TYPES: set[str] = {
    EVENT_SINGLE_CLICK,
    EVENT_DOUBLE_CLICK,
    EVENT_ROTATE_CLOCKWISE,
    EVENT_ROTATE_COUNTERCLOCKWISE,
    EVENT_ROTATION_ANY,
}

# Home Assistant event bus name
HA_EVENT_NAME = f"{DOMAIN}_event"

# Raw Tapo trigger log event names
RAW_SINGLE_CLICK = "singleClick"
RAW_DOUBLE_CLICK = "doubleClick"
RAW_ROTATION = "rotation"

# Dispatcher signal format when a new S200D event is parsed
SIGNAL_BUTTON_EVENT = f"{DOMAIN}_button_event_{{entry_id}}_{{device_id}}"
SIGNAL_NEW_DEVICE = f"{DOMAIN}_new_device_{{entry_id}}"
