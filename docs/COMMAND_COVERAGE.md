# DLC Pro Command Coverage Map

This document tracks DLC Pro parameter coverage and verification status.

Status values:
- **Implemented** — available in current high-level API
- **Needs-manual-verification** — parameter path derived from SDK naming conventions; must be confirmed on hardware against the installed firmware version
- **Planned** — identified for future API iterations

Parameter paths follow the toptica-lasersdk low-level Client convention:
`'{laser_prefix}:{subsystem}:{parameter}'`, e.g. `'laser1:dl:tc:temp-act'`.

## System

| Parameter | Path | Status | API method(s) |
|-----------|------|--------|---------------|
| Uptime / identity | `system:uptime:txt` | Implemented | `identify` |
| Firmware version | `system:firmware:version` | Implemented | `get_firmware_version` |
| Serial number | `system:serial-number` | Implemented | `get_serial_number` |

## Temperature Controller — DTC 110

| Parameter | Path | Status | API method(s) |
|-----------|------|--------|---------------|
| Actual temperature | `{laser}:dl:tc:temp-act` | Implemented | `get_temperature` |
| Temperature setpoint | `{laser}:dl:tc:temp-set` | Implemented | `get_temperature_setpoint`, `set_temperature` |
| TEC enabled | `{laser}:dl:tc:enabled` | Implemented | `get_tec_enabled`, `set_tec_enabled` |
| TEC status register | `{laser}:dl:tc:status` | Implemented | `get_tec_status` |
| PID P-gain | `{laser}:dl:tc:pid:p-gain` | Planned | — |
| PID I-time | `{laser}:dl:tc:pid:i-time` | Planned | — |
| Temperature limits | `{laser}:dl:tc:temp-min`, `temp-max` | Needs-manual-verification | — |

## Current Controller — DCC 110

| Parameter | Path | Status | API method(s) |
|-----------|------|--------|---------------|
| Actual current | `{laser}:dl:cc:current-act` | Implemented | `get_current` |
| Current setpoint | `{laser}:dl:cc:current-set` | Implemented | `get_current_setpoint`, `set_current` |
| CC output enabled | `{laser}:dl:cc:enabled` | Implemented | `get_cc_enabled`, `set_cc_enabled` |
| Current protection limit | `{laser}:dl:cc:current-limit` | Needs-manual-verification | — |
| Modulation enabled | `{laser}:dl:cc:mod:enabled` | Needs-manual-verification | — |
| Modulation amplitude | `{laser}:dl:cc:mod:amplitude` | Needs-manual-verification | — |

## Emission / Main Controller — DC 110

| Parameter | Path | Status | API method(s) |
|-----------|------|--------|---------------|
| Emission on/off | `{laser}:dl:emission` | Implemented | `get_emission`, `set_emission` |
| Key switch state | `{laser}:keyswitch` | Implemented | `get_keyswitch` |
| Interlock state | `{laser}:interlock` | Implemented | `get_interlock` |

## Scan Controller — SC 110

| Parameter | Path | Status | API method(s) |
|-----------|------|--------|---------------|
| Scan enabled | `{laser}:scan:enabled` | Implemented | `get_scan_enabled`, `set_scan_enabled` |
| Scan frequency | `{laser}:scan:frequency` | Implemented | `get_scan_frequency`, `set_scan_frequency` |
| Scan amplitude | `{laser}:scan:amplitude` | Implemented | `get_scan_amplitude`, `set_scan_amplitude` |
| Scan DC offset | `{laser}:scan:offset` | Implemented | `get_scan_offset`, `set_scan_offset` |
| Scan waveform shape | `{laser}:scan:shape` | Implemented | `get_scan_waveform`, `set_scan_waveform` |

## Lock Controller — FALC 110

**STATUS: REQUIRES THE FALC 110 MODULE**

| Parameter | Path | Status | API method(s) | Note |
|-----------|------|--------|---------------|----|
| Lock output enabled | `{laser}:lock:enabled` | Not-implemented | `get_lock_enabled`, `set_lock_enabled` | requires FALC 110 |
| Error signal level | `{laser}:lock:signal-act` | Not-implemented | `get_lock_signal` | requires FALC 110 |
| PID P-gain | `{laser}:lock:pid:p-gain` | Not-implemented | `get_pid_p_gain`, `set_pid_p_gain` | requires FALC 110 |
| PID I-time | `{laser}:lock:pid:i-time` | Not-implemented | `get_pid_i_time`, `set_pid_i_time` | requires FALC 110 |
| PID D-time | `{laser}:lock:pid:d-time` | Not-implemented | `get_pid_d_time`, `set_pid_d_time` | requires FALC 110 |
| Fast port gain | `{laser}:lock:fast-gain` | Not-implemented | — | requires FALC 110 |
| Integrator hold | `{laser}:lock:hold` | Not-implemented | — | requires FALC 110 |

## Verification Notes

- **Lock controller** — The lock:* parameters are available only if the FALC 110 module is installed.
  On a unit without it they return "Error: -3 no such parameter".
- `{laser}:scan:shape` waveform string values (TRI/SIN/SAW) must be confirmed from
  the DLC pro programming guide for the installed firmware version.
- Run `examples/enumerate_read_only_state.py` to dump the implemented read-only
  state paths on live hardware and confirm which ones answer on the installed
  firmware.
