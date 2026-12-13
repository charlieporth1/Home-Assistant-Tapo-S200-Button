"""TP-Link Tapo S200D Button (CTP) Home Assistant integration."""

from __future__ import annotations

import logging
from typing import TypeAlias

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant

from .const import DOMAIN
from .coordinator import TapoS200DCoordinator

_LOGGER = logging.getLogger(__name__)

PLATFORMS: list[Platform] = [
    Platform.EVENT,
    Platform.SENSOR,
    Platform.BINARY_SENSOR,
]

TapoS200DConfigEntry: TypeAlias = ConfigEntry[TapoS200DCoordinator]


async def async_setup_entry(hass: HomeAssistant, entry: TapoS200DConfigEntry) -> bool:
    """Set up TP-Link Tapo S200D Button (CTP) from a config entry."""
    coordinator = TapoS200DCoordinator(hass, entry)
    await coordinator.async_initialize()

    entry.runtime_data = coordinator
    hass.data.setdefault(DOMAIN, {})[entry.entry_id] = coordinator

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)

    coordinator.start_fast_polling()
    entry.async_on_unload(entry.add_update_listener(_async_update_listener))

    _LOGGER.info(
        "TP-Link Tapo S200D Button (CTP) ready on hub %s (%d button(s) discovered)",
        coordinator.host,
        len(coordinator.data or {}),
    )
    return True


async def _async_update_listener(
    hass: HomeAssistant, entry: TapoS200DConfigEntry
) -> None:
    """Reload the integration when options are updated."""
    await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(hass: HomeAssistant, entry: TapoS200DConfigEntry) -> bool:
    """Unload a config entry."""
    coordinator: TapoS200DCoordinator = entry.runtime_data
    await coordinator.async_shutdown()

    unload_ok = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unload_ok:
        hass.data.get(DOMAIN, {}).pop(entry.entry_id, None)
    return unload_ok
