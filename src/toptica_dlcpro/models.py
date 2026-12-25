from enum import Enum


class ConnectionType(str, Enum):
    NETWORK = "network"
    SERIAL = "serial"


class ScanWaveform(str, Enum):
    TRIANGLE = "TRI"
    SINE = "SIN"
    SAWTOOTH = "SAW"
