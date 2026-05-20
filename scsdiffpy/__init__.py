"""ScSDiffPy: differential S-ScS time-shift measurement tools."""

from .classes import ScSDiffEvent, ScSDiffMeta, ScSDiffData, ScSDiffResult
from .calc import measure_scsdiff, max_normalized_xcorr
from .process import filter_scsdiff_data

__version__ = "0.1.0"
__author__ = "Shicheng Sheng <shicheng@mail.ustc.edu.cn>"

__all__ = [
    "ScSDiffEvent",
    "ScSDiffMeta",
    "ScSDiffData",
    "ScSDiffResult",
    "measure_scsdiff",
    "max_normalized_xcorr",
    "filter_scsdiff_data",
]
