# -*- coding: utf-8 -*-
"""Container classes used by ScSDiffPy.

These classes are intentionally small and pickle-friendly. The station
metadata still come from an external stdb database; these objects only store
one-event, one-station processing products and manual measurement results.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Optional

import numpy as np
from obspy import UTCDateTime


@dataclass
class ScSDiffEvent:
    """Earthquake metadata for one ScSDiffPy event project."""

    time: UTCDateTime
    evla: float
    evlo: float
    evdp: float
    mag: Optional[float] = None
    event_id: Optional[str] = None


@dataclass
class ScSDiffMeta:
    """Station-event metadata for one station in one event project."""

    event: ScSDiffEvent
    station_key: str
    network: str
    station: str
    location: str
    stla: float
    stlo: float
    stel: Optional[float]
    gcarc: float
    epi_dist_km: float
    az: float
    baz: float
    phase_times: dict[str, float] = field(default_factory=dict)
    phase_ref: str = "S"
    sampling_rate: Optional[float] = None
    extra: dict[str, Any] = field(default_factory=dict)

    @property
    def label(self) -> str:
        if self.location:
            return f"{self.network}.{self.station}.{self.location}"
        return f"{self.network}.{self.station}"


@dataclass
class ScSDiffData:
    """Processed two-component data aligned on a reference phase."""

    time: np.ndarray
    r: np.ndarray
    t: np.ndarray
    meta: ScSDiffMeta
    processing: dict[str, Any] = field(default_factory=dict)

    def as_gui_dict(self) -> dict[str, Any]:
        """Return a dictionary compatible with the GUI plotting code."""
        return {
            "time": self.time,
            "R": self.r,
            "T": self.t,
            "metadata": {
                "station": self.meta.station_key,
                "evdp": self.meta.event.evdp,
                "evla": self.meta.event.evla,
                "evlo": self.meta.event.evlo,
                "gcarc": self.meta.gcarc,
                "az": self.meta.az,
                "baz": self.meta.baz,
                "stlo": self.meta.stlo,
                "stla": self.meta.stla,
                "phase_times": self.meta.phase_times,
            },
        }


@dataclass
class ScSDiffResult:
    """Manual S-ScS differential time-shift measurement result."""

    station_key: str
    s_window: tuple[float, float]
    scs_window: tuple[float, float]
    dt_r: float
    dt_t: float
    diff_dt: float
    cc_r: float
    cc_t: float
    dt_rt: float
    cc_rt: float
    accepted: bool = True
    note: str = ""
    meta: Optional[ScSDiffMeta] = None

    def to_export_row(self) -> dict[str, Any]:
        """Return a flat dictionary for CSV/TXT export."""
        row = {
            "station": self.station_key,
            "dt_r": self.dt_r,
            "dt_t": self.dt_t,
            "diff_dt": self.diff_dt,
            "cc_r": self.cc_r,
            "cc_t": self.cc_t,
            "dt_rt": self.dt_rt,
            "cc_rt": self.cc_rt,
            "accepted": self.accepted,
            "note": self.note,
        }
        if self.meta is not None:
            row.update(
                {
                    "stla": self.meta.stla,
                    "stlo": self.meta.stlo,
                    "evla": self.meta.event.evla,
                    "evlo": self.meta.event.evlo,
                    "evdp": self.meta.event.evdp,
                    "gcarc": self.meta.gcarc,
                    "az": self.meta.az,
                    "baz": self.meta.baz,
                }
            )
        return row
