"""Shared base entity for TP-Link Tapo S200D Button (CTP)."""

from __future__ import annotations

from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN, MANUFACTURER
from .coordinator import S200DDeviceState, TapoS200DCoordinator


class TapoS200DEntity(CoordinatorEntity[TapoS200DCoordinator]):
    """Base entity bound to a single Tapo S200D/S200B child device."""

    _attr_has_entity_name = True

    def __init__(self, coordinator: TapoS200DCoordinator, device_id: str) -> None:
        """Initialize the base entity."""
        super().__init__(coordinator)
        self._device_id = device_id

    @property
    def device_state(self) -> S200DDeviceState | None:
        """Return the current S200DDeviceState from the coordinator."""
        if not self.coordinator.data:
            return None
        return self.coordinator.data.get(self._device_id)

    @property
    def available(self) -> bool:
        """Return True if the hub and child button are available."""
        state = self.device_state
        return super().available and state is not None and state.available

    @property
    def device_info(self) -> DeviceInfo:
        """Return DeviceInfo linking the S200D to its parent Tapo Hub."""
        state = self.device_state
        return DeviceInfo(
            identifiers={(DOMAIN, self._device_id)},
            via_device=(DOMAIN, self.coordinator.hub_device_id),
            manufacturer=MANUFACTURER,
            name=state.alias if state else f"Tapo S200D ({self._device_id[-6:]})",
            model=state.model if state else "S200D",
            sw_version=state.sw_version if state else None,
            hw_version=state.hw_version if state else None,
        )
