"""
Comprehensive DLC Pro interface — mirrors every tab of the Toptica GUI.

Correct SDK parameter namespaces (verified from toptica-lasersdk v3.3.3 source):
  Piezo   → laser1:dl:pc:*
  Lock    → laser1:dl:lock:*          (NOT laser1:lock:*)
  Lock-in → laser1:dl:lock:lockin:*
  PID     → laser1:dl:lock:pid1:*  /  laser1:dl:lock:pid2:*
  Relock  → laser1:dl:lock:relock:*
  Scope   → laser1:scope:*           (binary data at laser1:scope:data)
  WideScan→ laser1:wide-scan:*

Parameters that return None were not available on the connected hardware.

Usage:
    with DLCProInterface(port='COM3') as dlc:
        state = dlc.get_all_state()
        x, ch1, ch2 = dlc.read_scope_arrays()
"""

from __future__ import annotations

import threading
from array import array
from typing import Optional, Dict, Tuple

from toptica.lasersdk.client import (
    Client, SerialConnection, NetworkConnection, DecopError
)
from toptica.lasersdk.utils.dlcpro import (
    extract_float_arrays, SignalChannel
)


class DLCProInterface:
    """
    Full read/write access to the Toptica DLC Pro, covering every GUI tab:
      CC  – current control
      TC  – temperature control
      PC  – piezo control
      SC  – scan generator (SC 110)
      S&L – Scan & Lock  (lock-in detection + PID feedback)
      RL  – ReLock
      Sig – Signal Display (scope trace readout)
      WS  – Wide Scan

    All getters return None if the parameter does not exist on the hardware.
    All setters return True on success, False on failure.
    """

    def __init__(
        self,
        port: str = 'COM3',
        host: Optional[str] = None,
        laser: str = 'laser1',
    ) -> None:
        self._laser = laser
        self._client: Optional[Client] = None
        # Serialises concurrent GUI access to the shared serial/network client.
        # When two DLCProInterface instances share the same _client (laser1/laser2
        # on the same device), assign dlc2._lock = dlc1._lock after creation.
        self._lock: threading.RLock = threading.RLock()
        if host:
            self._conn = NetworkConnection(host)
        else:
            self._conn = SerialConnection(port)

    # ── context manager ───────────────────────────────────────────────────────

    def __enter__(self) -> 'DLCProInterface':
        self.connect()
        return self

    def __exit__(self, *_) -> None:
        self.disconnect()

    # ── connection ────────────────────────────────────────────────────────────

    def connect(self) -> None:
        if self._client is not None:
            return
        self._client = Client(self._conn)
        self._client.open()

    def disconnect(self) -> None:
        if self._client is None:
            return
        try:
            self._client.close()
        finally:
            self._client = None

    @property
    def is_connected(self) -> bool:
        return self._client is not None

    # ── internal helpers ──────────────────────────────────────────────────────

    def _p(self, suffix: str) -> str:
        return f'{self._laser}:{suffix}'

    def _get(self, path: str, *types):
        with self._lock:
            try:
                return self._client.get(path, *types)
            except (DecopError, Exception):
                return None

    def _set(self, path: str, value) -> bool:
        with self._lock:
            try:
                self._client.set(path, value)
                return True
            except (DecopError, Exception):
                return False

    def _exec(self, cmd: str, *args) -> bool:
        with self._lock:
            try:
                self._client.exec(cmd, *args)
                return True
            except (DecopError, Exception):
                return False

    # ═══════════════════════════════════════════════════════════════════════
    # SYSTEM
    # ═══════════════════════════════════════════════════════════════════════

    def get_firmware_version(self) -> Optional[str]:
        return self._get('fw-ver')

    def get_serial_number(self) -> Optional[str]:
        return self._get('serial-number')

    def get_uptime_text(self) -> Optional[str]:
        return self._get('uptime-txt')

    def get_system_health_text(self) -> Optional[str]:
        return self._get('system-health-txt')

    def get_system_type(self) -> Optional[str]:
        return self._get('system-type')

    # ═══════════════════════════════════════════════════════════════════════
    # TC — Temperature control
    # ═══════════════════════════════════════════════════════════════════════

    def get_temp_actual(self) -> Optional[float]:
        return self._get(self._p('dl:tc:temp-act'))

    def get_temp_setpoint(self) -> Optional[float]:
        return self._get(self._p('dl:tc:temp-set'))

    def set_temp_setpoint(self, celsius: float) -> bool:
        return self._set(self._p('dl:tc:temp-set'), float(celsius))

    def get_tec_enabled(self) -> Optional[bool]:
        return self._get(self._p('dl:tc:enabled'))

    def set_tec_enabled(self, enabled: bool) -> bool:
        return self._set(self._p('dl:tc:enabled'), bool(enabled))

    def get_tec_status(self) -> Optional[int]:
        return self._get(self._p('dl:tc:status'))

    # ═══════════════════════════════════════════════════════════════════════
    # CC — Current control
    # ═══════════════════════════════════════════════════════════════════════

    def get_current_actual(self) -> Optional[float]:
        return self._get(self._p('dl:cc:current-act'))

    def get_current_setpoint(self) -> Optional[float]:
        return self._get(self._p('dl:cc:current-set'))

    def set_current_setpoint(self, milliamps: float) -> bool:
        return self._set(self._p('dl:cc:current-set'), float(milliamps))

    def get_cc_enabled(self) -> Optional[bool]:
        return self._get(self._p('dl:cc:enabled'))

    def set_cc_enabled(self, enabled: bool) -> bool:
        return self._set(self._p('dl:cc:enabled'), bool(enabled))

    def get_cc_emission(self) -> Optional[bool]:
        return self._get(self._p('dl:cc:emission'))

    # ═══════════════════════════════════════════════════════════════════════
    # PC — Piezo control
    # ═══════════════════════════════════════════════════════════════════════

    def get_piezo_voltage_actual(self) -> Optional[float]:
        return self._get(self._p('dl:pc:voltage-act'))

    def get_piezo_voltage_set(self) -> Optional[float]:
        return self._get(self._p('dl:pc:voltage-set'))

    def set_piezo_voltage(self, volts: float) -> bool:
        return self._set(self._p('dl:pc:voltage-set'), float(volts))

    def get_piezo_voltage_min(self) -> Optional[float]:
        return self._get(self._p('dl:pc:voltage-min'))

    def get_piezo_voltage_max(self) -> Optional[float]:
        return self._get(self._p('dl:pc:voltage-max'))

    def get_piezo_enabled(self) -> Optional[bool]:
        return self._get(self._p('dl:pc:enabled'))

    def set_piezo_enabled(self, enabled: bool) -> bool:
        return self._set(self._p('dl:pc:enabled'), bool(enabled))

    # ═══════════════════════════════════════════════════════════════════════
    # SC — Scan generator
    # ═══════════════════════════════════════════════════════════════════════

    def get_scan_enabled(self) -> Optional[bool]:
        return self._get(self._p('scan:enabled'))

    def set_scan_enabled(self, enabled: bool) -> bool:
        return self._set(self._p('scan:enabled'), bool(enabled))

    def get_scan_frequency(self) -> Optional[float]:
        return self._get(self._p('scan:frequency'))

    def set_scan_frequency(self, hz: float) -> bool:
        return self._set(self._p('scan:frequency'), float(hz))

    def get_scan_amplitude(self) -> Optional[float]:
        return self._get(self._p('scan:amplitude'))

    def set_scan_amplitude(self, volts: float) -> bool:
        return self._set(self._p('scan:amplitude'), float(volts))

    def get_scan_offset(self) -> Optional[float]:
        return self._get(self._p('scan:offset'))

    def set_scan_offset(self, volts: float) -> bool:
        return self._set(self._p('scan:offset'), float(volts))

    def get_scan_signal_type(self) -> Optional[int]:
        return self._get(self._p('scan:signal-type'))

    def set_scan_signal_type(self, signal_type: int) -> bool:
        return self._set(self._p('scan:signal-type'), int(signal_type))

    def get_scan_shape(self) -> Optional[str]:
        return self._get(self._p('scan:shape'))

    def set_scan_shape(self, shape: str) -> bool:
        return self._set(self._p('scan:shape'), shape)

    def get_scan_output_channel(self) -> Optional[int]:
        return self._get(self._p('scan:output-channel'))

    def set_scan_output_channel(self, ch: int) -> bool:
        return self._set(self._p('scan:output-channel'), int(ch))

    def get_scan_hold(self) -> Optional[bool]:
        return self._get(self._p('scan:hold'))

    def set_scan_hold(self, hold: bool) -> bool:
        return self._set(self._p('scan:hold'), bool(hold))

    # ═══════════════════════════════════════════════════════════════════════
    # S&L — Lock state and top-level settings
    #
    # IMPORTANT: correct path is laser1:dl:lock:* not laser1:lock:*
    # ═══════════════════════════════════════════════════════════════════════

    def get_lock_state(self) -> Optional[int]:
        return self._get(self._p('dl:lock:state'))

    def get_lock_state_text(self) -> Optional[str]:
        return self._get(self._p('dl:lock:state-txt'))

    def get_lock_enabled(self) -> Optional[bool]:
        return self._get(self._p('dl:lock:lock-enabled'))

    def set_lock_enabled(self, enabled: bool) -> bool:
        return self._set(self._p('dl:lock:lock-enabled'), bool(enabled))

    def get_lock_type(self) -> Optional[int]:
        return self._get(self._p('dl:lock:type'))

    def set_lock_type(self, lock_type: int) -> bool:
        return self._set(self._p('dl:lock:type'), int(lock_type))

    def get_lock_error_channel(self) -> Optional[int]:
        return self._get(self._p('dl:lock:error-channel'))

    def set_lock_error_channel(self, ch: int) -> bool:
        return self._set(self._p('dl:lock:error-channel'), int(ch))

    def get_lock_error_channel_inverted(self) -> Optional[bool]:
        return self._get(self._p('dl:lock:error-channel-inverted'))

    def set_lock_error_channel_inverted(self, inverted: bool) -> bool:
        return self._set(self._p('dl:lock:error-channel-inverted'), bool(inverted))

    def get_lock_setpoint(self) -> Optional[float]:
        return self._get(self._p('dl:lock:setpoint'))

    def set_lock_setpoint(self, value: float) -> bool:
        return self._set(self._p('dl:lock:setpoint'), float(value))

    def get_lock_spectrum_input_channel(self) -> Optional[int]:
        return self._get(self._p('dl:lock:spectrum-input-channel'))

    def set_lock_spectrum_input_channel(self, ch: int) -> bool:
        return self._set(self._p('dl:lock:spectrum-input-channel'), int(ch))

    def get_lock_hold(self) -> Optional[bool]:
        return self._get(self._p('dl:lock:hold'))

    def set_lock_hold(self, hold: bool) -> bool:
        return self._set(self._p('dl:lock:hold'), bool(hold))

    def lock_open(self) -> bool:
        """Engage the lock by setting lock-enabled = True."""
        return self._set(self._p('dl:lock:lock-enabled'), True)

    def lock_close(self) -> bool:
        """Release the lock by setting lock-enabled = False."""
        return self._set(self._p('dl:lock:lock-enabled'), False)

    def lock_find_candidates(self) -> bool:
        """Run the automatic lockpoint candidate search."""
        return self._exec(self._p('dl:lock:find-candidates'))

    def lock_select_lockpoint(self, x: float, y: float, lock_type: int) -> bool:
        """Set lockpoint at (x, y) with the given type."""
        try:
            self._client.exec(self._p('dl:lock:select-lockpoint'), x, y, lock_type)
            return True
        except (DecopError, Exception):
            return False

    # ── Lock-in (modulation / demodulation) ──────────────────────────────────

    def get_lockin_modulation_enabled(self) -> Optional[bool]:
        return self._get(self._p('dl:lock:lockin:modulation-enabled'))

    def set_lockin_modulation_enabled(self, enabled: bool) -> bool:
        return self._set(self._p('dl:lock:lockin:modulation-enabled'), bool(enabled))

    def get_lockin_frequency(self) -> Optional[float]:
        return self._get(self._p('dl:lock:lockin:frequency'))

    def set_lockin_frequency(self, hz: float) -> bool:
        return self._set(self._p('dl:lock:lockin:frequency'), float(hz))

    def get_lockin_amplitude(self) -> Optional[float]:
        return self._get(self._p('dl:lock:lockin:amplitude'))

    def set_lockin_amplitude(self, volts: float) -> bool:
        return self._set(self._p('dl:lock:lockin:amplitude'), float(volts))

    def get_lockin_phase_shift(self) -> Optional[float]:
        return self._get(self._p('dl:lock:lockin:phase-shift'))

    def set_lockin_phase_shift(self, degrees: float) -> bool:
        return self._set(self._p('dl:lock:lockin:phase-shift'), float(degrees))

    def get_lockin_input_channel(self) -> Optional[int]:
        return self._get(self._p('dl:lock:lockin:input-channel'))

    def set_lockin_input_channel(self, ch: int) -> bool:
        return self._set(self._p('dl:lock:lockin:input-channel'), int(ch))

    def get_lockin_modulation_output_channel(self) -> Optional[int]:
        return self._get(self._p('dl:lock:lockin:modulation-output-channel'))

    def set_lockin_modulation_output_channel(self, ch: int) -> bool:
        return self._set(self._p('dl:lock:lockin:modulation-output-channel'), int(ch))

    def get_lockin_lock_level(self) -> Optional[float]:
        return self._get(self._p('dl:lock:lockin:lock-level'))

    def set_lockin_lock_level(self, level: float) -> bool:
        return self._set(self._p('dl:lock:lockin:lock-level'), float(level))

    def lockin_auto_lir_start(self) -> bool:
        """Start automatic lock-in range calibration."""
        return self._exec(self._p('dl:lock:lockin:auto-lir:start'))

    # ── PID 1 ─────────────────────────────────────────────────────────────────

    def get_pid1_enabled(self) -> Optional[bool]:
        return self._get(self._p('dl:lock:pid1:enabled'))

    def set_pid1_enabled(self, enabled: bool) -> bool:
        return self._set(self._p('dl:lock:pid1:enabled'), bool(enabled))

    def get_pid1_all_gain(self) -> Optional[float]:
        return self._get(self._p('dl:lock:pid1:gain:all'))

    def set_pid1_all_gain(self, gain: float) -> bool:
        return self._set(self._p('dl:lock:pid1:gain:all'), float(gain))

    def get_pid1_p_gain(self) -> Optional[float]:
        return self._get(self._p('dl:lock:pid1:gain:p'))

    def set_pid1_p_gain(self, gain: float) -> bool:
        return self._set(self._p('dl:lock:pid1:gain:p'), float(gain))

    def get_pid1_i_gain(self) -> Optional[float]:
        return self._get(self._p('dl:lock:pid1:gain:i'))

    def set_pid1_i_gain(self, gain: float) -> bool:
        return self._set(self._p('dl:lock:pid1:gain:i'), float(gain))

    def get_pid1_d_gain(self) -> Optional[float]:
        return self._get(self._p('dl:lock:pid1:gain:d'))

    def set_pid1_d_gain(self, gain: float) -> bool:
        return self._set(self._p('dl:lock:pid1:gain:d'), float(gain))

    def get_pid1_i_cutoff(self) -> Optional[float]:
        return self._get(self._p('dl:lock:pid1:gain:i-cutoff'))

    def set_pid1_i_cutoff(self, hz: float) -> bool:
        return self._set(self._p('dl:lock:pid1:gain:i-cutoff'), float(hz))

    def get_pid1_i_cutoff_enabled(self) -> Optional[bool]:
        return self._get(self._p('dl:lock:pid1:gain:i-cutoff-enabled'))

    def set_pid1_i_cutoff_enabled(self, enabled: bool) -> bool:
        return self._set(self._p('dl:lock:pid1:gain:i-cutoff-enabled'), bool(enabled))

    def get_pid1_input_channel(self) -> Optional[int]:
        return self._get(self._p('dl:lock:pid1:input-channel'))

    def set_pid1_input_channel(self, ch: int) -> bool:
        return self._set(self._p('dl:lock:pid1:input-channel'), int(ch))

    def get_pid1_output_channel(self) -> Optional[int]:
        return self._get(self._p('dl:lock:pid1:output-channel'))

    def set_pid1_output_channel(self, ch: int) -> bool:
        return self._set(self._p('dl:lock:pid1:output-channel'), int(ch))

    def get_pid1_setpoint(self) -> Optional[float]:
        return self._get(self._p('dl:lock:pid1:setpoint'))

    def set_pid1_setpoint(self, setpoint: float) -> bool:
        return self._set(self._p('dl:lock:pid1:setpoint'), float(setpoint))

    def get_pid1_sign(self) -> Optional[bool]:
        return self._get(self._p('dl:lock:pid1:sign'))

    def set_pid1_sign(self, sign: bool) -> bool:
        return self._set(self._p('dl:lock:pid1:sign'), bool(sign))

    def get_pid1_lock_state(self) -> Optional[bool]:
        return self._get(self._p('dl:lock:pid1:lock-state'))

    def get_pid1_hold_state(self) -> Optional[bool]:
        return self._get(self._p('dl:lock:pid1:hold-state'))

    def get_pid1_regulating_state(self) -> Optional[bool]:
        return self._get(self._p('dl:lock:pid1:regulating-state'))

    # ── PID 2 ─────────────────────────────────────────────────────────────────

    def get_pid2_enabled(self) -> Optional[bool]:
        return self._get(self._p('dl:lock:pid2:enabled'))

    def set_pid2_enabled(self, enabled: bool) -> bool:
        return self._set(self._p('dl:lock:pid2:enabled'), bool(enabled))

    def get_pid2_p_gain(self) -> Optional[float]:
        return self._get(self._p('dl:lock:pid2:gain:p'))

    def set_pid2_p_gain(self, gain: float) -> bool:
        return self._set(self._p('dl:lock:pid2:gain:p'), float(gain))

    def get_pid2_i_gain(self) -> Optional[float]:
        return self._get(self._p('dl:lock:pid2:gain:i'))

    def set_pid2_i_gain(self, gain: float) -> bool:
        return self._set(self._p('dl:lock:pid2:gain:i'), float(gain))

    def get_pid2_d_gain(self) -> Optional[float]:
        return self._get(self._p('dl:lock:pid2:gain:d'))

    def set_pid2_d_gain(self, gain: float) -> bool:
        return self._set(self._p('dl:lock:pid2:gain:d'), float(gain))

    def get_pid2_input_channel(self) -> Optional[int]:
        return self._get(self._p('dl:lock:pid2:input-channel'))

    def set_pid2_input_channel(self, ch: int) -> bool:
        return self._set(self._p('dl:lock:pid2:input-channel'), int(ch))

    def get_pid2_output_channel(self) -> Optional[int]:
        return self._get(self._p('dl:lock:pid2:output-channel'))

    def set_pid2_output_channel(self, ch: int) -> bool:
        return self._set(self._p('dl:lock:pid2:output-channel'), int(ch))

    def get_pid2_lock_state(self) -> Optional[bool]:
        return self._get(self._p('dl:lock:pid2:lock-state'))

    # ── Relock ────────────────────────────────────────────────────────────────

    def get_relock_enabled(self) -> Optional[bool]:
        return self._get(self._p('dl:lock:relock:enabled'))

    def set_relock_enabled(self, enabled: bool) -> bool:
        return self._set(self._p('dl:lock:relock:enabled'), bool(enabled))

    def get_relock_output_channel(self) -> Optional[int]:
        return self._get(self._p('dl:lock:relock:output-channel'))

    def set_relock_output_channel(self, ch: int) -> bool:
        return self._set(self._p('dl:lock:relock:output-channel'), int(ch))

    def get_relock_frequency(self) -> Optional[float]:
        return self._get(self._p('dl:lock:relock:frequency'))

    def set_relock_frequency(self, hz: float) -> bool:
        return self._set(self._p('dl:lock:relock:frequency'), float(hz))

    def get_relock_amplitude(self) -> Optional[float]:
        return self._get(self._p('dl:lock:relock:amplitude'))

    def set_relock_amplitude(self, volts: float) -> bool:
        return self._set(self._p('dl:lock:relock:amplitude'), float(volts))

    def get_relock_delay(self) -> Optional[float]:
        return self._get(self._p('dl:lock:relock:delay'))

    def set_relock_delay(self, seconds: float) -> bool:
        return self._set(self._p('dl:lock:relock:delay'), float(seconds))

    # ── Lock window ───────────────────────────────────────────────────────────

    def get_window_enabled(self) -> Optional[bool]:
        return self._get(self._p('dl:lock:window:enabled'))

    def set_window_enabled(self, enabled: bool) -> bool:
        return self._set(self._p('dl:lock:window:enabled'), bool(enabled))

    def get_window_input_channel(self) -> Optional[int]:
        return self._get(self._p('dl:lock:window:input-channel'))

    def set_window_input_channel(self, ch: int) -> bool:
        return self._set(self._p('dl:lock:window:input-channel'), int(ch))

    def get_window_level_high(self) -> Optional[float]:
        return self._get(self._p('dl:lock:window:level-high'))

    def set_window_level_high(self, volts: float) -> bool:
        return self._set(self._p('dl:lock:window:level-high'), float(volts))

    def get_window_level_low(self) -> Optional[float]:
        return self._get(self._p('dl:lock:window:level-low'))

    def set_window_level_low(self, volts: float) -> bool:
        return self._set(self._p('dl:lock:window:level-low'), float(volts))

    def get_window_hysteresis(self) -> Optional[float]:
        return self._get(self._p('dl:lock:window:level-hysteresis'))

    def set_window_hysteresis(self, volts: float) -> bool:
        return self._set(self._p('dl:lock:window:level-hysteresis'), float(volts))

    # ═══════════════════════════════════════════════════════════════════════
    # Scope — Signal Display
    #
    # The scope captures two channels vs. a selectable X axis signal.
    # Binary data is decoded with toptica.lasersdk.utils.dlcpro.extract_float_arrays.
    #
    # Useful SignalChannel IDs (from toptica.lasersdk.utils.dlcpro.SignalChannel):
    #   LOCK_INPUT_ALIAS = 100  ← absorption / "Lock Input" (red trace)
    #   LOCKIN_OUTPUT    =  30  ← error signal (blue "Lock-In Output" trace)
    #   DL_PIEZO_VOLTAGE =  50  ← piezo voltage (X axis)
    #   FINE_IN1         =   0  ← external BNC Fine In 1
    #   FINE_IN2         =   1  ← external BNC Fine In 2
    #   FAST_IN3         =   2  ← external BNC Fast In 3
    #   SCAN_OUTPUT      =  34  ← scan generator output
    # ═══════════════════════════════════════════════════════════════════════

    SignalChannel = SignalChannel  # re-export for caller convenience

    def get_scope_channel1_signal(self) -> Optional[int]:
        return self._get(self._p('scope:channel1:signal'))

    def set_scope_channel1_signal(self, signal_id: int) -> bool:
        return self._set(self._p('scope:channel1:signal'), int(signal_id))

    def get_scope_channel1_enabled(self) -> Optional[bool]:
        return self._get(self._p('scope:channel1:enabled'))

    def set_scope_channel1_enabled(self, enabled: bool) -> bool:
        return self._set(self._p('scope:channel1:enabled'), bool(enabled))

    def get_scope_channel2_signal(self) -> Optional[int]:
        return self._get(self._p('scope:channel2:signal'))

    def set_scope_channel2_signal(self, signal_id: int) -> bool:
        return self._set(self._p('scope:channel2:signal'), int(signal_id))

    def get_scope_channel2_enabled(self) -> Optional[bool]:
        return self._get(self._p('scope:channel2:enabled'))

    def set_scope_channel2_enabled(self, enabled: bool) -> bool:
        return self._set(self._p('scope:channel2:enabled'), bool(enabled))

    def get_scope_x_signal(self) -> Optional[int]:
        return self._get(self._p('scope:channelx:xy-signal'))

    def set_scope_x_signal(self, signal_id: int) -> bool:
        return self._set(self._p('scope:channelx:xy-signal'), int(signal_id))

    def get_scope_timescale(self) -> Optional[float]:
        return self._get(self._p('scope:timescale'))

    def set_scope_timescale(self, seconds: float) -> bool:
        return self._set(self._p('scope:timescale'), float(seconds))

    def get_scope_update_rate(self) -> Optional[int]:
        return self._get(self._p('scope:update-rate'))

    def set_scope_update_rate(self, rate: int) -> bool:
        return self._set(self._p('scope:update-rate'), int(rate))

    def get_scope_variant(self) -> Optional[int]:
        return self._get(self._p('scope:variant'))

    def set_scope_variant(self, variant: int) -> bool:
        return self._set(self._p('scope:variant'), int(variant))

    def setup_scope_xy(
        self,
        ch1_signal: int = SignalChannel.LOCK_INPUT_ALIAS,
        ch2_signal: int = SignalChannel.LOCKIN_OUTPUT,
        x_signal: int = SignalChannel.DL_PIEZO_VOLTAGE,
    ) -> None:
        """Configure the scope for XY mode: absorption + error signal vs. piezo voltage."""
        self.set_scope_x_signal(x_signal)
        self.set_scope_channel1_signal(ch1_signal)
        self.set_scope_channel2_signal(ch2_signal)

    def read_scope_raw(self) -> Optional[bytes]:
        """Read the raw binary scope data packet."""
        return self._get(self._p('scope:data'), bytes)

    def read_scope_data(self) -> Dict[str, array]:
        """
        Read scope waveform data, decoded to float arrays.

        Returns dict with keys present in the data:
          'x'  — X axis (e.g. piezo voltage)
          'a'  — Channel 1 (absorption signal)
          'b'  — Channel 2 (lock-in error signal)
        Returns {} if scope data is unavailable.
        """
        raw = self.read_scope_raw()
        if not raw:
            return {}
        try:
            result = extract_float_arrays('xaAbByY', raw)
            return result
        except Exception:
            return {}

    def read_scope_diagnostic(self) -> str:
        """Return a human-readable summary of the raw scope data for debugging."""
        from toptica.lasersdk.utils.dlcpro import _binary_data_blocks
        raw = self.read_scope_raw()
        if not raw:
            return "scope:data returned None (read failed)"
        lines = [f"raw={len(raw)} bytes, ch1_signal={self.get_scope_channel1_signal()}, "
                 f"ch2_signal={self.get_scope_channel2_signal()}, variant={self.get_scope_variant()}"]
        try:
            for blk in _binary_data_blocks(raw):
                lines.append(f"  block '{blk.id}': {len(blk.payload)} bytes "
                             f"({'float32 × ' + str(len(blk.payload)//4) if len(blk.payload)%4==0 else 'raw'})")
        except Exception as e:
            lines.append(f"  parse error: {e}")
        return "\n".join(lines)

    def read_scope_arrays(self):
        """
        Read scope data as numpy arrays.

        Returns (x, ch1, ch2) — all numpy float32 arrays.
        Missing channels return empty arrays.
        Requires numpy.
        """
        import numpy as np
        data = self.read_scope_data()
        # XY mode (variant=0): device sends 'x'=X axis, 'y'=CH1, 'Y'=CH2
        # Time/Freq modes may use 'a'/'b' or 'A'/'B' — keep as fallbacks
        x   = np.array(data.get('x', []), dtype=np.float32)
        ch1 = np.array(data.get('y', data.get('a', data.get('A', []))), dtype=np.float32)
        ch2 = np.array(data.get('Y', data.get('b', data.get('B', []))), dtype=np.float32)
        return x, ch1, ch2

    # ═══════════════════════════════════════════════════════════════════════
    # Wide scan
    # ═══════════════════════════════════════════════════════════════════════

    def get_wide_scan_state(self) -> Optional[int]:
        return self._get(self._p('wide-scan:state'))

    def get_wide_scan_state_text(self) -> Optional[str]:
        return self._get(self._p('wide-scan:state-txt'))

    def get_wide_scan_begin(self) -> Optional[float]:
        return self._get(self._p('wide-scan:scan-begin'))

    def set_wide_scan_begin(self, volts: float) -> bool:
        return self._set(self._p('wide-scan:scan-begin'), float(volts))

    def get_wide_scan_end(self) -> Optional[float]:
        return self._get(self._p('wide-scan:scan-end'))

    def set_wide_scan_end(self, volts: float) -> bool:
        return self._set(self._p('wide-scan:scan-end'), float(volts))

    def get_wide_scan_speed(self) -> Optional[float]:
        return self._get(self._p('wide-scan:speed'))

    def set_wide_scan_speed(self, speed: float) -> bool:
        return self._set(self._p('wide-scan:speed'), float(speed))

    def get_wide_scan_value_actual(self) -> Optional[float]:
        return self._get(self._p('wide-scan:value-act'))

    def get_wide_scan_offset(self) -> Optional[float]:
        return self._get(self._p('wide-scan:offset'))

    def set_wide_scan_offset(self, volts: float) -> bool:
        return self._set(self._p('wide-scan:offset'), float(volts))

    def get_wide_scan_amplitude(self) -> Optional[float]:
        return self._get(self._p('wide-scan:amplitude'))

    def set_wide_scan_amplitude(self, volts: float) -> bool:
        return self._set(self._p('wide-scan:amplitude'), float(volts))

    def get_wide_scan_output_channel(self) -> Optional[int]:
        return self._get(self._p('wide-scan:output-channel'))

    def wide_scan_start(self) -> bool:
        return self._exec(self._p('wide-scan:start'))

    def wide_scan_stop(self) -> bool:
        return self._exec(self._p('wide-scan:stop'))

    # ═══════════════════════════════════════════════════════════════════════
    # CC external-input — Feed Forward (piezo → current compensation)
    #
    # Paths: laser1:dl:cc:external-input:*
    # The GUI "Feed Forward" section. When scanning the piezo, this
    # injects a proportional current change to keep the laser in single mode.
    # ═══════════════════════════════════════════════════════════════════════

    def get_cc_feedforward_enabled(self) -> Optional[bool]:
        return self._get(self._p('dl:cc:external-input:enabled'))

    def set_cc_feedforward_enabled(self, enabled: bool) -> bool:
        return self._set(self._p('dl:cc:external-input:enabled'), bool(enabled))

    def get_cc_feedforward_signal(self) -> Optional[int]:
        return self._get(self._p('dl:cc:external-input:signal'))

    def set_cc_feedforward_signal(self, signal_id: int) -> bool:
        return self._set(self._p('dl:cc:external-input:signal'), int(signal_id))

    def get_cc_feedforward_factor(self) -> Optional[float]:
        """Feed forward factor [mA/V]."""
        return self._get(self._p('dl:cc:external-input:factor'))

    def set_cc_feedforward_factor(self, ma_per_v: float) -> bool:
        return self._set(self._p('dl:cc:external-input:factor'), float(ma_per_v))

    # ═══════════════════════════════════════════════════════════════════════
    # PC external-input — Analog Remote Control
    # PC output-filter — Slew Rate
    # ═══════════════════════════════════════════════════════════════════════

    def get_pc_arc_enabled(self) -> Optional[bool]:
        return self._get(self._p('dl:pc:external-input:enabled'))

    def set_pc_arc_enabled(self, enabled: bool) -> bool:
        return self._set(self._p('dl:pc:external-input:enabled'), bool(enabled))

    def get_pc_arc_signal(self) -> Optional[int]:
        return self._get(self._p('dl:pc:external-input:signal'))

    def set_pc_arc_signal(self, signal_id: int) -> bool:
        return self._set(self._p('dl:pc:external-input:signal'), int(signal_id))

    def get_pc_arc_factor(self) -> Optional[float]:
        """ARC factor [V/V]."""
        return self._get(self._p('dl:pc:external-input:factor'))

    def set_pc_arc_factor(self, v_per_v: float) -> bool:
        return self._set(self._p('dl:pc:external-input:factor'), float(v_per_v))

    def get_pc_slew_rate(self) -> Optional[float]:
        """Piezo slew rate [V/s]."""
        return self._get(self._p('dl:pc:output-filter:slew-rate'))

    def set_pc_slew_rate(self, v_per_s: float) -> bool:
        return self._set(self._p('dl:pc:output-filter:slew-rate'), float(v_per_s))

    def get_pc_slew_rate_enabled(self) -> Optional[bool]:
        return self._get(self._p('dl:pc:output-filter:slew-rate-enabled'))

    def set_pc_slew_rate_enabled(self, enabled: bool) -> bool:
        return self._set(self._p('dl:pc:output-filter:slew-rate-enabled'), bool(enabled))

    # ═══════════════════════════════════════════════════════════════════════
    # TC external-input — Analog Remote Control
    # ═══════════════════════════════════════════════════════════════════════

    def get_tc_arc_enabled(self) -> Optional[bool]:
        return self._get(self._p('dl:tc:external-input:enabled'))

    def set_tc_arc_enabled(self, enabled: bool) -> bool:
        return self._set(self._p('dl:tc:external-input:enabled'), bool(enabled))

    def get_tc_arc_factor(self) -> Optional[float]:
        """ARC factor [K/V]."""
        return self._get(self._p('dl:tc:external-input:factor'))

    def set_tc_arc_factor(self, k_per_v: float) -> bool:
        return self._set(self._p('dl:tc:external-input:factor'), float(k_per_v))

    # ═══════════════════════════════════════════════════════════════════════
    # S&L extra — lock-without-lockpoint, pid-selection
    # ═══════════════════════════════════════════════════════════════════════

    def get_lock_without_lockpoint(self) -> Optional[bool]:
        """If True, lock engages without requiring a pre-selected lockpoint."""
        return self._get(self._p('dl:lock:lock-without-lockpoint'))

    def set_lock_without_lockpoint(self, enabled: bool) -> bool:
        return self._set(self._p('dl:lock:lock-without-lockpoint'), bool(enabled))

    def get_lock_pid_selection(self) -> Optional[int]:
        """Which PID controller is active (0=PID1, 1=PID2, etc.)."""
        return self._get(self._p('dl:lock:pid-selection'))

    def set_lock_pid_selection(self, pid: int) -> bool:
        return self._set(self._p('dl:lock:pid-selection'), int(pid))

    # ═══════════════════════════════════════════════════════════════════════
    # Stabilization 1 — Power Stabilization
    #
    # Paths: laser1:power-stabilization:*
    # The "Stabilization 1" GUI tab. Locks laser output power via PID
    # feedback (typically to current). Not the same as the frequency lock.
    # ═══════════════════════════════════════════════════════════════════════

    def get_pwrstab_enabled(self) -> Optional[bool]:
        return self._get(self._p('power-stabilization:enabled'))

    def set_pwrstab_enabled(self, enabled: bool) -> bool:
        return self._set(self._p('power-stabilization:enabled'), bool(enabled))

    def get_pwrstab_input_channel(self) -> Optional[int]:
        return self._get(self._p('power-stabilization:input-channel'))

    def set_pwrstab_input_channel(self, ch: int) -> bool:
        return self._set(self._p('power-stabilization:input-channel'), int(ch))

    def get_pwrstab_setpoint(self) -> Optional[float]:
        """Power setpoint [mW]."""
        return self._get(self._p('power-stabilization:setpoint'))

    def set_pwrstab_setpoint(self, mw: float) -> bool:
        return self._set(self._p('power-stabilization:setpoint'), float(mw))

    def get_pwrstab_actual_power(self) -> Optional[float]:
        """Actual measured power [mW]."""
        return self._get(self._p('power-stabilization:input-channel-value-act'))

    def get_pwrstab_state(self) -> Optional[int]:
        return self._get(self._p('power-stabilization:state'))

    def get_pwrstab_p_gain(self) -> Optional[float]:
        return self._get(self._p('power-stabilization:gain:p'))

    def set_pwrstab_p_gain(self, gain: float) -> bool:
        return self._set(self._p('power-stabilization:gain:p'), float(gain))

    def get_pwrstab_i_gain(self) -> Optional[float]:
        return self._get(self._p('power-stabilization:gain:i'))

    def set_pwrstab_i_gain(self, gain: float) -> bool:
        return self._set(self._p('power-stabilization:gain:i'), float(gain))

    def get_pwrstab_d_gain(self) -> Optional[float]:
        return self._get(self._p('power-stabilization:gain:d'))

    def set_pwrstab_d_gain(self, gain: float) -> bool:
        return self._set(self._p('power-stabilization:gain:d'), float(gain))

    def get_pwrstab_hold_on_unlock(self) -> Optional[bool]:
        return self._get(self._p('power-stabilization:hold-output-on-unlock'))

    def set_pwrstab_hold_on_unlock(self, hold: bool) -> bool:
        return self._set(self._p('power-stabilization:hold-output-on-unlock'), bool(hold))

    def get_pwrstab_window_enabled(self) -> Optional[bool]:
        return self._get(self._p('power-stabilization:window:enabled'))

    def set_pwrstab_window_enabled(self, enabled: bool) -> bool:
        return self._set(self._p('power-stabilization:window:enabled'), bool(enabled))

    def get_pwrstab_window_level_low(self) -> Optional[float]:
        return self._get(self._p('power-stabilization:window:level-low'))

    def set_pwrstab_window_level_low(self, mw: float) -> bool:
        return self._set(self._p('power-stabilization:window:level-low'), float(mw))

    def get_pwrstab_window_hysteresis(self) -> Optional[float]:
        return self._get(self._p('power-stabilization:window:level-hysteresis'))

    def set_pwrstab_window_hysteresis(self, mw: float) -> bool:
        return self._set(self._p('power-stabilization:window:level-hysteresis'), float(mw))

    # ═══════════════════════════════════════════════════════════════════════
    # Convenience: full state snapshot (for LLM context)
    # ═══════════════════════════════════════════════════════════════════════

    def get_all_state(self) -> dict:
        """
        Read every parameter and return as a nested dict.
        None values = parameter not available on this hardware.
        Safe to serialise as JSON for LLM context.
        """
        return {
            'system': {
                'firmware': self.get_firmware_version(),
                'serial': self.get_serial_number(),
                'uptime': self.get_uptime_text(),
                'health': self.get_system_health_text(),
            },
            'temperature': {
                'actual_c': self.get_temp_actual(),
                'setpoint_c': self.get_temp_setpoint(),
                'tec_enabled': self.get_tec_enabled(),
                'tec_status': self.get_tec_status(),
            },
            'current': {
                'actual_ma': self.get_current_actual(),
                'setpoint_ma': self.get_current_setpoint(),
                'enabled': self.get_cc_enabled(),
            },
            'piezo': {
                'voltage_actual_v': self.get_piezo_voltage_actual(),
                'voltage_set_v': self.get_piezo_voltage_set(),
                'voltage_min_v': self.get_piezo_voltage_min(),
                'voltage_max_v': self.get_piezo_voltage_max(),
                'enabled': self.get_piezo_enabled(),
            },
            'scan': {
                'enabled': self.get_scan_enabled(),
                'frequency_hz': self.get_scan_frequency(),
                'amplitude_v': self.get_scan_amplitude(),
                'offset_v': self.get_scan_offset(),
                'signal_type': self.get_scan_signal_type(),
                'shape': self.get_scan_shape(),
                'output_channel': self.get_scan_output_channel(),
                'hold': self.get_scan_hold(),
            },
            'lock': {
                'state': self.get_lock_state(),
                'state_text': self.get_lock_state_text(),
                'enabled': self.get_lock_enabled(),
                'type': self.get_lock_type(),
                'error_channel': self.get_lock_error_channel(),
                'error_channel_inverted': self.get_lock_error_channel_inverted(),
                'setpoint': self.get_lock_setpoint(),
                'spectrum_input_channel': self.get_lock_spectrum_input_channel(),
                'hold': self.get_lock_hold(),
            },
            'lockin': {
                'modulation_enabled': self.get_lockin_modulation_enabled(),
                'frequency_hz': self.get_lockin_frequency(),
                'amplitude_v': self.get_lockin_amplitude(),
                'phase_shift_deg': self.get_lockin_phase_shift(),
                'input_channel': self.get_lockin_input_channel(),
                'modulation_output_channel': self.get_lockin_modulation_output_channel(),
                'lock_level': self.get_lockin_lock_level(),
            },
            'pid1': {
                'enabled': self.get_pid1_enabled(),
                'all_gain': self.get_pid1_all_gain(),
                'p_gain': self.get_pid1_p_gain(),
                'i_gain': self.get_pid1_i_gain(),
                'd_gain': self.get_pid1_d_gain(),
                'i_cutoff_hz': self.get_pid1_i_cutoff(),
                'i_cutoff_enabled': self.get_pid1_i_cutoff_enabled(),
                'input_channel': self.get_pid1_input_channel(),
                'output_channel': self.get_pid1_output_channel(),
                'setpoint': self.get_pid1_setpoint(),
                'sign': self.get_pid1_sign(),
                'lock_state': self.get_pid1_lock_state(),
                'regulating': self.get_pid1_regulating_state(),
            },
            'pid2': {
                'enabled': self.get_pid2_enabled(),
                'p_gain': self.get_pid2_p_gain(),
                'i_gain': self.get_pid2_i_gain(),
                'd_gain': self.get_pid2_d_gain(),
                'input_channel': self.get_pid2_input_channel(),
                'output_channel': self.get_pid2_output_channel(),
                'lock_state': self.get_pid2_lock_state(),
            },
            'relock': {
                'enabled': self.get_relock_enabled(),
                'output_channel': self.get_relock_output_channel(),
                'frequency_hz': self.get_relock_frequency(),
                'amplitude_v': self.get_relock_amplitude(),
                'delay_s': self.get_relock_delay(),
            },
            'lock_window': {
                'enabled': self.get_window_enabled(),
                'input_channel': self.get_window_input_channel(),
                'high_v': self.get_window_level_high(),
                'low_v': self.get_window_level_low(),
                'hysteresis_v': self.get_window_hysteresis(),
            },
            'scope': {
                'variant': self.get_scope_variant(),
                'update_rate': self.get_scope_update_rate(),
                'timescale_s': self.get_scope_timescale(),
                'channel1_signal': self.get_scope_channel1_signal(),
                'channel2_signal': self.get_scope_channel2_signal(),
                'x_signal': self.get_scope_x_signal(),
            },
            'wide_scan': {
                'state': self.get_wide_scan_state(),
                'state_text': self.get_wide_scan_state_text(),
                'begin_v': self.get_wide_scan_begin(),
                'end_v': self.get_wide_scan_end(),
                'speed': self.get_wide_scan_speed(),
                'value_actual_v': self.get_wide_scan_value_actual(),
                'offset_v': self.get_wide_scan_offset(),
                'amplitude_v': self.get_wide_scan_amplitude(),
            },
        }
