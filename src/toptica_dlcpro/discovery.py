from __future__ import annotations

from typing import List


def list_dlcpro_serial_ports() -> List[str]:
    """Return serial port names that may host a Toptica DLC pro via USB-CDC."""
    try:
        import serial.tools.list_ports
    except ImportError:
        return []

    candidates: List[str] = []
    for port in serial.tools.list_ports.comports():
        desc = (port.description or '').upper()
        manufacturer = (port.manufacturer or '').upper()
        if 'TOPTICA' in desc or 'TOPTICA' in manufacturer:
            candidates.append(port.device)
        elif 'USB SERIAL' in desc or 'CDC' in desc:
            candidates.append(port.device)
    return candidates


def probe_dlcpro_serial(port: str, timeout_s: float = 2.0) -> bool:
    """Return True if the device on *port* responds to a DLC pro identity query."""
    try:
        from toptica.lasersdk.client import Client, SerialConnection
        with Client(SerialConnection(port)) as c:
            val = c.get('system:uptime:txt')
            return val is not None
    except Exception:
        return False


def probe_dlcpro_network(host: str, timeout_s: float = 2.0) -> bool:
    """Return True if the host responds to a DLC pro identity query."""
    try:
        from toptica.lasersdk.client import Client, NetworkConnection
        with Client(NetworkConnection(host)) as c:
            val = c.get('system:uptime:txt')
            return val is not None
    except Exception:
        return False
