# TP-Link Tapo S200D Button (CTP) for Home Assistant

A **100% local** Home Assistant custom integration (`tapo_s200d_ctp`) that recognizes **all functions** of the **TP-Link Tapo S200D** Smart Remote Dimmer Switch (and compatible **Tapo S200B** Smart Button) connected through a **Tapo H100 / H200 Smart Hub**.

Unlike cloud-polling integrations or the built-in `tplink` integration (which exposes S200D metadata but does not emit button clicks or dial rotations), this integration polls your Tapo Hub's local trigger logs directly over your LAN using Home Assistant's built-in `python-kasa` library—delivering fast, reliable, local-only events with **zero extra dependencies**.

---

## Supported Functions

Every physical action and diagnostic signal of the Tapo S200D is recognized and exposed:

| S200D Function | Raw Hub Event | Canonical Event Type | Extra Data |
| --- | --- | --- | --- |
| **Single Click** | `singleClick` | `single_click` | `log_id`, `event_id`, `timestamp` |
| **Double Click** | `doubleClick` | `double_click` | `log_id`, `event_id`, `timestamp` |
| **Rotate Clockwise** | `rotation` (`rotate_deg > 0`) | `rotate_clockwise` | `rotate_deg` (e.g. `+45`), `abs_degrees` (`45`), `direction` (`clockwise`) |
| **Rotate Counter-Clockwise** | `rotation` (`rotate_deg < 0`) | `rotate_counterclockwise` | `rotate_deg` (e.g. `-90`), `abs_degrees` (`90`), `direction` (`counterclockwise`) |
| **Battery Low Alert** | Child device feature | `binary_sensor.*_battery_low` | `on` when battery is low |
| **Sub-GHz Signal Strength (RSSI)** | Child device feature | `sensor.*_rssi` | `dBm` |
| **Sub-GHz Signal Level** | Child device feature | `sensor.*_signal_level` | `0–3` bars |
| **Availability & Firmware Info** | Child device info | Device Registry | Linked `via_device` to parent Tapo Hub |

---

## Entities Created per S200D / S200B Button

Each paired S200D or S200B is automatically discovered from your Tapo Hub and registered as its own Home Assistant device linked to the parent Hub:

- **`event.<name>_action`** (`EventDeviceClass.BUTTON`) — Native Home Assistant Event entity supporting `single_click`, `double_click`, `rotate_clockwise`, and `rotate_counterclockwise` with full rotation degree attributes.
- **`sensor.<name>_last_action`** — Displays the most recent action (`single_click`, `double_click`, `rotate_clockwise`, `rotate_counterclockwise`) with attributes: `rotate_deg`, `abs_degrees`, `direction`, `last_event_time`, `log_id`, `event_id`.
- **`sensor.<name>_last_rotation`** (`°`) — Signed rotation angle of the most recent dial turn (positive = clockwise, negative = counter-clockwise).
- **`sensor.<name>_event_count`** *(Diagnostic)* — Running count of events captured since Home Assistant started.
- **`sensor.<name>_rssi`** (`dBm`, *Diagnostic*) — Sub-GHz signal strength to the Tapo Hub.
- **`sensor.<name>_signal_level`** *(Diagnostic)* — Sub-GHz signal bars (`0–3`).
- **`binary_sensor.<name>_battery_low`** (*Diagnostic*) — Indicates when the CR2032 battery needs replacement.

---

## Device Triggers & Home Assistant Event Bus

### Native UI Device Triggers
When creating an automation in the Home Assistant UI, select your S200D device as the trigger and choose directly from:
- **Single click** (`single_click`)
- **Double click** (`double_click`)
- **Rotated clockwise** (`rotate_clockwise`)
- **Rotated counter-clockwise** (`rotate_counterclockwise`)
- **Rotated (any direction)** (`rotation`)

### Event Bus (`tapo_s200d_ctp_event`)
Every button click or dial rotation also fires a `tapo_s200d_ctp_event` on the Home Assistant event bus:

```json
{
  "device_id": "a1b2c3d4e5f6...",
  "tapo_device_id": "802EA47835F64DE05EDC2B7981D6EBD024D00CB6",
  "name": "Office Button #2",
  "model": "S200D",
  "type": "rotate_counterclockwise",
  "raw_event": "rotation",
  "rotate_deg": -90,
  "abs_degrees": 90,
  "direction": "counterclockwise",
  "log_id": 168182,
  "event_id": "3a1d060b-0d8e-cf6f-3f1f-8f4f2713090c",
  "timestamp": 1796951261
}
```

---

## Automation Examples

### 1. Control a Light with Single Click, Double Click, and Smooth Dial Dimming

```yaml
alias: "Office S200D Dimmer Control"
mode: queued
trigger:
  - platform: event
    event_type: tapo_s200d_ctp_event
    event_data:
      name: "Office Button #2"
action:
  - choose:
      - conditions: "{{ trigger.event.data.type == 'single_click' }}"
        sequence:
          - action: light.toggle
            target:
              entity_id: light.office_lamp

      - conditions: "{{ trigger.event.data.type == 'double_click' }}"
        sequence:
          - action: light.turn_on
            target:
              entity_id: light.office_lamp
            data:
              brightness_pct: 100

      - conditions: "{{ trigger.event.data.raw_event == 'rotation' }}"
        sequence:
          - action: light.turn_on
            target:
              entity_id: light.office_lamp
            data:
              # Scale rotation degrees (e.g. +30° -> +10%, -90° -> -30%)
              brightness_step_pct: "{{ (trigger.event.data.rotate_deg / 3) | round(0) | int }}"
```

### 2. Triggering from the Native `event` Entity

```yaml
alias: "Bedroom Switch Single Click"
trigger:
  - platform: state
    entity_id: event.bedroom_switch_action
condition:
  - condition: template
    value_template: "{{ state_attr('event.bedroom_switch_action', 'event_type') == 'single_click' }}"
action:
  - action: light.toggle
    target:
      entity_id: light.bedroom_ceiling
```

---

## Installation

### Option 1: HACS (Custom Repository)
1. Open **HACS** → **Integrations** → **⋮** → **Custom repositories**.
2. Add this repository URL with category **Integration**.
3. Search for **TP-Link Tapo S200D Button (CTP)** and click **Download**.
4. Restart Home Assistant.

### Option 2: Manual Installation
1. Copy `custom_components/tapo_s200d_ctp` into your Home Assistant `/config/custom_components/` directory.
2. Restart Home Assistant.

---

## Configuration

1. Make sure your **Tapo S200D / S200B** buttons are paired to your **Tapo H100 / H200 Hub** in the Tapo mobile app.
2. In the Tapo app, ensure **Me → Third-Party Services → Third-Party Compatibility** is enabled so local KLAP/AES authentication is allowed.
3. In Home Assistant, go to **Settings → Devices & services → Add Integration**.
4. Search for **TP-Link Tapo S200D Button (CTP)**.
5. Enter:
   - **Tapo Hub IP Address** (e.g. `192.168.14.124`)
   - **Tapo Account Email**
   - **Tapo Account Password**
   - **Event Poll Interval** (default `0.5s`, configurable from `0.2s` to `5.0s`)
6. Click **Submit** — all paired S200D and S200B buttons are discovered automatically!

### Tuning Options & Reconfiguration
- **Options** (*Configure* button): Adjust the **Event Poll Interval** (`0.2s–5.0s`), **Hub Metadata Refresh Interval** (`15s–600s`, default `60s`), and **Trigger Log Page Size** (`5–50`, default `10`).
- **Reconfigure** (*⋮ → Reconfigure*): Update the hub's local IP address or credentials without losing any entities, device IDs, or automations.
- **Re-authentication**: Automatically prompts for updated credentials if your Tapo password changes.

---

## How It Works (Architecture)

- **Startup Cursor Seeding**: On startup, the integration fetches the latest `log_id` for each button without firing events, so restarting Home Assistant never replays historical clicks or rotations.
- **Two-Tier Local Polling**:
  - A lightweight async background loop polls `control_child -> get_trigger_logs` at the configured poll interval (default `0.5s`), serialized with an `asyncio.Lock` so requests never overwhelm the H100 hub.
  - A `DataUpdateCoordinator` refreshes full hub/child metadata (`battery_low`, `rssi`, `signal_level`, firmware, availability, and newly paired buttons) every `60s`.
- **Chronological Ordering & Recovery**: Multiple rapid clicks or rotations between polls are sorted by ascending `log_id` and emitted in exact order. Transient hub hiccups or KLAP session expirations automatically back off and reconnect cleanly.

---

## Development & Testing

Run the unit test suite locally:

```bash
python3 -m unittest discover -s tests -v
```

---

## Troubleshooting

- **Authentication Failed (`invalid_auth`)**: Verify your Tapo app email/password and ensure **Third-Party Compatibility** is enabled in the Tapo app.
- **Cannot Connect (`cannot_connect`)**: Ensure the Tapo Hub is powered on, reachable at the configured local IP from Home Assistant, and on the same subnet/VLAN (or routable without firewall drops on port 80).
- **No Events Firing**: Check **Settings → System → Logs** and enable debug logging for `custom_components.tapo_s200d_ctp`:
  ```yaml
  logger:
    default: info
    logs:
      custom_components.tapo_s200d_ctp: debug
  ```
