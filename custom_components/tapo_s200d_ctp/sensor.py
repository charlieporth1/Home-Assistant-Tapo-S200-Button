"""Sensor platform for TP-Link Tapo S200D Button (CTP)."""

from __future__ import annotations

from typing import Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorStateClass,
)
from homeassistant.const import EntityCategory, SIGNAL_STRENGTH_DECIBELS_MILLIWATT
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import TapoS200DConfigEntry
from .const import SIGNAL_BUTTON_EVENT, SIGNAL_NEW_DEVICE
from .coordinator import TapoS200DCoordinator
from .entity import TapoS200DEntity
from .parser import S200DEvent


async def async_setup_entry(
    hass: HomeAssistant,
    entry: TapoS200DConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up Tapo S200D sensors from a config entry."""
    coordinator = entry.runtime_data
    known_ids: set[str] = set()

    @callback
    def _async_add_device(device_id: str) -> None:
        if device_id in known_ids:
            return
        known_ids.add(device_id)
        async_add_entities(
            [
                TapoS200DLastActionSensor(coordinator, device_id),
                TapoS200DLastRotationSensor(coordinator, device_id),
                TapoS200DEventCountSensor(coordinator, device_id),
                TapoS200DRssiSensor(coordinator, device_id),
                TapoS200DSignalLevelSensor(coordinator, device_id),
            ]
        )

    for dev_id in coordinator.data or {}:
        _async_add_device(dev_id)

    entry.async_on_unload(
        async_dispatcher_connect(
            hass,
            SIGNAL_NEW_DEVICE.format(entry_id=entry.entry_id),
            _async_add_device,
        )
    )


class _TapoS200DEventDrivenSensor(TapoS200DEntity, SensorEntity):
    """Base sensor that updates immediately on every S200D button/dial event."""

    async def async_added_to_hass(self) -> None:
        """Register dispatcher listener for instant event updates."""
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
    def _handle_button_event(self, _event: S200DEvent) -> None:
        """Write updated sensor state immediately."""
        self.async_write_ha_state()


class TapoS200DLastActionSensor(_TapoS200DEventDrivenSensor):
    """Sensor reporting the most recent S200D action."""

    _attr_translation_key = "last_action"
    _attr_icon = "mdi:gesture-tap-button"

    def __init__(self, coordinator: TapoS200DCoordinator, device_id: str) -> None:
        super().__init__(coordinator, device_id)
        self._attr_unique_id = f"{device_id}_last_action"

    @property
    def native_value(self) -> str | None:
        """Return the last canonical event type."""
        state = self.device_state
        if state is None or state.last_event is None:
            return None
        return state.last_event.event_type

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Return detailed metadata for the most recent action."""
        state = self.device_state
        if state is None or state.last_event is None:
            return {}
        attrs = state.last_event.as_event_data()
        if state.last_event_utc is not None:
            attrs["last_event_time"] = state.last_event_utc.isoformat()
        return attrs


class TapoS200DLastRotationSensor(_TapoS200DEventDrivenSensor):
    """Sensor reporting the signed rotation degrees of the last dial turn."""

    _attr_translation_key = "last_rotation"
    _attr_icon = "mdi:knob"
    _attr_native_unit_of_measurement = "°"
    _attr_state_class = SensorStateClass.MEASUREMENT

    def __init__(self, coordinator: TapoS200DCoordinator, device_id: str) -> None:
        super().__init__(coordinator, device_id)
        self._attr_unique_id = f"{device_id}_last_rotation"

    @property
    def native_value(self) -> int | None:
        """Return the signed degrees of the last rotation."""
        state = self.device_state
        return state.last_rotation_deg if state else None


class TapoS200DEventCountSensor(_TapoS200DEventDrivenSensor):
    """Diagnostic sensor counting S200D events captured since startup."""

    _attr_translation_key = "event_count"
    _attr_icon = "mdi:counter"
    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_state_class = SensorStateClass.TOTAL_INCREASING

    def __init__(self, coordinator: TapoS200DCoordinator, device_id: str) -> None:
        super().__init__(coordinator, device_id)
        self._attr_unique_id = f"{device_id}_event_count"

    @property
    def native_value(self) -> int:
        """Return total events captured since startup."""
        state = self.device_state
        return state.event_count if state else 0


class TapoS200DRssiSensor(TapoS200DEntity, SensorEntity):
    """Diagnostic sensor for Sub-GHz signal strength (RSSI in dBm)."""

    _attr_translation_key = "rssi"
    _attr_device_class = SensorDeviceClass.SIGNAL_STRENGTH
    _attr_native_unit_of_measurement = SIGNAL_STRENGTH_DECIBELS_MILLIWATT
    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_state_class = SensorStateClass.MEASUREMENT

    def __init__(self, coordinator: TapoS200DCoordinator, device_id: str) -> None:
        super().__init__(coordinator, device_id)
        self._attr_unique_id = f"{device_id}_rssi"

    @property
    def native_value(self) -> int | None:
        """Return RSSI in dBm."""
        state = self.device_state
        return state.rssi if state else None


class TapoS200DSignalLevelSensor(TapoS200DEntity, SensorEntity):
    """Diagnostic sensor for Sub-GHz signal level (0-3 bars)."""

    _attr_translation_key = "signal_level"
    _attr_icon = "mdi:signal"
    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_state_class = SensorStateClass.MEASUREMENT

    def __init__(self, coordinator: TapoS200DCoordinator, device_id: str) -> None:
        super().__init__(coordinator, device_id)
        self._attr_unique_id = f"{device_id}_signal_level"

    @property
    def native_value(self) -> int | None:
        """Return signal level (0-3)."""
        state = self.device_state
        return state.signal_level if state else None
