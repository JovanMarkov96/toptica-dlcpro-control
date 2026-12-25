#!/usr/bin/env python3
"""
Dump the read-only DLC Pro state that is covered by this package.

This script does not write any device state. It probes the live parameter tree
and prints values or errors for the documented read-only paths.
"""

from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from toptica.lasersdk.client import Client, SerialConnection


READ_ONLY_PATHS = [
    "dl:tc:temp-act",
    "dl:tc:temp-set",
    "dl:tc:enabled",
    "dl:tc:status",
    "dl:cc:current-act",
    "dl:cc:current-set",
    "dl:cc:enabled",
    "dl:cc:status",
    "scan:enabled",
    "scan:frequency",
    "scan:amplitude",
    "scan:offset",
]


def main() -> None:
    port = "COM3"
    laser_prefixes = ["laser1", "laser2"]

    with Client(SerialConnection(port)) as client:
        print(f"Connected on {port}")
        print(f"command_line_available = {client.command_line_available}")
        print(f"monitoring_line_available = {client.monitoring_line_available}")

        for prefix in laser_prefixes:
            print(f"\n=== {prefix} ===")
            for suffix in READ_ONLY_PATHS:
                path = f"{prefix}:{suffix}"
                try:
                    value = client.get(path)
                    print(f"{path} = {value!r}")
                except Exception as exc:
                    print(f"{path} -> {type(exc).__name__}: {exc}")


if __name__ == "__main__":
    main()