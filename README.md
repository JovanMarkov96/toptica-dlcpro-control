# Toptica DLC Pro Control

Python driver and standalone GUI for the **Toptica DLC Pro** laser controller.

Supported connection modes: **Ethernet (TCP/IP)** and **USB serial (CDC)**.

---

## Features

| Subsystem | Module | Implemented |
|-----------|--------|-------------|
| System info (uptime, firmware, serial) | — | Yes |
| Temperature control + TEC enable | DTC 110 | Yes |
| Current control + CC enable | DCC 110 | Yes |
| Emission on/off, keyswitch, interlock | DC 110 | Yes |
| Scan: frequency, amplitude, offset, waveform | SC 110 | Yes |
| Lock: error signal, PID P/I/D | FALC 110 | Yes |
| Auto-discover serial ports | — | Yes |
| Probe network / serial connectivity | — | Yes |
| Standalone GUI (tkinter) | — | Yes |

---

## Installation

```bash
pip install toptica-dlcpro-control
```

Or install from source:

```bash
git clone https://github.com/JovanMarkov96/toptica-dlcpro-control.git
cd toptica-dlcpro-control
pip install -e ".[dev]"
```

### Requirements

- Python ≥ 3.8
- `toptica-lasersdk` ≥ 2.0 (Toptica's official Python SDK)
- `pyserial` ≥ 3.5 (for USB serial connections)
- tkinter (standard library, for GUI)

---

## Quick Start

```python
from toptica_dlcpro import TopticaDLCpro

# Connect over Ethernet (default port 1998)
with TopticaDLCpro(host='192.168.178.1') as dlc:
    print(dlc.identify())

    # Read state
    print(f"Temperature: {dlc.get_temperature():.3f} °C")
    print(f"Current:     {dlc.get_current():.3f} mA")
    print(f"Emission:    {'ON' if dlc.get_emission() else 'OFF'}")

    # Set parameters
    dlc.set_temperature(25.0)
    dlc.set_current(80.0)
    dlc.set_emission(True)
```

### USB serial connection

```python
from toptica_dlcpro import TopticaDLCpro, ConnectionType

with TopticaDLCpro(port='COM5', connection_type=ConnectionType.SERIAL) as dlc:
    print(dlc.get_temperature())
```

### Auto-discover devices

```python
from toptica_dlcpro import list_dlcpro_serial_ports, probe_dlcpro_network

# Serial
ports = list_dlcpro_serial_ports()
print("Candidate serial ports:", ports)

# Network
if probe_dlcpro_network('192.168.178.1'):
    print("DLC pro found on network")
```

### Scan control

```python
from toptica_dlcpro import TopticaDLCpro, ScanWaveform

with TopticaDLCpro(host='192.168.178.1') as dlc:
    dlc.set_scan_waveform(ScanWaveform.TRIANGLE)
    dlc.set_scan_frequency(10.0)   # Hz
    dlc.set_scan_amplitude(1.0)    # V
    dlc.set_scan_offset(0.0)       # V
    dlc.set_scan_enabled(True)
```

### Dual-channel instruments

```python
with TopticaDLCpro(host='192.168.178.1', laser_prefix='laser2') as dlc:
    print(dlc.get_temperature())   # reads laser2:dl:tc:temp-act
```

---

## Launch GUI

```bash
dlcpro-gui
# or
python -m toptica_dlcpro.gui_app
# or
python examples/launch_gui.py
```

The GUI provides:
- Ethernet / serial connect and disconnect
- Live temperature and current readback (auto-polling)
- Setpoint control for temperature and current
- TEC and current controller enable/disable toggles
- Emission on/off with keyswitch and interlock status
- Scan panel: frequency, amplitude, offset, waveform, enable
- Lock panel: error signal, PID P/I/D gain, lock enable
- Color-coded status bar

For a read-only live dump of the device state, run `examples/enumerate_read_only_state.py` after connecting to the controller.

---

## Command Coverage

See [docs/COMMAND_COVERAGE.md](docs/COMMAND_COVERAGE.md) for the full parameter
map with implementation status.

---

## Examples

| File | Description |
|------|-------------|
| `examples/basic_connection.py` | Connect, read temperature/current/emission |
| `examples/scan_control.py` | Configure and start a frequency scan |
| `examples/launch_gui.py` | Launch the standalone GUI |

---

## Testing

Tests require no hardware:

```bash
pip install pytest
pytest tests/
```

---

## Legal and Trademark Notice

"Toptica" and "DLC pro" are trademarks of TOPTICA Photonics AG.
This software is an independent open-source project and is not affiliated with,
endorsed by, or sponsored by TOPTICA Photonics AG.

Vendor manuals in `docs/vendor_manuals/` are excluded from version control and
must not be redistributed. They are copyrighted by TOPTICA Photonics AG.

---

## License

MIT License. See [LICENSE](LICENSE).
