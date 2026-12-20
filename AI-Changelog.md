# AI Changelog

All notable changes made to **TP-Link Tapo S200D Button (CTP)** (`tapo_s200d_ctp`) with AI assistance.

## 1.0.1 (2026-12-19) — Brand Icon

**Request:** Add an icon.

### Added
- **Local Home Assistant Brand Icons (`custom_components/tapo_s200d_ctp/brand/`):**
  - `icon.png` (`256×256` RGBA PNG) and `icon@2x.png` (`512×512` RGBA PNG) — custom Tapo S200D rotary dimmer dial icon with rotation arrows on a transparent rounded-square teal-cyan badge.
  - Deployed to `max-ubuntu-server` and verified served locally by Home Assistant's `/api/brands/integration/tapo_s200d_ctp/icon.png` endpoint.

## 1.0.0 (2026-12-12) — Initial Release

**Request:** Create a custom Home Assistant plugin in `ha-tp-link-s200d-button-ctp` that recognizes all TP-Link Tapo S200D functions, include `README.md` and `AI-Changelog.md`, and deploy/test on `max-ubuntu-server` over Tailscale.

### Added
- **Core Integration (`custom_components/tapo_s200d_ctp/`):**
  - `manifest.json`, `const.py`, `__init__.py`, `entity.py` — HACS-compatible Home Assistant custom integration using HA's built-in `python-kasa` library (`>=0.10.0`) for 100% local Tapo H100/H200 Hub communication.
  - `parser.py` — Pure-Python trigger log extractor, normalizer (`S200DEvent`), and per-device cursor tracker (`TriggerLogTracker`) supporting `singleClick` → `single_click`, `doubleClick` → `double_click`, and `rotation` (`rotate_deg > 0` → `rotate_clockwise`, `rotate_deg < 0` → `rotate_counterclockwise`) with startup cursor seeding (no historical replay), chronological ordering, and hub-reset wrap-around handling.
  - `coordinator.py` — Two-tier local coordinator (`TapoS200DCoordinator`): fast async `get_trigger_logs` polling loop (default `0.5s`, configurable `0.2s–5.0s`) with `asyncio.Lock` serialization and exponential backoff/reconnect, plus periodic `DataUpdateCoordinator` metadata refresh (`60s`) for battery, RSSI, signal level, firmware, availability, and automatic discovery of newly paired S200D/S200B buttons.
  - `event.py` — Native Home Assistant `EventEntity` (`event.<name>_action`, `EventDeviceClass.BUTTON`) emitting all 4 S200D event types with `rotate_deg`, `abs_degrees`, `direction`, `raw_event`, `event_id`, `log_id`, and `timestamp`.
  - `sensor.py` — `Last action`, `Last rotation` (`°`), `Event count`, `Signal strength` (`dBm`), and `Signal level` (`0–3`) sensors.
  - `binary_sensor.py` — `Battery low` (`BinarySensorDeviceClass.BATTERY`) diagnostic binary sensor.
  - `device_trigger.py` — Native UI Device Automation Triggers (`single_click`, `double_click`, `rotate_clockwise`, `rotate_counterclockwise`, `rotation`) backed by the `tapo_s200d_ctp_event` HA event bus.
  - `config_flow.py`, `strings.json`, `translations/en.json` — Full UI setup flow with live hub validation, Options flow (`poll_interval`, `metadata_interval`, `page_size`), Reconfigure flow, and Reauth flow.
- **Repository & Documentation:**
  - `hacs.json`, `.gitignore`, `README.md`, `AI-Changelog.md`.
  - `tests/test_parser.py` — 10 unit tests covering real H100 `control_child` responses, all click/rotation event types, startup seeding, chronological ordering, deduplication, and hub-reset wrap-around.

### Verified on `max-ubuntu-server`
- Probed live Tapo Smart Hub H100 (`192.168.14.124`, firmware `1.7.10`) running under Home Assistant `2026.12.0` (`python-kasa 0.13.0`) to confirm exact `get_trigger_logs` JSON payloads across all 5 paired S200D buttons (`Office Button #1`, `Office Button #2`, `Office Switch #3`, `Bedroom Switch`, `Tapo S200D`).
- Deployed `custom_components/tapo_s200d_ctp` into the `home-assistant` Docker container's `/config/custom_components/` volume.
- Verified clean module imports inside the live Home Assistant container, verified `_validate_hub_connection` discovered all 5 S200D buttons, and restarted Home Assistant to load the integration.
