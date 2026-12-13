"""Binary sensor platform for TP-Link Tapo S200D Button (CTP)."""

from __future__ import annotations

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
)
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import TapoS200DConfigEntry
from .const import SIGNAL_NEW_DEVICE
from .coordinator import TapoS200DCoordinator
from .entity import TapoS200DEntity


async def async_setup_entry(
    hass: HomeAssistant,
    entry: TapoS200DConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up Tapo S200D binary sensors from a config entry."""
    coordinator = entry.runtime_data
    known_ids: set[str] = set()

    @callback
    def _async_add_device(device_id: str) -> None:
        if device_id in known_ids:
            return
        known_ids.add(device_id)
        async_add_entities([TapoS200DBatteryLowBinarySensor(coordinator, device_id)])

    for dev_id in coordinator.data or {}:
        _async_add_device(dev_id)

    entry.async_on_unload(
        async_dispatcher_connect(
            hass,
            SIGNAL_NEW_DEVICE.format(entry_id=entry.entry_id),
            _async_add_device,
        )
    )


class TapoS200DBatteryLowBinarySensor(TapoS200DEntity, BinarySensorEntity):
    """Binary sensor indicating whether the S200D battery is low."""

    _attr_device_class = BinarySensorDeviceClass.BATTERY
    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_translation_key = "battery_low"

    def __init__(self, coordinator: TapoS200DCoordinator, device_id: str) -> None:
        """Initialize the battery low binary sensor."""
        super().__init__(coordinator, device_id)
        self._attr_unique_id = f"{device_id}_battery_low"

    @property
    def is_on(self) -> bool | None:
        """Return True when the button battery is low."""
        state = self.device_state
        return state.battery_low if state else None
