from toptica_dlcpro import (
    ConnectionType,
    ScanWaveform,
    TopticaDLCpro,
    ValidationErrorDLC,
    ConnectionErrorDLC,
    ParameterError,
    TopticaDLCError,
)


# ---------------------------------------------------------------------------
# Laser prefix helper
# ---------------------------------------------------------------------------

def test_laser_prefix_default_is_laser1() -> None:
    dlc = TopticaDLCpro()
    assert dlc._p('dl:tc:temp-act') == 'laser1:dl:tc:temp-act'


def test_laser_prefix_custom_laser2() -> None:
    dlc = TopticaDLCpro(laser_prefix='laser2')
    assert dlc._p('dl:cc:current-set') == 'laser2:dl:cc:current-set'


def test_laser_prefix_roundtrip_scan() -> None:
    dlc = TopticaDLCpro(laser_prefix='laser1')
    assert dlc._p('scan:frequency') == 'laser1:scan:frequency'
    assert dlc._p('scan:shape') == 'laser1:scan:shape'


def test_laser_prefix_roundtrip_lock() -> None:
    dlc = TopticaDLCpro(laser_prefix='laser1')
    assert dlc._p('lock:pid:p-gain') == 'laser1:lock:pid:p-gain'
    assert dlc._p('lock:pid:i-time') == 'laser1:lock:pid:i-time'
    assert dlc._p('lock:pid:d-time') == 'laser1:lock:pid:d-time'


# ---------------------------------------------------------------------------
# Connection type enum
# ---------------------------------------------------------------------------

def test_connection_type_network_string() -> None:
    assert ConnectionType.NETWORK.value == 'network'


def test_connection_type_serial_string() -> None:
    assert ConnectionType.SERIAL.value == 'serial'


def test_connection_type_coercion() -> None:
    assert ConnectionType('network') is ConnectionType.NETWORK
    assert ConnectionType('serial') is ConnectionType.SERIAL


# ---------------------------------------------------------------------------
# ScanWaveform enum
# ---------------------------------------------------------------------------

def test_scan_waveform_values() -> None:
    assert ScanWaveform.TRIANGLE.value == 'TRI'
    assert ScanWaveform.SINE.value == 'SIN'
    assert ScanWaveform.SAWTOOTH.value == 'SAW'


def test_scan_waveform_coercion() -> None:
    assert ScanWaveform('TRI') is ScanWaveform.TRIANGLE
    assert ScanWaveform('SIN') is ScanWaveform.SINE
    assert ScanWaveform('SAW') is ScanWaveform.SAWTOOTH


# ---------------------------------------------------------------------------
# Waveform normalization edge cases
# ---------------------------------------------------------------------------

def test_normalize_waveform_case_insensitive_tri() -> None:
    assert TopticaDLCpro._normalize_waveform('tri') == 'TRI'
    assert TopticaDLCpro._normalize_waveform('Tri') == 'TRI'
    assert TopticaDLCpro._normalize_waveform('TRI') == 'TRI'


def test_normalize_waveform_case_insensitive_sin() -> None:
    assert TopticaDLCpro._normalize_waveform('sin') == 'SIN'
    assert TopticaDLCpro._normalize_waveform('Sin') == 'SIN'


def test_normalize_waveform_case_insensitive_saw() -> None:
    assert TopticaDLCpro._normalize_waveform('saw') == 'SAW'


def test_normalize_waveform_strips_whitespace() -> None:
    assert TopticaDLCpro._normalize_waveform('  TRI  ') == 'TRI'


def test_normalize_waveform_enum_passthrough_all() -> None:
    for wf in ScanWaveform:
        assert TopticaDLCpro._normalize_waveform(wf) == wf.value


def test_normalize_waveform_rejects_unknown() -> None:
    for bad in ('SQUARE', 'RAMP', '', 'T', 'TRIANGLE'):
        try:
            TopticaDLCpro._normalize_waveform(bad)
            assert False, f"expected ValidationErrorDLC for {bad!r}"
        except ValidationErrorDLC:
            pass


# ---------------------------------------------------------------------------
# Validation ranges
# ---------------------------------------------------------------------------

def test_temperature_lower_bound() -> None:
    dlc = TopticaDLCpro.__new__(TopticaDLCpro)
    dlc._client = object()
    try:
        dlc.set_temperature(-51.0)
        assert False
    except ValidationErrorDLC:
        pass


def test_temperature_upper_bound() -> None:
    dlc = TopticaDLCpro.__new__(TopticaDLCpro)
    dlc._client = object()
    try:
        dlc.set_temperature(101.0)
        assert False
    except ValidationErrorDLC:
        pass


def test_temperature_boundary_accepted() -> None:
    dlc = TopticaDLCpro.__new__(TopticaDLCpro)
    dlc._client = object()
    dlc._laser = 'laser1'

    class _FakeClient:
        def set(self, path, value):
            pass

    dlc._client = _FakeClient()
    dlc.set_temperature(-50.0)
    dlc.set_temperature(100.0)


def test_current_zero_accepted() -> None:
    dlc = TopticaDLCpro.__new__(TopticaDLCpro)
    dlc._laser = 'laser1'

    class _FakeClient:
        def set(self, path, value):
            pass

    dlc._client = _FakeClient()
    dlc.set_current(0.0)


def test_scan_frequency_zero_rejected() -> None:
    dlc = TopticaDLCpro.__new__(TopticaDLCpro)
    dlc._client = object()
    try:
        dlc.set_scan_frequency(0.0)
        assert False
    except ValidationErrorDLC:
        pass


def test_scan_amplitude_zero_accepted() -> None:
    dlc = TopticaDLCpro.__new__(TopticaDLCpro)
    dlc._laser = 'laser1'

    class _FakeClient:
        def set(self, path, value):
            pass

    dlc._client = _FakeClient()
    dlc.set_scan_amplitude(0.0)


def test_pid_i_time_zero_rejected() -> None:
    dlc = TopticaDLCpro.__new__(TopticaDLCpro)
    dlc._client = object()
    try:
        dlc.set_pid_i_time(0.0)
        assert False
    except ValidationErrorDLC:
        pass


def test_pid_d_time_zero_accepted() -> None:
    dlc = TopticaDLCpro.__new__(TopticaDLCpro)
    dlc._laser = 'laser1'

    class _FakeClient:
        def set(self, path, value):
            pass

    dlc._client = _FakeClient()
    dlc.set_pid_d_time(0.0)


# ---------------------------------------------------------------------------
# Error hierarchy
# ---------------------------------------------------------------------------

def test_all_errors_inherit_base() -> None:
    assert issubclass(ConnectionErrorDLC, TopticaDLCError)
    assert issubclass(ParameterError, TopticaDLCError)
    assert issubclass(ValidationErrorDLC, TopticaDLCError)


def test_all_errors_inherit_exception() -> None:
    assert issubclass(TopticaDLCError, Exception)
