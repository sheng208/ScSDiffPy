# -*- coding: utf-8 -*-
"""Qt worker thread for ScSDiffPy GUI calculations."""

from __future__ import annotations

from PyQt5.QtCore import QThread, pyqtSignal

from .calc import measure_scsdiff


class CalculationThread(QThread):
    """Background calculation thread for one station measurement."""

    result_ready = pyqtSignal(object)
    error_ready = pyqtSignal(str)

    def __init__(self, data_obj, s_window, scs_window, parent=None):
        super().__init__(parent)
        self.data_obj = data_obj
        self.s_window = s_window
        self.scs_window = scs_window

    def run(self):
        try:
            result = measure_scsdiff(
                time=self.data_obj.time,
                r_data=self.data_obj.r,
                t_data=self.data_obj.t,
                s_window=self.s_window,
                scs_window=self.scs_window,
                station_key=self.data_obj.meta.station_key,
                meta=self.data_obj.meta,
            )
            self.result_ready.emit(result)
        except Exception as exc:
            self.error_ready.emit(str(exc))
