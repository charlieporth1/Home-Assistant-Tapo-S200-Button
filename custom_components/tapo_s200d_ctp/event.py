"""Event platform for TP-Link Tapo S200D Button (CTP)."""

from __future__ import annotations

from homeassistant.components.event import EventDeviceClass, EventEntity
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import TapoS200DConfigEntry
from .const import ALL_EVENT_TYPES, SIGNAL_BUTTON_EVENT, SIGNAL_NEW_DEVICE
from .coordinator import TapoS200DCoordinator
from .entity import TapoS200DEntity
from .parser import S200DEvent


async def async_setup_entry(
    hass: HomeAssistant,
    entry: TapoS200DConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up Tapo S200D Event entities from a config entry."""
    coordinator = entry.runtime_data
    known_ids: set[str] = set()

    @callback
    def _async_add_device(device_id: str) -> None:
        if device_id in known_ids:
            return
        known_ids.add(device_id)
        async_add_entities([TapoS200DEventEntity(coordinator, device_id)])

    for dev_id in coordinator.data or {}:
        _async_add_device(dev_id)

    entry.async_on_unload(
        async_dispatcher_connect(
            hass,
            SIGNAL_NEW_DEVICE.format(entry_id=entry.entry_id),
            _async_add_device,
        )
    )


class TapoS200DEventEntity(TapoS200DEntity, EventEntity):
    """Native Home Assistant Event entity for all S200D button & dial actions."""

    _attr_device_class = EventDeviceClass.BUTTON
    _attr_event_types = ALL_EVENT_TYPES
    _attr_translation_key = "action"

    def __init__(self, coordinator: TapoS200DCoordinator, device_id: str) -> None:
        """Initialize the S200D event entity."""
        super().__init__(coordinator, device_id)
        self._attr_unique_id = f"{device_id}_action"

    async def async_added_to_hass(self) -> None:
        """Subscribe to real-time button/dial events from the coordinator."""
        await super().async_added_to_hass()
        self.async_on_remove(
            async_dispatcher_connect(
                self.hass,
                SIGNAL_BUTTON_EVENT.format(
                    entry_id=self.coordinator.entry.entry_id,
                    device_id=self._device_id,
                ),
                self._handle_button_event,
            )
        )

    @callback
    def _handle_button_event(self, event: S200DEvent) -> None:
        """Trigger the EventEntity with normalized type and rotation metadata."""
        self._trigger_event(event.event_type, event.as_event_data())
        self.async_write_ha_state()
