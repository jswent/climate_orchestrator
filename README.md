# Adaptive Climate Orchestrator (Custom Home Assistant Integration)

**Domain:** `climate_orchestrator`  
**Purpose:** A forecast‑aware, multi‑zone climate controller that makes _explicit_ heat vs cool decisions (no thermostat `auto`), composes setpoints from profiles/house modes/zonal offsets, applies feed‑forward preconditioning from weather forecasts, and enforces anti‑thrash protections — all while driving your existing `climate.*` devices.

> This integration **does not** create new climate devices. It orchestrates your existing thermostats by setting `hvac_mode` to `heat` or `cool` (never `heat_cool`/auto) and writing a **single** setpoint via `climate.set_temperature`.

---

## Features

- **Zones & Profiles**

  - Zones map 1:1 to existing `climate.*` entities.
  - Named **profiles** define target setpoints for `Day` and `Sleep` blocks (Night falls back to Sleep).
  - **House Modes** (`home`, `guest`, `away`, `shoulder`) apply configurable deltas to all zones.
  - Per‑zone offset, allowed modes, min/max clamps, and a `critical` flag.

- **Controller Logic**

  - **Mode Selector**: Picks **heat** or **cool** per zone using indoor temp, season bias, and next 6–12h **hourly forecast**. Enforces **lockout** windows to avoid ping‑pong; only crosses the line early for clear forecast spikes.
  - **Setpoint Composer**: Profile + House Mode delta + Zone offset ± **preconditioning bias** → clamped to device/zone limits.
  - **Preconditioning (feed‑forward)**: Uses `weather.get_forecasts(type=hourly)` and sun/wind scalars to bias setpoints within caps (cooling lowers setpoint; heating raises setpoint).
  - **Anti‑thrash**: Deadband, **min on/off**, concurrency caps, and **staggered starts**.
  - **Overrides**: Per‑zone overrides (`mode`, `temperature`, or `profile`) with TTL and an optional “**hold until next block**”.

- **Scheduling & Triggers**

  - Main tick every N seconds (default 300) using a **DataUpdateCoordinator**. Nudges on services, forecast refresh, and staggering timers.

- **Diagnostics & Entities**

  - Per‑zone sensors:
    - `sensor.<zone>_effective_setpoint`
    - `sensor.<zone>_preconditioning_bias`
    - `sensor.<zone>_hvac_decision_reason`
    - `sensor.<zone>_lockout_expires` (timestamp)
  - Global sensors:
    - `sensor.climate_orchestrator_house_mode`
    - `sensor.climate_orchestrator_active_zones`
  - Optional: `binary_sensor.<zone>_active_cycle`
  - A **Diagnostics** endpoint dumps config + live state.

- **Services (public API)**

  - `climate_orchestrator.set_global_mode(mode)`
  - `climate_orchestrator.set_zone_profile(zone_id, profile)`
  - `climate_orchestrator.set_zone_offset(zone_id, offset)`
  - `climate_orchestrator.set_zone_override(zone_id, mode?, temperature?, profile?, duration?, hold_until_next_block?)`
  - `climate_orchestrator.clear_zone_override(zone_id)`
  - `climate_orchestrator.pause(zone_id?, duration?)`
  - `climate_orchestrator.get_status(zone_id?)` → **Return Response** payload

- **Persistence & Resilience**

  - Overrides, lockouts, and timers persisted using `Store`. Restored on restart.

- **Shadow Mode**
  - Compute decisions but **never** call climate services (great for dry‑runs and Node‑RED prototyping).

---

## Installation

1. Copy this repository to:  
   `config/custom_components/climate_orchestrator/`
2. Restart Home Assistant.
3. Add **Adaptive Climate Orchestrator** via **Settings → Devices & Services → Add Integration**.
4. Pick your **weather** entity and leave defaults or tune options.
5. In **Options**, define **profiles** and **zones**.

> **Minimum HA Core:** 2024.6 ; **Python:** 3.11+

---

## Config & Options

All knobs live under the integration’s **Options**.

### Profiles

Profiles are a mapping from name to Day/Sleep setpoints per mode:

```yaml
profiles:
  default:
    heat_day: 70
    heat_sleep: 66
    cool_day: 75
    cool_sleep: 78
  wine:
    heat_day: 55
    heat_sleep: 55
    cool_day: 55
    cool_sleep: 55
```
