# -*- coding: utf-8 -*-
"""Processing helpers for ScSDiffPy.

The auto workflow saves a response-removed, unfiltered ``ScSDiff_raw_input.pkl``.
This module creates a filtered ``ScSDiff_input.pkl`` from that raw input. This
lets you change the frequency band without downloading the waveform again.
"""

from __future__ import annotations

from dataclasses import replace

import numpy as np
from obspy import Trace

from .classes import ScSDiffData


def _copy_trace_from_array(time: np.ndarray, data: np.ndarray) -> Trace:
    """Create an ObsPy Trace from an array and a relative time axis."""
    time = np.asarray(time, dtype=np.float64)
    arr = np.asarray(data, dtype=np.float64).copy()
    if time.size < 2:
        raise ValueError("Time axis must contain at least two samples")
    dt = float(np.median(np.diff(time)))
    if dt <= 0:
        raise ValueError("Time axis must be strictly increasing")
    tr = Trace(data=arr)
    tr.stats.delta = dt
    return tr


def filter_array(
    time: np.ndarray,
    data: np.ndarray,
    fmin: float | None = None,
    fmax: float | None = None,
    corners: int = 2,
    zerophase: bool = True,
    taper: bool = True,
) -> np.ndarray:
    """Filter one data array using ObsPy and return a new array."""
    tr = _copy_trace_from_array(time, data)
    tr.detrend("demean")
    tr.detrend("linear")
    if taper:
        tr.taper(max_percentage=0.05, max_length=5.0)

    if fmin is not None and fmax is not None:
        tr.filter("bandpass", freqmin=fmin, freqmax=fmax, corners=corners, zerophase=zerophase)
    elif fmax is not None:
        tr.filter("lowpass", freq=fmax, corners=corners, zerophase=zerophase)
    elif fmin is not None:
        tr.filter("highpass", freq=fmin, corners=corners, zerophase=zerophase)
    return tr.data.copy()


def filter_scsdiff_data(
    data: ScSDiffData,
    fmin: float | None = 0.02,
    fmax: float | None = 0.5,
    corners: int = 2,
    zerophase: bool = True,
) -> ScSDiffData:
    """Create a filtered ScSDiffData object from an unfiltered input object."""
    r = filter_array(data.time, data.r, fmin=fmin, fmax=fmax, corners=corners, zerophase=zerophase)
    t = filter_array(data.time, data.t, fmin=fmin, fmax=fmax, corners=corners, zerophase=zerophase)
    processing = dict(data.processing or {})
    processing.update(
        {
            "filter_fmin": fmin,
            "filter_fmax": fmax,
            "filter_corners": corners,
            "filter_zerophase": zerophase,
            "filtered": fmin is not None or fmax is not None,
        }
    )
    return replace(data, r=r, t=t, processing=processing)
