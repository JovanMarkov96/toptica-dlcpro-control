from __future__ import annotations

import threading
import tkinter as tk
from tkinter import messagebox, ttk
from typing import Optional

from .errors import TopticaDLCError, ValidationErrorDLC
from .instrument import TopticaDLCpro
from .models import ConnectionType, ScanWaveform

_POLL_INTERVAL_MS = 1000  # live readback cadence

_COLOR_BG = "#1e1e1e"
_COLOR_PANEL = "#2d2d2d"
_COLOR_ENTRY = "#3c3c3c"
_COLOR_FG = "#d4d4d4"
_COLOR_ACCENT = "#569cd6"
_COLOR_OK = "#4ec94e"
_COLOR_WARN = "#ce9178"
_COLOR_ERR = "#f44747"
_COLOR_ON = "#4ec94e"
_COLOR_OFF = "#888888"


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _label(parent, text, **kw):
    return tk.Label(parent, text=text, bg=_COLOR_PANEL, fg=_COLOR_FG,
                    font=("Segoe UI", 9), **kw)


def _entry(parent, textvariable, width=12):
    return tk.Entry(parent, textvariable=textvariable, width=width,
                    bg=_COLOR_ENTRY, fg=_COLOR_FG, insertbackground=_COLOR_FG,
                    relief="flat", font=("Segoe UI", 9))


def _button(parent, text, command, width=14, color=None):
    bg = color or _COLOR_ACCENT
    return tk.Button(parent, text=text, command=command, width=width,
                     bg=bg, fg="white", relief="flat", activebackground=bg,
                     font=("Segoe UI", 9, "bold"), cursor="hand2")


def _separator(parent):
    return ttk.Separator(parent, orient="horizontal")


# ---------------------------------------------------------------------------
# Status bar
# ---------------------------------------------------------------------------

class _StatusBar(tk.Label):
    def __init__(self, parent):
        super().__init__(parent, text="Ready", anchor="w", bd=1,
                         relief="sunken", bg=_COLOR_PANEL, fg=_COLOR_FG,
                         font=("Segoe UI", 9), padx=6)

    def set(self, msg: str, color: str = _COLOR_FG):
        self.configure(text=msg, fg=color)
        self.update_idletasks()

    def ok(self, msg: str):
        self.set(msg, _COLOR_OK)

    def working(self, msg: str):
        self.set(msg, _COLOR_ACCENT)

    def error(self, msg: str):
        self.set(msg, _COLOR_ERR)

    def warn(self, msg: str):
        self.set(msg, _COLOR_WARN)


# ---------------------------------------------------------------------------
# LED indicator
# ---------------------------------------------------------------------------

class _LED(tk.Canvas):
    def __init__(self, parent, size=14):
        super().__init__(parent, width=size, height=size,
                         bg=_COLOR_PANEL, highlightthickness=0)
        self._size = size
        self._oval = self.create_oval(2, 2, size - 2, size - 2,
                                      fill=_COLOR_OFF, outline="")

    def set_state(self, on: bool):
        self.itemconfigure(self._oval, fill=_COLOR_ON if on else _COLOR_OFF)


# ---------------------------------------------------------------------------
# Connection frame
# ---------------------------------------------------------------------------

class _ConnectionFrame(tk.LabelFrame):
    def __init__(self, parent, app: "DLCproApp"):
        super().__init__(parent, text=" Connection ", bg=_COLOR_PANEL,
                         fg=_COLOR_ACCENT, font=("Segoe UI", 9, "bold"),
                         relief="groove", padx=8, pady=6)
        self._app = app

        # Connection type
        self._conn_type = tk.StringVar(value="network")
        r_net = tk.Radiobutton(self, text="Ethernet", variable=self._conn_type,
                               value="network", bg=_COLOR_PANEL, fg=_COLOR_FG,
                               selectcolor=_COLOR_ENTRY, activebackground=_COLOR_PANEL,
                               font=("Segoe UI", 9), command=self._on_type_change)
        r_ser = tk.Radiobutton(self, text="Serial", variable=self._conn_type,
                               value="serial", bg=_COLOR_PANEL, fg=_COLOR_FG,
                               selectcolor=_COLOR_ENTRY, activebackground=_COLOR_PANEL,
                               font=("Segoe UI", 9), command=self._on_type_change)
        r_net.grid(row=0, column=0, sticky="w")
        r_ser.grid(row=0, column=1, sticky="w")

        # Host
        _label(self, "Host / IP:").grid(row=1, column=0, sticky="w", pady=2)
        self._host_var = tk.StringVar(value="192.168.178.1")
        self._host_entry = _entry(self, self._host_var, width=18)
        self._host_entry.grid(row=1, column=1, columnspan=2, sticky="ew", pady=2)

        # Serial port
        _label(self, "Serial port:").grid(row=2, column=0, sticky="w", pady=2)
        self._port_var = tk.StringVar(value="COM1")
        self._port_entry = _entry(self, self._port_var, width=18)
        self._port_entry.grid(row=2, column=1, columnspan=2, sticky="ew", pady=2)
        self._port_entry.configure(state="disabled")

        # Laser prefix
        _label(self, "Laser prefix:").grid(row=3, column=0, sticky="w", pady=2)
        self._prefix_var = tk.StringVar(value="laser1")
        _entry(self, self._prefix_var, width=8).grid(row=3, column=1, sticky="w", pady=2)

        # Connect / Disconnect
        self._btn_connect = _button(self, "Connect", app.connect, width=10)
        self._btn_connect.grid(row=4, column=0, pady=6, padx=(0, 4))
        self._btn_disconnect = _button(self, "Disconnect", app.disconnect,
                                       width=10, color="#555555")
        self._btn_disconnect.grid(row=4, column=1, pady=6)

        # Info labels
        _separator(self).grid(row=5, column=0, columnspan=3, sticky="ew", pady=4)
        _label(self, "Firmware:").grid(row=6, column=0, sticky="w")
        self._fw_var = tk.StringVar(value="—")
        tk.Label(self, textvariable=self._fw_var, bg=_COLOR_PANEL,
                 fg=_COLOR_ACCENT, font=("Segoe UI", 9)).grid(row=6, column=1,
                                                               columnspan=2, sticky="w")
        _label(self, "Serial #:").grid(row=7, column=0, sticky="w")
        self._sn_var = tk.StringVar(value="—")
        tk.Label(self, textvariable=self._sn_var, bg=_COLOR_PANEL,
                 fg=_COLOR_ACCENT, font=("Segoe UI", 9)).grid(row=7, column=1,
                                                               columnspan=2, sticky="w")

    def _on_type_change(self):
        is_net = self._conn_type.get() == "network"
        self._host_entry.configure(state="normal" if is_net else "disabled")
        self._port_entry.configure(state="disabled" if is_net else "normal")

    @property
    def host(self) -> str:
        return self._host_var.get().strip()

    @property
    def port(self) -> str:
        return self._port_var.get().strip()

    @property
    def conn_type(self) -> ConnectionType:
        return ConnectionType(self._conn_type.get())

    @property
    def laser_prefix(self) -> str:
        return self._prefix_var.get().strip() or "laser1"

    def set_info(self, firmware: str, serial: str):
        self._fw_var.set(firmware)
        self._sn_var.set(serial)

    def clear_info(self):
        self._fw_var.set("—")
        self._sn_var.set("—")


# ---------------------------------------------------------------------------
# Safety indicators frame
# ---------------------------------------------------------------------------

class _SafetyFrame(tk.LabelFrame):
    def __init__(self, parent):
        super().__init__(parent, text=" Status ", bg=_COLOR_PANEL,
                         fg=_COLOR_ACCENT, font=("Segoe UI", 9, "bold"),
                         relief="groove", padx=8, pady=6)

        for row, (label, attr) in enumerate([
            ("Keyswitch", "_led_key"),
            ("Interlock", "_led_ilock"),
            ("Emission", "_led_emission"),
        ]):
            led = _LED(self)
            led.grid(row=row, column=0, padx=(0, 6), pady=3)
            _label(self, label).grid(row=row, column=1, sticky="w")
            setattr(self, attr, led)

    def update(self, keyswitch: bool, interlock: bool, emission: bool):
        self._led_key.set_state(keyswitch)
        self._led_ilock.set_state(interlock)
        self._led_emission.set_state(emission)


# ---------------------------------------------------------------------------
# Temperature tab
# ---------------------------------------------------------------------------

class _TempTab(tk.Frame):
    def __init__(self, parent):
        super().__init__(parent, bg=_COLOR_PANEL)

        _label(self, "Actual temperature:").grid(row=0, column=0, sticky="w", padx=8, pady=6)
        self._actual_var = tk.StringVar(value="— °C")
        tk.Label(self, textvariable=self._actual_var, bg=_COLOR_PANEL,
                 fg=_COLOR_OK, font=("Segoe UI", 11, "bold")).grid(row=0, column=1, sticky="w", padx=8)

        _label(self, "Setpoint [°C]:").grid(row=1, column=0, sticky="w", padx=8, pady=4)
        self._sp_var = tk.StringVar(value="25.0")
        _entry(self, self._sp_var, width=10).grid(row=1, column=1, sticky="w", padx=8)

        self._btn_apply = _button(self, "Apply setpoint", self._apply, width=14)
        self._btn_apply.grid(row=2, column=0, columnspan=2, pady=8, padx=8, sticky="w")

        _separator(self).grid(row=3, column=0, columnspan=3, sticky="ew", padx=8, pady=4)

        _label(self, "TEC output:").grid(row=4, column=0, sticky="w", padx=8)
        self._tec_led = _LED(self)
        self._tec_led.grid(row=4, column=1, sticky="w", padx=8, pady=4)
        self._btn_tec = _button(self, "TEC ON", self._toggle_tec, width=10)
        self._btn_tec.grid(row=4, column=2, padx=8)

        self._tec_on = False
        self._app: Optional["DLCproApp"] = None

    def bind_app(self, app: "DLCproApp"):
        self._app = app

    def _apply(self):
        if not self._app:
            return
        try:
            val = float(self._sp_var.get())
        except ValueError:
            self._app.status.warn("Invalid temperature value")
            return
        self._app._run(lambda: self._app.dlc.set_temperature(val),
                       f"Temperature setpoint → {val:.2f} °C")

    def _toggle_tec(self):
        if not self._app:
            return
        new_state = not self._tec_on
        self._app._run(lambda: self._app.dlc.set_tec_enabled(new_state),
                       f"TEC {'enabled' if new_state else 'disabled'}")

    def update_actual(self, temp: float):
        self._actual_var.set(f"{temp:.3f} °C")

    def update_tec(self, enabled: bool):
        self._tec_on = enabled
        self._tec_led.set_state(enabled)
        self._btn_tec.configure(text="TEC ON" if not enabled else "TEC OFF")


# ---------------------------------------------------------------------------
# Current tab
# ---------------------------------------------------------------------------

class _CurrentTab(tk.Frame):
    def __init__(self, parent):
        super().__init__(parent, bg=_COLOR_PANEL)

        _label(self, "Actual current:").grid(row=0, column=0, sticky="w", padx=8, pady=6)
        self._actual_var = tk.StringVar(value="— mA")
        tk.Label(self, textvariable=self._actual_var, bg=_COLOR_PANEL,
                 fg=_COLOR_OK, font=("Segoe UI", 11, "bold")).grid(row=0, column=1, sticky="w", padx=8)

        _label(self, "Setpoint [mA]:").grid(row=1, column=0, sticky="w", padx=8, pady=4)
        self._sp_var = tk.StringVar(value="0.0")
        _entry(self, self._sp_var, width=10).grid(row=1, column=1, sticky="w", padx=8)

        self._btn_apply = _button(self, "Apply setpoint", self._apply, width=14)
        self._btn_apply.grid(row=2, column=0, columnspan=2, pady=8, padx=8, sticky="w")

        _separator(self).grid(row=3, column=0, columnspan=3, sticky="ew", padx=8, pady=4)

        _label(self, "CC output:").grid(row=4, column=0, sticky="w", padx=8)
        self._cc_led = _LED(self)
        self._cc_led.grid(row=4, column=1, sticky="w", padx=8, pady=4)
        self._btn_cc = _button(self, "CC ON", self._toggle_cc, width=10)
        self._btn_cc.grid(row=4, column=2, padx=8)

        self._cc_on = False
        self._app: Optional["DLCproApp"] = None

    def bind_app(self, app: "DLCproApp"):
        self._app = app

    def _apply(self):
        if not self._app:
            return
        try:
            val = float(self._sp_var.get())
        except ValueError:
            self._app.status.warn("Invalid current value")
            return
        self._app._run(lambda: self._app.dlc.set_current(val),
                       f"Current setpoint → {val:.2f} mA")

    def _toggle_cc(self):
        if not self._app:
            return
        new_state = not self._cc_on
        self._app._run(lambda: self._app.dlc.set_cc_enabled(new_state),
                       f"CC output {'enabled' if new_state else 'disabled'}")

    def update_actual(self, current: float):
        self._actual_var.set(f"{current:.3f} mA")

    def update_cc(self, enabled: bool):
        self._cc_on = enabled
        self._cc_led.set_state(enabled)
        self._btn_cc.configure(text="CC ON" if not enabled else "CC OFF")


# ---------------------------------------------------------------------------
# Emission tab
# ---------------------------------------------------------------------------

class _EmissionTab(tk.Frame):
    def __init__(self, parent):
        super().__init__(parent, bg=_COLOR_PANEL)

        self._emission_on = False
        self._app: Optional["DLCproApp"] = None

        _label(self, "Keyswitch:").grid(row=0, column=0, sticky="w", padx=8, pady=6)
        self._led_key = _LED(self)
        self._led_key.grid(row=0, column=1, sticky="w", padx=8)

        _label(self, "Interlock:").grid(row=1, column=0, sticky="w", padx=8, pady=4)
        self._led_ilock = _LED(self)
        self._led_ilock.grid(row=1, column=1, sticky="w", padx=8)

        _separator(self).grid(row=2, column=0, columnspan=3, sticky="ew", padx=8, pady=8)

        self._btn_emission = tk.Button(
            self, text="EMISSION  OFF", width=22, height=2,
            bg="#444444", fg="white", relief="flat",
            font=("Segoe UI", 13, "bold"), cursor="hand2",
            command=self._toggle_emission,
        )
        self._btn_emission.grid(row=3, column=0, columnspan=3, pady=16, padx=20)

    def bind_app(self, app: "DLCproApp"):
        self._app = app

    def _toggle_emission(self):
        if not self._app:
            return
        if not self._emission_on:
            if not messagebox.askyesno(
                "Enable emission",
                "Enable laser emission?\n\nEnsure keyswitch is ON and interlock is closed.",
            ):
                return
        new_state = not self._emission_on
        self._app._run(lambda: self._app.dlc.set_emission(new_state),
                       f"Emission {'ON' if new_state else 'OFF'}")

    def update(self, emission: bool, keyswitch: bool, interlock: bool):
        self._emission_on = emission
        self._led_key.set_state(keyswitch)
        self._led_ilock.set_state(interlock)
        if emission:
            self._btn_emission.configure(text="EMISSION   ON", bg="#1a6e1a")
        else:
            self._btn_emission.configure(text="EMISSION  OFF", bg="#444444")


# ---------------------------------------------------------------------------
# Scan tab
# ---------------------------------------------------------------------------

class _ScanTab(tk.Frame):
    def __init__(self, parent):
        super().__init__(parent, bg=_COLOR_PANEL)
        self._app: Optional["DLCproApp"] = None
        self._scan_on = False

        fields = [
            ("Frequency [Hz]:", "10.0"),
            ("Amplitude [V]:", "1.0"),
            ("Offset [V]:", "0.0"),
        ]
        self._vars = {}
        for r, (label, default) in enumerate(fields):
            key = label.split()[0].lower()
            _label(self, label).grid(row=r, column=0, sticky="w", padx=8, pady=4)
            var = tk.StringVar(value=default)
            _entry(self, var).grid(row=r, column=1, sticky="w", padx=8, pady=4)
            self._vars[key] = var

        _label(self, "Waveform:").grid(row=3, column=0, sticky="w", padx=8, pady=4)
        self._wf_var = tk.StringVar(value="TRI")
        wf_menu = ttk.Combobox(self, textvariable=self._wf_var, width=8,
                               values=["TRI", "SIN", "SAW"], state="readonly")
        wf_menu.grid(row=3, column=1, sticky="w", padx=8, pady=4)

        _button(self, "Apply all", self._apply, width=10).grid(
            row=4, column=0, columnspan=2, pady=8, padx=8, sticky="w")

        _separator(self).grid(row=5, column=0, columnspan=3, sticky="ew", padx=8, pady=4)

        _label(self, "Scan output:").grid(row=6, column=0, sticky="w", padx=8)
        self._scan_led = _LED(self)
        self._scan_led.grid(row=6, column=1, sticky="w", padx=8, pady=4)
        self._btn_scan = _button(self, "Scan ON", self._toggle_scan, width=10)
        self._btn_scan.grid(row=6, column=2, padx=8)

    def bind_app(self, app: "DLCproApp"):
        self._app = app

    def _apply(self):
        if not self._app:
            return
        try:
            freq = float(self._vars["frequency"].get())
            amp = float(self._vars["amplitude"].get())
            off = float(self._vars["offset"].get())
            wf = self._wf_var.get()
        except ValueError:
            self._app.status.warn("Invalid scan parameter value")
            return

        def _do():
            self._app.dlc.set_scan_frequency(freq)
            self._app.dlc.set_scan_amplitude(amp)
            self._app.dlc.set_scan_offset(off)
            self._app.dlc.set_scan_waveform(wf)

        self._app._run(_do, "Scan parameters applied")

    def _toggle_scan(self):
        if not self._app:
            return
        new_state = not self._scan_on
        self._app._run(lambda: self._app.dlc.set_scan_enabled(new_state),
                       f"Scan {'enabled' if new_state else 'disabled'}")

    def update_scan(self, enabled: bool):
        self._scan_on = enabled
        self._scan_led.set_state(enabled)
        self._btn_scan.configure(text="Scan ON" if not enabled else "Scan OFF")


# ---------------------------------------------------------------------------
# Lock tab
# ---------------------------------------------------------------------------

class _LockTab(tk.Frame):
    def __init__(self, parent):
        super().__init__(parent, bg=_COLOR_PANEL)
        self._app: Optional["DLCproApp"] = None
        self._lock_on = False

        _label(self, "Error signal:").grid(row=0, column=0, sticky="w", padx=8, pady=6)
        self._signal_var = tk.StringVar(value="— V")
        tk.Label(self, textvariable=self._signal_var, bg=_COLOR_PANEL,
                 fg=_COLOR_OK, font=("Segoe UI", 11, "bold")).grid(
            row=0, column=1, sticky="w", padx=8)

        _separator(self).grid(row=1, column=0, columnspan=3, sticky="ew", padx=8, pady=6)

        pid_fields = [
            ("P-gain:", "p_gain", "1.0"),
            ("I-time [s]:", "i_time", "0.001"),
            ("D-time [s]:", "d_time", "0.0"),
        ]
        self._pid_vars = {}
        for r, (label, key, default) in enumerate(pid_fields):
            _label(self, label).grid(row=2 + r, column=0, sticky="w", padx=8, pady=4)
            var = tk.StringVar(value=default)
            _entry(self, var).grid(row=2 + r, column=1, sticky="w", padx=8, pady=4)
            self._pid_vars[key] = var

        _button(self, "Apply PID", self._apply_pid, width=10).grid(
            row=5, column=0, columnspan=2, pady=8, padx=8, sticky="w")

        _separator(self).grid(row=6, column=0, columnspan=3, sticky="ew", padx=8, pady=4)

        _label(self, "Lock output:").grid(row=7, column=0, sticky="w", padx=8)
        self._lock_led = _LED(self)
        self._lock_led.grid(row=7, column=1, sticky="w", padx=8, pady=4)
        self._btn_lock = _button(self, "Lock ON", self._toggle_lock, width=10)
        self._btn_lock.grid(row=7, column=2, padx=8)

    def bind_app(self, app: "DLCproApp"):
        self._app = app

    def _apply_pid(self):
        if not self._app:
            return
        try:
            p = float(self._pid_vars["p_gain"].get())
            i = float(self._pid_vars["i_time"].get())
            d = float(self._pid_vars["d_time"].get())
        except ValueError:
            self._app.status.warn("Invalid PID value")
            return

        def _do():
            self._app.dlc.set_pid_p_gain(p)
            self._app.dlc.set_pid_i_time(i)
            self._app.dlc.set_pid_d_time(d)

        self._app._run(_do, "PID parameters applied")

    def _toggle_lock(self):
        if not self._app:
            return
        new_state = not self._lock_on
        self._app._run(lambda: self._app.dlc.set_lock_enabled(new_state),
                       f"Lock {'engaged' if new_state else 'released'}")

    def update_signal(self, volts: float):
        self._signal_var.set(f"{volts:.4f} V")

    def update_lock(self, enabled: bool):
        self._lock_on = enabled
        self._lock_led.set_state(enabled)
        self._btn_lock.configure(text="Lock ON" if not enabled else "Lock OFF")


# ---------------------------------------------------------------------------
# Main application
# ---------------------------------------------------------------------------

class DLCproApp(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Toptica DLC pro Control")
        self.configure(bg=_COLOR_BG)
        self.resizable(True, True)

        self.dlc: Optional[TopticaDLCpro] = None
        self._poll_job = None
        self._lock = threading.Lock()

        self._build_ui()
        self.protocol("WM_DELETE_WINDOW", self._on_close)

    # ------------------------------------------------------------------
    # UI construction
    # ------------------------------------------------------------------

    def _build_ui(self):
        # Top row: connection + safety indicators
        top = tk.Frame(self, bg=_COLOR_BG)
        top.pack(side="top", fill="x", padx=10, pady=(10, 0))

        self._conn_frame = _ConnectionFrame(top, self)
        self._conn_frame.pack(side="left", fill="y", padx=(0, 8))

        self._safety_frame = _SafetyFrame(top)
        self._safety_frame.pack(side="left", fill="y")

        # Notebook
        style = ttk.Style(self)
        style.theme_use("clam")
        style.configure("TNotebook", background=_COLOR_BG, borderwidth=0)
        style.configure("TNotebook.Tab", background=_COLOR_PANEL, foreground=_COLOR_FG,
                        padding=[10, 4], font=("Segoe UI", 9))
        style.map("TNotebook.Tab", background=[("selected", _COLOR_ACCENT)],
                  foreground=[("selected", "white")])

        nb = ttk.Notebook(self)
        nb.pack(fill="both", expand=True, padx=10, pady=8)

        self._tab_temp = _TempTab(nb)
        self._tab_curr = _CurrentTab(nb)
        self._tab_emission = _EmissionTab(nb)
        self._tab_scan = _ScanTab(nb)
        self._tab_lock = _LockTab(nb)

        nb.add(self._tab_temp, text="  Temperature  ")
        nb.add(self._tab_curr, text="  Current  ")
        nb.add(self._tab_emission, text="  Emission  ")
        nb.add(self._tab_scan, text="  Scan  ")
        nb.add(self._tab_lock, text="  Lock  ")

        for tab in (self._tab_temp, self._tab_curr, self._tab_emission,
                    self._tab_scan, self._tab_lock):
            tab.bind_app(self)

        # Status bar
        self.status = _StatusBar(self)
        self.status.pack(side="bottom", fill="x")

    # ------------------------------------------------------------------
    # Connect / disconnect
    # ------------------------------------------------------------------

    def connect(self):
        if self.dlc is not None:
            return
        host = self._conn_frame.host
        port = self._conn_frame.port
        conn_type = self._conn_frame.conn_type
        prefix = self._conn_frame.laser_prefix

        self.status.working("Connecting…")

        def _do():
            dlc = TopticaDLCpro(host=host, port=port,
                                connection_type=conn_type,
                                laser_prefix=prefix)
            dlc.connect()
            fw = dlc.get_firmware_version()
            sn = dlc.get_serial_number()
            return dlc, fw, sn

        def _done(result):
            dlc, fw, sn = result
            self.dlc = dlc
            self._conn_frame.set_info(fw, sn)
            self.status.ok(f"Connected — firmware {fw}  serial {sn}")
            self._start_polling()

        self._bg(_do, _done)

    def disconnect(self):
        self._stop_polling()
        if self.dlc is None:
            return
        self.status.working("Disconnecting…")

        dlc = self.dlc
        self.dlc = None

        def _do():
            dlc.disconnect()

        def _done(_):
            self._conn_frame.clear_info()
            self._safety_frame.update(False, False, False)
            self.status.ok("Disconnected")

        self._bg(_do, _done)

    # ------------------------------------------------------------------
    # Background task runner
    # ------------------------------------------------------------------

    def _run(self, fn, success_msg: str = "Done"):
        self.status.working("Working…")

        def _do():
            fn()

        def _done(_):
            self.status.ok(success_msg)

        self._bg(_do, _done)

    def _bg(self, fn, on_done=None):
        def _worker():
            try:
                result = fn()
                if on_done:
                    self.after(0, lambda: on_done(result))
            except ValidationErrorDLC as exc:
                self.after(0, lambda e=exc: self.status.warn(f"Validation: {e}"))
            except TopticaDLCError as exc:
                self.after(0, lambda e=exc: self.status.error(f"Error: {e}"))
            except Exception as exc:
                self.after(0, lambda e=exc: self.status.error(f"Unexpected: {e}"))

        threading.Thread(target=_worker, daemon=True).start()

    # ------------------------------------------------------------------
    # Live polling
    # ------------------------------------------------------------------

    def _start_polling(self):
        self._poll()

    def _stop_polling(self):
        if self._poll_job is not None:
            self.after_cancel(self._poll_job)
            self._poll_job = None

    def _poll(self):
        if self.dlc is None:
            return

        def _read():
            d = self.dlc
            return {
                "temp": d.get_temperature(),
                "current": d.get_current(),
                "tec": d.get_tec_enabled(),
                "cc": d.get_cc_enabled(),
                "emission": d.get_emission(),
                "keyswitch": d.get_keyswitch(),
                "interlock": d.get_interlock(),
                "scan_enabled": d.get_scan_enabled(),
            }

        def _apply(data: dict):
            self._tab_temp.update_actual(data["temp"])
            self._tab_temp.update_tec(data["tec"])
            self._tab_curr.update_actual(data["current"])
            self._tab_curr.update_cc(data["cc"])
            self._tab_emission.update(data["emission"], data["keyswitch"], data["interlock"])
            self._tab_scan.update_scan(data["scan_enabled"])
            self._safety_frame.update(data["keyswitch"], data["interlock"], data["emission"])
            self._poll_job = self.after(_POLL_INTERVAL_MS, self._poll)

        def _worker():
            try:
                data = _read()
                self.after(0, lambda d=data: _apply(d))
            except TopticaDLCError:
                self.after(0, lambda: None)  # skip silently
                self.after(0, lambda: setattr(self, "_poll_job",
                           self.after(_POLL_INTERVAL_MS, self._poll)))
            except Exception:
                pass

        threading.Thread(target=_worker, daemon=True).start()

    # ------------------------------------------------------------------
    # Close
    # ------------------------------------------------------------------

    def _on_close(self):
        self._stop_polling()
        if self.dlc is not None:
            try:
                self.dlc.disconnect()
            except Exception:
                pass
        self.destroy()


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

def main():
    app = DLCproApp()
    app.mainloop()


if __name__ == "__main__":
    main()
