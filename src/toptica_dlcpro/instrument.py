from __future__ import annotations

from typing import Optional, Union

from .errors import ConnectionErrorDLC, ParameterError, ValidationErrorDLC
from .models import ConnectionType, ScanWaveform

ScanWaveformLike = Union[ScanWaveform, str]


class TopticaDLCpro:
    """
    High-level Python wrapper for the Toptica DLC pro laser controller.

    Wraps the toptica-lasersdk ``Client`` for both Ethernet and USB serial
    connections.  Each public method maps directly to a single DLC pro
    parameter read, write, or command execution.

    Parameters
    ----------
    host : str
        IP address of the DLC pro for network connections, e.g. '192.168.178.1'.
        Ignored when *connection_type* is SERIAL.
    port : str
        Serial port string for USB connections, e.g. 'COM5' or '/dev/ttyUSB0'.
        Ignored when *connection_type* is NETWORK.
    connection_type : ConnectionType
        NETWORK (default) or SERIAL.
    laser_prefix : str
        DLC pro laser channel prefix, default 'laser1'.  Use 'laser2' on
        dual-channel instruments.

    Usage
    -----
    ::

        with TopticaDLCpro(host='192.168.178.1') as dlc:
            print(dlc.identify())
            dlc.set_temperature(25.0)
            dlc.set_current(80.0)
            dlc.set_emission(True)

    or without context manager::

        dlc = TopticaDLCpro(port='COM5', connection_type=ConnectionType.SERIAL)
        dlc.connect()
        temp = dlc.get_temperature()
        dlc.disconnect()
    """

    def __init__(
        self,
        host: str = '192.168.178.1',
        port: str = 'COM1',
        connection_type: ConnectionType = ConnectionType.NETWORK,
        laser_prefix: str = 'laser1',
    ) -> None:
        self._host = host
        self._port = port
        self._conn_type = ConnectionType(connection_type)
        self._laser = laser_prefix
        self._client = None

    # ------------------------------------------------------------------
    # Context manager
    # ------------------------------------------------------------------

    def __enter__(self) -> 'TopticaDLCpro':
        self.connect()
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        self.disconnect()

    @property
    def is_connected(self) -> bool:
        return self._client is not None

    # ------------------------------------------------------------------
    # Connection
    # ------------------------------------------------------------------

    def connect(self) -> None:
        if self._client is not None:
            return
        try:
            from toptica.lasersdk.client import Client, NetworkConnection, SerialConnection
            if self._conn_type == ConnectionType.NETWORK:
                conn = NetworkConnection(self._host)
            else:
                conn = SerialConnection(self._port)
            self._client = Client(conn)
            self._client.open()
        except Exception as exc:
            self._client = None
            raise ConnectionErrorDLC(
                f"Failed to connect to DLC pro "
                f"({'network: ' + self._host if self._conn_type == ConnectionType.NETWORK else 'serial: ' + self._port}): {exc}"
            ) from exc

    def disconnect(self) -> None:
        if self._client is None:
            return
        try:
            self._client.close()
        except Exception as exc:
            raise ConnectionErrorDLC(f"Error during disconnect: {exc}") from exc
        finally:
            self._client = None

    # ------------------------------------------------------------------
    # System
    # ------------------------------------------------------------------

    def identify(self) -> str:
        """Return the DLC pro uptime string as an identity check."""
        return str(self._get('system:uptime:txt'))

    def get_firmware_version(self) -> str:
        """Return the firmware version string."""
        return str(self._get('system:firmware:version'))

    def get_serial_number(self) -> str:
        """Return the instrument serial number."""
        return str(self._get('system:serial-number'))

    # ------------------------------------------------------------------
    # Temperature controller — DTC 110
    # All paths confirmed against toptica-lasersdk documentation.
    # ------------------------------------------------------------------

    def get_temperature(self) -> float:
        """Return the measured diode temperature [°C]."""
        return float(self._get(self._p('dl:tc:temp-act')))

    def get_temperature_setpoint(self) -> float:
        """Return the active temperature setpoint [°C]."""
        return float(self._get(self._p('dl:tc:temp-set')))

    def set_temperature(self, celsius: float) -> None:
        """Set the temperature setpoint [°C]."""
        if celsius < -50.0 or celsius > 100.0:
            raise ValidationErrorDLC(f"Temperature {celsius} °C outside plausible range [-50, 100]")
        self._set(self._p('dl:tc:temp-set'), float(celsius))

    def get_tec_enabled(self) -> bool:
        """Return True if the TEC output is enabled."""
        return bool(self._get(self._p('dl:tc:enabled')))

    def set_tec_enabled(self, enabled: bool) -> None:
        """Enable or disable the TEC output."""
        self._set(self._p('dl:tc:enabled'), bool(enabled))

    def get_tec_status(self) -> int:
        """Return the TEC status register value."""
        return int(self._get(self._p('dl:tc:status')))

    # ------------------------------------------------------------------
    # Current controller — DCC 110
    # All paths confirmed against toptica-lasersdk documentation.
    # ------------------------------------------------------------------

    def get_current(self) -> float:
        """Return the measured laser diode current [mA]."""
        return float(self._get(self._p('dl:cc:current-act')))

    def get_current_setpoint(self) -> float:
        """Return the active current setpoint [mA]."""
        return float(self._get(self._p('dl:cc:current-set')))

    def set_current(self, milliamps: float) -> None:
        """Set the laser diode current setpoint [mA].  Must be >= 0."""
        if milliamps < 0:
            raise ValidationErrorDLC("Current setpoint must be >= 0 mA")
        self._set(self._p('dl:cc:current-set'), float(milliamps))

    def get_cc_enabled(self) -> bool:
        """Return True if the current controller output is enabled."""
        return bool(self._get(self._p('dl:cc:enabled')))

    def set_cc_enabled(self, enabled: bool) -> None:
        """Enable or disable the current controller output."""
        self._set(self._p('dl:cc:enabled'), bool(enabled))

    # ------------------------------------------------------------------
    # Emission — DC 110 main controller
    # ------------------------------------------------------------------

    def get_emission(self) -> bool:
        """Return True if laser emission is enabled."""
        return bool(self._get(self._p('dl:emission')))

    def set_emission(self, enabled: bool) -> None:
        """Enable or disable laser emission."""
        cmd = 'on' if enabled else 'off'
        self._exec(self._p(f'dl:emission:{cmd}'))

    def get_keyswitch(self) -> bool:
        """Return True if the front-panel key switch is in the ON position."""
        return bool(self._get(self._p('keyswitch')))

    def get_interlock(self) -> bool:
        """Return True if the interlock circuit is closed (safe to run)."""
        return bool(self._get(self._p('interlock')))

    # ------------------------------------------------------------------
    # Scan controller — SC 110
    # Paths confirmed for 'laser1:scan:frequency'; others need verification
    # on hardware — see docs/COMMAND_COVERAGE.md.
    # ------------------------------------------------------------------

    def get_scan_enabled(self) -> bool:
        """Return True if the scan output is active."""
        return bool(self._get(self._p('scan:enabled')))

    def set_scan_enabled(self, enabled: bool) -> None:
        """Start (True) or stop (False) the scan output."""
        self._set(self._p('scan:enabled'), bool(enabled))

    def get_scan_frequency(self) -> float:
        """Return the scan frequency [Hz]."""
        return float(self._get(self._p('scan:frequency')))

    def set_scan_frequency(self, hz: float) -> None:
        """Set the scan frequency [Hz].  Must be > 0."""
        if hz <= 0:
            raise ValidationErrorDLC("Scan frequency must be > 0 Hz")
        self._set(self._p('scan:frequency'), float(hz))

    def get_scan_amplitude(self) -> float:
        """Return the scan amplitude [V]."""
        return float(self._get(self._p('scan:amplitude')))

    def set_scan_amplitude(self, volts: float) -> None:
        """Set the scan amplitude [V].  Must be >= 0."""
        if volts < 0:
            raise ValidationErrorDLC("Scan amplitude must be >= 0 V")
        self._set(self._p('scan:amplitude'), float(volts))

    def get_scan_offset(self) -> float:
        """Return the scan DC offset [V]."""
        return float(self._get(self._p('scan:offset')))

    def set_scan_offset(self, volts: float) -> None:
        """Set the scan DC offset [V]."""
        self._set(self._p('scan:offset'), float(volts))

    def get_scan_waveform(self) -> str:
        """Return the scan waveform shape string (e.g. 'TRI', 'SIN', 'SAW')."""
        return str(self._get(self._p('scan:shape')))

    def set_scan_waveform(self, waveform: ScanWaveformLike) -> None:
        """Set the scan waveform shape."""
        value = self._normalize_waveform(waveform)
        self._set(self._p('scan:shape'), value)

    # ------------------------------------------------------------------
    # Lock controller — FALC 110
    # Paths are derived from DLC pro parameter naming conventions;
    # verify against firmware on hardware — see docs/COMMAND_COVERAGE.md.
    # ------------------------------------------------------------------

    def get_lock_enabled(self) -> bool:
        """Return True if the lock output is active."""
        return bool(self._get(self._p('lock:enabled')))

    def set_lock_enabled(self, enabled: bool) -> None:
        """Engage (True) or release (False) the lock output."""
        self._set(self._p('lock:enabled'), bool(enabled))

    def get_lock_signal(self) -> float:
        """Return the current error signal input level [V]."""
        return float(self._get(self._p('lock:signal-act')))

    def get_pid_p_gain(self) -> float:
        """Return the PID proportional gain."""
        return float(self._get(self._p('lock:pid:p-gain')))

    def set_pid_p_gain(self, gain: float) -> None:
        """Set the PID proportional gain."""
        self._set(self._p('lock:pid:p-gain'), float(gain))

    def get_pid_i_time(self) -> float:
        """Return the PID integration time [s]."""
        return float(self._get(self._p('lock:pid:i-time')))

    def set_pid_i_time(self, seconds: float) -> None:
        """Set the PID integration time [s].  Must be > 0."""
        if seconds <= 0:
            raise ValidationErrorDLC("Integration time must be > 0 s")
        self._set(self._p('lock:pid:i-time'), float(seconds))

    def get_pid_d_time(self) -> float:
        """Return the PID derivative time [s]."""
        return float(self._get(self._p('lock:pid:d-time')))

    def set_pid_d_time(self, seconds: float) -> None:
        """Set the PID derivative time [s].  Must be >= 0."""
        if seconds < 0:
            raise ValidationErrorDLC("Derivative time must be >= 0 s")
        self._set(self._p('lock:pid:d-time'), float(seconds))

    # ------------------------------------------------------------------
    # Private helpers
    # ------------------------------------------------------------------

    def _p(self, suffix: str) -> str:
        return f'{self._laser}:{suffix}'

    def _get(self, param: str):
        self._require_connection()
        try:
            return self._client.get(param)
        except Exception as exc:
            raise ParameterError(f"Failed to read parameter '{param}': {exc}") from exc

    def _set(self, param: str, value) -> None:
        self._require_connection()
        try:
            self._client.set(param, value)
        except Exception as exc:
            raise ParameterError(f"Failed to set parameter '{param}' = {value!r}: {exc}") from exc

    def _exec(self, cmd: str) -> None:
        self._require_connection()
        try:
            self._client.exec(cmd)
        except Exception as exc:
            raise ParameterError(f"Failed to execute command '{cmd}': {exc}") from exc

    def _require_connection(self) -> None:
        if self._client is None:
            raise ConnectionErrorDLC("DLC pro is not connected")

    @staticmethod
    def _normalize_waveform(value: ScanWaveformLike) -> str:
        if isinstance(value, ScanWaveform):
            return value.value
        if isinstance(value, str):
            normalized = value.strip().upper()
            if normalized in {w.value for w in ScanWaveform}:
                return normalized
        valid = ', '.join(w.value for w in ScanWaveform)
        raise ValidationErrorDLC(f"Invalid waveform. Expected one of: {valid}")
