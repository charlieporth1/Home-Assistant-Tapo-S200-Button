"""Device automation triggers for TP-Link Tapo S200D Button (CTP)."""

from __future__ import annotations

from typing import Any

import voluptuous as vol

from homeassistant.components.device_automation import DEVICE_TRIGGER_BASE_SCHEMA
from homeassistant.components.homeassistant.triggers import event as event_trigger
from homeassistant.const import CONF_DEVICE_ID, CONF_DOMAIN, CONF_PLATFORM, CONF_TYPE
from homeassistant.core import CALLBACK_TYPE, HomeAssistant
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers.trigger import TriggerActionType, TriggerInfo
from homeassistant.helpers.typing import ConfigType

from .const import (
    DEVICE_TRIGGER_TYPES,
    DOMAIN,
    EVENT_DOUBLE_CLICK,
    EVENT_ROTATE_CLOCKWISE,
    EVENT_ROTATE_COUNTERCLOCKWISE,
    EVENT_ROTATION_ANY,
    EVENT_SINGLE_CLICK,
    HA_EVENT_NAME,
    SUPPORTED_MODELS,
)

TRIGGER_SCHEMA = DEVICE_TRIGGER_BASE_SCHEMA.extend(
    {
        vol.Required(CONF_TYPE): vol.In(DEVICE_TRIGGER_TYPES),
    }
)


async def async_get_triggers(
    hass: HomeAssistant, device_id: str
) -> list[dict[str, Any]]:
    """List device triggers for a Tapo S200D/S200B device."""
    device_registry = dr.async_get(hass)
    device = device_registry.async_get(device_id)
    if device is None:
        return []

    model = (device.model or "").upper()
    if not any(model.startswith(prefix) for prefix in SUPPORTED_MODELS):
        return []

    return [
        {
            CONF_PLATFORM: "device",
            CONF_DOMAIN: DOMAIN,
            CONF_DEVICE_ID: device_id,
            CONF_TYPE: trigger_type,
        }
        for trigger_type in (
            EVENT_SINGLE_CLICK,
            EVENT_DOUBLE_CLICK,
            EVENT_ROTATE_CLOCKWISE,
            EVENT_ROTATE_COUNTERCLOCKWISE,
            EVENT_ROTATION_ANY,
        )
    ]


async def async_attach_trigger(
    hass: HomeAssistant,
    config: ConfigType,
    action: TriggerActionType,
    trigger_info: TriggerInfo,
) -> CALLBACK_TYPE:
    """Attach a device trigger backed by the tapo_s200d_ctp_event bus event."""
    trigger_type: str = config[CONF_TYPE]
    event_data: dict[str, Any] = {
        CONF_DEVICE_ID: config[CONF_DEVICE_ID],
    }

    if trigger_type == EVENT_ROTATION_ANY:
        event_data["raw_event"] = "rotation"
    else:
        event_data[CONF_TYPE] = trigger_type

    event_config = event_trigger.TRIGGER_SCHEMA(
        {
            event_trigger.CONF_PLATFORM: "event",
            event_trigger.CONF_EVENT_TYPE: HA_EVENT_NAME,
            event_trigger.CONF_EVENT_DATA: event_data,
        }
    )

    return await event_trigger.async_attach_trigger(
        hass, event_config, action, trigger_info, platform_type="device"
    )
