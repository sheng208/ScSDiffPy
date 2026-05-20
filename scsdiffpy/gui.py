# -*- coding: utf-8 -*-
"""Manual picking GUI for ScSDiffPy."""

from __future__ import annotations

import numpy as np
from pathlib import Path
from PyQt5.QtCore import Qt
from PyQt5.QtGui import QKeySequence
from PyQt5.QtWidgets import (
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QShortcut,
    QVBoxLayout,
    QWidget,
)
from matplotlib.backends.backend_qt5agg import FigureCanvasQTAgg as FigureCanvas
from matplotlib.figure import Figure
from matplotlib.patches import Rectangle
from matplotlib.widgets import SpanSelector

from .project import ScSDiffProject
from .thread import CalculationThread


class ScSDiffGUI(QMainWindow):
    """GUI for manually picking S/ScS windows and saving results."""

    def __init__(self, event_dir=None, db=None, stkeys=None):
        super().__init__()
        self.setWindowTitle("ScSDiffPy - S/ScS Differential Time Shift")
        self.setGeometry(100, 100, 1320, 580)

        self.project = None
        self.data_keys = []
        self.current_index = 0
        self.current_data = None
        self.s_window = None
        self.scs_window = None
        self.current_result = None
        self.rectangles = {"S": None, "ScS": None}
        self.worker = None

        self.validation_window = None
        self.validation_fig = None
        self.validation_ax = None
        self.validation_axes = {}
        self.validation_canvas = None
        self.validation_save_button = None
        self.validation_auto_save_button = None
        self.validation_save_label = None
        self.validation_auto_save_enabled = False
        self.validation_xlim = None
        self.r_polarity = 1
        self.r_center_move = 0.0

        self.main_widget = QWidget()
        self.setCentralWidget(self.main_widget)
        self.layout = QVBoxLayout(self.main_widget)

        self.fig = Figure(figsize=(10, 6))
        self.canvas = FigureCanvas(self.fig)
        self.ax = self.fig.add_subplot(111)
        self.layout.addWidget(self.canvas)

        self._create_control_panel()
        self._create_shortcuts()
        self._init_span_selectors()
        self.statusBar().showMessage("Ready")

        if event_dir is not None:
            self.open_event(event_dir, db=db, stkeys=stkeys)

    def _create_control_panel(self):
        control = QHBoxLayout()

        self.btn_open = QPushButton("Open Event", self)
        self.btn_open.clicked.connect(self.open_event_dialog)
        control.addWidget(self.btn_open)

        self.btn_prev = QPushButton("Previous", self)
        self.btn_prev.clicked.connect(self.prev_data)
        self.btn_prev.setEnabled(False)
        control.addWidget(self.btn_prev)

        self.btn_next = QPushButton("Next", self)
        self.btn_next.clicked.connect(self.next_data)
        self.btn_next.setEnabled(False)
        control.addWidget(self.btn_next)

        control.addWidget(QLabel("fmin"))
        self.edit_fmin = QLineEdit("0.02", self)
        self.edit_fmin.setFixedWidth(60)
        control.addWidget(self.edit_fmin)

        control.addWidget(QLabel("fmax"))
        self.edit_fmax = QLineEdit("0.50", self)
        self.edit_fmax.setFixedWidth(60)
        control.addWidget(self.edit_fmax)

        self.btn_apply_filter = QPushButton("Apply Filter", self)
        self.btn_apply_filter.clicked.connect(self.apply_filter_current)
        self.btn_apply_filter.setEnabled(False)
        control.addWidget(self.btn_apply_filter)

        self.btn_select_s = QPushButton("Window S", self)
        self.btn_select_s.clicked.connect(lambda: self.start_selection("S"))
        self.btn_select_s.setEnabled(False)
        control.addWidget(self.btn_select_s)

        self.btn_select_scs = QPushButton("Window ScS", self)
        self.btn_select_scs.clicked.connect(lambda: self.start_selection("ScS"))
        self.btn_select_scs.setEnabled(False)
        control.addWidget(self.btn_select_scs)

        self.btn_finish = QPushButton("Finish", self)
        self.btn_finish.clicked.connect(self.finish_selection)
        self.btn_finish.setEnabled(False)
        control.addWidget(self.btn_finish)

        self.btn_calculate = QPushButton("Calculate", self)
        self.btn_calculate.clicked.connect(self.start_calculation)
        self.btn_calculate.setEnabled(False)
        control.addWidget(self.btn_calculate)

        self.btn_delete = QPushButton("Delete Result", self)
        self.btn_delete.clicked.connect(self.delete_current_result)
        self.btn_delete.setEnabled(False)
        control.addWidget(self.btn_delete)

        self.lbl_result = QLabel("Δt: --")
        control.addWidget(self.lbl_result)

        self.layout.addLayout(control)

    def _create_shortcuts(self):
        self.setFocusPolicy(Qt.StrongFocus)
        QShortcut(QKeySequence("b"), self).activated.connect(self.prev_data)
        QShortcut(QKeySequence("n"), self).activated.connect(self.next_data)
        QShortcut(QKeySequence("1"), self).activated.connect(lambda: self.start_selection("S"))
        QShortcut(QKeySequence("2"), self).activated.connect(lambda: self.start_selection("ScS"))
        QShortcut(QKeySequence("f"), self).activated.connect(self.finish_selection)
        QShortcut(QKeySequence("c"), self).activated.connect(self.start_calculation)
        QShortcut(QKeySequence("Ctrl+D"), self).activated.connect(self.delete_current_result)

    def open_event_dialog(self):
        event_dir = QFileDialog.getExistingDirectory(self, "Open ScSDiffPy Event Directory", "")
        if event_dir:
            self.open_event(event_dir)

    def open_event(self, event_dir, db=None, stkeys=None):
        self.project = ScSDiffProject(event_dir, db=db, stkeys=stkeys)
        self.data_keys = self.project.available_station_keys()
        if not self.data_keys:
            QMessageBox.warning(self, "Warning", "No ScSDiff input files found in this event directory.")
            return
        self.current_index = 0
        self.btn_select_s.setEnabled(True)
        self.btn_select_scs.setEnabled(True)
        self.btn_finish.setEnabled(True)
        self.btn_prev.setEnabled(True)
        self.btn_next.setEnabled(len(self.data_keys) > 1)
        self.btn_apply_filter.setEnabled(True)
        self.load_current_data()

    def _init_span_selectors(self):
        self.span_s = SpanSelector(
            self.ax,
            self.on_select_s,
            "horizontal",
            useblit=True,
            minspan=0.1,
            props=dict(facecolor="gray", alpha=0.3),
        )
        self.span_scs = SpanSelector(
            self.ax,
            self.on_select_scs,
            "horizontal",
            useblit=True,
            minspan=0.1,
            props=dict(facecolor="gray", alpha=0.3),
        )
        self.span_s.set_active(False)
        self.span_scs.set_active(False)

    def prev_data(self):
        if self.project and self.current_index > 0:
            self.current_index -= 1
            self.load_current_data()

    def next_data(self):
        if self.project and self.current_index < len(self.data_keys) - 1:
            self.current_index += 1
            self.load_current_data()

    def load_current_data(self):
        stkey = self.data_keys[self.current_index]
        self.current_data = self.project.load_input(stkey)
        self.current_result = self.project.load_result(stkey)
        self.s_window = None
        self.scs_window = None
        self.btn_calculate.setEnabled(False)
        self.btn_delete.setEnabled(self.current_result is not None)
        self._sync_filter_edits_from_data()
        self.plot_waveforms()
        self._plot_saved_result()
        self._init_span_selectors()
        self.statusBar().showMessage(f"Station {self.current_index + 1}/{len(self.data_keys)}: {stkey}")

    def _sync_filter_edits_from_data(self):
        if self.current_data is None:
            return
        proc = getattr(self.current_data, "processing", {}) or {}
        fmin = proc.get("filter_fmin", None)
        fmax = proc.get("filter_fmax", None)
        if fmin is not None:
            self.edit_fmin.setText(f"{float(fmin):g}")
        if fmax is not None:
            self.edit_fmax.setText(f"{float(fmax):g}")

    def _read_filter_values(self):
        def parse(text):
            text = text.strip()
            if text == "" or text.lower() in {"none", "nan", "off"}:
                return None
            value = float(text)
            return None if value < 0 else value

        try:
            fmin = parse(self.edit_fmin.text())
            fmax = parse(self.edit_fmax.text())
        except ValueError as exc:
            raise ValueError("Filter corners must be numbers, empty, none, off, or -1") from exc
        if fmin is not None and fmax is not None and fmin >= fmax:
            raise ValueError("fmin must be smaller than fmax")
        return fmin, fmax

    def apply_filter_current(self):
        if self.project is None or self.current_data is None:
            return
        stkey = self.data_keys[self.current_index]
        if self.current_result is not None:
            reply = QMessageBox.question(
                self,
                "Existing Result",
                "This station already has a saved result. Re-filtering makes the old result stale. Delete it and continue?",
                QMessageBox.Yes | QMessageBox.No,
                QMessageBox.No,
            )
            if reply != QMessageBox.Yes:
                return
            self.project.delete_result(stkey)

        try:
            fmin, fmax = self._read_filter_values()
            self.current_data = self.project.apply_filter(stkey, fmin=fmin, fmax=fmax, corners=2, zerophase=True, save=True)
            self.current_result = None
            self.load_current_data()
            self.statusBar().showMessage(f"Applied filter to {stkey}: fmin={fmin}, fmax={fmax}")
        except Exception as exc:
            QMessageBox.critical(self, "Filter error", str(exc))

    def plot_waveforms(self):
        self.ax.clear()
        # After ax.clear(), old Rectangle artists become invalid.
        # Do not keep references to artists from the previous Axes state.
        self.rectangles = {"S": None, "ScS": None}
        if self.current_data is None:
            return
        t = self.current_data.time
        r = self.current_data.r
        tr = self.current_data.t
        self.ax.plot(t, r, "r-", lw=1.0, label="R / SV-like")
        self.ax.plot(t, tr, "b-", lw=1.0, label="T / SH-like")

        phase_style = {
            "S": {"color": "#4CAF50", "ls": "--", "lw": 1.2},
            "ScS": {"color": "#FF9800", "ls": "--", "lw": 1.2},
            "SKS": {"color": "#808080", "ls": "--", "lw": 0.8},
            "SKKS": {"color": "#808080", "ls": "--", "lw": 0.8},
            "PS": {"color": "#808080", "ls": "--", "lw": 0.8},
            "SS": {"color": "#808080", "ls": "--", "lw": 0.8},
            "ScP": {"color": "#808080", "ls": "--", "lw": 0.8},
            "PcS": {"color": "#808080", "ls": "--", "lw": 0.8},
            "SP": {"color": "#808080", "ls": "--", "lw": 0.8},
            "sS": {"color": "#808080", "ls": "--", "lw": 0.8},
            "pS": {"color": "#808080", "ls": "--", "lw": 0.8},
        }
        ymin, ymax = self.ax.get_ylim()
        for phase, tt in self.current_data.meta.phase_times.items():
            if phase in phase_style:
                self.ax.axvline(tt, **phase_style[phase])
                self.ax.text(tt, ymin + 0.05 * (ymax - ymin), phase, color=phase_style[phase]["color"], ha="center")

        meta = self.current_data.meta
        proc = getattr(self.current_data, "processing", {}) or {}
        band = "unfiltered"
        if proc.get("filtered", False):
            band = f"{proc.get('filter_fmin')}–{proc.get('filter_fmax')} Hz"
        title = (
            f"{meta.station_key} | Δ={meta.gcarc:.2f}° | az={meta.az:.2f}° | "
            f"baz={meta.baz:.2f}° | evdp={meta.event.evdp:.1f} km | {band}"
        )
        self.ax.set_title(title)
        self.ax.set_xlabel(f"Time (s), aligned on {meta.phase_ref}")
        self.ax.set_ylabel("Amplitude")
        self.ax.legend(loc="upper right")
        self.canvas.draw_idle()

    def _plot_saved_result(self):
        if self.current_result is None:
            self.lbl_result.setText("Δt: --")
            return
        self._draw_rect_for_window("S", self.current_result.s_window, saved=True)
        self._draw_rect_for_window("ScS", self.current_result.scs_window, saved=True)
        self.lbl_result.setText(
            # f"tR/tT: {self.current_result.dt_r:.2f}/{self.current_result.dt_t:.2f} s\n"
            f"dt: {self.current_result.diff_dt:.2f} s\n"
            f"cc R/T: {self.current_result.cc_r:.3f}/{self.current_result.cc_t:.3f}"
        )

    def on_select_s(self, tmin, tmax):
        self.s_window = (float(tmin), float(tmax))
        self._draw_rect_for_window("S", self.s_window)
        self.statusBar().showMessage(f"Selected S window: {tmin:.2f} to {tmax:.2f} s")

    def on_select_scs(self, tmin, tmax):
        self.scs_window = (float(tmin), float(tmax))
        self._draw_rect_for_window("ScS", self.scs_window)
        self.statusBar().showMessage(f"Selected ScS window: {tmin:.2f} to {tmax:.2f} s")

    def _draw_rect_for_window(self, wave_type, window, saved=False):
        """Draw or replace the selection rectangle for S or ScS.

        Matplotlib artists can become invalid after ax.clear(). In that case,
        calling remove() may raise NotImplementedError instead of ValueError.
        Therefore, remove only when possible and always drop the old reference.
        """
        old_rect = self.rectangles.get(wave_type)
        self.rectangles[wave_type] = None
        if old_rect is not None:
            try:
                if getattr(old_rect, "axes", None) is not None:
                    old_rect.remove()
            except (ValueError, NotImplementedError, RuntimeError):
                pass

        color = (
            (0.5, 0.5, 0.5, 0.25)
            if saved
            else ((0, 1, 0, 0.3) if wave_type == "S" else (1, 0.5, 0, 0.3))
        )
        tmin, tmax = sorted(window)
        ymin, ymax = self.ax.get_ylim()
        rect = Rectangle(
            (tmin, ymin),
            tmax - tmin,
            ymax - ymin,
            facecolor=color,
            edgecolor="none",
        )
        self.ax.add_patch(rect)
        self.rectangles[wave_type] = rect
        self.canvas.draw_idle()

    def start_selection(self, wave_type):
        if self.current_data is None:
            return
        self.span_s.set_active(wave_type == "S")
        self.span_scs.set_active(wave_type == "ScS")
        self.btn_select_s.setStyleSheet("background-color: #4CAF50; color: white;" if wave_type == "S" else "")
        self.btn_select_scs.setStyleSheet("background-color: #FF9800; color: white;" if wave_type == "ScS" else "")

    def finish_selection(self):
        self.span_s.set_active(False)
        self.span_scs.set_active(False)
        self.btn_select_s.setStyleSheet("")
        self.btn_select_scs.setStyleSheet("")
        if self.s_window and self.scs_window:
            self.btn_calculate.setEnabled(True)
            self.statusBar().showMessage("Ready to calculate")
        else:
            QMessageBox.warning(self, "Warning", "Please select both S and ScS windows.")

    def start_calculation(self):
        if not (self.current_data and self.s_window and self.scs_window):
            return
        self.btn_calculate.setEnabled(False)
        self.worker = CalculationThread(self.current_data, self.s_window, self.scs_window, parent=self)
        self.worker.result_ready.connect(self.update_result)
        self.worker.error_ready.connect(self.show_calculation_error)
        self.worker.finished.connect(self.worker.deleteLater)
        self.worker.start()

    def show_calculation_error(self, message):
        self.btn_calculate.setEnabled(True)
        QMessageBox.critical(self, "Calculation error", message)

    def update_result(self, result):
        stkey = self.data_keys[self.current_index]
        self.current_result = result
        self.project.save_result(stkey, result)
        self.btn_delete.setEnabled(True)
        self.lbl_result.setText(
            # f"tR/tT: {result.dt_r:.2f}/{result.dt_t:.2f} s\n"
            f"dt: {result.diff_dt:.2f} s\n"
            f"cc R/T: {result.cc_r:.3f}/{result.cc_t:.3f}"
        )
        self.update_validation_plot(result)
        self.statusBar().showMessage(f"Saved result for {stkey}")

    def delete_current_result(self):
        if self.current_data is None:
            return
        stkey = self.data_keys[self.current_index]
        reply = QMessageBox.question(
            self,
            "Confirm Delete",
            f"Delete saved result for {stkey}?",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No,
        )
        if reply == QMessageBox.Yes:
            self.project.delete_result(stkey)
            self.current_result = None
            self.load_current_data()

    def init_validation_plot(self):
        if self.validation_window is not None:
            try:
                self.validation_window.close()
            except Exception:
                pass
        self.validation_fig = Figure(figsize=(14, 4.8), constrained_layout=True)
        grid = self.validation_fig.add_gridspec(
            1, 3,
            width_ratios=[1.15, 1.15, 0.85],
        )
        self.validation_axes = {
            "S": self.validation_fig.add_subplot(grid[0, 0]),
            "ScS": self.validation_fig.add_subplot(grid[0, 1]),
            "Result": self.validation_fig.add_subplot(grid[0, 2]),
        }
        # Keep this alias for simple compatibility with older checks.
        self.validation_ax = self.validation_axes["S"]
        self.validation_canvas = FigureCanvas(self.validation_fig)
        self.validation_window = QWidget()

        layout = QVBoxLayout()
        save_control = QHBoxLayout()

        self.validation_auto_save_button = QPushButton("Auto Save Figure: OFF", self.validation_window)
        self.validation_auto_save_button.setCheckable(True)
        self.validation_auto_save_button.setChecked(self.validation_auto_save_enabled)
        self.validation_auto_save_button.clicked.connect(self.toggle_validation_auto_save)
        save_control.addWidget(self.validation_auto_save_button)

        self.validation_save_button = QPushButton("Save Figure Now", self.validation_window)
        self.validation_save_button.clicked.connect(self.save_validation_figure)
        save_control.addWidget(self.validation_save_button)

        self.validation_save_label = QLabel("Figure not saved", self.validation_window)
        save_control.addWidget(self.validation_save_label)
        save_control.addStretch(1)

        layout.addLayout(save_control)
        layout.addWidget(self.validation_canvas)
        self.validation_window.setLayout(layout)
        self.validation_window.setWindowTitle("ScSDiffPy Validation")
        self.validation_canvas.setFocusPolicy(Qt.StrongFocus)
        self.validation_canvas.mpl_connect("key_press_event", self.on_validation_key_press)

    def toggle_validation_auto_save(self, checked):
        self.validation_auto_save_enabled = bool(checked)
        if self.validation_auto_save_button is not None:
            text = "Auto Save Figure: ON" if self.validation_auto_save_enabled else "Auto Save Figure: OFF"
            self.validation_auto_save_button.setText(text)

    def update_validation_plot(self, result):
        if self.validation_fig is None or self.validation_window is None:
            self.init_validation_plot()
        self.redraw_validation_plot(result)
        self.validation_window.show()
        if self.validation_auto_save_enabled:
            self.save_validation_figure(auto=True)

    @staticmethod
    def _window_mask(x, window):
        xmin, xmax = sorted(window)
        return (x >= xmin) & (x <= xmax)

    @staticmethod
    def _normalize_for_plot(data):
        """Normalize a waveform segment for display only."""
        y = np.asarray(data, dtype=np.float64).copy()
        if y.size == 0:
            return y
        y -= np.nanmean(y)
        amp = np.nanmax(np.abs(y))
        if not np.isfinite(amp) or amp <= 0.0:
            return y
        return y / amp

    def _plot_line_in_panel(self, ax, x, y, xlim, *, color, label, lw=0.8, alpha=1.0, ls="-"):
        """Plot only samples whose shifted x coordinates fall inside xlim."""
        x0, x1 = sorted(xlim)
        mask = (x >= x0) & (x <= x1)
        if not np.any(mask):
            return
        ax.plot(
            x[mask],
            self._normalize_for_plot(y[mask]),
            color=color,
            lw=lw,
            alpha=alpha,
            ls=ls,
            label=label,
        )

    def _plot_s_validation_window(self, ax, result):
        """Plot the selected S window.

        S is kept as the reference window. The T component stays fixed, while
        the R component is also shown after the differential shift dt.
        """
        time = np.asarray(self.current_data.time, dtype=np.float64)
        r = np.asarray(self.current_data.r, dtype=np.float64) * self.r_polarity + self.r_center_move
        t = np.asarray(self.current_data.t, dtype=np.float64)
        s0, s1 = sorted(result.s_window)
        s_len = s1 - s0
        xlim = (0.0, s_len)

        self._plot_line_in_panel(
            ax, time - s0, r, xlim,
            color="red", label="R original", lw=1.0, alpha=0.5, ls="--",
        )
        self._plot_line_in_panel(
            ax, time - s0, t, xlim,
            color="blue", label="T original", lw=1.0, alpha=1.0,
        )
        self._plot_line_in_panel(
            ax, time - s0 + result.dt_rt, t, xlim,
            color="red", label="T shifted", lw=1.0, alpha=1.0,
        )

        ax.set_xlim(*xlim)
        ax.set_ylim(-1.25, 1.25)
        ax.axhline(0.0, color="0.6", lw=0.5, alpha=0.6)
        ax.set_title("S window")
        ax.set_xlabel("Time in S window (s)")
        ax.grid(True, axis="x", lw=0.4, alpha=0.35)

    def _plot_scs_validation_window(self, ax, result):
        """Plot the selected ScS window after ScS-S and differential shifts.

        Original ScS waveforms are shown with dashed lines. Shifted ScS curves
        are mapped onto the S-window time axis:
          T: time - tT_ScS-S
          R: time - tR_ScS-S - dt
        """
        time = np.asarray(self.current_data.time, dtype=np.float64)
        r = np.asarray(self.current_data.r, dtype=np.float64) * self.r_polarity + self.r_center_move
        t = np.asarray(self.current_data.t, dtype=np.float64)
        s0, s1 = sorted(result.s_window)
        scs0, scs1 = sorted(result.scs_window)
        s_len = s1 - s0
        scs_len = scs1 - scs0

        # Dashed original ScS curves are shown in their own selected window.
        # Solid shifted curves are mapped onto the S-window time axis.
        self._plot_line_in_panel(
            ax, time - scs0, r, (0.0, scs_len),
            color="red", label="R original", lw=1.0, alpha=0.5, ls="--",
        )
        self._plot_line_in_panel(
            ax, time - scs0, t, (0.0, scs_len),
            color="blue", label="T original", lw=1.0, alpha=1.0,
        )
        self._plot_line_in_panel(
            ax, time - scs0 + result.dt_rt + result.diff_dt, t, (0.0, scs_len),
            color="red", label="T shifted", lw=1.0, alpha=1.0,
        )

        ax.set_xlim(0.0, max(s_len, scs_len))
        ax.set_ylim(-1.25, 1.25)
        ax.axhline(0.0, color="0.6", lw=0.5, alpha=0.6)
        ax.set_title("ScS window")
        ax.set_xlabel("Time in selected window (s)")
        ax.grid(True, axis="x", lw=0.4, alpha=0.35)

    def _plot_validation_result_text(self, ax, result):
        ax.clear()
        ax.axis("off")
        meta = self.current_data.meta
        s0, s1 = sorted(result.s_window)
        scs0, scs1 = sorted(result.scs_window)
        proc = getattr(self.current_data, "processing", {}) or {}
        band = "unfiltered"
        if proc.get("filtered", False):
            band = f"{proc.get('filter_fmin')}–{proc.get('filter_fmax')} Hz"

        lines = [
            f"Station: {meta.station_key}",
            f"Band   : {band}",
            "",
            "",
            "Times",
            f"dt     : {result.diff_dt:.3f} s",
            "",
            "CC",
            f"  cc_R : {result.cc_r:.3f}",
            f"  cc_T : {result.cc_t:.3f}",
            "",
        ]
        ax.text(
            0.2, 0.7, "\n".join(lines),
            transform=ax.transAxes,
            va="top", ha="left",
            family="monospace", fontsize=9.3,
        )

    def redraw_validation_plot(self, result=None, keep_zoom=False):
        if result is None:
            result = self.current_result
        if result is None or self.current_data is None:
            return
        if not self.validation_axes:
            self.init_validation_plot()

        ax_s = self.validation_axes["S"]
        ax_scs = self.validation_axes["ScS"]
        ax_result = self.validation_axes["Result"]
        ax_s.clear()
        ax_scs.clear()

        self._plot_s_validation_window(ax_s, result)
        self._plot_scs_validation_window(ax_scs, result)
        ax_s.set_ylabel("Normalized amplitude")
        ax_s.legend(loc="upper right", fontsize=7.5)
        ax_scs.legend(loc="upper right", fontsize=7.5)
        self._plot_validation_result_text(ax_result, result)

        if keep_zoom and isinstance(self.validation_xlim, dict):
            for phase_name, ax in (("S", ax_s), ("ScS", ax_scs)):
                if phase_name in self.validation_xlim:
                    ax.set_xlim(self.validation_xlim[phase_name])
        else:
            self.validation_xlim = {
                "S": ax_s.get_xlim(),
                "ScS": ax_scs.get_xlim(),
            }

        self.validation_fig.suptitle(
            f"Validation: {self.current_data.meta.station_key}, dt={result.diff_dt:.2f} s"
        )
        self.validation_canvas.draw_idle()

    def _default_validation_figure_path(self):
        """Return an automatic output path for the validation figure."""
        base_dir = None
        if self.project is not None:
            for attr in ("event_dir", "root", "root_dir", "base_dir", "project_dir"):
                value = getattr(self.project, attr, None)
                if value:
                    base_dir = Path(value)
                    break
        if base_dir is None:
            base_dir = Path.cwd()

        out_dir = base_dir / "figures"
        out_dir.mkdir(parents=True, exist_ok=True)

        station = "station"
        if self.current_data is not None:
            station = str(self.current_data.meta.station_key)
        station = "".join(ch if ch.isalnum() or ch in "._-" else "_" for ch in station)
        return out_dir / f"{station}_scsdiff_validation.png"

    def save_validation_figure(self, checked=False, auto=False):
        """Save the current validation figure manually or automatically."""
        if self.validation_fig is None:
            return

        if auto:
            filename = self._default_validation_figure_path()
        else:
            default = str(self._default_validation_figure_path())
            filename, _ = QFileDialog.getSaveFileName(
                self.validation_window or self,
                "Save validation figure",
                default,
                "PNG Files (*.png);;PDF Files (*.pdf);;SVG Files (*.svg);;All Files (*)",
            )
            if not filename:
                return
            filename = Path(filename)

        try:
            filename.parent.mkdir(parents=True, exist_ok=True)
            self.validation_fig.savefig(filename, dpi=200, bbox_inches="tight")
            msg = f"Saved figure: {filename}"
            if self.validation_save_label is not None:
                self.validation_save_label.setText(msg)
            self.statusBar().showMessage(msg)
        except Exception as exc:
            QMessageBox.critical(self, "Save figure error", str(exc))

    def on_validation_key_press(self, event):
        if not self.validation_axes:
            return
        waveform_axes = [self.validation_axes["S"], self.validation_axes["ScS"]]
        if event.key in {"w", "s", "a", "d"}:
            self.validation_xlim = {}
            for phase_name, ax in (("S", waveform_axes[0]), ("ScS", waveform_axes[1])):
                xlim = ax.get_xlim()
                width = xlim[1] - xlim[0]
                center = 0.5 * (xlim[0] + xlim[1])
                if event.key == "w":
                    new_width = width / 1.1
                    self.validation_xlim[phase_name] = (center - new_width / 2, center + new_width / 2)
                elif event.key == "s":
                    new_width = width * 1.1
                    self.validation_xlim[phase_name] = (center - new_width / 2, center + new_width / 2)
                elif event.key == "a":
                    self.validation_xlim[phase_name] = (xlim[0] + 0.015 * width, xlim[1] + 0.015 * width)
                elif event.key == "d":
                    self.validation_xlim[phase_name] = (xlim[0] - 0.015 * width, xlim[1] - 0.015 * width)
        elif event.key == "up":
            ylim = waveform_axes[0].get_ylim()
            self.r_center_move += 0.015 * (ylim[1] - ylim[0])
        elif event.key == "down":
            ylim = waveform_axes[0].get_ylim()
            self.r_center_move -= 0.015 * (ylim[1] - ylim[0])
        elif event.key == "escape":
            self.validation_window.close()
            return
        else:
            return
        self.redraw_validation_plot(keep_zoom=True)

    def keyPressEvent(self, event):
        key = event.key()
        if key == Qt.Key_Escape:
            self.span_s.set_active(False)
            self.span_scs.set_active(False)
            self.btn_select_s.setStyleSheet("")
            self.btn_select_scs.setStyleSheet("")
        elif key == Qt.Key_W:
            self.adjust_time_range(zoom=0.9)
        elif key == Qt.Key_S:
            self.adjust_time_range(zoom=1.1)
        elif key == Qt.Key_A:
            self.adjust_time_range(pan=0.015)
        elif key == Qt.Key_D:
            self.adjust_time_range(pan=-0.015)
        else:
            super().keyPressEvent(event)

    def adjust_time_range(self, zoom=None, pan=None):
        x0, x1 = self.ax.get_xlim()
        width = x1 - x0
        if zoom:
            center = 0.5 * (x0 + x1)
            new_width = width * zoom
            self.ax.set_xlim(center - new_width / 2, center + new_width / 2)
        elif pan:
            self.ax.set_xlim(x0 + width * pan, x1 + width * pan)
        self.canvas.draw_idle()
