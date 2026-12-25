"""
Toptica DLC Pro — standalone PyQt5 control GUI.

All subsystem parameters exposed, live polling (1 s), full-state JSON snapshots.
Laser 1 is the focus; Laser 2 tab included for dual-channel instruments.
"""
from __future__ import annotations

import json
import sys
from datetime import datetime
from pathlib import Path
from typing import Optional, Callable, Any, Dict

from PyQt5.QtCore import (
    Qt, QTimer, QObject, pyqtSignal, QRunnable, QThreadPool,
)
from PyQt5.QtGui import QFont, QTextCursor
from PyQt5.QtWidgets import (
    QApplication, QMainWindow, QWidget, QTabWidget,
    QVBoxLayout, QHBoxLayout, QGridLayout,
    QLabel, QLineEdit, QPushButton, QGroupBox, QTextEdit,
    QFrame, QMessageBox, QScrollArea, QSplitter, QStatusBar,
)

from .dlc_interface import DLCProInterface

# ── File paths ─────────────────────────────────────────────────────────────────
_LOGS_DIR = Path(__file__).parent.parent.parent / "logs"

# ── Colour palette ─────────────────────────────────────────────────────────────
_BG     = "#1e1e1e"
_BG2    = "#252526"
_PANEL  = "#2d2d2d"
_ENTRY  = "#3c3c3c"
_BDR    = "#454545"
_FG     = "#d4d4d4"
_DIM    = "#888888"
_ACCENT = "#569cd6"
_GREEN  = "#4ec94e"
_ORANGE = "#ce9178"
_RED    = "#f44747"
_CYAN   = "#4ec9b0"
_YELLOW = "#dcdcaa"

_SS = f"""
* {{
    background-color:{_BG}; color:{_FG};
    font-family:"Segoe UI",Arial,sans-serif; font-size:9pt;
}}
QGroupBox {{
    border:1px solid {_BDR}; border-radius:4px;
    margin-top:10px; padding:6px 4px 4px 4px;
    font-weight:bold; color:{_ACCENT};
}}
QGroupBox::title {{
    subcontrol-origin:margin; subcontrol-position:top left;
    left:8px; padding:0 4px;
}}
QLineEdit {{
    background:{_ENTRY}; border:1px solid {_BDR};
    border-radius:3px; padding:2px 5px;
}}
QLineEdit:focus {{ border-color:{_ACCENT}; }}
QPushButton {{
    background:{_PANEL}; border:1px solid {_BDR};
    border-radius:3px; padding:3px 8px; min-height:20px;
}}
QPushButton:hover {{ background:{_ACCENT}; border-color:{_ACCENT}; color:white; }}
QPushButton:pressed {{ background:#3a6fa8; }}
QPushButton[cls="on"]  {{ background:#1a5f1a; color:{_GREEN};  border-color:#1a5f1a; }}
QPushButton[cls="off"] {{ background:#3a1a1a; color:{_ORANGE}; border-color:#3a1a1a; }}
QPushButton#conn  {{ background:#1a5f1a; color:white; border-color:#1a5f1a; font-weight:bold; }}
QPushButton#disc  {{ background:#5f1a1a; color:white; border-color:#5f1a1a; }}
QPushButton#snap  {{ background:#3a3a00; color:{_YELLOW}; border-color:#5a5a00; font-weight:bold; }}
QPushButton#emit_on  {{ background:#0d4f0d; color:{_GREEN};  font-size:13pt; font-weight:bold; min-height:40px; }}
QPushButton#emit_off {{ background:#3a3a3a; color:{_DIM};    font-size:13pt; font-weight:bold; min-height:40px; }}
QTabWidget::pane {{ border:1px solid {_BDR}; }}
QTabBar::tab {{
    background:{_PANEL}; color:{_DIM};
    padding:5px 12px; border:1px solid {_BDR}; border-bottom:none;
}}
QTabBar::tab:selected {{ background:{_ACCENT}; color:white; border-color:{_ACCENT}; }}
QTabBar::tab:hover    {{ color:{_FG}; }}
QTextEdit {{
    background:{_BG2}; color:{_DIM}; border:1px solid {_BDR};
    font-family:Consolas,monospace; font-size:8pt;
}}
QScrollArea {{ border:none; }}
QLabel#hdr {{ color:{_ACCENT}; font-weight:bold; margin-top:6px; }}
"""


# ═══════════════════════════════════════════════════════════════════════════════
# Small helpers
# ═══════════════════════════════════════════════════════════════════════════════

class _LED(QLabel):
    def __init__(self, size: int = 12):
        super().__init__()
        self.setFixedSize(size, size)
        self._r = size // 2
        self.set_state(False)

    def set_state(self, on: bool, color: str = _GREEN):
        c = color if on else "#444"
        self.setStyleSheet(
            f"background-color:{c};border-radius:{self._r}px;border:1px solid #222;"
        )


def _hdr(text: str) -> QLabel:
    lbl = QLabel(text)
    lbl.setObjectName("hdr")
    return lbl


def _hrule() -> QFrame:
    f = QFrame()
    f.setFrameShape(QFrame.HLine)
    f.setStyleSheet(f"background:{_BDR};max-height:1px;")
    return f


class _Row:
    """
    One row in a QGridLayout:
      col0: label  col1: live value  col2: input  col3: apply/toggle button
    Pass on_apply(str) for text-input rows, or on_toggle(bool) for toggle rows.
    """
    def __init__(
        self,
        grid: QGridLayout,
        row: int,
        label: str,
        on_apply: Optional[Callable[[str], None]] = None,
        on_toggle: Optional[Callable[[bool], None]] = None,
        placeholder: str = "",
    ):
        lbl = QLabel(label + ":")
        lbl.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        lbl.setStyleSheet(f"color:{_DIM};")
        lbl.setMinimumWidth(170)

        self.val = QLabel("—")
        self.val.setStyleSheet(f"color:{_CYAN};font-weight:bold;min-width:90px;")
        self.val.setAlignment(Qt.AlignLeft | Qt.AlignVCenter)

        grid.addWidget(lbl, row, 0)
        grid.addWidget(self.val, row, 1)

        self.inp: Optional[QLineEdit] = None
        self.btn: Optional[QPushButton] = None

        if on_apply:
            self.inp = QLineEdit()
            self.inp.setPlaceholderText(placeholder)
            self.inp.setMaximumWidth(110)
            self.inp.returnPressed.connect(lambda: on_apply(self.inp.text().strip()))
            self.btn = QPushButton("Apply")
            self.btn.setMaximumWidth(54)
            self.btn.clicked.connect(lambda: on_apply(self.inp.text().strip()))
            grid.addWidget(self.inp, row, 2)
            grid.addWidget(self.btn, row, 3)
        elif on_toggle:
            self.btn = QPushButton("OFF")
            self.btn.setMaximumWidth(54)
            self.btn.setCheckable(True)
            self.btn.clicked.connect(lambda checked, f=on_toggle: f(checked))
            grid.addWidget(self.btn, row, 2, 1, 2)

    def set(self, v: Any) -> None:
        if v is None:
            self.val.setText("N/A")
            self.val.setStyleSheet(f"color:{_DIM};")
            return
        if isinstance(v, bool):
            self.val.setText("ON" if v else "OFF")
            self.val.setStyleSheet(
                f"color:{'#4ec94e' if v else _ORANGE};font-weight:bold;min-width:90px;"
            )
            if self.btn and self.btn.isCheckable():
                self.btn.blockSignals(True)
                self.btn.setChecked(v)
                self.btn.setText("ON" if v else "OFF")
                self.btn.setProperty("cls", "on" if v else "off")
                self.btn.style().unpolish(self.btn)
                self.btn.style().polish(self.btn)
                self.btn.blockSignals(False)
        elif isinstance(v, float):
            self.val.setText(f"{v:.5g}")
            self.val.setStyleSheet(f"color:{_CYAN};font-weight:bold;min-width:90px;")
        else:
            self.val.setText(str(v))
            self.val.setStyleSheet(f"color:{_CYAN};font-weight:bold;min-width:90px;")

    def get_text(self) -> str:
        return self.inp.text().strip() if self.inp else ""


def _scrolled_grid() -> tuple:
    """Return (QScrollArea, QGridLayout) — grid lives inside the scroll area."""
    sa = QScrollArea()
    sa.setWidgetResizable(True)
    w = QWidget()
    sa.setWidget(w)
    g = QGridLayout(w)
    g.setColumnStretch(1, 1)
    g.setHorizontalSpacing(12)
    g.setVerticalSpacing(4)
    g.setContentsMargins(14, 8, 14, 8)
    return sa, g


# ═══════════════════════════════════════════════════════════════════════════════
# Threading helpers
# ═══════════════════════════════════════════════════════════════════════════════

class _Signals(QObject):
    overview_data = pyqtSignal(dict)
    tab_data      = pyqtSignal(dict)
    error         = pyqtSignal(str)
    logged        = pyqtSignal(str)


class _OverviewRunnable(QRunnable):
    def __init__(self, dlc1: DLCProInterface, dlc2: Optional[DLCProInterface],
                 sig: _Signals):
        super().__init__()
        self.setAutoDelete(True)
        self._d1, self._d2, self._s = dlc1, dlc2, sig

    def run(self):
        try:
            d = self._d1
            data = {
                "temp":       d.get_temp_actual(),
                "temp_sp":    d.get_temp_setpoint(),
                "current":    d.get_current_actual(),
                "current_sp": d.get_current_setpoint(),
                "piezo_v":    d.get_piezo_voltage_actual(),
                "tec_on":     d.get_tec_enabled(),
                "cc_on":      d.get_cc_enabled(),
                "scan_on":    d.get_scan_enabled(),
                "lock_txt":   d.get_lock_state_text(),
                "pid1_reg":   d.get_pid1_regulating_state(),
                "relock":     d.get_relock_enabled(),
                "emission":   d.get_cc_emission(),
                "keyswitch":  d._get(d._p("keyswitch")),
                "interlock":  d._get(d._p("interlock")),
            }
            self._s.overview_data.emit(data)
        except Exception as exc:
            self._s.error.emit(str(exc))


class _TabRunnable(QRunnable):
    def __init__(self, read_fn: Callable, sig: _Signals):
        super().__init__()
        self.setAutoDelete(True)
        self._fn, self._s = read_fn, sig

    def run(self):
        try:
            data = self._fn()
            self._s.tab_data.emit(data)
        except Exception as exc:
            self._s.error.emit(str(exc))


class _WriteRunnable(QRunnable):
    def __init__(self, write_fn: Callable, sig: _Signals, msg: str):
        super().__init__()
        self.setAutoDelete(True)
        self._fn, self._s, self._msg = write_fn, sig, msg

    def run(self):
        try:
            ok = self._fn()
            status = "OK" if ok else "FAIL"
            self._s.logged.emit(f"[{status}] {self._msg}")
        except Exception as exc:
            self._s.logged.emit(f"[ERR] {self._msg}: {exc}")


# ═══════════════════════════════════════════════════════════════════════════════
# Overview tab
# ═══════════════════════════════════════════════════════════════════════════════

class _OverviewTab(QScrollArea):
    def __init__(self):
        super().__init__()
        self.setWidgetResizable(True)
        w = QWidget()
        self.setWidget(w)
        g = QGridLayout(w)
        g.setColumnStretch(1, 1)
        g.setHorizontalSpacing(16)
        g.setVerticalSpacing(10)
        g.setContentsMargins(20, 14, 20, 14)

        items = [
            ("Temperature actual",   "temp",       "°C"),
            ("Temperature setpoint", "temp_sp",    "°C"),
            ("Current actual",       "current",    "mA"),
            ("Current setpoint",     "current_sp", "mA"),
            ("Piezo voltage actual", "piezo_v",    "V"),
            ("TEC enabled",          "tec_on",     ""),
            ("CC output enabled",    "cc_on",      ""),
            ("Scan enabled",         "scan_on",    ""),
            ("Lock state",           "lock_txt",   ""),
            ("PID1 regulating",      "pid1_reg",   ""),
            ("Relock enabled",       "relock",     ""),
            ("Emission",             "emission",   ""),
        ]
        self._vals: Dict[str, QLabel] = {}
        for i, (label, key, unit) in enumerate(items):
            txt = label + (f"  [{unit}]" if unit else "") + ":"
            lbl = QLabel(txt)
            lbl.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
            lbl.setStyleSheet(f"color:{_DIM};")
            val = QLabel("—")
            val.setStyleSheet(f"color:{_CYAN};font-weight:bold;font-size:11pt;")
            g.addWidget(lbl, i, 0)
            g.addWidget(val, i, 1)
            self._vals[key] = val
        g.setRowStretch(len(items), 1)

    def apply_data(self, d: dict):
        for key, lbl in self._vals.items():
            v = d.get(key)
            if v is None:
                lbl.setText("—")
                lbl.setStyleSheet(f"color:{_DIM};font-weight:bold;font-size:11pt;")
            elif isinstance(v, bool):
                lbl.setText("ON" if v else "OFF")
                c = _GREEN if v else _ORANGE
                lbl.setStyleSheet(f"color:{c};font-weight:bold;font-size:11pt;")
            elif isinstance(v, float):
                lbl.setText(f"{v:.5g}")
                lbl.setStyleSheet(f"color:{_CYAN};font-weight:bold;font-size:11pt;")
            else:
                lbl.setText(str(v))
                lbl.setStyleSheet(f"color:{_CYAN};font-weight:bold;font-size:11pt;")


# ═══════════════════════════════════════════════════════════════════════════════
# Temperature tab (TC)
# ═══════════════════════════════════════════════════════════════════════════════

class _TempTab(QScrollArea):
    def __init__(self, write: Callable):
        super().__init__()
        self.setWidgetResizable(True)
        self._w = write
        w = QWidget(); self.setWidget(w)
        g = QGridLayout(w)
        g.setColumnStretch(1, 1)
        g.setHorizontalSpacing(12); g.setVerticalSpacing(4)
        g.setContentsMargins(14, 8, 14, 8)
        r = 0

        g.addWidget(_hdr("Temperature Control (TC)"), r, 0, 1, 4); r += 1
        g.addWidget(_hrule(), r, 0, 1, 4); r += 1
        self._act   = _Row(g, r, "Actual [°C]"); r += 1
        self._sp    = _Row(g, r, "Setpoint [°C]",
                           on_apply=lambda t: self._w("temp_set", float(t), "Temp setpoint"),
                           placeholder="°C"); r += 1
        self._tec   = _Row(g, r, "TEC enabled",
                           on_toggle=lambda v: self._w("tec_en", v, f"TEC {'ON' if v else 'OFF'}")); r += 1
        self._stat  = _Row(g, r, "TEC status"); r += 1

        r += 1
        g.addWidget(_hdr("TC Analog Remote Control"), r, 0, 1, 4); r += 1
        g.addWidget(_hrule(), r, 0, 1, 4); r += 1
        self._arc_en  = _Row(g, r, "ARC enabled",
                             on_toggle=lambda v: self._w("tc_arc_en", v, f"TC ARC {'ON' if v else 'OFF'}")); r += 1
        self._arc_fac = _Row(g, r, "ARC factor [K/V]",
                             on_apply=lambda t: self._w("tc_arc_fac", float(t), f"TC ARC factor → {t} K/V"),
                             placeholder="K/V"); r += 1
        g.setRowStretch(r, 1)

    def read_all(self, dlc: DLCProInterface) -> dict:
        return {
            "act":     dlc.get_temp_actual(),
            "sp":      dlc.get_temp_setpoint(),
            "tec":     dlc.get_tec_enabled(),
            "stat":    dlc.get_tec_status(),
            "arc_en":  dlc.get_tc_arc_enabled(),
            "arc_fac": dlc.get_tc_arc_factor(),
        }

    def apply_data(self, d: dict):
        self._act.set(d["act"])
        self._sp.set(d["sp"])
        self._tec.set(d["tec"])
        self._stat.set(d["stat"])
        self._arc_en.set(d["arc_en"])
        self._arc_fac.set(d["arc_fac"])


# ═══════════════════════════════════════════════════════════════════════════════
# Current tab (CC) + Emission
# ═══════════════════════════════════════════════════════════════════════════════

class _CurrentTab(QScrollArea):
    def __init__(self, write: Callable):
        super().__init__()
        self.setWidgetResizable(True)
        self._w = write
        w = QWidget(); self.setWidget(w)
        g = QGridLayout(w)
        g.setColumnStretch(1, 1)
        g.setHorizontalSpacing(12); g.setVerticalSpacing(4)
        g.setContentsMargins(14, 8, 14, 8)
        r = 0

        g.addWidget(_hdr("Current Control (CC)"), r, 0, 1, 4); r += 1
        g.addWidget(_hrule(), r, 0, 1, 4); r += 1
        self._act   = _Row(g, r, "Actual [mA]"); r += 1
        self._sp    = _Row(g, r, "Setpoint [mA]",
                           on_apply=lambda t: self._w("cc_set", float(t), f"Current setpoint → {t} mA"),
                           placeholder="mA"); r += 1
        self._cc_en = _Row(g, r, "CC output enabled",
                           on_toggle=lambda v: self._w("cc_en", v, f"CC {'ON' if v else 'OFF'}")); r += 1

        r += 1
        g.addWidget(_hdr("Emission & Safety"), r, 0, 1, 4); r += 1
        g.addWidget(_hrule(), r, 0, 1, 4); r += 1

        # Big emission button (separate from _Row)
        self._emit_btn = QPushButton("EMISSION  OFF")
        self._emit_btn.setObjectName("emit_off")
        self._emit_btn.setCheckable(True)
        g.addWidget(self._emit_btn, r, 0, 1, 4); r += 1

        h = QHBoxLayout()
        self._led_key   = _LED(14); kl = QLabel("Keyswitch")
        self._led_ilock = _LED(14); il = QLabel("Interlock")
        for w2, ll in [(self._led_key, kl), (self._led_ilock, il)]:
            h.addWidget(w2); h.addWidget(ll); h.addSpacing(12)
        h.addStretch()
        g.addLayout(h, r, 0, 1, 4); r += 1

        r += 1
        g.addWidget(_hdr("CC Feed Forward"), r, 0, 1, 4); r += 1
        g.addWidget(_hrule(), r, 0, 1, 4); r += 1
        self._ff_en  = _Row(g, r, "Feed forward enabled",
                            on_toggle=lambda v: self._w("ff_en", v, f"CC feedfwd {'ON' if v else 'OFF'}")); r += 1
        self._ff_fac = _Row(g, r, "Factor [mA/V]",
                            on_apply=lambda t: self._w("ff_fac", float(t), f"CC feedfwd factor → {t} mA/V")); r += 1
        g.setRowStretch(r, 1)

        self._emit_btn.clicked.connect(self._on_emit)
        self._emission_on = False

    def _on_emit(self, checked: bool):
        if checked and not self._emission_on:
            if QMessageBox.question(
                self, "Enable emission",
                "Enable laser emission?\n\nEnsure keyswitch is ON and interlock is closed.",
                QMessageBox.Yes | QMessageBox.No,
            ) != QMessageBox.Yes:
                self._emit_btn.blockSignals(True)
                self._emit_btn.setChecked(False)
                self._emit_btn.blockSignals(False)
                return
        self._w("emission", checked, f"Emission {'ON' if checked else 'OFF'}")

    def read_all(self, dlc: DLCProInterface) -> dict:
        return {
            "act":      dlc.get_current_actual(),
            "sp":       dlc.get_current_setpoint(),
            "cc_en":    dlc.get_cc_enabled(),
            "emission": dlc.get_cc_emission(),
            "ff_en":    dlc.get_cc_feedforward_enabled(),
            "ff_fac":   dlc.get_cc_feedforward_factor(),
        }

    def apply_data(self, d: dict):
        self._act.set(d["act"])
        self._sp.set(d["sp"])
        self._cc_en.set(d["cc_en"])
        self._ff_en.set(d["ff_en"])
        self._ff_fac.set(d["ff_fac"])
        em = d.get("emission") or False
        self._emission_on = bool(em)
        self._emit_btn.blockSignals(True)
        self._emit_btn.setChecked(em)
        if em:
            self._emit_btn.setText("EMISSION   ON")
            self._emit_btn.setObjectName("emit_on")
        else:
            self._emit_btn.setText("EMISSION  OFF")
            self._emit_btn.setObjectName("emit_off")
        self._emit_btn.style().unpolish(self._emit_btn)
        self._emit_btn.style().polish(self._emit_btn)
        self._emit_btn.blockSignals(False)

    def update_safety(self, keyswitch: Optional[bool], interlock: Optional[bool]):
        self._led_key.set_state(bool(keyswitch))
        self._led_ilock.set_state(bool(interlock))


# ═══════════════════════════════════════════════════════════════════════════════
# Piezo tab (PC)
# ═══════════════════════════════════════════════════════════════════════════════

class _PiezoTab(QScrollArea):
    def __init__(self, write: Callable):
        super().__init__()
        self.setWidgetResizable(True)
        self._w = write
        w = QWidget(); self.setWidget(w)
        g = QGridLayout(w)
        g.setColumnStretch(1, 1)
        g.setHorizontalSpacing(12); g.setVerticalSpacing(4)
        g.setContentsMargins(14, 8, 14, 8)
        r = 0

        g.addWidget(_hdr("Piezo Control (PC)"), r, 0, 1, 4); r += 1
        g.addWidget(_hrule(), r, 0, 1, 4); r += 1
        self._act   = _Row(g, r, "Voltage actual [V]"); r += 1
        self._sp    = _Row(g, r, "Voltage setpoint [V]",
                           on_apply=lambda t: self._w("pc_set", float(t), f"Piezo → {t} V"),
                           placeholder="V"); r += 1
        self._vmin  = _Row(g, r, "Voltage min [V]"); r += 1
        self._vmax  = _Row(g, r, "Voltage max [V]"); r += 1
        self._pc_en = _Row(g, r, "Piezo enabled",
                           on_toggle=lambda v: self._w("pc_en", v, f"Piezo {'ON' if v else 'OFF'}")); r += 1

        r += 1
        g.addWidget(_hdr("PC Analog Remote Control (ARC)"), r, 0, 1, 4); r += 1
        g.addWidget(_hrule(), r, 0, 1, 4); r += 1
        self._arc_en  = _Row(g, r, "ARC enabled",
                             on_toggle=lambda v: self._w("pc_arc_en", v, f"PC ARC {'ON' if v else 'OFF'}")); r += 1
        self._arc_fac = _Row(g, r, "ARC factor [V/V]",
                             on_apply=lambda t: self._w("pc_arc_fac", float(t), f"PC ARC factor → {t} V/V")); r += 1

        r += 1
        g.addWidget(_hdr("Piezo Slew Rate"), r, 0, 1, 4); r += 1
        g.addWidget(_hrule(), r, 0, 1, 4); r += 1
        self._slew_en  = _Row(g, r, "Slew rate enabled",
                              on_toggle=lambda v: self._w("slew_en", v, f"Slew rate {'ON' if v else 'OFF'}")); r += 1
        self._slew_val = _Row(g, r, "Slew rate [V/s]",
                              on_apply=lambda t: self._w("slew_val", float(t), f"Slew rate → {t} V/s")); r += 1
        g.setRowStretch(r, 1)

    def read_all(self, dlc: DLCProInterface) -> dict:
        return {
            "act":      dlc.get_piezo_voltage_actual(),
            "sp":       dlc.get_piezo_voltage_set(),
            "vmin":     dlc.get_piezo_voltage_min(),
            "vmax":     dlc.get_piezo_voltage_max(),
            "pc_en":    dlc.get_piezo_enabled(),
            "arc_en":   dlc.get_pc_arc_enabled(),
            "arc_fac":  dlc.get_pc_arc_factor(),
            "slew_en":  dlc.get_pc_slew_rate_enabled(),
            "slew_val": dlc.get_pc_slew_rate(),
        }

    def apply_data(self, d: dict):
        self._act.set(d["act"]); self._sp.set(d["sp"])
        self._vmin.set(d["vmin"]); self._vmax.set(d["vmax"])
        self._pc_en.set(d["pc_en"])
        self._arc_en.set(d["arc_en"]); self._arc_fac.set(d["arc_fac"])
        self._slew_en.set(d["slew_en"]); self._slew_val.set(d["slew_val"])


# ═══════════════════════════════════════════════════════════════════════════════
# Scan tab (SC)
# ═══════════════════════════════════════════════════════════════════════════════

class _ScanTab(QScrollArea):
    def __init__(self, write: Callable):
        super().__init__()
        self.setWidgetResizable(True)
        self._w = write
        w = QWidget(); self.setWidget(w)
        g = QGridLayout(w)
        g.setColumnStretch(1, 1)
        g.setHorizontalSpacing(12); g.setVerticalSpacing(4)
        g.setContentsMargins(14, 8, 14, 8)
        r = 0

        g.addWidget(_hdr("Scan Generator (SC 110)"), r, 0, 1, 4); r += 1
        g.addWidget(_hrule(), r, 0, 1, 4); r += 1
        self._en   = _Row(g, r, "Scan enabled",
                          on_toggle=lambda v: self._w("scan_en", v, f"Scan {'ON' if v else 'OFF'}")); r += 1
        self._freq = _Row(g, r, "Frequency [Hz]",
                          on_apply=lambda t: self._w("scan_freq", float(t), f"Scan freq → {t} Hz"),
                          placeholder="Hz"); r += 1
        self._amp  = _Row(g, r, "Amplitude [V]",
                          on_apply=lambda t: self._w("scan_amp", float(t), f"Scan amp → {t} V"),
                          placeholder="V"); r += 1
        self._off  = _Row(g, r, "Offset [V]",
                          on_apply=lambda t: self._w("scan_off", float(t), f"Scan offset → {t} V"),
                          placeholder="V"); r += 1
        self._shape= _Row(g, r, "Shape (TRI/SIN/SAW)",
                          on_apply=lambda t: self._w("scan_shape", t.upper(), f"Scan shape → {t}"),
                          placeholder="TRI/SIN/SAW"); r += 1
        self._sig  = _Row(g, r, "Signal type"); r += 1
        self._out  = _Row(g, r, "Output channel",
                          on_apply=lambda t: self._w("scan_out_ch", int(t), f"Scan out ch → {t}")); r += 1
        self._hold = _Row(g, r, "Hold",
                          on_toggle=lambda v: self._w("scan_hold", v, f"Scan hold {'ON' if v else 'OFF'}")); r += 1
        g.setRowStretch(r, 1)

    def read_all(self, dlc: DLCProInterface) -> dict:
        return {
            "en":    dlc.get_scan_enabled(),
            "freq":  dlc.get_scan_frequency(),
            "amp":   dlc.get_scan_amplitude(),
            "off":   dlc.get_scan_offset(),
            "shape": dlc.get_scan_shape(),
            "sig":   dlc.get_scan_signal_type(),
            "out":   dlc.get_scan_output_channel(),
            "hold":  dlc.get_scan_hold(),
        }

    def apply_data(self, d: dict):
        self._en.set(d["en"]); self._freq.set(d["freq"])
        self._amp.set(d["amp"]); self._off.set(d["off"])
        self._shape.set(d["shape"]); self._sig.set(d["sig"])
        self._out.set(d["out"]); self._hold.set(d["hold"])


# ═══════════════════════════════════════════════════════════════════════════════
# Lock & Lock-in tab
# ═══════════════════════════════════════════════════════════════════════════════

class _LockTab(QScrollArea):
    def __init__(self, write: Callable):
        super().__init__()
        self.setWidgetResizable(True)
        self._w = write
        w = QWidget(); self.setWidget(w)
        g = QGridLayout(w)
        g.setColumnStretch(1, 1)
        g.setHorizontalSpacing(12); g.setVerticalSpacing(4)
        g.setContentsMargins(14, 8, 14, 8)
        r = 0

        g.addWidget(_hdr("Lock State (S&L)"), r, 0, 1, 4); r += 1
        g.addWidget(_hrule(), r, 0, 1, 4); r += 1
        self._state_txt = _Row(g, r, "State"); r += 1
        self._lock_en   = _Row(g, r, "Lock enabled",
                               on_toggle=lambda v: self._w("lock_en", v, f"Lock {'ON' if v else 'OFF'}")); r += 1
        self._type      = _Row(g, r, "Lock type",
                               on_apply=lambda t: self._w("lock_type", int(t), f"Lock type → {t}")); r += 1
        self._err_ch    = _Row(g, r, "Error channel",
                               on_apply=lambda t: self._w("lock_err_ch", int(t), f"Error ch → {t}")); r += 1
        self._err_inv   = _Row(g, r, "Error ch inverted",
                               on_toggle=lambda v: self._w("lock_err_inv", v, f"Error inv → {v}")); r += 1
        self._setpt     = _Row(g, r, "Lock setpoint",
                               on_apply=lambda t: self._w("lock_sp", float(t), f"Lock setpoint → {t}")); r += 1
        self._spec_in   = _Row(g, r, "Spectrum input channel",
                               on_apply=lambda t: self._w("lock_spec_in", int(t), f"Spec in → {t}")); r += 1
        self._hold      = _Row(g, r, "Hold",
                               on_toggle=lambda v: self._w("lock_hold", v, f"Lock hold → {v}")); r += 1
        self._wlp       = _Row(g, r, "Lock without lockpoint",
                               on_toggle=lambda v: self._w("lock_wlp", v, f"Lock w/o lockpoint → {v}")); r += 1
        self._pid_sel   = _Row(g, r, "PID selection",
                               on_apply=lambda t: self._w("lock_pid_sel", int(t), f"PID sel → {t}")); r += 1

        r += 1
        g.addWidget(_hdr("Lock-in (Modulation / Demodulation)"), r, 0, 1, 4); r += 1
        g.addWidget(_hrule(), r, 0, 1, 4); r += 1
        self._li_mod_en = _Row(g, r, "Modulation enabled",
                               on_toggle=lambda v: self._w("li_mod_en", v, f"Lock-in mod {'ON' if v else 'OFF'}")); r += 1
        self._li_freq   = _Row(g, r, "Frequency [Hz]",
                               on_apply=lambda t: self._w("li_freq", float(t), f"LI freq → {t} Hz"),
                               placeholder="Hz"); r += 1
        self._li_amp    = _Row(g, r, "Amplitude [V pp]",
                               on_apply=lambda t: self._w("li_amp", float(t), f"LI amp → {t} V"),
                               placeholder="V"); r += 1
        self._li_phase  = _Row(g, r, "Phase shift [°]",
                               on_apply=lambda t: self._w("li_phase", float(t), f"LI phase → {t}°"),
                               placeholder="deg"); r += 1
        self._li_in_ch  = _Row(g, r, "Input channel",
                               on_apply=lambda t: self._w("li_in_ch", int(t), f"LI in ch → {t}")); r += 1
        self._li_out_ch = _Row(g, r, "Modulation output channel",
                               on_apply=lambda t: self._w("li_out_ch", int(t), f"LI out ch → {t}")); r += 1
        self._li_level  = _Row(g, r, "Lock level",
                               on_apply=lambda t: self._w("li_level", float(t), f"LI lock level → {t}")); r += 1
        g.setRowStretch(r + 1, 1)

    def read_all(self, dlc: DLCProInterface) -> dict:
        return {
            "state_txt": dlc.get_lock_state_text(),
            "lock_en":   dlc.get_lock_enabled(),
            "type":      dlc.get_lock_type(),
            "err_ch":    dlc.get_lock_error_channel(),
            "err_inv":   dlc.get_lock_error_channel_inverted(),
            "setpt":     dlc.get_lock_setpoint(),
            "spec_in":   dlc.get_lock_spectrum_input_channel(),
            "hold":      dlc.get_lock_hold(),
            "wlp":       dlc.get_lock_without_lockpoint(),
            "pid_sel":   dlc.get_lock_pid_selection(),
            "li_mod_en": dlc.get_lockin_modulation_enabled(),
            "li_freq":   dlc.get_lockin_frequency(),
            "li_amp":    dlc.get_lockin_amplitude(),
            "li_phase":  dlc.get_lockin_phase_shift(),
            "li_in_ch":  dlc.get_lockin_input_channel(),
            "li_out_ch": dlc.get_lockin_modulation_output_channel(),
            "li_level":  dlc.get_lockin_lock_level(),
        }

    def apply_data(self, d: dict):
        self._state_txt.set(d["state_txt"]); self._lock_en.set(d["lock_en"])
        self._type.set(d["type"]); self._err_ch.set(d["err_ch"])
        self._err_inv.set(d["err_inv"]); self._setpt.set(d["setpt"])
        self._spec_in.set(d["spec_in"]); self._hold.set(d["hold"])
        self._wlp.set(d["wlp"]); self._pid_sel.set(d["pid_sel"])
        self._li_mod_en.set(d["li_mod_en"]); self._li_freq.set(d["li_freq"])
        self._li_amp.set(d["li_amp"]); self._li_phase.set(d["li_phase"])
        self._li_in_ch.set(d["li_in_ch"]); self._li_out_ch.set(d["li_out_ch"])
        self._li_level.set(d["li_level"])


# ═══════════════════════════════════════════════════════════════════════════════
# PID 1 tab
# ═══════════════════════════════════════════════════════════════════════════════

class _PID1Tab(QScrollArea):
    def __init__(self, write: Callable):
        super().__init__()
        self.setWidgetResizable(True)
        self._w = write
        w = QWidget(); self.setWidget(w)
        g = QGridLayout(w)
        g.setColumnStretch(1, 1)
        g.setHorizontalSpacing(12); g.setVerticalSpacing(4)
        g.setContentsMargins(14, 8, 14, 8)
        r = 0

        g.addWidget(_hdr("PID Controller 1"), r, 0, 1, 4); r += 1
        g.addWidget(_hrule(), r, 0, 1, 4); r += 1
        self._en       = _Row(g, r, "PID1 enabled",
                              on_toggle=lambda v: self._w("p1_en", v, f"PID1 {'ON' if v else 'OFF'}")); r += 1
        self._all_gain = _Row(g, r, "All gain (master)",
                              on_apply=lambda t: self._w("p1_all", float(t), f"PID1 all gain → {t}"),
                              placeholder="gain"); r += 1
        self._p_gain   = _Row(g, r, "P gain",
                              on_apply=lambda t: self._w("p1_p", float(t), f"PID1 P → {t}"),
                              placeholder="gain"); r += 1
        self._i_gain   = _Row(g, r, "I gain",
                              on_apply=lambda t: self._w("p1_i", float(t), f"PID1 I → {t}"),
                              placeholder="gain"); r += 1
        self._d_gain   = _Row(g, r, "D gain",
                              on_apply=lambda t: self._w("p1_d", float(t), f"PID1 D → {t}"),
                              placeholder="gain"); r += 1
        self._i_cut_en = _Row(g, r, "I cutoff enabled",
                              on_toggle=lambda v: self._w("p1_icut_en", v, f"PID1 I-cut {'ON' if v else 'OFF'}")); r += 1
        self._i_cut    = _Row(g, r, "I cutoff [Hz]",
                              on_apply=lambda t: self._w("p1_icut", float(t), f"PID1 I-cut → {t} Hz"),
                              placeholder="Hz"); r += 1
        self._in_ch    = _Row(g, r, "Input channel",
                              on_apply=lambda t: self._w("p1_in_ch", int(t), f"PID1 in ch → {t}")); r += 1
        self._out_ch   = _Row(g, r, "Output channel",
                              on_apply=lambda t: self._w("p1_out_ch", int(t), f"PID1 out ch → {t}")); r += 1
        self._setpt    = _Row(g, r, "Setpoint",
                              on_apply=lambda t: self._w("p1_sp", float(t), f"PID1 setpoint → {t}")); r += 1
        self._sign     = _Row(g, r, "Sign (inverted)",
                              on_toggle=lambda v: self._w("p1_sign", v, f"PID1 sign → {v}")); r += 1

        r += 1
        g.addWidget(_hdr("PID1 Status (read-only)"), r, 0, 1, 4); r += 1
        g.addWidget(_hrule(), r, 0, 1, 4); r += 1
        self._lock_st  = _Row(g, r, "Lock state"); r += 1
        self._hold_st  = _Row(g, r, "Hold state"); r += 1
        self._reg_st   = _Row(g, r, "Regulating"); r += 1
        g.setRowStretch(r, 1)

    def read_all(self, dlc: DLCProInterface) -> dict:
        return {
            "en":       dlc.get_pid1_enabled(),
            "all_gain": dlc.get_pid1_all_gain(),
            "p_gain":   dlc.get_pid1_p_gain(),
            "i_gain":   dlc.get_pid1_i_gain(),
            "d_gain":   dlc.get_pid1_d_gain(),
            "i_cut_en": dlc.get_pid1_i_cutoff_enabled(),
            "i_cut":    dlc.get_pid1_i_cutoff(),
            "in_ch":    dlc.get_pid1_input_channel(),
            "out_ch":   dlc.get_pid1_output_channel(),
            "setpt":    dlc.get_pid1_setpoint(),
            "sign":     dlc.get_pid1_sign(),
            "lock_st":  dlc.get_pid1_lock_state(),
            "hold_st":  dlc.get_pid1_hold_state(),
            "reg_st":   dlc.get_pid1_regulating_state(),
        }

    def apply_data(self, d: dict):
        self._en.set(d["en"]); self._all_gain.set(d["all_gain"])
        self._p_gain.set(d["p_gain"]); self._i_gain.set(d["i_gain"])
        self._d_gain.set(d["d_gain"]); self._i_cut_en.set(d["i_cut_en"])
        self._i_cut.set(d["i_cut"]); self._in_ch.set(d["in_ch"])
        self._out_ch.set(d["out_ch"]); self._setpt.set(d["setpt"])
        self._sign.set(d["sign"]); self._lock_st.set(d["lock_st"])
        self._hold_st.set(d["hold_st"]); self._reg_st.set(d["reg_st"])


# ═══════════════════════════════════════════════════════════════════════════════
# PID 2 tab
# ═══════════════════════════════════════════════════════════════════════════════

class _PID2Tab(QScrollArea):
    def __init__(self, write: Callable):
        super().__init__()
        self.setWidgetResizable(True)
        self._w = write
        w = QWidget(); self.setWidget(w)
        g = QGridLayout(w)
        g.setColumnStretch(1, 1)
        g.setHorizontalSpacing(12); g.setVerticalSpacing(4)
        g.setContentsMargins(14, 8, 14, 8)
        r = 0

        g.addWidget(_hdr("PID Controller 2"), r, 0, 1, 4); r += 1
        g.addWidget(_hrule(), r, 0, 1, 4); r += 1
        self._en     = _Row(g, r, "PID2 enabled",
                            on_toggle=lambda v: self._w("p2_en", v, f"PID2 {'ON' if v else 'OFF'}")); r += 1
        self._p_gain = _Row(g, r, "P gain",
                            on_apply=lambda t: self._w("p2_p", float(t), f"PID2 P → {t}"),
                            placeholder="gain"); r += 1
        self._i_gain = _Row(g, r, "I gain",
                            on_apply=lambda t: self._w("p2_i", float(t), f"PID2 I → {t}"),
                            placeholder="gain"); r += 1
        self._d_gain = _Row(g, r, "D gain",
                            on_apply=lambda t: self._w("p2_d", float(t), f"PID2 D → {t}"),
                            placeholder="gain"); r += 1
        self._in_ch  = _Row(g, r, "Input channel",
                            on_apply=lambda t: self._w("p2_in_ch", int(t), f"PID2 in ch → {t}")); r += 1
        self._out_ch = _Row(g, r, "Output channel",
                            on_apply=lambda t: self._w("p2_out_ch", int(t), f"PID2 out ch → {t}")); r += 1
        self._lock_st= _Row(g, r, "Lock state (read-only)"); r += 1
        g.setRowStretch(r, 1)

    def read_all(self, dlc: DLCProInterface) -> dict:
        return {
            "en":      dlc.get_pid2_enabled(),
            "p_gain":  dlc.get_pid2_p_gain(),
            "i_gain":  dlc.get_pid2_i_gain(),
            "d_gain":  dlc.get_pid2_d_gain(),
            "in_ch":   dlc.get_pid2_input_channel(),
            "out_ch":  dlc.get_pid2_output_channel(),
            "lock_st": dlc.get_pid2_lock_state(),
        }

    def apply_data(self, d: dict):
        self._en.set(d["en"]); self._p_gain.set(d["p_gain"])
        self._i_gain.set(d["i_gain"]); self._d_gain.set(d["d_gain"])
        self._in_ch.set(d["in_ch"]); self._out_ch.set(d["out_ch"])
        self._lock_st.set(d["lock_st"])


# ═══════════════════════════════════════════════════════════════════════════════
# Relock & Lock Window tab
# ═══════════════════════════════════════════════════════════════════════════════

class _RelockTab(QScrollArea):
    def __init__(self, write: Callable):
        super().__init__()
        self.setWidgetResizable(True)
        self._w = write
        w = QWidget(); self.setWidget(w)
        g = QGridLayout(w)
        g.setColumnStretch(1, 1)
        g.setHorizontalSpacing(12); g.setVerticalSpacing(4)
        g.setContentsMargins(14, 8, 14, 8)
        r = 0

        g.addWidget(_hdr("Re-Lock"), r, 0, 1, 4); r += 1
        g.addWidget(_hrule(), r, 0, 1, 4); r += 1
        self._rl_en   = _Row(g, r, "Relock enabled",
                             on_toggle=lambda v: self._w("rl_en", v, f"Relock {'ON' if v else 'OFF'}")); r += 1
        self._rl_out  = _Row(g, r, "Output channel",
                             on_apply=lambda t: self._w("rl_out", int(t), f"Relock out ch → {t}")); r += 1
        self._rl_freq = _Row(g, r, "Frequency [Hz]",
                             on_apply=lambda t: self._w("rl_freq", float(t), f"Relock freq → {t} Hz"),
                             placeholder="Hz"); r += 1
        self._rl_amp  = _Row(g, r, "Amplitude [V]",
                             on_apply=lambda t: self._w("rl_amp", float(t), f"Relock amp → {t} V"),
                             placeholder="V"); r += 1
        self._rl_del  = _Row(g, r, "Delay [s]",
                             on_apply=lambda t: self._w("rl_delay", float(t), f"Relock delay → {t} s"),
                             placeholder="s"); r += 1

        r += 1
        g.addWidget(_hdr("Lock Window"), r, 0, 1, 4); r += 1
        g.addWidget(_hrule(), r, 0, 1, 4); r += 1
        self._win_en  = _Row(g, r, "Window enabled",
                             on_toggle=lambda v: self._w("win_en", v, f"Lock window {'ON' if v else 'OFF'}")); r += 1
        self._win_in  = _Row(g, r, "Input channel",
                             on_apply=lambda t: self._w("win_in", int(t), f"Window in ch → {t}")); r += 1
        self._win_hi  = _Row(g, r, "Level high [V]",
                             on_apply=lambda t: self._w("win_hi", float(t), f"Window high → {t} V"),
                             placeholder="V"); r += 1
        self._win_lo  = _Row(g, r, "Level low [V]",
                             on_apply=lambda t: self._w("win_lo", float(t), f"Window low → {t} V"),
                             placeholder="V"); r += 1
        self._win_hys = _Row(g, r, "Hysteresis [V]",
                             on_apply=lambda t: self._w("win_hys", float(t), f"Window hyst → {t} V"),
                             placeholder="V"); r += 1
        g.setRowStretch(r, 1)

    def read_all(self, dlc: DLCProInterface) -> dict:
        return {
            "rl_en":   dlc.get_relock_enabled(),
            "rl_out":  dlc.get_relock_output_channel(),
            "rl_freq": dlc.get_relock_frequency(),
            "rl_amp":  dlc.get_relock_amplitude(),
            "rl_del":  dlc.get_relock_delay(),
            "win_en":  dlc.get_window_enabled(),
            "win_in":  dlc.get_window_input_channel(),
            "win_hi":  dlc.get_window_level_high(),
            "win_lo":  dlc.get_window_level_low(),
            "win_hys": dlc.get_window_hysteresis(),
        }

    def apply_data(self, d: dict):
        self._rl_en.set(d["rl_en"]); self._rl_out.set(d["rl_out"])
        self._rl_freq.set(d["rl_freq"]); self._rl_amp.set(d["rl_amp"])
        self._rl_del.set(d["rl_del"])
        self._win_en.set(d["win_en"]); self._win_in.set(d["win_in"])
        self._win_hi.set(d["win_hi"]); self._win_lo.set(d["win_lo"])
        self._win_hys.set(d["win_hys"])


# ═══════════════════════════════════════════════════════════════════════════════
# Wide Scan tab
# ═══════════════════════════════════════════════════════════════════════════════

class _WideScanTab(QScrollArea):
    def __init__(self, write: Callable):
        super().__init__()
        self.setWidgetResizable(True)
        self._w = write
        w = QWidget(); self.setWidget(w)
        g = QGridLayout(w)
        g.setColumnStretch(1, 1)
        g.setHorizontalSpacing(12); g.setVerticalSpacing(4)
        g.setContentsMargins(14, 8, 14, 8)
        r = 0

        g.addWidget(_hdr("Wide Scan"), r, 0, 1, 4); r += 1
        g.addWidget(_hrule(), r, 0, 1, 4); r += 1
        self._state_txt = _Row(g, r, "State"); r += 1
        self._val_act   = _Row(g, r, "Current position [V]"); r += 1
        self._begin     = _Row(g, r, "Scan begin [V]",
                               on_apply=lambda t: self._w("ws_begin", float(t), f"Wide scan begin → {t} V")); r += 1
        self._end       = _Row(g, r, "Scan end [V]",
                               on_apply=lambda t: self._w("ws_end", float(t), f"Wide scan end → {t} V")); r += 1
        self._speed     = _Row(g, r, "Speed",
                               on_apply=lambda t: self._w("ws_speed", float(t), f"Wide scan speed → {t}")); r += 1
        self._offset    = _Row(g, r, "Offset [V]",
                               on_apply=lambda t: self._w("ws_offset", float(t), f"Wide scan offset → {t} V")); r += 1
        self._amp       = _Row(g, r, "Amplitude [V]",
                               on_apply=lambda t: self._w("ws_amp", float(t), f"Wide scan amp → {t} V")); r += 1
        self._out_ch    = _Row(g, r, "Output channel"); r += 1

        r += 1
        btn_row = QWidget(); bh = QHBoxLayout(btn_row); bh.setContentsMargins(0, 0, 0, 0)
        self._btn_start = QPushButton("Start wide scan")
        self._btn_stop  = QPushButton("Stop wide scan")
        self._btn_start.clicked.connect(lambda: self._w("ws_start", None, "Wide scan START"))
        self._btn_stop.clicked.connect(lambda: self._w("ws_stop", None, "Wide scan STOP"))
        bh.addWidget(self._btn_start); bh.addWidget(self._btn_stop); bh.addStretch()
        g.addWidget(btn_row, r, 0, 1, 4); r += 1
        g.setRowStretch(r, 1)

    def read_all(self, dlc: DLCProInterface) -> dict:
        return {
            "state_txt": dlc.get_wide_scan_state_text(),
            "val_act":   dlc.get_wide_scan_value_actual(),
            "begin":     dlc.get_wide_scan_begin(),
            "end":       dlc.get_wide_scan_end(),
            "speed":     dlc.get_wide_scan_speed(),
            "offset":    dlc.get_wide_scan_offset(),
            "amp":       dlc.get_wide_scan_amplitude(),
            "out_ch":    dlc.get_wide_scan_output_channel(),
        }

    def apply_data(self, d: dict):
        self._state_txt.set(d["state_txt"]); self._val_act.set(d["val_act"])
        self._begin.set(d["begin"]); self._end.set(d["end"])
        self._speed.set(d["speed"]); self._offset.set(d["offset"])
        self._amp.set(d["amp"]); self._out_ch.set(d["out_ch"])


# ═══════════════════════════════════════════════════════════════════════════════
# Power Stabilization tab
# ═══════════════════════════════════════════════════════════════════════════════

class _PwrStabTab(QScrollArea):
    def __init__(self, write: Callable):
        super().__init__()
        self.setWidgetResizable(True)
        self._w = write
        w = QWidget(); self.setWidget(w)
        g = QGridLayout(w)
        g.setColumnStretch(1, 1)
        g.setHorizontalSpacing(12); g.setVerticalSpacing(4)
        g.setContentsMargins(14, 8, 14, 8)
        r = 0

        g.addWidget(_hdr("Power Stabilization"), r, 0, 1, 4); r += 1
        g.addWidget(_hrule(), r, 0, 1, 4); r += 1
        self._en      = _Row(g, r, "Enabled",
                             on_toggle=lambda v: self._w("ps_en", v, f"Power stab {'ON' if v else 'OFF'}")); r += 1
        self._state   = _Row(g, r, "State"); r += 1
        self._in_ch   = _Row(g, r, "Input channel",
                             on_apply=lambda t: self._w("ps_in_ch", int(t), f"Pwrstab in ch → {t}")); r += 1
        self._setpt   = _Row(g, r, "Setpoint [mW]",
                             on_apply=lambda t: self._w("ps_sp", float(t), f"Pwrstab setpoint → {t} mW"),
                             placeholder="mW"); r += 1
        self._act_pow = _Row(g, r, "Actual power [mW]"); r += 1
        self._hold    = _Row(g, r, "Hold on unlock",
                             on_toggle=lambda v: self._w("ps_hold", v, f"Pwrstab hold → {v}")); r += 1

        r += 1
        g.addWidget(_hdr("Stabilization PID"), r, 0, 1, 4); r += 1
        g.addWidget(_hrule(), r, 0, 1, 4); r += 1
        self._p_gain  = _Row(g, r, "P gain",
                             on_apply=lambda t: self._w("ps_p", float(t), f"Pwrstab P → {t}")); r += 1
        self._i_gain  = _Row(g, r, "I gain",
                             on_apply=lambda t: self._w("ps_i", float(t), f"Pwrstab I → {t}")); r += 1
        self._d_gain  = _Row(g, r, "D gain",
                             on_apply=lambda t: self._w("ps_d", float(t), f"Pwrstab D → {t}")); r += 1

        r += 1
        g.addWidget(_hdr("Stabilization Window"), r, 0, 1, 4); r += 1
        g.addWidget(_hrule(), r, 0, 1, 4); r += 1
        self._win_en  = _Row(g, r, "Window enabled",
                             on_toggle=lambda v: self._w("ps_win_en", v, f"Pwrstab window {'ON' if v else 'OFF'}")); r += 1
        self._win_lo  = _Row(g, r, "Level low [mW]",
                             on_apply=lambda t: self._w("ps_win_lo", float(t), f"Pwrstab window lo → {t}")); r += 1
        self._win_hys = _Row(g, r, "Hysteresis [mW]",
                             on_apply=lambda t: self._w("ps_win_hys", float(t), f"Pwrstab window hys → {t}")); r += 1
        g.setRowStretch(r, 1)

    def read_all(self, dlc: DLCProInterface) -> dict:
        return {
            "en":      dlc.get_pwrstab_enabled(),
            "state":   dlc.get_pwrstab_state(),
            "in_ch":   dlc.get_pwrstab_input_channel(),
            "setpt":   dlc.get_pwrstab_setpoint(),
            "act_pow": dlc.get_pwrstab_actual_power(),
            "hold":    dlc.get_pwrstab_hold_on_unlock(),
            "p_gain":  dlc.get_pwrstab_p_gain(),
            "i_gain":  dlc.get_pwrstab_i_gain(),
            "d_gain":  dlc.get_pwrstab_d_gain(),
            "win_en":  dlc.get_pwrstab_window_enabled(),
            "win_lo":  dlc.get_pwrstab_window_level_low(),
            "win_hys": dlc.get_pwrstab_window_hysteresis(),
        }

    def apply_data(self, d: dict):
        self._en.set(d["en"]); self._state.set(d["state"])
        self._in_ch.set(d["in_ch"]); self._setpt.set(d["setpt"])
        self._act_pow.set(d["act_pow"]); self._hold.set(d["hold"])
        self._p_gain.set(d["p_gain"]); self._i_gain.set(d["i_gain"])
        self._d_gain.set(d["d_gain"]); self._win_en.set(d["win_en"])
        self._win_lo.set(d["win_lo"]); self._win_hys.set(d["win_hys"])


# ═══════════════════════════════════════════════════════════════════════════════
# LaserPanel — all tabs for one laser channel
# ═══════════════════════════════════════════════════════════════════════════════

class LaserPanel(QWidget):
    """Holds all subsystem tabs for one laser (laser1 or laser2)."""

    def __init__(self, laser: str, log_fn: Callable[[str], None]):
        super().__init__()
        self._laser = laser
        self._dlc: Optional[DLCProInterface] = None
        self._log = log_fn
        self._pool = QThreadPool.globalInstance()
        self._signals = _Signals()
        self._signals.tab_data.connect(self._on_tab_data)
        self._signals.error.connect(lambda e: self._log(f"[ERR] Poll: {e}"))
        self._signals.logged.connect(self._log)
        self._active_tab_widget = None

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        self._tabs = QTabWidget()
        layout.addWidget(self._tabs)

        self._overview  = _OverviewTab()
        self._temp      = _TempTab(self._write)
        self._current   = _CurrentTab(self._write)
        self._piezo     = _PiezoTab(self._write)
        self._scan      = _ScanTab(self._write)
        self._lock      = _LockTab(self._write)
        self._pid1      = _PID1Tab(self._write)
        self._pid2      = _PID2Tab(self._write)
        self._relock    = _RelockTab(self._write)
        self._widescan  = _WideScanTab(self._write)
        self._pwrstab   = _PwrStabTab(self._write)

        self._sub_tabs = [
            (self._overview, "Overview"),
            (self._temp,     "TC — Temp"),
            (self._current,  "CC — Current"),
            (self._piezo,    "PC — Piezo"),
            (self._scan,     "Scan"),
            (self._lock,     "Lock & LI"),
            (self._pid1,     "PID 1"),
            (self._pid2,     "PID 2"),
            (self._relock,   "Relock & Win"),
            (self._widescan, "Wide Scan"),
            (self._pwrstab,  "Power Stab"),
        ]
        for widget, label in self._sub_tabs:
            self._tabs.addTab(widget, label)

        self._tabs.currentChanged.connect(self._on_tab_changed)
        self._active_tab_widget = self._overview

    # ── write dispatch ─────────────────────────────────────────────────────────

    _WRITE_MAP: Dict[str, str] = {
        # key: dlc method name suffix or special
        "temp_set":    "set_temp_setpoint",
        "tec_en":      "set_tec_enabled",
        "tc_arc_en":   "set_tc_arc_enabled",
        "tc_arc_fac":  "set_tc_arc_factor",
        "cc_set":      "set_current_setpoint",
        "cc_en":       "set_cc_enabled",
        "ff_en":       "set_cc_feedforward_enabled",
        "ff_fac":      "set_cc_feedforward_factor",
        "pc_set":      "set_piezo_voltage",
        "pc_en":       "set_piezo_enabled",
        "pc_arc_en":   "set_pc_arc_enabled",
        "pc_arc_fac":  "set_pc_arc_factor",
        "slew_en":     "set_pc_slew_rate_enabled",
        "slew_val":    "set_pc_slew_rate",
        "scan_en":     "set_scan_enabled",
        "scan_freq":   "set_scan_frequency",
        "scan_amp":    "set_scan_amplitude",
        "scan_off":    "set_scan_offset",
        "scan_shape":  "set_scan_shape",
        "scan_out_ch": "set_scan_output_channel",
        "scan_hold":   "set_scan_hold",
        "lock_en":     "set_lock_enabled",
        "lock_type":   "set_lock_type",
        "lock_err_ch": "set_lock_error_channel",
        "lock_err_inv":"set_lock_error_channel_inverted",
        "lock_sp":     "set_lock_setpoint",
        "lock_spec_in":"set_lock_spectrum_input_channel",
        "lock_hold":   "set_lock_hold",
        "lock_wlp":    "set_lock_without_lockpoint",
        "lock_pid_sel":"set_lock_pid_selection",
        "li_mod_en":   "set_lockin_modulation_enabled",
        "li_freq":     "set_lockin_frequency",
        "li_amp":      "set_lockin_amplitude",
        "li_phase":    "set_lockin_phase_shift",
        "li_in_ch":    "set_lockin_input_channel",
        "li_out_ch":   "set_lockin_modulation_output_channel",
        "li_level":    "set_lockin_lock_level",
        "p1_en":       "set_pid1_enabled",
        "p1_all":      "set_pid1_all_gain",
        "p1_p":        "set_pid1_p_gain",
        "p1_i":        "set_pid1_i_gain",
        "p1_d":        "set_pid1_d_gain",
        "p1_icut_en":  "set_pid1_i_cutoff_enabled",
        "p1_icut":     "set_pid1_i_cutoff",
        "p1_in_ch":    "set_pid1_input_channel",
        "p1_out_ch":   "set_pid1_output_channel",
        "p1_sp":       "set_pid1_setpoint",
        "p1_sign":     "set_pid1_sign",
        "p2_en":       "set_pid2_enabled",
        "p2_p":        "set_pid2_p_gain",
        "p2_i":        "set_pid2_i_gain",
        "p2_d":        "set_pid2_d_gain",
        "p2_in_ch":    "set_pid2_input_channel",
        "p2_out_ch":   "set_pid2_output_channel",
        "rl_en":       "set_relock_enabled",
        "rl_out":      "set_relock_output_channel",
        "rl_freq":     "set_relock_frequency",
        "rl_amp":      "set_relock_amplitude",
        "rl_delay":    "set_relock_delay",
        "win_en":      "set_window_enabled",
        "win_in":      "set_window_input_channel",
        "win_hi":      "set_window_level_high",
        "win_lo":      "set_window_level_low",
        "win_hys":     "set_window_hysteresis",
        "ws_begin":    "set_wide_scan_begin",
        "ws_end":      "set_wide_scan_end",
        "ws_speed":    "set_wide_scan_speed",
        "ws_offset":   "set_wide_scan_offset",
        "ws_amp":      "set_wide_scan_amplitude",
        "ps_en":       "set_pwrstab_enabled",
        "ps_in_ch":    "set_pwrstab_input_channel",
        "ps_sp":       "set_pwrstab_setpoint",
        "ps_hold":     "set_pwrstab_hold_on_unlock",
        "ps_p":        "set_pwrstab_p_gain",
        "ps_i":        "set_pwrstab_i_gain",
        "ps_d":        "set_pwrstab_d_gain",
        "ps_win_en":   "set_pwrstab_window_enabled",
        "ps_win_lo":   "set_pwrstab_window_level_low",
        "ps_win_hys":  "set_pwrstab_window_hysteresis",
        # special commands (no value)
        "ws_start":    "_wide_scan_start",
        "ws_stop":     "_wide_scan_stop",
        "emission":    "_emission",
    }

    def _write(self, key: str, value: Any, msg: str):
        if not self._dlc:
            return
        method_name = self._WRITE_MAP.get(key)
        if not method_name:
            self._log(f"[ERR] Unknown write key: {key}")
            return

        dlc = self._dlc

        def _do():
            if method_name == "_wide_scan_start":
                return dlc.wide_scan_start()
            if method_name == "_wide_scan_stop":
                return dlc.wide_scan_stop()
            if method_name == "_emission":
                try:
                    cmd = "on" if value else "off"
                    dlc._exec(dlc._p(f"dl:emission:{cmd}"))
                    return True
                except Exception:
                    return False
            fn = getattr(dlc, method_name, None)
            if fn is None:
                return False
            return fn(value)

        self._pool.start(_WriteRunnable(_do, self._signals, msg))

    # ── bind / unbind ──────────────────────────────────────────────────────────

    def bind(self, dlc: DLCProInterface):
        self._dlc = dlc
        self._refresh_active_tab()

    def unbind(self):
        self._dlc = None

    # ── overview polling ───────────────────────────────────────────────────────

    def poll_overview(self, dlc2: Optional[DLCProInterface] = None):
        if not self._dlc:
            return
        self._pool.start(_OverviewRunnable(self._dlc, dlc2, self._signals))

    # ── tab change → refresh ───────────────────────────────────────────────────

    def _on_tab_changed(self, idx: int):
        if idx < len(self._sub_tabs):
            self._active_tab_widget = self._sub_tabs[idx][0]
        self._refresh_active_tab()

    def _refresh_active_tab(self):
        if not self._dlc or self._active_tab_widget is self._overview:
            return
        tab = self._active_tab_widget
        if not hasattr(tab, "read_all"):
            return
        dlc = self._dlc

        def _read():
            return tab.read_all(dlc)

        self._pool.start(_TabRunnable(_read, self._signals))

    def _on_tab_data(self, d: dict):
        if self._active_tab_widget is not self._overview and hasattr(self._active_tab_widget, "apply_data"):
            self._active_tab_widget.apply_data(d)

    # ── overview data callback ─────────────────────────────────────────────────

    def on_overview_data(self, d: dict):
        self._overview.apply_data(d)
        self._current.update_safety(d.get("keyswitch"), d.get("interlock"))

    # ── snapshot ───────────────────────────────────────────────────────────────

    def get_snapshot(self) -> dict:
        if not self._dlc:
            return {}
        return self._dlc.get_all_state()


# ═══════════════════════════════════════════════════════════════════════════════
# Connection bar
# ═══════════════════════════════════════════════════════════════════════════════

class _ConnBar(QGroupBox):
    def __init__(self, on_connect: Callable, on_disconnect: Callable,
                 on_snapshot: Callable):
        super().__init__("Connection")
        h = QHBoxLayout(self)
        h.setSpacing(8)

        # Serial / Ethernet toggle
        self._serial_btn = QPushButton("Serial")
        self._serial_btn.setCheckable(True)
        self._serial_btn.setChecked(True)
        self._net_btn = QPushButton("Ethernet")
        self._net_btn.setCheckable(True)
        self._serial_btn.toggled.connect(self._on_type)
        h.addWidget(self._serial_btn)
        h.addWidget(self._net_btn)

        # Port / Host
        self._port = QLineEdit("COM3")
        self._port.setMaximumWidth(80)
        self._port.setPlaceholderText("Port")
        self._host = QLineEdit("192.168.178.1")
        self._host.setMaximumWidth(130)
        self._host.setPlaceholderText("Host IP")
        self._host.setVisible(False)
        h.addWidget(self._port)
        h.addWidget(self._host)

        # Connect / Disconnect
        self._btn_conn = QPushButton("Connect")
        self._btn_conn.setObjectName("conn")
        self._btn_conn.setMinimumWidth(80)
        self._btn_disc = QPushButton("Disconnect")
        self._btn_disc.setObjectName("disc")
        self._btn_disc.setMinimumWidth(90)
        self._btn_conn.clicked.connect(on_connect)
        self._btn_disc.clicked.connect(on_disconnect)
        h.addWidget(self._btn_conn)
        h.addWidget(self._btn_disc)

        h.addSpacing(12)

        # Firmware / Serial
        self._fw_lbl = QLabel("Firmware: —")
        self._fw_lbl.setStyleSheet(f"color:{_CYAN};")
        self._sn_lbl = QLabel("S/N: —")
        self._sn_lbl.setStyleSheet(f"color:{_CYAN};")
        h.addWidget(self._fw_lbl)
        h.addWidget(self._sn_lbl)

        h.addSpacing(12)

        # Safety LEDs
        for label, attr in [("Key", "_led_key"), ("Ilock", "_led_ilock"), ("Emit", "_led_emit")]:
            led = _LED(12)
            setattr(self, attr, led)
            h.addWidget(led)
            lbl = QLabel(label)
            lbl.setStyleSheet(f"color:{_DIM};")
            h.addWidget(lbl)
            h.addSpacing(4)

        h.addStretch()

        # Snapshot
        self._btn_snap = QPushButton("Save Snapshot")
        self._btn_snap.setObjectName("snap")
        self._btn_snap.setMinimumWidth(110)
        self._btn_snap.clicked.connect(on_snapshot)
        h.addWidget(self._btn_snap)

    def _on_type(self, serial_checked: bool):
        self._net_btn.blockSignals(True)
        self._net_btn.setChecked(not serial_checked)
        self._net_btn.blockSignals(False)
        self._port.setVisible(serial_checked)
        self._host.setVisible(not serial_checked)

    @property
    def use_serial(self) -> bool:
        return self._serial_btn.isChecked()

    @property
    def port(self) -> str:
        return self._port.text().strip()

    @property
    def host(self) -> str:
        return self._host.text().strip()

    def set_info(self, fw: str, sn: str):
        self._fw_lbl.setText(f"Firmware: {fw}")
        self._sn_lbl.setText(f"S/N: {sn}")

    def clear_info(self):
        self._fw_lbl.setText("Firmware: —")
        self._sn_lbl.setText("S/N: —")

    def update_safety(self, keyswitch, interlock, emission):
        self._led_key.set_state(bool(keyswitch))
        self._led_ilock.set_state(bool(interlock))
        self._led_emit.set_state(bool(emission))


# ═══════════════════════════════════════════════════════════════════════════════
# Log widget
# ═══════════════════════════════════════════════════════════════════════════════

class _LogWidget(QTextEdit):
    def __init__(self):
        super().__init__()
        self.setReadOnly(True)
        self.setMaximumHeight(130)
        self.setMinimumHeight(80)
        self.document().setMaximumBlockCount(500)

    def add(self, msg: str):
        ts = datetime.now().strftime("%H:%M:%S")
        color = _RED if "[ERR]" in msg else (_ORANGE if "[FAIL]" in msg else _DIM)
        self.append(f'<span style="color:{_DIM};">[{ts}]</span> '
                    f'<span style="color:{color};">{msg}</span>')
        self.moveCursor(QTextCursor.End)


# ═══════════════════════════════════════════════════════════════════════════════
# Main Window
# ═══════════════════════════════════════════════════════════════════════════════

class DLCProWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Toptica DLC Pro Control")
        self.resize(860, 700)

        self._dlc1: Optional[DLCProInterface] = None
        self._dlc2: Optional[DLCProInterface] = None
        self._pool = QThreadPool.globalInstance()
        self._pool.setMaxThreadCount(4)

        self._signals = _Signals()
        self._signals.overview_data.connect(self._on_overview_data)
        self._signals.error.connect(lambda e: self._log(f"[ERR] {e}"))

        central = QWidget()
        self.setCentralWidget(central)
        vbox = QVBoxLayout(central)
        vbox.setContentsMargins(6, 6, 6, 4)
        vbox.setSpacing(4)

        # Connection bar
        self._conn_bar = _ConnBar(self.connect, self.disconnect, self.save_snapshot)
        vbox.addWidget(self._conn_bar)

        # Laser tabs
        self._laser_tabs = QTabWidget()
        self._panel1 = LaserPanel("laser1", self._log)
        self._panel2 = LaserPanel("laser2", self._log)
        self._laser_tabs.addTab(self._panel1, "Laser 1")
        self._laser_tabs.addTab(self._panel2, "Laser 2")
        vbox.addWidget(self._laser_tabs, 1)

        # Log panel
        self._log_widget = _LogWidget()
        vbox.addWidget(self._log_widget)

        # Status bar
        self._status = QStatusBar()
        self.setStatusBar(self._status)
        self._status.showMessage("Ready — not connected")

        # Poll timer
        self._poll_timer = QTimer(self)
        self._poll_timer.setInterval(1000)
        self._poll_timer.timeout.connect(self._poll)

        self._log("DLC Pro GUI started")

    # ── connect / disconnect ───────────────────────────────────────────────────

    def connect(self):
        if self._dlc1 is not None:
            self._log("Already connected")
            return
        cb = self._conn_bar
        self._status.showMessage("Connecting…")
        self._log("Connecting…")

        def _do():
            if cb.use_serial:
                dlc1 = DLCProInterface(port=cb.port, laser="laser1")
            else:
                dlc1 = DLCProInterface(host=cb.host, laser="laser1")
            dlc1.connect()
            fw  = dlc1.get_firmware_version() or "?"
            sn  = dlc1.get_serial_number()    or "?"
            sys_type = dlc1.get_system_type() or "?"

            # Laser 2 shares the same underlying client — share the lock too
            dlc2 = DLCProInterface(port=cb.port, laser="laser2")
            dlc2._conn   = dlc1._conn
            dlc2._client = dlc1._client
            dlc2._lock   = dlc1._lock   # same serial port → same lock

            return dlc1, dlc2, fw, sn, sys_type

        def _done(r):
            dlc1, dlc2, fw, sn, sys_type = r
            self._dlc1, self._dlc2 = dlc1, dlc2
            self._conn_bar.set_info(fw, sn)
            msg = f"Connected — {sys_type}  FW:{fw}  S/N:{sn}"
            self._status.showMessage(msg)
            self._log(f"[OK] {msg}")
            self._panel1.bind(dlc1)
            self._panel2.bind(dlc2)
            self._poll_timer.start()
            # Auto-save initial state snapshot
            self._bg(self._do_snapshot, "Auto-snapshot on connect")

        self._bg(_do, on_done=_done)

    def disconnect(self):
        self._poll_timer.stop()
        self._panel1.unbind()
        self._panel2.unbind()
        if self._dlc1 is None:
            return
        dlc1 = self._dlc1
        self._dlc1 = None
        self._dlc2 = None

        def _do():
            dlc1.disconnect()

        def _done(_):
            self._conn_bar.clear_info()
            self._conn_bar.update_safety(False, False, False)
            self._status.showMessage("Disconnected")
            self._log("[OK] Disconnected")

        self._bg(_do, on_done=_done)

    # ── polling ────────────────────────────────────────────────────────────────

    def _poll(self):
        if not self._dlc1:
            return
        self._pool.start(_OverviewRunnable(self._dlc1, None, self._signals))

    def _on_overview_data(self, d: dict):
        self._panel1.on_overview_data(d)
        self._conn_bar.update_safety(d.get("keyswitch"), d.get("interlock"), d.get("emission"))

    # ── snapshot ───────────────────────────────────────────────────────────────

    def save_snapshot(self):
        if not self._dlc1:
            self._log("[WARN] Not connected — cannot save snapshot")
            return
        self._status.showMessage("Saving snapshot…")
        self._bg(self._do_snapshot, "Manual snapshot")

    def _do_snapshot(self):
        _LOGS_DIR.mkdir(parents=True, exist_ok=True)
        ts = datetime.now()
        state: Dict[str, Any] = {
            "timestamp": ts.isoformat(),
            "connection": {
                "type": "serial" if self._conn_bar.use_serial else "ethernet",
                "port_or_host": (self._conn_bar.port
                                 if self._conn_bar.use_serial
                                 else self._conn_bar.host),
            },
        }
        if self._dlc1:
            state["laser1"] = self._dlc1.get_all_state()
        if self._dlc2:
            state["laser2"] = self._dlc2.get_all_state()

        sn = state.get("laser1", {}).get("system", {}).get("serial") or "unknown"
        fname = f"DLCPro_{sn}_state_{ts.strftime('%Y%m%d_%H%M%S')}.json"
        fpath = _LOGS_DIR / fname
        with open(fpath, "w", encoding="utf-8") as fh:
            json.dump(state, fh, indent=2, default=str)
        return str(fpath)

    # ── background runner ──────────────────────────────────────────────────────

    def _bg(self, fn: Callable, label: str = "", on_done: Optional[Callable] = None):
        """Run fn in worker thread; deliver result to main thread via signal."""
        import threading

        _sigs = self._signals

        class _Sig(QObject):
            done = pyqtSignal(object)

        sig = _Sig()
        if on_done:
            sig.done.connect(on_done)
        else:
            sig.done.connect(lambda r: (
                self._log(f"[OK] Snapshot saved: {r}") if isinstance(r, str) else None
            ))
        # keep all pending signals alive (cleared on next call cycle)
        if not hasattr(self, "_bg_sigs"):
            self._bg_sigs = []
        self._bg_sigs.append(sig)

        def _worker():
            try:
                result = fn()
                sig.done.emit(result)
            except Exception as exc:
                _sigs.error.emit(f"{label}: {exc}")
            finally:
                # remove once fired
                try:
                    self._bg_sigs.remove(sig)
                except ValueError:
                    pass

        threading.Thread(target=_worker, daemon=True).start()

    def _log(self, msg: str):
        self._log_widget.add(msg)

    def closeEvent(self, event):
        self._poll_timer.stop()
        if self._dlc1:
            try:
                self._dlc1.disconnect()
            except Exception:
                pass
        event.accept()


# ═══════════════════════════════════════════════════════════════════════════════
# Entry point
# ═══════════════════════════════════════════════════════════════════════════════

def main():
    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    app.setStyleSheet(_SS)
    win = DLCProWindow()
    win.show()
    sys.exit(app.exec_())


if __name__ == "__main__":
    main()
