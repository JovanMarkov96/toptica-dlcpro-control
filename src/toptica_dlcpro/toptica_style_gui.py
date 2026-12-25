"""
Toptica DLC Pro — Signal Display GUI (Toptica-style layout).

Mimics the Toptica DLC Pro software layout:
  Left panel  : 7 tabs (Laser 1 / Scan & Lock 1 / Stabilization 1 /
                         Laser 2 / Scan & Lock 2 / Stabilization 2 / Params)
  Right panel : two stacked live signal displays (one per laser)
                  Red  = CH1 (Input Trace Signal, default: Lock Input)
                  Blue = CH2 (Auxiliary Trace Signal, default: Lock-In Out)

Both lasers share a single serial/network connection to the DLC Pro.

Usage:
    python examples/launch_toptica_style_gui.py [--port COM3]
"""
from __future__ import annotations

import sys
import time
from datetime import datetime
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

import numpy as np

try:
    import pyqtgraph as pg
    _HAS_PG = True
except ImportError:
    _HAS_PG = False

from PyQt5.QtCore import Qt, QObject, QRunnable, QTimer, QThreadPool, pyqtSignal
from PyQt5.QtGui import QTextCursor
from PyQt5.QtWidgets import (
    QApplication, QComboBox, QFrame, QGridLayout, QGroupBox,
    QHBoxLayout, QLabel, QLineEdit, QMainWindow, QMessageBox,
    QPushButton, QScrollArea, QSplitter, QStatusBar, QTabWidget,
    QTextEdit, QVBoxLayout, QWidget,
)

from .dlc_interface import DLCProInterface

# ── Paths ────────────────────────────────────────────────────────────────────
_LOGS_DIR = Path(__file__).parent.parent.parent / "logs"

# ── Scope signal options ─────────────────────────────────────────────────────
_SC_SIGNALS: List[Tuple[str, int]] = [
    ("Fine In 1",       0),
    ("Fine In 2",       1),
    ("Fast In 3",       2),
    ("Scan Output",    34),
    ("Lock-In Out",    30),
    ("Lock Input",    100),
    ("Piezo Voltage",  50),
]
_SC_ID_TO_IDX: Dict[int, int] = {v: i for i, (_, v) in enumerate(_SC_SIGNALS)}

# Display refresh rates in Hz (integers sent to device)
_SC_RATES: List[int] = [1, 2, 3, 5, 10]
_SC_RATE_LABELS: List[str] = [f"{r} Hz" for r in _SC_RATES]

# ── Colour palette ───────────────────────────────────────────────────────────
_BG    = "#1e1e1e"
_BG2   = "#252526"
_PANEL = "#2d2d2d"
_ENTRY = "#3c3c3c"
_BDR   = "#454545"
_FG    = "#d4d4d4"
_DIM   = "#808080"
_ACC   = "#569cd6"
_GRN   = "#4ec94e"
_ORG   = "#ce9178"
_RED   = "#f44747"
_CYAN  = "#4ec9b0"
_YEL   = "#dcdcaa"
_PLOT  = "#090909"
_C1    = "#cc2222"   # red  trace (CH1)
_C2    = "#2255cc"   # blue trace (CH2)

_SS = f"""
* {{ background:{_BG}; color:{_FG};
     font-family:"Segoe UI",Arial,sans-serif; font-size:9pt; }}
QGroupBox {{
    border:1px solid {_BDR}; border-radius:3px; margin-top:8px;
    padding:4px 2px 2px 2px; font-weight:bold; color:{_CYAN};
}}
QGroupBox::title {{ subcontrol-origin:margin; left:6px; padding:0 3px; }}
QLineEdit {{
    background:{_ENTRY}; border:1px solid {_BDR}; border-radius:2px;
    padding:1px 4px; min-height:17px;
}}
QLineEdit:focus {{ border-color:{_ACC}; }}
QPushButton {{
    background:{_PANEL}; border:1px solid {_BDR}; border-radius:2px;
    padding:2px 6px; min-height:17px;
}}
QPushButton:hover    {{ background:{_ACC}; border-color:{_ACC}; color:white; }}
QPushButton:pressed  {{ background:#3a6fa8; }}
QPushButton[s="on"]  {{ background:#1a4a1a; color:{_GRN};  border-color:#2a7a2a; }}
QPushButton[s="off"] {{ background:#3a1a1a; color:{_ORG};  border-color:#6a2a2a; }}
QPushButton#conn  {{ background:#1a5f1a; color:white; border-color:#1a5f1a; font-weight:bold; }}
QPushButton#disc  {{ background:#5f1a1a; color:white; border-color:#5f1a1a; }}
QPushButton#snap  {{ background:#3a3a00; color:{_YEL}; border-color:#5a5a00; }}
QPushButton#emit_on  {{ background:#0d4f0d; color:{_GRN}; font-weight:bold; min-height:26px; }}
QPushButton#emit_off {{ background:#333;    color:{_DIM}; font-weight:bold; min-height:26px; }}
QComboBox {{
    background:{_ENTRY}; border:1px solid {_BDR}; border-radius:2px;
    padding:1px 4px; min-height:17px;
}}
QComboBox::drop-down {{ border:none; width:16px; }}
QComboBox QAbstractItemView {{
    background:{_PANEL}; border:1px solid {_BDR}; selection-background-color:{_ACC};
}}
QTabWidget::pane {{ border:1px solid {_BDR}; top:-1px; }}
QTabBar::tab {{
    background:{_PANEL}; color:{_DIM}; padding:4px 8px;
    border:1px solid {_BDR}; border-bottom:none; min-width:40px;
}}
QTabBar::tab:selected {{ background:{_BG}; color:{_FG}; border-bottom:2px solid {_ACC}; }}
QTabBar::tab:hover    {{ color:{_FG}; }}
QTextEdit {{
    background:{_BG2}; color:{_DIM}; border:1px solid {_BDR};
    font-family:Consolas,monospace; font-size:8pt;
}}
QScrollArea {{ border:none; }}
"""


# ═══════════════════════════════════════════════════════════════════════════
# Small helpers
# ═══════════════════════════════════════════════════════════════════════════

class _LED(QLabel):
    def __init__(self, size: int = 11):
        super().__init__()
        self.setFixedSize(size, size)
        self._r = size // 2
        self.set_state(False)

    def set_state(self, on: bool, color: str = _GRN):
        c = color if on else "#333"
        self.setStyleSheet(
            f"background:{c};border-radius:{self._r}px;border:1px solid #111;"
        )


def _sep() -> QFrame:
    f = QFrame()
    f.setFrameShape(QFrame.HLine)
    f.setStyleSheet(f"color:{_BDR};background:{_BDR};max-height:1px;margin:2px 0;")
    return f


def _v_label(text: str = "—") -> QLabel:
    lbl = QLabel(text)
    lbl.setStyleSheet(f"color:{_YEL};font-weight:bold;")
    return lbl


def _set_val(lbl: QLabel, v: Any):
    if v is None:
        lbl.setText("N/A"); lbl.setStyleSheet(f"color:{_DIM};")
        return
    if isinstance(v, bool):
        lbl.setText("ON" if v else "OFF")
        lbl.setStyleSheet(f"color:{_GRN if v else _ORG};font-weight:bold;")
    elif isinstance(v, float):
        lbl.setText(f"{v:.5g}")
        lbl.setStyleSheet(f"color:{_YEL};font-weight:bold;")
    else:
        lbl.setText(str(v))
        lbl.setStyleSheet(f"color:{_YEL};font-weight:bold;")


def _tog_style(btn: QPushButton, on: bool):
    btn.setProperty("s", "on" if on else "off")
    btn.setText("ON" if on else "OFF")
    btn.style().unpolish(btn)
    btn.style().polish(btn)


def _dim_lbl(text: str) -> QLabel:
    l = QLabel(text + ":")
    l.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
    l.setStyleSheet(f"color:{_DIM};font-size:8pt;")
    l.setMinimumWidth(10)
    return l


# ═══════════════════════════════════════════════════════════════════════════
# Threading helpers
# ═══════════════════════════════════════════════════════════════════════════

class _Sig(QObject):
    scope_data = pyqtSignal(int, object, object, object)  # laser_idx, x, ch1, ch2
    status     = pyqtSignal(int, dict)    # laser_idx, {lock_txt, locked, scan_on, emit, ...}
    tab_data   = pyqtSignal(int, int, dict)  # laser_idx, sub (0-3), data dict
    logged     = pyqtSignal(str)
    error      = pyqtSignal(str)


# ═══════════════════════════════════════════════════════════════════════════
# Signal Display widget (right panel — one per laser)
# ═══════════════════════════════════════════════════════════════════════════

class _SignalDisplay(QWidget):
    """
    Live pyqtgraph scope trace for one laser.
    Toolbar: [Slow][Time][Freq] mode buttons + [Scan][Lock] + status.
    Plot: CH1 (red, left Y) + CH2 (blue, right Y), X = scope X axis.
    Bottom: Input/Auxiliary signal selectors + Display Refresh Rate.
    """
    scan_toggled          = pyqtSignal(bool)
    lock_toggled          = pyqtSignal(bool)
    ch1_signal_changed    = pyqtSignal(int)    # signal ID written to device
    ch2_signal_changed    = pyqtSignal(int)    # signal ID written to device
    scope_variant_changed = pyqtSignal(int)    # 0=Slow, 1=Time, 2=Freq
    refresh_rate_changed  = pyqtSignal(int)    # Hz (integer)
    lock_point_requested  = pyqtSignal(float)  # setpoint from plot click
    zoom_range_changed    = pyqtSignal(float, float)  # x_min, x_max → write scan offset+amp

    def __init__(self, title: str, show_lock_points: bool = False):
        super().__init__()
        vbox = QVBoxLayout(self)
        vbox.setContentsMargins(0, 0, 0, 0)
        vbox.setSpacing(0)

        # ── toolbar: two-tier sectioned layout ────────────────────────────────
        bar = QWidget()
        bar.setStyleSheet(f"background:{_BG2};border-bottom:1px solid {_BDR};")
        bar.setFixedHeight(44)
        bh = QHBoxLayout(bar)
        bh.setContentsMargins(6, 2, 6, 2)
        bh.setSpacing(0)

        # Title on the far left
        t_lbl = QLabel(title)
        t_lbl.setStyleSheet(
            f"color:{_FG};font-weight:bold;font-size:8pt;"
            f"border-right:1px solid {_BDR};padding-right:6px;min-width:110px;"
        )
        bh.addWidget(t_lbl)
        bh.addSpacing(4)

        def _vsep():
            f = QFrame()
            f.setFrameShape(QFrame.VLine)
            f.setFixedWidth(1)
            f.setStyleSheet(f"background:{_BDR};margin:2px 4px;")
            return f

        def _sec(hdr_txt):
            """Labeled section: header label on top, button row below."""
            w = QWidget()
            vl = QVBoxLayout(w)
            vl.setContentsMargins(4, 1, 4, 1)
            vl.setSpacing(1)
            hdr = QLabel(hdr_txt)
            hdr.setAlignment(Qt.AlignHCenter)
            hdr.setStyleSheet(f"color:{_DIM};font-size:7pt;background:transparent;")
            vl.addWidget(hdr)
            row = QHBoxLayout()
            row.setContentsMargins(0, 0, 0, 0)
            row.setSpacing(2)
            vl.addLayout(row)
            return w, row

        # ── Display Mode ──────────────────────────────────────────────────────
        dm_w, dm_row = _sec("Display Mode")
        self._mode_btns: List[QPushButton] = []
        for lbl_txt, variant, w in [("XY", 0, 30), ("Time", 1, 40), ("Frequency", 2, 72)]:
            btn = QPushButton(lbl_txt)
            btn.setFixedWidth(w)
            btn.setFixedHeight(22)
            btn.clicked.connect(lambda _, v=variant: self._on_mode_btn(v))
            self._mode_btns.append(btn)
            dm_row.addWidget(btn)
        self._current_variant = 0
        self._mode_btns[0].setStyleSheet(
            f"background:{_ACC};color:white;border:1px solid {_ACC};"
        )
        bh.addWidget(dm_w)
        bh.addWidget(_vsep())

        # ── Tools ─────────────────────────────────────────────────────────────
        tl_w, tl_row = _sec("Tools")
        self._btn_zoom = QPushButton("Zoom")
        self._btn_zoom.setFixedWidth(44)
        self._btn_zoom.setFixedHeight(22)
        self._btn_zoom.setToolTip("Zoom — drag to select region (right-click to reset)")
        tl_row.addWidget(self._btn_zoom)
        if _HAS_PG:
            self._btn_zoom.clicked.connect(
                lambda: self._pw.getViewBox().setMouseMode(pg.ViewBox.RectMode)
            )

        # Lock Points — only for lasers that support it (Laser 2)
        if show_lock_points:
            self._lock_pts_btn = QPushButton("Lock Points")
            self._lock_pts_btn.setCheckable(True)
            self._lock_pts_btn.setFixedWidth(80)
            self._lock_pts_btn.setFixedHeight(22)
            self._lock_pts_btn.setToolTip("Click on plot to set the lock setpoint")
            self._lock_pts_btn.toggled.connect(self._on_lock_points_toggle)
            tl_row.addWidget(self._lock_pts_btn)
        else:
            self._lock_pts_btn = None

        bh.addWidget(tl_w)
        bh.addWidget(_vsep())

        # ── Lock ──────────────────────────────────────────────────────────────
        lk_w, lk_row = _sec("Lock")
        self._lock_btn = QPushButton("Enable")
        self._lock_btn.setCheckable(True)
        self._lock_btn.setFixedWidth(56)
        self._lock_btn.setFixedHeight(22)
        self._lock_btn.clicked.connect(lambda c: self.lock_toggled.emit(c))
        lk_row.addWidget(self._lock_btn)
        self._lock_led = _LED(10)
        lk_row.addWidget(self._lock_led)
        bh.addWidget(lk_w)
        bh.addWidget(_vsep())

        # ── Lock Status ───────────────────────────────────────────────────────
        ls_w, ls_row = _sec("Lock Status")
        self._lock_lbl = QLabel("IDLE")
        self._lock_lbl.setStyleSheet(f"color:{_DIM};font-size:8pt;min-width:70px;")
        ls_row.addWidget(self._lock_lbl)
        bh.addWidget(ls_w)

        bh.addStretch()
        vbox.addWidget(bar)

        # ── plot ─────────────────────────────────────────────────────────────
        if _HAS_PG:
            pg.setConfigOptions(antialias=True, foreground=_DIM)
            self._pw = pg.PlotWidget()
            self._pw.setBackground(_PLOT)
            self._pw.showGrid(x=True, y=True, alpha=0.20)
            self._pw.showAxis('right')

            # Left Y axis — CH1 (red)
            self._pw.setLabel("bottom", "Piezo Voltage", units="V",
                              **{"color": _DIM, "font-size": "8pt"})
            self._pw.setLabel("left", "Fast In 3", units="V",
                              **{"color": _C1, "font-size": "8pt"})
            self._pw.getAxis("bottom").setTextPen(_DIM)
            self._pw.getAxis("left").setTextPen(_C1)

            # Right Y axis ViewBox — CH2 (blue)
            self._vb2 = pg.ViewBox()
            self._pw.scene().addItem(self._vb2)
            self._pw.getAxis("right").linkToView(self._vb2)
            self._pw.getAxis("right").setLabel("Lock-In Out", units="V",
                                               **{"color": _C2, "font-size": "8pt"})
            self._pw.getAxis("right").setTextPen(_C2)
            self._vb2.setXLink(self._pw.plotItem)

            _pw = self._pw
            _vb2 = self._vb2
            def _update_views():
                _vb2.setGeometry(_pw.plotItem.vb.sceneBoundingRect())
                _vb2.linkedViewChanged(_pw.plotItem.vb, _vb2.XAxis)
            _pw.plotItem.vb.sigResized.connect(_update_views)

            # Traces (CH2 lives in the secondary ViewBox)
            self._c1 = self._pw.plot(pen=pg.mkPen(_C1, width=1.5))
            self._c2 = pg.PlotDataItem(pen=pg.mkPen(_C2, width=1.5))
            self._vb2.addItem(self._c2)

            # Ensure Y auto-range stays on for both axes (primary vb can lose it after X zoom/pan)
            self._pw.plotItem.vb.setAutoVisible(y=True)
            self._pw.plotItem.vb.enableAutoRange(axis=pg.ViewBox.YAxis, enable=True)
            self._vb2.setAutoVisible(y=True)
            self._vb2.enableAutoRange(axis=pg.ViewBox.YAxis, enable=True)

            # Zoom → scan range: debounce 600 ms so we only write after user stops
            self._zoom_timer = QTimer()
            self._zoom_timer.setSingleShot(True)
            self._zoom_timer.setInterval(600)
            self._zoom_pending: tuple = None
            self._auto_fitting = False   # True while auto-fitting X so we skip the zoom→scan write
            self._first_data  = True     # auto-fit only on the very first frame after connect
            self._pw.plotItem.vb.sigXRangeChanged.connect(self._on_xrange_changed)
            self._zoom_timer.timeout.connect(self._emit_zoom)

            vbox.addWidget(self._pw, 1)
        else:
            ph = QLabel("pyqtgraph not installed\n\npip install pyqtgraph")
            ph.setAlignment(Qt.AlignCenter)
            ph.setStyleSheet(f"color:{_DIM};")
            vbox.addWidget(ph, 1)

        # ── bottom strip: signal selectors + refresh rate ─────────────────────
        sb = QWidget()
        sb.setStyleSheet(f"background:{_BG2};border-top:1px solid {_BDR};")
        sb.setFixedHeight(26)
        sh = QHBoxLayout(sb)
        sh.setContentsMargins(6, 2, 6, 2)
        sh.setSpacing(4)

        # CH1 (red)
        r_dot = QLabel("■")
        r_dot.setStyleSheet(f"color:{_C1};font-size:9pt;")
        sh.addWidget(r_dot)
        sh.addWidget(QLabel("Input Trace Signal:"))
        self._ch1_combo = QComboBox()
        self._ch1_combo.setFixedHeight(20)
        self._ch1_combo.setMinimumWidth(100)
        for name, sid in _SC_SIGNALS:
            self._ch1_combo.addItem(name, sid)
        self._ch1_combo.setCurrentIndex(_SC_ID_TO_IDX.get(2, 2))  # default Fast In 3
        self._ch1_combo.currentIndexChanged.connect(self._on_ch1_changed)
        sh.addWidget(self._ch1_combo)

        sh.addSpacing(10)

        # CH2 (blue)
        b_dot = QLabel("■")
        b_dot.setStyleSheet(f"color:{_C2};font-size:9pt;")
        sh.addWidget(b_dot)
        sh.addWidget(QLabel("Auxiliary Trace Signal:"))
        self._ch2_combo = QComboBox()
        self._ch2_combo.setFixedHeight(20)
        self._ch2_combo.setMinimumWidth(100)
        for name, sid in _SC_SIGNALS:
            self._ch2_combo.addItem(name, sid)
        self._ch2_combo.setCurrentIndex(_SC_ID_TO_IDX.get(30, 4))  # default Lock-In Out
        self._ch2_combo.currentIndexChanged.connect(self._on_ch2_changed)
        sh.addWidget(self._ch2_combo)

        sh.addStretch()

        sh.addWidget(QLabel("Display Refresh Rate:"))
        self._rate_combo = QComboBox()
        self._rate_combo.setFixedHeight(20)
        self._rate_combo.setFixedWidth(62)
        for label in _SC_RATE_LABELS:
            self._rate_combo.addItem(label)
        self._rate_combo.setCurrentIndex(len(_SC_RATES) - 1)  # default 10 Hz
        self._rate_combo.currentIndexChanged.connect(self._on_rate_changed)
        sh.addWidget(self._rate_combo)

        sh.addSpacing(6)
        self._fps_lbl = QLabel("↻ —")
        self._fps_lbl.setStyleSheet(f"color:{_DIM};font-size:8pt;min-width:50px;")
        sh.addWidget(self._fps_lbl)

        vbox.addWidget(sb)

        # Rate tracking
        self._last_t = 0.0
        self._ftimes: List[float] = []
        # Block combo signals during init
        self._combos_ready = True

    # ── toolbar mode button handler ──────────────────────────────────────────

    def _on_mode_btn(self, variant: int):
        self._current_variant = variant
        for i, btn in enumerate(self._mode_btns):
            if i == variant:
                btn.setStyleSheet(
                    f"background:{_ACC};color:white;border:1px solid {_ACC};"
                )
            else:
                btn.setStyleSheet("")
        if _HAS_PG and hasattr(self, '_pw'):
            labels = {0: ("Piezo Voltage", "V"), 1: ("Time", "s"), 2: ("Frequency", "Hz")}
            lbl, unit = labels.get(variant, ("Signal", ""))
            self._pw.setLabel("bottom", lbl, units=unit,
                              **{"color": _DIM, "font-size": "8pt"})
            self._pw.getAxis("bottom").setTextPen(_DIM)
        self.scope_variant_changed.emit(variant)

    # ── Lock Points — click on plot to set lock setpoint ─────────────────────

    def _on_lock_points_toggle(self, active: bool):
        if self._lock_pts_btn is None:
            return
        if active:
            self._lock_pts_btn.setStyleSheet(
                f"background:#3a2800;color:{_YEL};border:2px solid {_YEL};"
                f"font-weight:bold;border-radius:2px;")
            if _HAS_PG and hasattr(self, '_pw'):
                self._pw.scene().sigMouseClicked.connect(self._on_plot_clicked)
        else:
            self._lock_pts_btn.setStyleSheet("")
            if _HAS_PG and hasattr(self, '_pw'):
                try:
                    self._pw.scene().sigMouseClicked.disconnect(self._on_plot_clicked)
                except Exception:
                    pass

    def _on_plot_clicked(self, event):
        if not _HAS_PG or not hasattr(self, '_pw'):
            return
        pos = event.scenePos()
        if self._pw.plotItem.vb.sceneBoundingRect().contains(pos):
            pt = self._pw.plotItem.vb.mapSceneToView(pos)
            self.lock_point_requested.emit(pt.x())
            self._lock_pts_btn.blockSignals(True)
            self._lock_pts_btn.setChecked(False)
            self._lock_pts_btn.blockSignals(False)
            self._on_lock_points_toggle(False)

    # ── bottom combo handlers ─────────────────────────────────────────────────

    def _on_ch1_changed(self, idx: int):
        if not self._combos_ready:
            return
        name, sid = _SC_SIGNALS[idx]
        if _HAS_PG:
            self._pw.setLabel("left", name, units="V",
                              **{"color": _C1, "font-size": "8pt"})
            self._pw.getAxis("left").setTextPen(_C1)
        self.ch1_signal_changed.emit(sid)

    def _on_ch2_changed(self, idx: int):
        if not self._combos_ready:
            return
        name, sid = _SC_SIGNALS[idx]
        if _HAS_PG:
            self._pw.getAxis("right").setLabel(name, units="V",
                                               **{"color": _C2, "font-size": "8pt"})
            self._pw.getAxis("right").setTextPen(_C2)
        self.ch2_signal_changed.emit(sid)

    def _on_rate_changed(self, idx: int):
        if not self._combos_ready:
            return
        self.refresh_rate_changed.emit(_SC_RATES[idx])

    # ── external setters (from connect read — no write triggered) ─────────────

    def set_scope_channels(self, ch1_id: Optional[int], ch2_id: Optional[int]):
        self._combos_ready = False
        if ch1_id is not None:
            idx = _SC_ID_TO_IDX.get(ch1_id, -1)
            if idx >= 0:
                self._ch1_combo.setCurrentIndex(idx)
                name = _SC_SIGNALS[idx][0]
                if _HAS_PG:
                    self._pw.setLabel("left", name, units="V",
                                      **{"color": _C1, "font-size": "8pt"})
                    self._pw.getAxis("left").setTextPen(_C1)
        if ch2_id is not None:
            idx = _SC_ID_TO_IDX.get(ch2_id, -1)
            if idx >= 0:
                self._ch2_combo.setCurrentIndex(idx)
                name = _SC_SIGNALS[idx][0]
                if _HAS_PG:
                    self._pw.getAxis("right").setLabel(name, units="V",
                                                       **{"color": _C2, "font-size": "8pt"})
                    self._pw.getAxis("right").setTextPen(_C2)
        self._combos_ready = True

    def set_scope_variant_ui(self, variant: Optional[int]):
        if variant is None:
            return
        if variant < 3:
            # Highlight the matching mode button
            self._current_variant = variant
            for i, btn in enumerate(self._mode_btns):
                if i == variant:
                    btn.setStyleSheet(
                        f"background:{_ACC};color:white;border:1px solid {_ACC};"
                    )
                else:
                    btn.setStyleSheet("")
        else:
            # XY or unknown — no mode button highlighted
            for btn in self._mode_btns:
                btn.setStyleSheet("")
            if _HAS_PG and variant == 3:
                self._pw.setLabel("bottom", "Piezo Voltage", units="V",
                                  **{"color": _DIM, "font-size": "8pt"})
                self._pw.getAxis("bottom").setTextPen(_DIM)

    def set_refresh_rate_ui(self, rate: Optional[int]):
        if rate is None:
            return
        closest = min(range(len(_SC_RATES)), key=lambda i: abs(_SC_RATES[i] - rate))
        self._combos_ready = False
        self._rate_combo.setCurrentIndex(closest)
        self._combos_ready = True

    # ── zoom → scan range ─────────────────────────────────────────────────────

    def _on_xrange_changed(self, vb, x_range):
        if self._auto_fitting: return   # programmatic fit — don't treat as user zoom
        self._zoom_pending = x_range
        self._zoom_timer.start()   # restarts if already running (debounce)

    def _emit_zoom(self):
        if self._zoom_pending is not None:
            x0, x1 = self._zoom_pending
            if x1 > x0:
                self.zoom_range_changed.emit(float(x0), float(x1))

    # ── data update ───────────────────────────────────────────────────────────

    def update_data(self, x: np.ndarray, ch1: np.ndarray, ch2: np.ndarray):
        if not _HAS_PG:
            return
        if len(x) > 1:
            xf = x.astype(float)
            if len(ch1) > 0:
                n1 = min(len(xf), len(ch1))
                self._c1.setData(xf[:n1], ch1[:n1].astype(float))
            if len(ch2) > 0:
                n2 = min(len(xf), len(ch2))
                self._c2.setData(xf[:n2], ch2[:n2].astype(float))
            # Auto-fit X on the very first frame only (so data fills the view at startup).
            # After that the user controls the view; we never overwrite their zoom.
            if self._first_data:
                self._first_data = False
                self._auto_fitting = True
                self._zoom_timer.stop()    # discard any stale pending write
                self._zoom_pending = None
                self._pw.setXRange(float(xf.min()), float(xf.max()), padding=0.02)
                self._auto_fitting = False
        # Measured display rate
        now = time.monotonic()
        if self._last_t:
            self._ftimes.append(now - self._last_t)
            if len(self._ftimes) > 8:
                self._ftimes.pop(0)
            avg = sum(self._ftimes) / len(self._ftimes)
            self._fps_lbl.setText(f"↻ {1/avg:.1f} Hz" if avg > 0 else "↻ —")
        self._last_t = now

    def update_status(self, state_txt: Optional[str], locked: bool, scan_on: bool,
                      piezo_v: Optional[float] = None):
        txt = (state_txt or "IDLE")[:24]
        self._lock_lbl.setText(txt)
        self._lock_led.set_state(locked, _GRN)
        if locked:
            self._lock_lbl.setStyleSheet(
                f"color:{_GRN};font-size:8pt;min-width:70px;font-weight:bold;")
            self._lock_btn.setStyleSheet(
                f"background:#1a4a1a;color:{_GRN};border:2px solid #2a7a2a;"
                f"font-weight:bold;border-radius:2px;")
        elif scan_on:
            self._lock_lbl.setStyleSheet(
                f"color:{_ACC};font-size:8pt;min-width:70px;font-weight:bold;")
            self._lock_btn.setStyleSheet("")
        else:
            self._lock_lbl.setStyleSheet(f"color:{_DIM};font-size:8pt;min-width:70px;")
            self._lock_btn.setStyleSheet("")
        self._lock_btn.setText("Enable")

        self._lock_btn.blockSignals(True)
        self._lock_btn.setChecked(locked)
        self._lock_btn.blockSignals(False)



# ═══════════════════════════════════════════════════════════════════════════
# Left-panel tab content helpers
# ═══════════════════════════════════════════════════════════════════════════

class _TogRow:
    """Label + ON/OFF toggle button. 3-column grid: [label][button span 2]."""
    def __init__(self, grid: QGridLayout, row: int, label: str,
                 on_toggle: Callable[[bool], None]):
        grid.addWidget(_dim_lbl(label), row, 0)
        self.btn = QPushButton("OFF")
        self.btn.setCheckable(True)
        self.btn.setMaximumWidth(54)
        self.btn.clicked.connect(lambda c, f=on_toggle: f(c))
        grid.addWidget(self.btn, row, 1, 1, 2)
        _tog_style(self.btn, False)   # apply initial OFF styling

    def set(self, v: Any):
        if isinstance(v, bool):
            self.btn.blockSignals(True)
            self.btn.setChecked(v)
            _tog_style(self.btn, v)
            self.btn.blockSignals(False)


class _InpRow:
    """Label + editable QLineEdit (shows current value) + Set button. 3-column."""
    def __init__(self, grid: QGridLayout, row: int, label: str,
                 on_apply: Callable[[str], None], ph: str = ""):
        grid.addWidget(_dim_lbl(label), row, 0)
        self.inp = QLineEdit()
        self.inp.setPlaceholderText(ph)
        self.inp.returnPressed.connect(lambda: on_apply(self.inp.text().strip()))
        self.btn = QPushButton("Set")
        self.btn.setMaximumWidth(36)
        self.btn.clicked.connect(lambda: on_apply(self.inp.text().strip()))
        grid.addWidget(self.inp, row, 1)
        grid.addWidget(self.btn, row, 2)

    def set(self, v: Any):
        if v is not None and not self.inp.hasFocus():
            txt = f"{v:.5g}" if isinstance(v, float) else str(v)
            self.inp.setText(txt)


class _RORow:
    """Read-only label + value display. 3-column: [label][value span 2]."""
    def __init__(self, grid: QGridLayout, row: int, label: str):
        grid.addWidget(_dim_lbl(label), row, 0)
        self.val = _v_label()
        grid.addWidget(self.val, row, 1, 1, 2)

    def set(self, v: Any):
        _set_val(self.val, v)


def _make_group_grid(box: QGroupBox) -> QGridLayout:
    g = QGridLayout(box)
    g.setColumnStretch(1, 1)
    g.setHorizontalSpacing(6)
    g.setVerticalSpacing(3)
    g.setContentsMargins(6, 4, 6, 4)
    return g


# ═══════════════════════════════════════════════════════════════════════════
# Laser tab (CC / TC / PC)
# ═══════════════════════════════════════════════════════════════════════════

class _LaserContent(QScrollArea):
    write_requested = pyqtSignal(str, object, str)

    def __init__(self):
        super().__init__()
        self.setWidgetResizable(True)
        w = QWidget(); self.setWidget(w)
        g = QGridLayout(w)
        g.setColumnStretch(1, 1)
        g.setHorizontalSpacing(6); g.setVerticalSpacing(4)
        g.setContentsMargins(6, 4, 6, 4)
        r = 0

        def W(key, val, msg):
            self.write_requested.emit(key, val, msg)

        # ── CC ────────────────────────────────────────────────────────────────
        box_cc = QGroupBox("CC — Current Control")
        gc = _make_group_grid(box_cc)
        rc = 0
        self._cc_act  = _RORow(gc, rc, "Actual [mA]");                          rc += 1
        self._cc_sp   = _InpRow(gc, rc, "Setpoint [mA]",
                                lambda t: W("cc_set", float(t), f"CC → {t} mA"), "mA"); rc += 1
        self._cc_en   = _TogRow(gc, rc, "CC enabled",
                                lambda v: W("cc_en", v, f"CC {'ON' if v else 'OFF'}")); rc += 1
        self._cc_ff   = _InpRow(gc, rc, "Feed Forward",
                                lambda t: W("cc_ff", float(t), f"CC FeedFwd → {t}")); rc += 1

        # Emission button
        self._emit_btn = QPushButton("EMISSION  OFF")
        self._emit_btn.setObjectName("emit_off")
        self._emit_btn.setCheckable(True)
        self._emit_btn.clicked.connect(self._on_emit)
        self._emit_on_state = False
        gc.addWidget(self._emit_btn, rc, 0, 1, 3); rc += 1

        # Key / Interlock indicators
        h_led = QHBoxLayout()
        self._led_key = _LED(9); h_led.addWidget(self._led_key)
        lk = QLabel("Key"); lk.setStyleSheet(f"color:{_DIM};font-size:8pt;")
        h_led.addWidget(lk); h_led.addSpacing(8)
        self._led_ilk = _LED(9); h_led.addWidget(self._led_ilk)
        li_ = QLabel("ILock"); li_.setStyleSheet(f"color:{_DIM};font-size:8pt;")
        h_led.addWidget(li_); h_led.addStretch()
        gc.addLayout(h_led, rc, 0, 1, 3); rc += 1

        g.addWidget(box_cc, r, 0); r += 1

        # ── TC ────────────────────────────────────────────────────────────────
        box_tc = QGroupBox("TC — Temperature Control")
        gt = _make_group_grid(box_tc)
        rt = 0
        self._tc_act  = _RORow(gt, rt, "Actual [°C]");                          rt += 1
        self._tc_sp   = _InpRow(gt, rt, "Setpoint [°C]",
                                lambda t: W("tc_set", float(t), f"Temp → {t} °C"), "°C"); rt += 1
        self._tec_en  = _TogRow(gt, rt, "TEC enabled",
                                lambda v: W("tec_en", v, f"TEC {'ON' if v else 'OFF'}")); rt += 1
        self._tc_stat = _RORow(gt, rt, "TEC status");                           rt += 1
        g.addWidget(box_tc, r, 0); r += 1

        # ── PC ────────────────────────────────────────────────────────────────
        box_pc = QGroupBox("PC — Piezo Control")
        gp = _make_group_grid(box_pc)
        rp = 0
        self._pc_act  = _RORow(gp, rp, "Voltage actual [V]");                  rp += 1
        self._pc_sp   = _InpRow(gp, rp, "Voltage set [V]",
                                lambda t: W("pc_set", float(t), f"Piezo → {t} V"), "V"); rp += 1
        self._pc_en   = _TogRow(gp, rp, "Piezo enabled",
                                lambda v: W("pc_en", v, f"Piezo {'ON' if v else 'OFF'}")); rp += 1
        self._pc_slew = _InpRow(gp, rp, "Slew rate [V/s]",
                                lambda t: W("pc_slew", float(t), f"Piezo slew → {t} V/s"), "V/s"); rp += 1
        self._pc_min  = _RORow(gp, rp, "Vmin [V]");                            rp += 1
        self._pc_max  = _RORow(gp, rp, "Vmax [V]");                            rp += 1
        g.addWidget(box_pc, r, 0); r += 1

        g.setRowStretch(r, 1)
        self._W = W

    def _on_emit(self, checked: bool):
        if checked and not self._emit_on_state:
            if QMessageBox.question(
                self, "Enable emission",
                "Enable laser emission?\n\nEnsure keyswitch is ON and interlock is closed.",
                QMessageBox.Yes | QMessageBox.No,
            ) != QMessageBox.Yes:
                self._emit_btn.blockSignals(True)
                self._emit_btn.setChecked(False)
                self._emit_btn.blockSignals(False)
                return
        self._W("emission", checked, f"Emission {'ON' if checked else 'OFF'}")

    def apply(self, d: dict):
        self._cc_act.set(d.get("cc_act"))
        self._cc_sp.set(d.get("cc_sp"))
        self._cc_en.set(d.get("cc_en"))
        self._tc_act.set(d.get("tc_act"))
        self._tc_sp.set(d.get("tc_sp"))
        self._tec_en.set(d.get("tec_en"))
        self._tc_stat.set(d.get("tc_stat"))
        self._pc_act.set(d.get("pc_act"))
        self._pc_sp.set(d.get("pc_sp"))
        self._pc_en.set(d.get("pc_en"))
        self._pc_min.set(d.get("pc_min"))
        self._pc_max.set(d.get("pc_max"))
        em = bool(d.get("emission"))
        self._emit_on_state = em
        self._emit_btn.blockSignals(True)
        self._emit_btn.setChecked(em)
        self._emit_btn.setObjectName("emit_on" if em else "emit_off")
        self._emit_btn.setText("EMISSION   ON" if em else "EMISSION  OFF")
        self._emit_btn.style().unpolish(self._emit_btn)
        self._emit_btn.style().polish(self._emit_btn)
        self._emit_btn.blockSignals(False)
        self._led_key.set_state(bool(d.get("keyswitch")))
        self._led_ilk.set_state(bool(d.get("interlock")))

    def read_all(self, dlc: DLCProInterface) -> dict:
        def _safe(fn):
            try: return fn()
            except Exception: return None
        return {
            "cc_act":    _safe(dlc.get_current_actual),
            "cc_sp":     _safe(dlc.get_current_setpoint),
            "cc_en":     _safe(dlc.get_cc_enabled),
            "emission":  _safe(dlc.get_cc_emission),
            "keyswitch": _safe(lambda: dlc._get(dlc._p("keyswitch"))),
            "interlock": _safe(lambda: dlc._get(dlc._p("interlock"))),
            "tc_act":    _safe(dlc.get_temp_actual),
            "tc_sp":     _safe(dlc.get_temp_setpoint),
            "tec_en":    _safe(dlc.get_tec_enabled),
            "tc_stat":   _safe(dlc.get_tec_status),
            "pc_act":    _safe(dlc.get_piezo_voltage_actual),
            "pc_sp":     _safe(dlc.get_piezo_voltage_set),
            "pc_en":     _safe(dlc.get_piezo_enabled),
            "pc_min":    _safe(dlc.get_piezo_voltage_min),
            "pc_max":    _safe(dlc.get_piezo_voltage_max),
        }


# ═══════════════════════════════════════════════════════════════════════════
# Scan & Lock tab
# ═══════════════════════════════════════════════════════════════════════════

class _ScanLockContent(QScrollArea):
    write_requested = pyqtSignal(str, object, str)

    def __init__(self):
        super().__init__()
        self.setWidgetResizable(True)
        w = QWidget(); self.setWidget(w)
        g = QGridLayout(w)
        g.setColumnStretch(1, 1)
        g.setHorizontalSpacing(6); g.setVerticalSpacing(4)
        g.setContentsMargins(6, 4, 6, 4)
        r = 0

        def W(key, val, msg):
            self.write_requested.emit(key, val, msg)

        # ── Scan ──────────────────────────────────────────────────────────────
        box_sc = QGroupBox("Scan Control (SC)")
        gs = _make_group_grid(box_sc)
        rs = 0
        self._sc_en   = _TogRow(gs, rs, "Scan enabled",
                                lambda v: W("scan_en", v, f"Scan {'ON' if v else 'OFF'}")); rs += 1
        self._sc_freq = _InpRow(gs, rs, "Frequency [Hz]",
                                lambda t: W("scan_freq", float(t), f"Scan freq → {t} Hz"), "Hz"); rs += 1
        self._sc_amp  = _InpRow(gs, rs, "Amplitude [V]",
                                lambda t: W("scan_amp", float(t), f"Scan amp → {t} V"), "V"); rs += 1
        self._sc_off  = _InpRow(gs, rs, "Offset [V]",
                                lambda t: W("scan_off", float(t), f"Scan offset → {t} V"), "V"); rs += 1
        self._sc_shp  = _RORow(gs, rs, "Shape");                                rs += 1
        self._sc_hold = _TogRow(gs, rs, "Hold",
                                lambda v: W("scan_hold", v, f"Scan hold {'ON' if v else 'OFF'}")); rs += 1
        g.addWidget(box_sc, r, 0); r += 1

        # ── Lock ──────────────────────────────────────────────────────────────
        box_lk = QGroupBox("Lock Settings")
        gl = _make_group_grid(box_lk)
        rl = 0
        self._lk_state = _RORow(gl, rl, "State");                               rl += 1
        btn_row = QWidget()
        bh = QHBoxLayout(btn_row); bh.setContentsMargins(0, 0, 0, 0)
        self._btn_lock   = QPushButton("Lock")
        self._btn_unlock = QPushButton("Unlock")
        self._btn_lock.clicked.connect(lambda: W("lock_open", None, "Lock"))
        self._btn_unlock.clicked.connect(lambda: W("lock_close", None, "Unlock"))
        bh.addWidget(self._btn_lock); bh.addWidget(self._btn_unlock); bh.addStretch()
        gl.addWidget(btn_row, rl, 0, 1, 3); rl += 1
        self._lk_sp   = _InpRow(gl, rl, "Setpoint",
                                lambda t: W("lock_sp", float(t), f"Lock setpoint → {t}"), "V"); rl += 1
        self._lk_hold = _TogRow(gl, rl, "Hold",
                                lambda v: W("lock_hold", v, f"Lock hold {'ON' if v else 'OFF'}")); rl += 1
        g.addWidget(box_lk, r, 0); r += 1

        # ── Lock-In ───────────────────────────────────────────────────────────
        box_li = QGroupBox("Lock-In Modulation")
        gli = _make_group_grid(box_li)
        rli = 0
        self._li_en   = _TogRow(gli, rli, "Modulation",
                                lambda v: W("li_mod_en", v, f"LI mod {'ON' if v else 'OFF'}")); rli += 1
        self._li_freq = _InpRow(gli, rli, "Frequency [Hz]",
                                lambda t: W("li_freq", float(t), f"LI freq → {t} Hz"), "Hz"); rli += 1
        self._li_amp  = _InpRow(gli, rli, "Amplitude [V]",
                                lambda t: W("li_amp", float(t), f"LI amp → {t} V"), "V"); rli += 1
        self._li_ph   = _InpRow(gli, rli, "Phase [°]",
                                lambda t: W("li_phase", float(t), f"LI phase → {t}°"), "°"); rli += 1
        g.addWidget(box_li, r, 0); r += 1

        # ── PID 1 ─────────────────────────────────────────────────────────────
        box_p1 = QGroupBox("PID 1")
        gp1 = _make_group_grid(box_p1)
        rp1 = 0
        self._p1_en   = _TogRow(gp1, rp1, "PID1 enabled",
                                lambda v: W("p1_en", v, f"PID1 {'ON' if v else 'OFF'}")); rp1 += 1
        self._p1_p    = _InpRow(gp1, rp1, "P gain",
                                lambda t: W("p1_p", float(t), f"PID1 P → {t}")); rp1 += 1
        self._p1_i    = _InpRow(gp1, rp1, "I gain",
                                lambda t: W("p1_i", float(t), f"PID1 I → {t}")); rp1 += 1
        self._p1_d    = _InpRow(gp1, rp1, "D gain",
                                lambda t: W("p1_d", float(t), f"PID1 D → {t}")); rp1 += 1
        self._p1_reg  = _RORow(gp1, rp1, "Regulating");                         rp1 += 1
        g.addWidget(box_p1, r, 0); r += 1

        # ── Relock ────────────────────────────────────────────────────────────
        box_rl = QGroupBox("Relock")
        grl = _make_group_grid(box_rl)
        rrl = 0
        self._rl_en   = _TogRow(grl, rrl, "Relock enabled",
                                lambda v: W("rl_en", v, f"Relock {'ON' if v else 'OFF'}")); rrl += 1
        self._rl_freq = _InpRow(grl, rrl, "Frequency [Hz]",
                                lambda t: W("rl_freq", float(t), f"Relock freq → {t} Hz"), "Hz"); rrl += 1
        self._rl_amp  = _InpRow(grl, rrl, "Amplitude [V]",
                                lambda t: W("rl_amp", float(t), f"Relock amp → {t} V"), "V"); rrl += 1
        self._rl_del  = _InpRow(grl, rrl, "Delay [s]",
                                lambda t: W("rl_delay", float(t), f"Relock delay → {t} s"), "s"); rrl += 1
        g.addWidget(box_rl, r, 0); r += 1

        g.setRowStretch(r, 1)

    def apply(self, d: dict):
        self._sc_en.set(d.get("scan_en"))
        self._sc_freq.set(d.get("scan_freq"))
        self._sc_amp.set(d.get("scan_amp"))
        self._sc_off.set(d.get("scan_off"))
        self._sc_shp.set(d.get("scan_shape"))
        self._sc_hold.set(d.get("scan_hold"))
        self._lk_state.set(d.get("lock_txt"))
        self._lk_sp.set(d.get("lock_sp"))
        self._lk_hold.set(d.get("lock_hold"))
        self._li_en.set(d.get("li_mod_en"))
        self._li_freq.set(d.get("li_freq"))
        self._li_amp.set(d.get("li_amp"))
        self._li_ph.set(d.get("li_phase"))
        self._p1_en.set(d.get("p1_en"))
        self._p1_p.set(d.get("p1_p"))
        self._p1_i.set(d.get("p1_i"))
        self._p1_d.set(d.get("p1_d"))
        self._p1_reg.set(d.get("p1_reg"))
        self._rl_en.set(d.get("rl_en"))
        self._rl_freq.set(d.get("rl_freq"))
        self._rl_amp.set(d.get("rl_amp"))
        self._rl_del.set(d.get("rl_del"))

    def read_all(self, dlc: DLCProInterface) -> dict:
        def _safe(fn):
            try: return fn()
            except Exception: return None
        return {
            "scan_en":    _safe(dlc.get_scan_enabled),
            "scan_freq":  _safe(dlc.get_scan_frequency),
            "scan_amp":   _safe(dlc.get_scan_amplitude),
            "scan_off":   _safe(dlc.get_scan_offset),
            "scan_shape": _safe(dlc.get_scan_shape),
            "scan_hold":  _safe(dlc.get_scan_hold),
            "lock_txt":   _safe(dlc.get_lock_state_text),
            "lock_sp":    _safe(dlc.get_lock_setpoint),
            "lock_hold":  _safe(dlc.get_lock_hold),
            "li_mod_en":  _safe(dlc.get_lockin_modulation_enabled),
            "li_freq":    _safe(dlc.get_lockin_frequency),
            "li_amp":     _safe(dlc.get_lockin_amplitude),
            "li_phase":   _safe(dlc.get_lockin_phase_shift),
            "p1_en":      _safe(dlc.get_pid1_enabled),
            "p1_p":       _safe(dlc.get_pid1_p_gain),
            "p1_i":       _safe(dlc.get_pid1_i_gain),
            "p1_d":       _safe(dlc.get_pid1_d_gain),
            "p1_reg":     _safe(dlc.get_pid1_regulating_state),
            "rl_en":      _safe(dlc.get_relock_enabled),
            "rl_freq":    _safe(dlc.get_relock_frequency),
            "rl_amp":     _safe(dlc.get_relock_amplitude),
            "rl_del":     _safe(dlc.get_relock_delay),
        }


# ═══════════════════════════════════════════════════════════════════════════
# Stabilization tab
# ═══════════════════════════════════════════════════════════════════════════

class _StabContent(QScrollArea):
    write_requested = pyqtSignal(str, object, str)

    def __init__(self):
        super().__init__()
        self.setWidgetResizable(True)
        w = QWidget(); self.setWidget(w)
        g = QGridLayout(w)
        g.setColumnStretch(1, 1)
        g.setHorizontalSpacing(6); g.setVerticalSpacing(4)
        g.setContentsMargins(6, 4, 6, 4)
        r = 0

        def W(key, val, msg):
            self.write_requested.emit(key, val, msg)

        box = QGroupBox("Power Stabilization")
        gps = _make_group_grid(box)
        rps = 0
        self._ps_en   = _TogRow(gps, rps, "Enabled",
                                lambda v: W("ps_en", v, f"PwrStab {'ON' if v else 'OFF'}")); rps += 1
        self._ps_st   = _RORow(gps, rps, "State");                              rps += 1
        self._ps_sp   = _InpRow(gps, rps, "Setpoint [mW]",
                                lambda t: W("ps_sp", float(t), f"PwrStab → {t} mW"), "mW"); rps += 1
        self._ps_act  = _RORow(gps, rps, "Actual power [mW]");                  rps += 1
        self._ps_p    = _InpRow(gps, rps, "P gain",
                                lambda t: W("ps_p", float(t), f"PwrStab P → {t}")); rps += 1
        self._ps_i    = _InpRow(gps, rps, "I gain",
                                lambda t: W("ps_i", float(t), f"PwrStab I → {t}")); rps += 1
        self._ps_d    = _InpRow(gps, rps, "D gain",
                                lambda t: W("ps_d", float(t), f"PwrStab D → {t}")); rps += 1
        g.addWidget(box, r, 0); r += 1
        g.setRowStretch(r, 1)

    def apply(self, d: dict):
        self._ps_en.set(d.get("ps_en"))
        self._ps_st.set(d.get("ps_st"))
        self._ps_sp.set(d.get("ps_sp"))
        self._ps_act.set(d.get("ps_act"))
        self._ps_p.set(d.get("ps_p"))
        self._ps_i.set(d.get("ps_i"))
        self._ps_d.set(d.get("ps_d"))

    def read_all(self, dlc: DLCProInterface) -> dict:
        def _safe(fn):
            try: return fn()
            except Exception: return None
        return {
            "ps_en":  _safe(dlc.get_pwrstab_enabled),
            "ps_st":  _safe(dlc.get_pwrstab_state),
            "ps_sp":  _safe(dlc.get_pwrstab_setpoint),
            "ps_act": _safe(dlc.get_pwrstab_actual_power),
            "ps_p":   _safe(dlc.get_pwrstab_p_gain),
            "ps_i":   _safe(dlc.get_pwrstab_i_gain),
            "ps_d":   _safe(dlc.get_pwrstab_d_gain),
        }


# ═══════════════════════════════════════════════════════════════════════════
# Params tab — read-only snapshot of key values for both lasers
# ═══════════════════════════════════════════════════════════════════════════

_PARAM_KEYS = [
    ("CC actual [mA]",         "cc_act"),
    ("CC setpoint [mA]",       "cc_sp"),
    ("CC enabled",             "cc_en"),
    ("TC actual [°C]",         "tc_act"),
    ("TC setpoint [°C]",       "tc_sp"),
    ("TEC enabled",            "tec_en"),
    ("Piezo actual [V]",       "pc_act"),
    ("Piezo setpoint [V]",     "pc_sp"),
    ("Scan enabled",           "scan_en"),
    ("Scan frequency [Hz]",    "scan_freq"),
    ("Scan amplitude [V]",     "scan_amp"),
    ("Lock state",             "lock_txt"),
    ("Lock setpoint",          "lock_sp"),
    ("LI modulation",          "li_mod_en"),
    ("LI frequency [Hz]",      "li_freq"),
    ("PID1 enabled",           "p1_en"),
    ("PID1 P gain",            "p1_p"),
    ("PID1 I gain",            "p1_i"),
    ("PID1 regulating",        "p1_reg"),
    ("Relock enabled",         "rl_en"),
    ("PwrStab enabled",        "ps_en"),
]


class _ParamsContent(QScrollArea):
    def __init__(self):
        super().__init__()
        self.setWidgetResizable(True)
        w = QWidget(); self.setWidget(w)
        g = QGridLayout(w)
        g.setHorizontalSpacing(12); g.setVerticalSpacing(2)
        g.setContentsMargins(10, 8, 10, 8)

        g.addWidget(self._hcol("Parameter"), 0, 0)
        g.addWidget(self._hcol("Laser 1"),   0, 1)
        g.addWidget(self._hcol("Laser 2"),   0, 2)
        g.addWidget(_sep(), 1, 0, 1, 3)

        self._cells: Dict[str, List[QLabel]] = {}
        for i, (label, key) in enumerate(_PARAM_KEYS, start=2):
            lbl = QLabel(label)
            lbl.setStyleSheet(f"color:{_DIM};font-size:8pt;")
            v1 = _v_label(); v2 = _v_label()
            g.addWidget(lbl, i, 0)
            g.addWidget(v1,  i, 1)
            g.addWidget(v2,  i, 2)
            self._cells[key] = [v1, v2]

        g.setRowStretch(len(_PARAM_KEYS) + 2, 1)
        g.setColumnStretch(0, 2); g.setColumnStretch(1, 1); g.setColumnStretch(2, 1)

    @staticmethod
    def _hcol(text: str) -> QLabel:
        l = QLabel(text)
        l.setStyleSheet(f"color:{_ACC};font-weight:bold;font-size:9pt;")
        return l

    def apply(self, laser_idx: int, d: dict):
        for key, cells in self._cells.items():
            _set_val(cells[laser_idx], d.get(key))

    def read_all(self, dlc: DLCProInterface) -> dict:
        def _safe(fn):
            try: return fn()
            except Exception: return None
        return {
            "cc_act":   _safe(dlc.get_current_actual),
            "cc_sp":    _safe(dlc.get_current_setpoint),
            "cc_en":    _safe(dlc.get_cc_enabled),
            "tc_act":   _safe(dlc.get_temp_actual),
            "tc_sp":    _safe(dlc.get_temp_setpoint),
            "tec_en":   _safe(dlc.get_tec_enabled),
            "pc_act":   _safe(dlc.get_piezo_voltage_actual),
            "pc_sp":    _safe(dlc.get_piezo_voltage_set),
            "scan_en":  _safe(dlc.get_scan_enabled),
            "scan_freq":_safe(dlc.get_scan_frequency),
            "scan_amp": _safe(dlc.get_scan_amplitude),
            "lock_txt": _safe(dlc.get_lock_state_text),
            "lock_sp":  _safe(dlc.get_lock_setpoint),
            "li_mod_en":_safe(dlc.get_lockin_modulation_enabled),
            "li_freq":  _safe(dlc.get_lockin_frequency),
            "p1_en":    _safe(dlc.get_pid1_enabled),
            "p1_p":     _safe(dlc.get_pid1_p_gain),
            "p1_i":     _safe(dlc.get_pid1_i_gain),
            "p1_reg":   _safe(dlc.get_pid1_regulating_state),
            "rl_en":    _safe(dlc.get_relock_enabled),
            "ps_en":    _safe(dlc.get_pwrstab_enabled),
        }


# ═══════════════════════════════════════════════════════════════════════════
# Connection bar
# ═══════════════════════════════════════════════════════════════════════════

class _ConnBar(QGroupBox):
    def __init__(self, on_connect: Callable, on_disconnect: Callable,
                 on_snapshot: Callable):
        super().__init__("Connection")
        self.setMaximumHeight(90)

        outer = QVBoxLayout(self)
        outer.setSpacing(3)
        outer.setContentsMargins(6, 4, 6, 4)

        # ── Row 1: connect controls ───────────────────────────────────────────
        row1 = QHBoxLayout()
        row1.setSpacing(5)

        self._ser_btn = QPushButton("Serial")
        self._ser_btn.setCheckable(True)
        self._ser_btn.setChecked(True)
        self._ser_btn.setFixedHeight(22)
        self._net_btn = QPushButton("Ethernet")
        self._net_btn.setCheckable(True)
        self._net_btn.setFixedHeight(22)
        self._ser_btn.toggled.connect(self._on_type)
        row1.addWidget(self._ser_btn); row1.addWidget(self._net_btn)

        self._port = QLineEdit("COM3")
        self._port.setMaximumWidth(66)
        self._port.setFixedHeight(22)
        self._port.setPlaceholderText("Port")
        self._host = QLineEdit("192.168.178.1")
        self._host.setMaximumWidth(120)
        self._host.setFixedHeight(22)
        self._host.setPlaceholderText("Host IP")
        self._host.setVisible(False)
        row1.addWidget(self._port); row1.addWidget(self._host)

        self._btn_c = QPushButton("Connect")
        self._btn_c.setObjectName("conn")
        self._btn_c.setMinimumWidth(74)
        self._btn_c.setFixedHeight(22)
        self._btn_d = QPushButton("Disconnect")
        self._btn_d.setObjectName("disc")
        self._btn_d.setMinimumWidth(88)
        self._btn_d.setFixedHeight(22)
        self._btn_c.clicked.connect(on_connect)
        self._btn_d.clicked.connect(on_disconnect)
        row1.addWidget(self._btn_c); row1.addWidget(self._btn_d)

        row1.addSpacing(8)
        self._fw  = QLabel("FW: —")
        self._sn  = QLabel("S/N: —")
        self._fw.setStyleSheet(f"color:{_CYAN};")
        self._sn.setStyleSheet(f"color:{_CYAN};")
        row1.addWidget(self._fw); row1.addWidget(self._sn)

        row1.addStretch()
        self._btn_s = QPushButton("Save Snapshot")
        self._btn_s.setObjectName("snap")
        self._btn_s.setMinimumWidth(100)
        self._btn_s.setFixedHeight(22)
        self._btn_s.clicked.connect(on_snapshot)
        row1.addWidget(self._btn_s)
        outer.addLayout(row1)

        # ── Row 2: per-laser status indicators ───────────────────────────────
        row2 = QHBoxLayout()
        row2.setSpacing(4)

        dim_st = f"color:{_DIM};font-size:8pt;"

        def _led_grp(prefix, row_layout):
            leds = {}
            for name, color in [("Emit", _GRN), ("Lock", _GRN), ("Scan", _ACC)]:
                led = _LED(9)
                lbl = QLabel(name); lbl.setStyleSheet(dim_st)
                row_layout.addWidget(led); row_layout.addWidget(lbl)
                leds[name] = (led, color)
            return leds

        lbl_l1 = QLabel("L1:"); lbl_l1.setStyleSheet(f"color:{_CYAN};font-size:8pt;font-weight:bold;")
        row2.addWidget(lbl_l1)
        self._l1_leds = _led_grp("L1", row2)

        row2.addSpacing(14)
        lbl_l2 = QLabel("L2:"); lbl_l2.setStyleSheet(f"color:{_CYAN};font-size:8pt;font-weight:bold;")
        row2.addWidget(lbl_l2)
        self._l2_leds = _led_grp("L2", row2)

        row2.addStretch()
        outer.addLayout(row2)

    def _on_type(self, serial: bool):
        self._net_btn.blockSignals(True)
        self._net_btn.setChecked(not serial)
        self._net_btn.blockSignals(False)
        self._port.setVisible(serial)
        self._host.setVisible(not serial)

    @property
    def use_serial(self) -> bool: return self._ser_btn.isChecked()
    @property
    def port(self) -> str: return self._port.text().strip()
    @property
    def host(self) -> str: return self._host.text().strip()

    def set_info(self, fw: str, sn: str):
        self._fw.setText(f"FW: {fw}"); self._sn.setText(f"S/N: {sn}")

    def clear_info(self):
        self._fw.setText("FW: —"); self._sn.setText("S/N: —")

    def update_laser_status(self, idx: int, emit: bool, lock: bool, scan: bool):
        leds = self._l1_leds if idx == 0 else self._l2_leds
        for name, state in [("Emit", emit), ("Lock", lock), ("Scan", scan)]:
            led, color = leds[name]
            led.set_state(state, color)


# ═══════════════════════════════════════════════════════════════════════════
# Log widget
# ═══════════════════════════════════════════════════════════════════════════

class _Log(QTextEdit):
    def __init__(self):
        super().__init__()
        self.setReadOnly(True)
        self.setMaximumHeight(110)
        self.setMinimumHeight(70)
        self.document().setMaximumBlockCount(400)
        _LOGS_DIR.mkdir(parents=True, exist_ok=True)
        log_path = _LOGS_DIR / f"gui_session_{datetime.now().strftime('%Y%m%d_%H%M%S')}.log"
        try:
            self._file = open(log_path, "w", encoding="utf-8", buffering=1)
        except Exception:
            self._file = None

    def add(self, msg: str):
        ts = datetime.now().strftime("%H:%M:%S.%f")[:-3]
        color = _RED if "[ERR]" in msg else (_ORG if "[WARN]" in msg else _DIM)
        self.append(
            f'<span style="color:{_DIM};">[{ts}]</span> '
            f'<span style="color:{color};">{msg}</span>'
        )
        self.moveCursor(QTextCursor.End)
        if self._file:
            try:
                self._file.write(f"[{ts}] {msg}\n")
            except Exception:
                pass


# ═══════════════════════════════════════════════════════════════════════════
# Write-key dispatch map
# ═══════════════════════════════════════════════════════════════════════════

_WRITE_MAP: Dict[str, str] = {
    "cc_set":      "set_current_setpoint",
    "cc_en":       "set_cc_enabled",
    "tc_set":      "set_temp_setpoint",
    "tec_en":      "set_tec_enabled",
    "pc_set":      "set_piezo_voltage",
    "pc_en":       "set_piezo_enabled",
    "scan_en":     "set_scan_enabled",
    "scan_freq":   "set_scan_frequency",
    "scan_amp":    "set_scan_amplitude",
    "scan_off":    "set_scan_offset",
    "scan_shape":  "set_scan_shape",
    "scan_hold":   "set_scan_hold",
    "lock_sp":     "set_lock_setpoint",
    "lock_hold":   "set_lock_hold",
    "li_mod_en":   "set_lockin_modulation_enabled",
    "li_freq":     "set_lockin_frequency",
    "li_amp":      "set_lockin_amplitude",
    "li_phase":    "set_lockin_phase_shift",
    "p1_en":       "set_pid1_enabled",
    "p1_p":        "set_pid1_p_gain",
    "p1_i":        "set_pid1_i_gain",
    "p1_d":        "set_pid1_d_gain",
    "rl_en":       "set_relock_enabled",
    "rl_freq":     "set_relock_frequency",
    "rl_amp":      "set_relock_amplitude",
    "rl_delay":    "set_relock_delay",
    "ps_en":       "set_pwrstab_enabled",
    "ps_sp":       "set_pwrstab_setpoint",
    "ps_p":        "set_pwrstab_p_gain",
    "ps_i":        "set_pwrstab_i_gain",
    "ps_d":        "set_pwrstab_d_gain",
    "emission":    "_emission",
    "lock_open":   "_lock_open",
    "lock_close":  "_lock_close",
}


# ═══════════════════════════════════════════════════════════════════════════
# Main Window
# ═══════════════════════════════════════════════════════════════════════════

class TopticaWindow(QMainWindow):
    """Main window mimicking the Toptica DLC Pro software layout."""

    def __init__(self):
        super().__init__()
        self.setWindowTitle("Toptica DLC Pro — Signal Display")
        self.resize(1300, 840)

        self._dlc1: Optional[DLCProInterface] = None
        self._dlc2: Optional[DLCProInterface] = None
        self._pool = QThreadPool.globalInstance()
        self._pool.setMaxThreadCount(4)
        self._sig = _Sig()
        self._carriers: list = []

        self._sig.scope_data.connect(self._on_scope_data)
        self._sig.status.connect(self._on_status)
        self._sig.tab_data.connect(self._on_tab_data)
        self._sig.logged.connect(self._log_msg)
        self._sig.error.connect(lambda e: self._log_msg(f"[ERR] {e}"))

        central = QWidget()
        self.setCentralWidget(central)
        root = QVBoxLayout(central)
        root.setContentsMargins(4, 4, 4, 4)
        root.setSpacing(4)

        self._conn_bar = _ConnBar(self._connect, self._disconnect, self._snapshot)
        root.addWidget(self._conn_bar)

        splitter = QSplitter(Qt.Horizontal)
        splitter.setHandleWidth(4)
        splitter.addWidget(self._build_left_panel())
        splitter.addWidget(self._build_right_panel())
        splitter.setSizes([340, 940])
        root.addWidget(splitter, 1)

        self._log_widget = _Log()
        root.addWidget(self._log_widget)

        self._sb = QStatusBar()
        self.setStatusBar(self._sb)
        self._sb.showMessage("Ready — not connected")

        # Poll timer (scope data + status) — 150 ms
        self._poll_timer = QTimer(self)
        self._poll_timer.setInterval(150)
        self._poll_timer.timeout.connect(self._poll)
        self._poll_busy  = False   # prevents pile-up when a poll takes longer than the interval
        self._poll_cycle = 0       # cycle counter; L2 scope read every 3rd cycle
        self._l1_locked  = False   # cached lock state — suppress zoom→scan while locked

        # Tab refresh timer — 2 s
        self._tab_timer = QTimer(self)
        self._tab_timer.setInterval(2000)
        self._tab_timer.timeout.connect(self._refresh_active_left_tab)

        self._scope_diag_count = 0   # logs scope block summary on first few polls

        self._log_msg("Toptica DLC Pro signal display GUI started")
        QTimer.singleShot(600, self._connect)   # auto-connect on startup

    # ── Layout builders ──────────────────────────────────────────────────────

    def _build_left_panel(self) -> QTabWidget:
        tabs = QTabWidget()

        self._laser_content:   List[_LaserContent]    = []
        self._scanlock_content: List[_ScanLockContent] = []
        self._stab_content:    List[_StabContent]     = []

        for i, suffix in enumerate(["1", "2"]):
            lc = _LaserContent()
            sl = _ScanLockContent()
            st = _StabContent()
            lc.write_requested.connect(
                lambda key, val, msg, idx=i: self._write(idx, key, val, msg)
            )
            sl.write_requested.connect(
                lambda key, val, msg, idx=i: self._write(idx, key, val, msg)
            )
            st.write_requested.connect(
                lambda key, val, msg, idx=i: self._write(idx, key, val, msg)
            )
            self._laser_content.append(lc)
            self._scanlock_content.append(sl)
            self._stab_content.append(st)
            tabs.addTab(lc, f"Laser {suffix}")
            tabs.addTab(sl, f"Scan && Lock {suffix}")
            tabs.addTab(st, f"Stabilization {suffix}")

        self._params = _ParamsContent()
        tabs.addTab(self._params, "Params")

        tabs.currentChanged.connect(self._on_left_tab_changed)
        self._left_tabs = tabs
        self._active_left_idx = 0
        return tabs

    def _build_right_panel(self) -> QSplitter:
        vsplit = QSplitter(Qt.Vertical)
        vsplit.setHandleWidth(4)

        self._disp: List[_SignalDisplay] = []
        for i, label in enumerate(["Laser 1 Signal Display", "Laser 2 Signal Display"]):
            d = _SignalDisplay(label, show_lock_points=(i == 1))
            d.lock_toggled.connect(
                lambda on, idx=i: self._write(idx,
                                              "lock_open" if on else "lock_close",
                                              None,
                                              f"Lock {'engage' if on else 'release'}")
            )
            d.ch1_signal_changed.connect(
                lambda sig_id, idx=i: self._set_scope_ch1(idx, sig_id)
            )
            d.ch2_signal_changed.connect(
                lambda sig_id, idx=i: self._set_scope_ch2(idx, sig_id)
            )
            d.scope_variant_changed.connect(
                lambda variant, idx=i: self._set_scope_variant(idx, variant)
            )
            d.refresh_rate_changed.connect(
                lambda rate, idx=i: self._set_scope_rate(idx, rate)
            )
            d.lock_point_requested.connect(
                lambda sp, idx=i: self._write(idx, "lock_sp", sp,
                                              f"L{idx+1} Lock setpoint → {sp:.4f} V")
            )
            d.zoom_range_changed.connect(
                lambda x0, x1, idx=i: self._on_zoom_range(idx, x0, x1)
            )
            self._disp.append(d)
            vsplit.addWidget(d)

        return vsplit

    # ── Connection ────────────────────────────────────────────────────────────

    def _connect(self):
        if self._dlc1 is not None:
            self._log_msg("[WARN] Already connected"); return
        cb = self._conn_bar
        self._sb.showMessage("Connecting…")
        self._log_msg("Connecting…")

        def _do():
            if cb.use_serial:
                dlc1 = DLCProInterface(port=cb.port, laser="laser1")
            else:
                dlc1 = DLCProInterface(host=cb.host, laser="laser1")
            dlc1.connect()
            fw       = dlc1.get_firmware_version() or "?"
            sn       = dlc1.get_serial_number()    or "?"
            sys_type = dlc1.get_system_type()      or "?"

            dlc2 = DLCProInterface(port=cb.port, laser="laser2")
            dlc2._conn   = dlc1._conn
            dlc2._client = dlc1._client
            dlc2._lock   = dlc1._lock

            # Read scope config.  Safe writes:
            #   signal  == None  → query failed; warn user, don't write
            #   signal  == -3   → confirmed NONE; write default
            #   signal  >= 0    → valid; leave as-is
            #   enabled == None  → query failed; warn user, don't write
            #   enabled == False → confirmed disabled; enable it
            def _rd_scope(dlc):
                try:
                    ch1    = dlc.get_scope_channel1_signal()
                    ch1_en = dlc.get_scope_channel1_enabled()
                    ch2    = dlc.get_scope_channel2_signal()
                    ch2_en = dlc.get_scope_channel2_enabled()
                    variant = dlc.get_scope_variant()
                    rate    = dlc.get_scope_update_rate()
                    warns = []
                    if ch1 is not None and ch1 < 0:
                        dlc.set_scope_channel1_signal(2)    # Fast In 3
                        ch1 = 2
                    elif ch1 is None:
                        warns.append('ch1:signal')
                    if ch1_en is not None and not ch1_en:
                        dlc.set_scope_channel1_enabled(True)
                    elif ch1_en is None:
                        warns.append('ch1:enabled')
                    if ch2 is not None and ch2 < 0:
                        dlc.set_scope_channel2_signal(30)   # Lock-In Out
                        ch2 = 30
                    elif ch2 is None:
                        warns.append('ch2:signal')
                    if ch2_en is not None and not ch2_en:
                        dlc.set_scope_channel2_enabled(True)
                    elif ch2_en is None:
                        warns.append('ch2:enabled')
                    return (ch1, ch2, variant, rate, warns)
                except Exception:
                    return None

            scope1 = _rd_scope(dlc1)
            scope2 = _rd_scope(dlc2)
            diag1 = dlc1.read_scope_diagnostic()
            diag2 = dlc2.read_scope_diagnostic()
            return dlc1, dlc2, fw, sn, sys_type, scope1, scope2, diag1, diag2

        def _done(r):
            dlc1, dlc2, fw, sn, sys_type, scope1, scope2, diag1, diag2 = r
            self._dlc1, self._dlc2 = dlc1, dlc2
            self._conn_bar.set_info(fw, sn)
            msg = f"Connected — {sys_type}  FW:{fw}  S/N:{sn}"
            self._sb.showMessage(msg)
            self._log_msg(f"[OK] {msg}")
            for laser_idx, diag in enumerate([diag1, diag2]):
                for line in diag.splitlines():
                    self._log_msg(f"[ScopeDiag L{laser_idx+1}] {line}")

            # Populate scope channel dropdowns from device state
            for idx, scope in enumerate([scope1, scope2]):
                if scope:
                    ch1_id, ch2_id, variant, rate, warns = scope
                    self._disp[idx].set_scope_channels(ch1_id, ch2_id)
                    self._disp[idx].set_scope_variant_ui(variant)
                    self._disp[idx].set_refresh_rate_ui(rate)
                    for w in warns:
                        self._log_msg(
                            f"[WARN] L{idx+1} scope {w} query returned None "
                            f"(path may be wrong). Please check "
                            f"laser{idx+1}:scope:channel{'1' if w=='ch1' else '2'}:signal "
                            f"on the device and tell me the value so I can configure it."
                        )

            self._poll_timer.start()
            self._tab_timer.start()
            self._refresh_active_left_tab()
            self._dump_lock_params()   # read and log all lock-in / PID params

        self._run_bg(_do, _done)

    def _dump_lock_params(self):
        """Read and log all lock-in / PID / error-channel parameters for L1."""
        if not self._dlc1: return
        dlc = self._dlc1
        def _do():
            li = {
                'mod_en':    dlc.get_lockin_modulation_enabled(),
                'freq_hz':   dlc.get_lockin_frequency(),
                'amp_v':     dlc.get_lockin_amplitude(),
                'phase_deg': dlc.get_lockin_phase_shift(),
                'in_ch':     dlc.get_lockin_input_channel(),
                'out_ch':    dlc.get_lockin_modulation_output_channel(),
                'lock_lvl':  dlc.get_lockin_lock_level(),
            }
            p1 = {
                'en':      dlc.get_pid1_enabled(),
                'P':       dlc.get_pid1_p_gain(),
                'I':       dlc.get_pid1_i_gain(),
                'D':       dlc.get_pid1_d_gain(),
                'all':     dlc.get_pid1_all_gain(),
                'in_ch':   dlc.get_pid1_input_channel(),
                'out_ch':  dlc.get_pid1_output_channel(),
                'setpt':   dlc.get_pid1_setpoint(),
                'sign':    dlc.get_pid1_sign(),
            }
            err = {
                'ch':       dlc.get_lock_error_channel(),
                'inv':      dlc.get_lock_error_channel_inverted(),
                'setpt':    dlc.get_lock_setpoint(),
                'type':     dlc.get_lock_type(),
            }
            return li, p1, err
        def _done(r):
            li, p1, err = r
            self._log_msg(
                f"[LockIn L1] mod={'ON' if li['mod_en'] else 'OFF'}"
                f" freq={li['freq_hz']}Hz amp={li['amp_v']}V"
                f" phase={li['phase_deg']}° in_ch={li['in_ch']}"
                f" out_ch={li['out_ch']} lock_lvl={li['lock_lvl']}"
            )
            self._log_msg(
                f"[PID1  L1] en={p1['en']} P={p1['P']} I={p1['I']} D={p1['D']}"
                f" all={p1['all']} setpt={p1['setpt']} sign={p1['sign']}"
                f" in_ch={p1['in_ch']} out_ch={p1['out_ch']}"
            )
            self._log_msg(
                f"[Lock  L1] type={err['type']} err_ch={err['ch']}"
                f" err_inv={err['inv']} setpt={err['setpt']}"
            )
        self._run_bg(_do, _done)

    def _disconnect(self):
        self._poll_timer.stop()
        self._tab_timer.stop()
        if self._dlc1 is None: return
        dlc1 = self._dlc1
        self._dlc1 = self._dlc2 = None

        def _do():
            dlc1.disconnect()

        def _done(_):
            self._conn_bar.clear_info()
            for idx in range(2):
                self._conn_bar.update_laser_status(idx, False, False, False)
            self._sb.showMessage("Disconnected")
            self._log_msg("[OK] Disconnected")

        self._run_bg(_do, _done)

    # ── Polling (scope data + lock/scan/emit status) ───────────────────────────

    def _poll(self):
        if not self._dlc1: return
        if self._poll_busy: return        # previous poll still in flight — skip this tick
        self._poll_busy  = True
        self._poll_cycle += 1
        cycle = self._poll_cycle
        dlc1, dlc2 = self._dlc1, self._dlc2

        def _do():
            results = []
            for idx, dlc in enumerate([dlc1, dlc2]):
                try:
                    # Read L2 scope only every 3rd cycle
                    read_scope = (idx == 0) or (cycle % 3 == 0)
                    if read_scope:
                        x, ch1, ch2 = dlc.read_scope_arrays()
                    else:
                        x, ch1, ch2 = None, None, None
                    lock_txt  = dlc.get_lock_state_text()
                    p1_lock   = dlc.get_pid1_lock_state()
                    scan_on   = dlc.get_scan_enabled()
                    emission  = dlc.get_cc_emission()
                    piezo_v   = dlc.get_piezo_voltage_actual()

                    lock_txt_l = (lock_txt or "").lower()
                    locked = (bool(p1_lock) or
                              ("lock" in lock_txt_l and "out" not in lock_txt_l))

                    results.append((idx, x, ch1, ch2, lock_txt, locked,
                                    bool(scan_on), bool(emission), piezo_v))
                except Exception:
                    results.append((idx, None, None, None, None, False, False, False, None))
            return results

        def _done(results):
            self._poll_busy = False
            log_stats = (cycle % 10 == 1)   # every ~1.5 s at 150 ms interval
            for item in results:
                idx, x, ch1, ch2, lock_txt, locked, scan_on, emission, piezo_v = item
                if x is not None and len(x) > 1:
                    self._sig.scope_data.emit(idx, x, ch1, ch2)
                    if self._scope_diag_count < 3:
                        self._scope_diag_count += 1
                        x_rng = f"{float(x.min()):.3f}–{float(x.max()):.3f}V" if len(x) else "empty"
                        c1 = f"{len(ch1)}pts({float(ch1.min()):.3f}–{float(ch1.max()):.3f}V)" if len(ch1) else "EMPTY"
                        c2 = f"{len(ch2)}pts({float(ch2.min()):.3f}–{float(ch2.max()):.3f}V)" if len(ch2) else "EMPTY"
                        self._log_msg(f"[Scope L{idx+1}] x={len(x)}pts({x_rng}) ch1={c1} ch2={c2}")
                    elif log_stats:
                        def _fmt(a):
                            if a is None or len(a) == 0: return "empty"
                            mn, mx, rms = float(a.min()), float(a.max()), float(np.sqrt(np.mean(a**2)))
                            return f"pp={mx-mn:.4f}V rms={rms:.4f}V [{mn:.4f},{mx:.4f}]"
                        pv = f"{piezo_v:.3f}V" if piezo_v is not None else "N/A"
                        lk = "LOCKED" if locked else ("scan" if scan_on else "free")
                        self._log_msg(
                            f"[Stats L{idx+1}] {lk} piezo={pv} | "
                            f"CH1(red):{_fmt(ch1)} | CH2(blue):{_fmt(ch2)}"
                        )
                self._sig.status.emit(idx, {
                    "lock_txt": lock_txt,
                    "locked":   locked,
                    "scan_on":  scan_on,
                    "emission": emission,
                    "piezo_v":  piezo_v,
                })

        self._run_bg(_do, _done)

    def _on_scope_data(self, idx: int, x, ch1, ch2):
        self._disp[idx].update_data(
            np.asarray(x), np.asarray(ch1), np.asarray(ch2)
        )

    def _on_status(self, idx: int, d: dict):
        if idx == 0:
            self._l1_locked = bool(d.get("locked", False))
        self._disp[idx].update_status(
            d.get("lock_txt"), d.get("locked", False), d.get("scan_on", False),
            d.get("piezo_v"),
        )
        self._conn_bar.update_laser_status(
            idx,
            bool(d.get("emission")),
            bool(d.get("locked")),
            bool(d.get("scan_on")),
        )

    # ── Tab data ──────────────────────────────────────────────────────────────

    def _on_tab_data(self, laser_idx: int, sub: int, d: dict):
        """Always apply to the right content widget (regardless of active tab)."""
        if sub == 0:
            self._laser_content[laser_idx].apply(d)
        elif sub == 1:
            self._scanlock_content[laser_idx].apply(d)
        elif sub == 2:
            self._stab_content[laser_idx].apply(d)
        elif sub == 3:
            self._params.apply(laser_idx, d)

    def _on_left_tab_changed(self, idx: int):
        self._active_left_idx = idx
        self._refresh_active_left_tab()

    def _refresh_active_left_tab(self):
        if not self._dlc1: return
        idx = self._active_left_idx

        if idx < 6:
            laser_idx = idx // 3
            sub = idx % 3
            dlc = self._dlc1 if laser_idx == 0 else self._dlc2
            if sub == 0:
                content = self._laser_content[laser_idx]
            elif sub == 1:
                content = self._scanlock_content[laser_idx]
            else:
                content = self._stab_content[laser_idx]

            def _read(c=content, d=dlc, li=laser_idx, s=sub):
                try:
                    data = c.read_all(d)
                except Exception:
                    data = {}
                return li, s, data

            self._run_bg(_read,
                         lambda r: self._sig.tab_data.emit(r[0], r[1], r[2]))
        else:
            # Params tab — read both lasers
            for li, dlc in [(0, self._dlc1), (1, self._dlc2)]:
                def _read(d=dlc, l=li):
                    try:
                        data = self._params.read_all(d)
                    except Exception:
                        data = {}
                    return l, 3, data

                self._run_bg(_read,
                             lambda r: self._sig.tab_data.emit(r[0], r[1], r[2]))

    # ── Scope channel / variant / rate writes (user-initiated) ────────────────

    def _set_scope_ch1(self, laser_idx: int, signal_id: int):
        dlc = self._dlc1 if laser_idx == 0 else self._dlc2
        if dlc is None: return
        sig_name = next((n for n, i in _SC_SIGNALS if i == signal_id), str(signal_id))
        def _do(d=dlc, s=signal_id):
            return d.set_scope_channel1_signal(s)
        self._run_bg(_do,
                     lambda ok: self._sig.logged.emit(
                         f"[{'OK' if ok else 'FAIL'}] L{laser_idx+1} Scope CH1 → {sig_name}"))

    def _set_scope_ch2(self, laser_idx: int, signal_id: int):
        dlc = self._dlc1 if laser_idx == 0 else self._dlc2
        if dlc is None: return
        sig_name = next((n for n, i in _SC_SIGNALS if i == signal_id), str(signal_id))
        def _do(d=dlc, s=signal_id):
            return d.set_scope_channel2_signal(s)
        self._run_bg(_do,
                     lambda ok: self._sig.logged.emit(
                         f"[{'OK' if ok else 'FAIL'}] L{laser_idx+1} Scope CH2 → {sig_name}"))

    def _set_scope_variant(self, laser_idx: int, variant: int):
        dlc = self._dlc1 if laser_idx == 0 else self._dlc2
        if dlc is None: return
        vname = {0: "XY", 1: "Time", 2: "Frequency"}.get(variant, str(variant))
        def _do(d=dlc, v=variant):
            return d.set_scope_variant(v)
        self._run_bg(_do,
                     lambda ok: self._sig.logged.emit(
                         f"[{'OK' if ok else 'FAIL'}] L{laser_idx+1} Scope mode → {vname}"))

    def _set_scope_rate(self, laser_idx: int, rate: int):
        dlc = self._dlc1 if laser_idx == 0 else self._dlc2
        if dlc is None: return
        def _do(d=dlc, r=rate):
            return d.set_scope_update_rate(r)
        self._run_bg(_do,
                     lambda ok: self._sig.logged.emit(
                         f"[{'OK' if ok else 'FAIL'}] L{laser_idx+1} Scope rate → {rate} Hz"))

    def _on_zoom_range(self, laser_idx: int, x_min: float, x_max: float):
        """User zoomed/panned the X axis — update scan offset and amplitude to match."""
        if laser_idx != 0:
            return   # only touch Laser 1; never write scan params for Laser 2
        if self._l1_locked:
            return   # locked: piezo x-range is near-zero → would write nonsense amplitude
        dlc = self._dlc1
        if dlc is None: return
        span = x_max - x_min
        offset = (x_min + x_max) / 2.0
        amplitude = span / 2.0          # DLC Pro amplitude = half peak-to-peak (zero-to-peak)
        # Safety limits — reject pans that would write nonsense scan params
        _MAX_AMP    = 2.0    # V   never write amplitude larger than ±2 V
        _MIN_AMP    = 0.01   # V   never write amplitude smaller than 10 mV (avoids near-zero scan)
        _MAX_OFFSET = 90.0   # V   piezo cannot exceed ~100 V
        _MIN_OFFSET = 0.5    # V
        if amplitude < _MIN_AMP:
            self._sig.logged.emit(
                f"[WARN] Zoom → scan skipped: amplitude {amplitude*1000:.0f}mV < {_MIN_AMP*1000:.0f}mV limit")
            return
        if amplitude > _MAX_AMP:
            self._sig.logged.emit(
                f"[WARN] Zoom → scan skipped: amplitude {amplitude:.2f}V > {_MAX_AMP}V limit")
            return
        if not (_MIN_OFFSET < offset < _MAX_OFFSET):
            self._sig.logged.emit(
                f"[WARN] Zoom → scan skipped: offset {offset:.2f}V out of safe range")
            return
        def _do(d=dlc, o=offset, a=amplitude):
            ok1 = d.set_scan_offset(o)
            ok2 = d.set_scan_amplitude(a)
            return ok1 and ok2
        self._run_bg(_do,
                     lambda ok: self._sig.logged.emit(
                         f"[{'OK' if ok else 'FAIL'}] L{laser_idx+1} Scan → "
                         f"offset={offset:.4f}V amp={amplitude:.4f}V"))

    # ── Write dispatch ────────────────────────────────────────────────────────

    def _write(self, laser_idx: int, key: str, value: Any, msg: str):
        dlc = self._dlc1 if laser_idx == 0 else self._dlc2
        if dlc is None:
            self._log_msg("[WARN] Not connected"); return

        method_name = _WRITE_MAP.get(key)
        if not method_name:
            self._log_msg(f"[ERR] Unknown key: {key}"); return

        def _do(d=dlc, mn=method_name, v=value):
            if mn == "_emission":
                cmd = "on" if v else "off"
                d._exec(d._p(f"dl:emission:{cmd}"))
                return True
            if mn == "_lock_open":
                return d.lock_open()
            if mn == "_lock_close":
                return d.lock_close()
            fn = getattr(d, mn, None)
            if fn is None: return False
            return fn(v)

        def _done(ok):
            self._sig.logged.emit(f"[{'OK' if ok else 'FAIL'}] {msg}")

        self._run_bg(_do, _done)

    # ── Snapshot ──────────────────────────────────────────────────────────────

    def _snapshot(self):
        if not self._dlc1:
            self._log_msg("[WARN] Not connected"); return
        self._sb.showMessage("Saving snapshot…")

        def _do():
            _LOGS_DIR.mkdir(parents=True, exist_ok=True)
            ts = datetime.now()
            state = {
                "timestamp": ts.isoformat(),
                "laser1": self._dlc1.get_all_state() if self._dlc1 else {},
                "laser2": self._dlc2.get_all_state() if self._dlc2 else {},
            }
            import json
            sn = state["laser1"].get("system", {}).get("serial") or "unknown"
            fname = f"DLCPro_{sn}_{ts.strftime('%Y%m%d_%H%M%S')}.json"
            p = _LOGS_DIR / fname
            p.write_text(json.dumps(state, indent=2, default=str), encoding="utf-8")
            return str(p)

        def _done(path):
            self._log_msg(f"[OK] Snapshot saved: {path}")
            self._sb.showMessage("Snapshot saved")

        self._run_bg(_do, _done)

    # ── Background task runner ────────────────────────────────────────────────

    def _run_bg(self, fn: Callable, on_done: Callable):
        """
        Run fn() in a thread-pool worker; deliver result to on_done() in the
        main thread via pyqtSignal (thread-safe — QRunnable has no event loop).
        """
        sig = self._sig

        class _Carrier(QObject):
            result = pyqtSignal(object)

        carrier = _Carrier()
        carrier.result.connect(on_done)
        self._carriers.append(carrier)
        carriers = self._carriers

        class _W(QRunnable):
            def __init__(self, c):
                super().__init__()
                self.setAutoDelete(True)
                self._c = c

            def run(self):
                try:
                    r = fn()
                    self._c.result.emit(r)
                except Exception as exc:
                    sig.error.emit(str(exc))
                finally:
                    try:
                        carriers.remove(self._c)
                    except ValueError:
                        pass

        self._pool.start(_W(carrier))

    def _log_msg(self, msg: str):
        self._log_widget.add(msg)

    def closeEvent(self, event):
        self._poll_timer.stop()
        self._tab_timer.stop()
        if self._dlc1:
            try: self._dlc1.disconnect()
            except Exception: pass
        event.accept()


# ═══════════════════════════════════════════════════════════════════════════
# Entry point
# ═══════════════════════════════════════════════════════════════════════════

def main():
    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    app.setStyleSheet(_SS)
    win = TopticaWindow()
    win.show()
    sys.exit(app.exec_())


if __name__ == "__main__":
    main()
