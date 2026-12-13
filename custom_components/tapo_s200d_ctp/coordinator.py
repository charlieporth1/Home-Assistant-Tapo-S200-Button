"""Coordinator and fast trigger-log poller for TP-Link Tapo S200D buttons."""

from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
import logging
from typing import Any

from kasa import Credentials, Device, Discover
from kasa.exceptions import AuthenticationError, KasaException

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed, ConfigEntryNotReady
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers.dispatcher import async_dispatcher_send
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .const import (
    CONF_HOST,
    CONF_METADATA_INTERVAL,
    CONF_PAGE_SIZE,
    CONF_PASSWORD,
    CONF_POLL_INTERVAL,
    CONF_USERNAME,
    DEFAULT_METADATA_INTERVAL,
    DEFAULT_PAGE_SIZE,
    DEFAULT_POLL_INTERVAL,
    DOMAIN,
    HA_EVENT_NAME,
    MANUFACTURER,
    SIGNAL_BUTTON_EVENT,
    SIGNAL_NEW_DEVICE,
    SUPPORTED_MODELS,
)
from .parser import S200DEvent, TriggerLogTracker, extract_trigger_logs

_LOGGER = logging.getLogger(__name__)


@dataclass
class S200DDeviceState:
    """Snapshot of a single S200D/S200B child device."""

    device_id: str
    alias: str
    model: str
    hw_version: str | None = None
    sw_version: str | None = None
    mac: str | None = None
    available: bool = True
    battery_low: bool | None = None
    rssi: int | None = None
    signal_level: int | None = None
    last_event: S200DEvent | None = None
    last_rotation_deg: int | None = None
    last_event_utc: datetime | None = None
    event_count: int = 0
    extra: dict[str, Any] = field(default_factory=dict)


def _is_supported_button(child: Any) -> bool:
    """Return True if a hub child device is a supported Tapo S200D/S200B button."""
    model = str(getattr(child, "model", "") or "").upper()
    return any(model.startswith(prefix) for prefix in SUPPORTED_MODELS)


def _safe_feature_value(child: Any, feature_name: str) -> Any:
    """Safely read a feature value from a python-kasa child device."""
    features = getattr(child, "features", None)
    if not isinstance(features, dict):
        return None
    feat = features.get(feature_name)
    if feat is None:
        return None
    try:
        return feat.value
    except Exception:  # noqa: BLE001
        return None


class TapoS200DCoordinator(DataUpdateCoordinator[dict[str, S200DDeviceState]]):
    """Coordinates Tapo H100/H200 hub metadata and fast S200D trigger-log polling."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        """Initialize the coordinator."""
        self.entry = entry
        self.host: str = entry.data[CONF_HOST]
        self._username: str = entry.data[CONF_USERNAME]
        self._password: str = entry.data[CONF_PASSWORD]

        self.poll_interval: float = float(
            entry.options.get(
                CONF_POLL_INTERVAL,
                entry.data.get(CONF_POLL_INTERVAL, DEFAULT_POLL_INTERVAL),
            )
        )
        self.page_size: int = int(
            entry.options.get(CONF_PAGE_SIZE, DEFAULT_PAGE_SIZE)
        )
        metadata_interval: int = int(
            entry.options.get(CONF_METADATA_INTERVAL, DEFAULT_METADATA_INTERVAL)
        )

        self._hub: Device | None = None
        self._hub_device_id: str | None = None
        self._hub_alias: str = "Tapo Smart Hub"
        self._hub_model: str = "H100"
        self._hub_sw_version: str | None = None
        self._hub_hw_version: str | None = None
        self._hub_mac: str | None = None

        self._io_lock = asyncio.Lock()
        self._tracker = TriggerLogTracker()
        self._devices: dict[str, S200DDeviceState] = {}
        self._poll_task: asyncio.Task[None] | None = None
        self._stop_event = asyncio.Event()
        self._consecutive_poll_errors = 0

        super().__init__(
            hass,
            _LOGGER,
            name=f"{DOMAIN}_{self.host}",
            update_interval=timedelta(seconds=metadata_interval),
        )

    @property
    def hub_device_id(self) -> str:
        """Return the hub's unique Tapo device ID (or host fallback)."""
        return self._hub_device_id or self.host

    @property
    def hub_alias(self) -> str:
        """Return the hub's friendly name."""
        return self._hub_alias

    @property
    def hub_model(self) -> str:
        """Return the hub's model string."""
        return self._hub_model

    @property
    def hub_sw_version(self) -> str | None:
        """Return the hub's firmware version."""
        return self._hub_sw_version

    @property
    def hub_hw_version(self) -> str | None:
        """Return the hub's hardware version."""
        return self._hub_hw_version

    @property
    def hub_mac(self) -> str | None:
        """Return the hub's MAC address."""
        return self._hub_mac

    async def _connect_hub(self) -> Device:
        """Discover and connect to the Tapo Hub locally using python-kasa."""
        if self._hub is not None:
            try:
                await self._hub.disconnect()
            except Exception:  # noqa: BLE001
                pass
            self._hub = None

        creds = Credentials(self._username, self._password)
        hub = await Discover.discover_single(self.host, credentials=creds)
        await hub.update()
        self._hub = hub

        self._hub_device_id = str(getattr(hub, "device_id", "") or self.host)
        self._hub_alias = str(getattr(hub, "alias", "") or f"Tapo Hub ({self.host})")
        self._hub_model = str(getattr(hub, "model", "") or "H100")
        hw_info = getattr(hub, "hw_info", None) or {}
        if isinstance(hw_info, dict):
            self._hub_sw_version = hw_info.get("sw_ver")
            self._hub_hw_version = hw_info.get("hw_ver")
        self._hub_mac = getattr(hub, "mac", None)
        return hub

    async def async_initialize(self) -> None:
        """Connect to the hub, discover S200D devices, and seed trigger-log cursors."""
        try:
            async with self._io_lock:
                await self._connect_hub()
                self._sync_children_from_hub()
                await self._poll_trigger_logs_locked(seed_only=True)
        except AuthenticationError as err:
            raise ConfigEntryAuthFailed(
                f"Authentication failed for Tapo Hub at {self.host}: {err}"
            ) from err
        except (KasaException, OSError, TimeoutError) as err:
            raise ConfigEntryNotReady(
                f"Unable to connect to Tapo Hub at {self.host}: {err}"
            ) from err

        self._register_hub_device()
        self.async_set_updated_data(dict(self._devices))

    def _register_hub_device(self) -> None:
        """Register the parent Tapo Hub in the Home Assistant Device Registry."""
        device_registry = dr.async_get(self.hass)
        connections: set[tuple[str, str]] = set()
        if self._hub_mac:
            connections.add((dr.CONNECTION_NETWORK_MAC, self._hub_mac))

        device_registry.async_get_or_create(
            config_entry_id=self.entry.entry_id,
            identifiers={(DOMAIN, self.hub_device_id)},
            connections=connections,
            manufacturer=MANUFACTURER,
            name=self._hub_alias,
            model=self._hub_model,
            sw_version=self._hub_sw_version,
            hw_version=self._hub_hw_version,
        )

    def _sync_children_from_hub(self) -> list[str]:
        """Update internal device states from the hub's child list.

        Returns a list of newly discovered child device IDs.
        """
        if self._hub is None:
            return []

        newly_discovered: list[str] = []
        seen_ids: set[str] = set()

        for child in getattr(self._hub, "children", []):
            if not _is_supported_button(child):
                continue

            dev_id = str(getattr(child, "device_id", "") or "")
            if not dev_id:
                continue
            seen_ids.add(dev_id)

            alias = str(getattr(child, "alias", "") or f"Tapo {child.model}")
            model = str(getattr(child, "model", "") or "S200D")
            hw_info = getattr(child, "hw_info", None) or {}
            sw_ver = hw_info.get("sw_ver") if isinstance(hw_info, dict) else None
            hw_ver = hw_info.get("hw_ver") if isinstance(hw_info, dict) else None
            mac = getattr(child, "mac", None)

            battery_low = _safe_feature_value(child, "battery_low")
            rssi = _safe_feature_value(child, "rssi")
            signal_level = _safe_feature_value(child, "signal_level")
            available = _safe_feature_value(child, "available")
            if available is None:
                available = True

            existing = self._devices.get(dev_id)
            if existing is None:
                self._devices[dev_id] = S200DDeviceState(
                    device_id=dev_id,
                    alias=alias,
                    model=model,
                    hw_version=hw_ver,
                    sw_version=sw_ver,
                    mac=mac,
                    available=bool(available),
                    battery_low=bool(battery_low) if battery_low is not None else None,
                    rssi=int(rssi) if rssi is not None else None,
                    signal_level=int(signal_level) if signal_level is not None else None,
                )
                newly_discovered.append(dev_id)
            else:
                existing.alias = alias
                existing.model = model
                existing.hw_version = hw_ver or existing.hw_version
                existing.sw_version = sw_ver or existing.sw_version
                existing.mac = mac or existing.mac
                existing.available = bool(available)
                if battery_low is not None:
                    existing.battery_low = bool(battery_low)
                if rssi is not None:
                    existing.rssi = int(rssi)
                if signal_level is not None:
                    existing.signal_level = int(signal_level)

        # Mark any previously known buttons missing from the hub as unavailable
        for dev_id, state in self._devices.items():
            if dev_id not in seen_ids:
                state.available = False

        return newly_discovered

    async def _async_update_data(self) -> dict[str, S200DDeviceState]:
        """Periodic metadata refresh (battery, RSSI, signal level, firmware, new buttons)."""
        try:
            async with self._io_lock:
                if self._hub is None:
                    await self._connect_hub()
                else:
                    await self._hub.update()
                newly_discovered = self._sync_children_from_hub()
                if newly_discovered:
                    await self._poll_trigger_logs_locked(
                        seed_only=True,
                        device_ids=newly_discovered,
                    )
        except AuthenticationError as err:
            raise ConfigEntryAuthFailed(
                f"Authentication failed for Tapo Hub at {self.host}: {err}"
            ) from err
        except (KasaException, OSError, TimeoutError) as err:
            # Reset hub reference so the next attempt reconnects cleanly
            self._hub = None
            raise UpdateFailed(
                f"Error refreshing Tapo Hub metadata at {self.host}: {err}"
            ) from err

        for dev_id in newly_discovered:
            async_dispatcher_send(
                self.hass,
                SIGNAL_NEW_DEVICE.format(entry_id=self.entry.entry_id),
                dev_id,
            )

        return dict(self._devices)

    def start_fast_polling(self) -> None:
        """Start the background trigger-log polling loop."""
        if self._poll_task is not None and not self._poll_task.done():
            return
        self._stop_event.clear()
        self._poll_task = self.entry.async_create_background_task(
            self.hass,
            self._fast_poll_loop(),
            name=f"{DOMAIN}_poll_{self.host}",
        )

    async def async_shutdown(self) -> None:
        """Stop background polling and close hub connection."""
        self._stop_event.set()
        if self._poll_task is not None:
            self._poll_task.cancel()
            try:
                await self._poll_task
            except asyncio.CancelledError:
                pass
            self._poll_task = None

        async with self._io_lock:
            if self._hub is not None:
                try:
                    await self._hub.disconnect()
                except Exception:  # noqa: BLE001
                    pass
                self._hub = None

    async def _fast_poll_loop(self) -> None:
        """Continuously poll S200D trigger logs for near-instant button/dial events."""
        _LOGGER.debug(
            "Starting fast trigger-log poller for Tapo Hub %s (interval=%.2fs, devices=%d)",
            self.host,
            self.poll_interval,
            len(self._devices),
        )
        while not self._stop_event.is_set():
            sleep_for = self.poll_interval
            try:
                async with self._io_lock:
                    if self._hub is None:
                        await self._connect_hub()
                        self._sync_children_from_hub()
                    emitted = await self._poll_trigger_logs_locked(seed_only=False)
                self._consecutive_poll_errors = 0
                for dev_id, event in emitted:
                    self._dispatch_button_event(dev_id, event)
            except asyncio.CancelledError:
                raise
            except AuthenticationError as err:
                _LOGGER.error(
                    "Authentication error while polling Tapo Hub %s: %s",
                    self.host,
                    err,
                )
                self.entry.async_start_reauth(self.hass)
                return
            except Exception as err:  # noqa: BLE001
                self._consecutive_poll_errors += 1
                backoff = min(
                    self.poll_interval * (2 ** min(self._consecutive_poll_errors, 5)),
                    30.0,
                )
                sleep_for = backoff
                if self._consecutive_poll_errors in (1, 5) or self._consecutive_poll_errors % 20 == 0:
                    _LOGGER.warning(
                        "Error polling Tapo Hub %s (attempt %d, retry in %.1fs): %s",
                        self.host,
                        self._consecutive_poll_errors,
                        backoff,
                        err,
                    )
                if self._consecutive_poll_errors >= 3:
                    # Force fresh KLAP/AES session on repeated failures
                    async with self._io_lock:
                        if self._hub is not None:
                            try:
                                await self._hub.disconnect()
                            except Exception:  # noqa: BLE001
                                pass
                            self._hub = None

            try:
                await asyncio.wait_for(self._stop_event.wait(), timeout=sleep_for)
            except TimeoutError:
                continue

    async def _poll_trigger_logs_locked(
        self,
        *,
        seed_only: bool = False,
        device_ids: list[str] | None = None,
    ) -> list[tuple[str, S200DEvent]]:
        """Query get_trigger_logs on the hub for each S200D child device."""
        if self._hub is None:
            return []

        target_ids = device_ids if device_ids is not None else list(self._devices.keys())
        emitted: list[tuple[str, S200DEvent]] = []

        for dev_id in target_ids:
            state = self._devices.get(dev_id)
            if state is None or not state.available:
                continue

            request = {
                "control_child": {
                    "device_id": dev_id,
                    "requestData": {
                        "method": "get_trigger_logs",
                        "params": {
                            "start_id": 0,
                            "page_size": self.page_size,
                        },
                    },
                }
            }
            resp = await self._hub.protocol.query(request)
            start_id, logs = extract_trigger_logs(resp)
            events = self._tracker.process(dev_id, logs, start_id=start_id)

            if not seed_only and events:
                for ev in events:
                    emitted.append((dev_id, ev))

        return emitted

    def _dispatch_button_event(self, dev_id: str, event: S200DEvent) -> None:
        """Update state, fire HA bus event, and notify Event/Sensor entities."""
        state = self._devices.get(dev_id)
        if state is None:
            return

        now_utc = datetime.now(timezone.utc)
        state.last_event = event
        state.last_event_utc = now_utc
        state.event_count += 1
        if event.rotate_deg != 0:
            state.last_rotation_deg = event.rotate_deg

        # Resolve Home Assistant Device Registry ID for device triggers & bus events
        device_registry = dr.async_get(self.hass)
        ha_device = device_registry.async_get_device(identifiers={(DOMAIN, dev_id)})
        ha_device_id = ha_device.id if ha_device is not None else None

        bus_payload: dict[str, Any] = {
            "device_id": ha_device_id,
            "tapo_device_id": dev_id,
            "name": state.alias,
            "model": state.model,
            "type": event.event_type,
            **event.as_event_data(),
        }

        _LOGGER.debug(
            "Tapo S200D event: %s (%s) -> %s (rotate_deg=%d, log_id=%d)",
            state.alias,
            dev_id,
            event.event_type,
            event.rotate_deg,
            event.log_id,
        )

        # 1. Fire HA Event Bus event (also drives device_trigger.py automations)
        self.hass.bus.async_fire(HA_EVENT_NAME, bus_payload)

        # 2. Notify EventEntity and Sensor entities directly for instant updates
        async_dispatcher_send(
            self.hass,
            SIGNAL_BUTTON_EVENT.format(entry_id=self.entry.entry_id, device_id=dev_id),
            event,
        )
