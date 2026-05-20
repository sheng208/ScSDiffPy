# -*- coding: utf-8 -*-
"""Event-directory project access for ScSDiffPy.

ScSDiffPy does not use JSON. The station database is loaded from stdb, while
station products and manual measurements are stored as pickle files under one
event directory.
"""

from __future__ import annotations

from pathlib import Path
from typing import Iterable

from .io import INPUT_FILE, RAW_INPUT_FILE, RESULT_FILE, load_pickle, save_pickle
from .process import filter_scsdiff_data


class ScSDiffProject:
    """A file-system project for one earthquake and many stations."""

    def __init__(self, event_dir: str | Path, db=None, stkeys: Iterable[str] | None = None):
        self.event_dir = Path(event_dir).expanduser().resolve()
        self.db = db
        self.stkeys = list(stkeys) if stkeys is not None else None

    def station_dir(self, stkey: str) -> Path:
        return self.event_dir / stkey

    def input_file(self, stkey: str) -> Path:
        return self.station_dir(stkey) / INPUT_FILE

    def raw_input_file(self, stkey: str) -> Path:
        return self.station_dir(stkey) / RAW_INPUT_FILE

    def result_file(self, stkey: str) -> Path:
        return self.station_dir(stkey) / RESULT_FILE

    def available_station_keys(self) -> list[str]:
        """Return station keys with a processed ScSDiff input file."""
        if not self.event_dir.exists():
            raise FileNotFoundError(f"Event directory not found: {self.event_dir}")

        keys = []
        candidates = self.stkeys if self.stkeys is not None else [p.name for p in self.event_dir.iterdir() if p.is_dir()]
        for stkey in candidates:
            if self.input_file(stkey).exists() or self.raw_input_file(stkey).exists():
                keys.append(stkey)
        return sorted(keys)

    def load_input(self, stkey: str):
        path = self.input_file(stkey)
        if path.exists():
            return load_pickle(path)
        return self.load_raw_input(stkey)

    def load_raw_input(self, stkey: str):
        path = self.raw_input_file(stkey)
        if not path.exists():
            raise FileNotFoundError(f"Raw ScSDiff input not found: {path}")
        return load_pickle(path)

    def apply_filter(
        self,
        stkey: str,
        fmin: float | None = 0.02,
        fmax: float | None = 0.5,
        corners: int = 2,
        zerophase: bool = True,
        save: bool = True,
    ):
        """Rebuild filtered input from raw response-removed data."""
        raw = self.load_raw_input(stkey)
        filtered = filter_scsdiff_data(raw, fmin=fmin, fmax=fmax, corners=corners, zerophase=zerophase)
        if save:
            save_pickle(filtered, self.input_file(stkey))
        return filtered

    def apply_filter_all(
        self,
        fmin: float | None = 0.01,
        fmax: float | None = 1.0,
        corners: int = 2,
        zerophase: bool = True,
        keys: Iterable[str] | None = None,
    ) -> int:
        """Apply one filter band to all available station raw inputs."""
        count = 0
        for stkey in keys or self.available_station_keys():
            if not self.raw_input_file(stkey).exists():
                continue
            self.apply_filter(stkey, fmin=fmin, fmax=fmax, corners=corners, zerophase=zerophase, save=True)
            count += 1
        return count

    def load_result(self, stkey: str):
        path = self.result_file(stkey)
        if not path.exists():
            return None
        return load_pickle(path)

    def save_result(self, stkey: str, result) -> None:
        save_pickle(result, self.result_file(stkey))

    def delete_result(self, stkey: str) -> None:
        path = self.result_file(stkey)
        if path.exists():
            path.unlink()

    def iter_results(self):
        """Yield ``(station_key, result)`` for all saved station results."""
        for path in sorted(self.event_dir.glob(f"*/{RESULT_FILE}")):
            yield path.parent.name, load_pickle(path)
