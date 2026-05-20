# -*- coding: utf-8 -*-
"""Numerical measurement routines for ScSDiffPy."""

from __future__ import annotations

import numpy as np
from scipy.signal import fftconvolve

from .classes import ScSDiffResult


def extract_window(time: np.ndarray, data: np.ndarray, window: tuple[float, float]) -> np.ndarray:
    """Extract data samples inside an inclusive time window."""
    tmin, tmax = sorted(window)
    mask = (time >= tmin) & (time <= tmax)
    out = np.asarray(data, dtype=np.float64)[mask].copy()
    if out.size < 2:
        raise ValueError(f"Not enough data in window {window}")
    return out


def max_normalized_xcorr(
    sig1: np.ndarray,
    sig2: np.ndarray,
    dt: float,
    absolute: bool = True,
    demean: bool = True,
) -> tuple[float, float]:
    """Return lag and maximum normalized cross-correlation coefficient.

    Parameters
    ----------
    sig1, sig2
        Input windows. In the ScSDiffPy workflow, ``sig1`` is usually the
        ScS window and ``sig2`` is the S window.
    dt
        Sampling interval in seconds.
    absolute
        If True, maximize absolute correlation and return the absolute
        coefficient. This is useful when polarity is uncertain.
    demean
        Remove the mean from each window before correlation.

    Returns
    -------
    lag, coeff
        ``lag`` is in seconds. Positive lag follows the standard full
        correlation lag convention for ``correlate(sig1, sig2)``.
    """
    x = np.asarray(sig1, dtype=np.float64).copy()
    y = np.asarray(sig2, dtype=np.float64).copy()
    if x.size < 2 or y.size < 2:
        raise ValueError("Both signals must contain at least two samples")

    if demean:
        x -= np.mean(x)
        y -= np.mean(y)

    nx = np.linalg.norm(x)
    ny = np.linalg.norm(y)
    denom = nx * ny
    if denom <= np.finfo(float).eps:
        raise ValueError("Zero-amplitude signal in correlation window")

    corr = fftconvolve(x, y[::-1], mode="full") / denom
    lags = np.arange(-(y.size - 1), x.size, dtype=np.float64) * dt

    if absolute:
        idx = int(np.argmax(np.abs(corr)))
        coeff = float(abs(corr[idx]))
    else:
        idx = int(np.argmax(corr))
        coeff = float(corr[idx])

    return float(lags[idx]), coeff


def measure_scsdiff(
    time: np.ndarray,
    r_data: np.ndarray,
    t_data: np.ndarray,
    s_window: tuple[float, float],
    scs_window: tuple[float, float],
    station_key: str = "",
    meta=None,
    absolute: bool = True,
) -> ScSDiffResult:
    """Measure differential S-ScS time shift on R and T components."""
    time = np.asarray(time, dtype=np.float64)
    r_data = np.asarray(r_data, dtype=np.float64)
    t_data = np.asarray(t_data, dtype=np.float64)

    if time.size < 2:
        raise ValueError("Time axis must contain at least two samples")
    if r_data.size != time.size or t_data.size != time.size:
        raise ValueError("R/T data and time axis must have the same length")

    dt = float(np.median(np.diff(time)))
    if dt <= 0:
        raise ValueError("Time axis must be strictly increasing")

    s_r = extract_window(time, r_data, s_window)
    s_t = extract_window(time, t_data, s_window)
    scs_r = extract_window(time, r_data, scs_window)
    scs_t = extract_window(time, t_data, scs_window)

    dt_r, cc_r = max_normalized_xcorr(scs_r, s_r, dt=dt, absolute=absolute)
    dt_t, cc_t = max_normalized_xcorr(scs_t, s_t, dt=dt, absolute=absolute)
    dt_rt, cc_rt = max_normalized_xcorr(s_r, s_t, dt=dt, absolute=absolute)

    return ScSDiffResult(
        station_key=station_key,
        s_window=tuple(map(float, s_window)),
        scs_window=tuple(map(float, scs_window)),
        dt_r=dt_r,
        dt_t=dt_t,
        diff_dt=dt_r - dt_t,
        cc_r=cc_r,
        cc_t=cc_t,
        dt_rt=dt_rt,
        cc_rt=cc_rt,
        meta=meta,
    )
