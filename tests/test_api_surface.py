from toptica_dlcpro import (
    ConnectionType,
    ConnectionErrorDLC,
    ParameterError,
    ScanWaveform,
    TopticaDLCpro,
    TopticaDLCError,
    ValidationErrorDLC,
)


def test_enums_expose_expected_values() -> None:
    assert ConnectionType.NETWORK.value == "network"
    assert ConnectionType.SERIAL.value == "serial"
    assert ScanWaveform.TRIANGLE.value == "TRI"
    assert ScanWaveform.SINE.value == "SIN"
    assert ScanWaveform.SAWTOOTH.value == "SAW"


def test_error_hierarchy() -> None:
    assert issubclass(ConnectionErrorDLC, TopticaDLCError)
    assert issubclass(ParameterError, TopticaDLCError)
    assert issubclass(ValidationErrorDLC, TopticaDLCError)


def test_normalize_waveform_accepts_enum() -> None:
    assert TopticaDLCpro._normalize_waveform(ScanWaveform.TRIANGLE) == "TRI"
    assert TopticaDLCpro._normalize_waveform(ScanWaveform.SINE) == "SIN"


def test_normalize_waveform_accepts_string() -> None:
    assert TopticaDLCpro._normalize_waveform("tri") == "TRI"
    assert TopticaDLCpro._normalize_waveform("SIN") == "SIN"
    assert TopticaDLCpro._normalize_waveform("saw") == "SAW"


def test_normalize_waveform_rejects_invalid() -> None:
    try:
        TopticaDLCpro._normalize_waveform("SQUARE")
        assert False, "expected ValidationErrorDLC"
    except ValidationErrorDLC:
        pass


def test_requires_connection_raises_before_connect() -> None:
    dlc = TopticaDLCpro(host='0.0.0.0')
    try:
        dlc.get_temperature()
        assert False, "expected ConnectionErrorDLC"
    except ConnectionErrorDLC:
        pass


def test_set_temperature_rejects_out_of_range() -> None:
    dlc = TopticaDLCpro.__new__(TopticaDLCpro)
    dlc._client = object()  # fake connected state
    try:
        dlc.set_temperature(200.0)
        assert False, "expected ValidationErrorDLC"
    except ValidationErrorDLC:
        pass


def test_set_current_rejects_negative() -> None:
    dlc = TopticaDLCpro.__new__(TopticaDLCpro)
    dlc._client = object()
    try:
        dlc.set_current(-1.0)
        assert False, "expected ValidationErrorDLC"
    except ValidationErrorDLC:
        pass


def test_set_scan_frequency_rejects_zero() -> None:
    dlc = TopticaDLCpro.__new__(TopticaDLCpro)
    dlc._client = object()
    try:
        dlc.set_scan_frequency(0.0)
        assert False, "expected ValidationErrorDLC"
    except ValidationErrorDLC:
        pass


def test_laser_prefix_default() -> None:
    dlc = TopticaDLCpro()
    assert dlc._p('dl:tc:temp-act') == 'laser1:dl:tc:temp-act'


def test_laser_prefix_custom() -> None:
    dlc = TopticaDLCpro(laser_prefix='laser2')
    assert dlc._p('dl:cc:current-set') == 'laser2:dl:cc:current-set'
