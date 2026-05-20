# -*- coding: utf-8 -*-
"""File and stdb helpers for ScSDiffPy."""

from __future__ import annotations

import pickle
from pathlib import Path
from typing import Iterable

from obspy import UTCDateTime

EVENT_FILE = "Event_data.pkl"
STATION_FILE = "Station_data.pkl"
META_FILE = "Meta_data.pkl"
RAW_RT_FILE = "RT_raw.pkl"
RT_FILE = "RT_data.pkl"
RAW_INPUT_FILE = "ScSDiff_raw_input.pkl"
INPUT_FILE = "ScSDiff_input.pkl"
RESULT_FILE = "ScSDiff_result.pkl"


def event_key(time: UTCDateTime, prefix: str = "EVENT") -> str:
    """Return a safe event directory key from an ObsPy UTCDateTime."""
    return f"{prefix}_{time.strftime('%Y%m%d_%H%M%S')}"


def save_pickle(obj, filename: str | Path) -> None:
    """Save an object to pickle, creating parent folders if needed."""
    path = Path(filename)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("wb") as f:
        pickle.dump(obj, f, protocol=pickle.HIGHEST_PROTOCOL)


def load_pickle(filename: str | Path):
    """Load an object from pickle."""
    with Path(filename).open("rb") as f:
        return pickle.load(f)


def load_stdb(indb: str, keys: Iterable[str] | str | None = None):
    """Load an stdb database with compatibility for old and new stdb versions."""
    import stdb

    stkeys = []
    if isinstance(keys, str) and keys:
        stkeys = [x.strip() for x in keys.split(",") if x.strip()]
    elif keys:
        stkeys = list(keys)

    try:
        db, selected = stdb.io.load_db(fname=indb, keys=stkeys)
        return db, list(selected)
    except Exception:
        db = stdb.io.load_db(fname=indb)
        allkeys = sorted(db.keys())
        if stkeys:
            selected = []
            for skey in stkeys:
                selected.extend([k for k in allkeys if skey in k])
        else:
            selected = allkeys
        return db, list(selected)


def station_locations(sta) -> list[str]:
    """Return station locations as a normalized list of strings."""
    loc = getattr(sta, "location", [""])
    if loc is None:
        return [""]
    if isinstance(loc, str):
        return [loc]
    return list(loc)


def clean_location(location: str | None) -> str:
    """Normalize stdb location strings for ObsPy requests and labels."""
    if location in (None, "--"):
        return ""
    return str(location)


def station_label(stkey: str, sta, location: str | None = None) -> str:
    """Return a stable station key used for output folders."""
    if stkey:
        base = stkey
    else:
        base = f"{getattr(sta, 'network', '')}.{getattr(sta, 'station', '')}"
    loc = clean_location(location)
    if loc and loc not in base.split("."):
        return f"{base}.{loc}"
    return base
