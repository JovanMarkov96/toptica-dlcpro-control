# GUI Roadmap

This document defines the standalone GUI direction for interactive control and
testing of the Toptica DLC pro.

## Goals

- Connect to the DLC pro via Ethernet or serial from the GUI
- Provide full read/write access to all module parameters
- Safe defaults for emission state during connect and startup
- Command trace for debugging communication

## Phase 1 GUI Scope

- Connection panel: host/port entry, connect/disconnect button, firmware/serial display
- Temperature panel (DTC 110):
  - actual temperature display (live update)
  - setpoint spinbox + apply button
  - TEC enable/disable toggle
- Current panel (DCC 110):
  - actual current display (live update)
  - setpoint spinbox + apply button
  - output enable/disable toggle
- Emission panel (DC 110):
  - emission on/off button with key switch and interlock status indicators
- Error/status panel: connection status, last exception message

## Phase 2 GUI Scope

- Scan panel (SC 110):
  - frequency, amplitude, offset spinboxes
  - waveform selector
  - scan enable/disable toggle
  - live output readback
- Lock panel (FALC 110):
  - error signal level display
  - PID P/I/D spinboxes
  - lock enable/hold controls

## Phase 3 GUI Scope

- Live time-series plots of temperature, current, and error signal
- Command history log panel
- Session state save/load

## Suggested Technical Stack

- UI toolkit: PyQt5 or PySide6
- Device backend: `toptica_dlcpro.TopticaDLCpro`
- Non-blocking reads via a QThread polling loop
- Structured logging for parameter read/write traceability

## Safety Defaults

- Keep emission OFF immediately after connection
- Confirm before enabling emission if TEC is not yet at setpoint (status not stable)
- Validate all numeric input before sending to device
- Surface ParameterError and ConnectionErrorDLC prominently
