# -*- coding: utf-8 -*-
"""Auto download and preprocessing workflow for ScSDiffPy.

This module keeps the ScSDiffPy one-event/many-station workflow, but the
waveform download and sanity checks follow the RotCorrPy-style ``download_data``
logic: request waveforms, optionally remove response, align start times,
resample, trim, check lengths, then rotate to R/T and save ScSDiffPy inputs.
"""

from __future__ import annotations

import copy
import math
import warnings
from pathlib import Path
from typing import Iterable

import numpy as np
from obspy import Stream, UTCDateTime
from obspy.clients.fdsn import Client as FDSNClient
from obspy.clients.filesystem.sds import Client as SDSClient
from obspy.geodetics import kilometer2degrees
from obspy.geodetics.base import gps2dist_azimuth
from obspy.signal.rotate import rotate2zne
from obspy.taup import TauPyModel

from .classes import ScSDiffData, ScSDiffEvent, ScSDiffMeta
from .io import (
    EVENT_FILE,
    INPUT_FILE,
    META_FILE,
    RAW_INPUT_FILE,
    RAW_RT_FILE,
    RT_FILE,
    STATION_FILE,
    clean_location,
    event_key,
    save_pickle,
    station_label,
    station_locations,
)
from .process import filter_scsdiff_data


def floor_decimal(n: float, decimals: int = 0) -> float:
    """Floor a number to a fixed number of decimal places."""
    multiplier = 10**decimals
    return math.floor(n * multiplier) / multiplier


def traceshift(trace, tt: float):
    """Shift a trace in time using the Fourier shift theorem."""
    nt = trace.stats.npts
    dt = trace.stats.delta
    freq = np.fft.fftfreq(nt, d=dt)

    ftrace = np.fft.fft(trace.data)
    ftrace *= np.exp(-2.0 * np.pi * 1j * freq * tt)

    rtrace = trace.copy()
    rtrace.data = np.real(np.fft.ifft(ftrace))
    rtrace.stats.starttime -= tt
    return rtrace


def _get_client(server: str | None = None, local_data: str | None = None):
    """Return either an FDSN client or an SDS filesystem client."""
    if local_data:
        return SDSClient(str(Path(local_data).expanduser()))
    return FDSNClient(server or "EARTHSCOPE")


def _request_waveforms(
    client,
    sta,
    start: UTCDateTime,
    end: UTCDateTime,
    location: str | None = None,
):
    """Request waveform data for one station/location.

    The old ``attach_response`` keyword is intentionally not used because ObsPy
    marks it as deprecated. Response metadata, when needed, are requested
    separately by ``_request_inventory``.
    """
    loc = clean_location(location)
    channel = getattr(sta, "channel", "BH").upper() + "?"
    return client.get_waveforms(
        network=sta.network,
        station=sta.station,
        location=loc,
        channel=channel,
        starttime=start,
        endtime=end + 1.0,  # extra second, then trim exactly later
    )


def _request_inventory(
    client,
    sta,
    start: UTCDateTime,
    end: UTCDateTime,
    location: str | None = None,
):
    """Request response metadata for an FDSN waveform request."""
    if not isinstance(client, FDSNClient):
        return None

    loc = clean_location(location)
    channel = getattr(sta, "channel", "BH").upper() + "?"
    return client.get_stations(
        network=sta.network,
        station=sta.station,
        location=loc,
        channel=channel,
        starttime=start,
        endtime=end,
        level="response",
    )


def download_data(
    client=None,
    sta=None,
    start: UTCDateTime = UTCDateTime(),
    end: UTCDateTime = UTCDateTime(),
    new_sr: float = 0.0,
    verbose: bool = False,
    remove_response: bool = False,
    zcomp: str = "Z",
    location: str | None = None,
    response_output: str = "DISP",
    water_level: float = 60.0,
    pre_filt: tuple[float, float, float, float] | None = None,
):
    """Build a clean waveform stream for one station/location.

    Returns
    -------
    err : bool
        ``False`` means success; ``True`` means this station/location should be
        skipped.
    st : :class:`obspy.Stream` or ``None``
        Cleaned waveform stream.
    """
    if client is None:
        raise ValueError("client must be provided")
    if sta is None:
        raise ValueError("sta must be provided")

    loc = clean_location(location)
    loc_print = loc if loc else "--"
    cha = getattr(sta, "channel", "BH").upper() + "?"

    print(
        "*     {0:s}.{1:2s}?.{2:2s} - Checking waveforms".format(
            sta.station, getattr(sta, "channel", "BH").upper(), loc_print
        )
    )

    try:
        st = _request_waveforms(client, sta, start, end, location=loc)
    except Exception as exc:
        if verbose:
            print("* Met exception:")
            print("* " + exc.__repr__())
        return True, None

    if st is None or len(st) < 3:
        print("* Error retrieving waveforms")
        print("**************************************************")
        return True, None

    print("*                  - Data Downloaded")

    # Remove instrument response during the auto stage. For FDSN clients, use a
    # separately requested Inventory instead of deprecated attach_response=True.
    if remove_response:
        inventory = None
        try:
            inventory = _request_inventory(client, sta, start, end, location=loc)
        except Exception as exc:
            if verbose:
                print("* Cannot request response inventory:")
                print("* " + exc.__repr__())

        try:
            if inventory is not None:
                st.remove_response(
                    inventory=inventory,
                    output=response_output,
                    water_level=water_level,
                    pre_filt=pre_filt,
                )
            else:
                # This supports streams that already contain response metadata.
                st.remove_response(
                    output=response_output,
                    water_level=water_level,
                    pre_filt=pre_filt,
                )
            if verbose:
                print("*")
                print("* Restituted stream to true ground motion.")
                print("*")
        except Exception as exc:
            print("*")
            print("* Cannot remove response, moving on with uncorrected data.")
            if verbose:
                print("* " + exc.__repr__())
            print("*")

    # Detrend and taper before time alignment/resampling.
    try:
        st.detrend("demean").detrend("linear").taper(
            max_percentage=0.05, max_length=5.0
        )
    except Exception as exc:
        print("* Unable to detrend/taper")
        if verbose:
            print("* " + exc.__repr__())
        print("* -> Skipping")
        print("**************************************************")
        return True, None

    # Force all start times to match the requested start.
    if not np.all([tr.stats.starttime == start for tr in st]):
        if verbose:
            print("* Start times are not all equal to requested start:")
            for tr in st:
                print(
                    "*   "
                    + tr.stats.channel
                    + " "
                    + str(tr.stats.starttime)
                    + " "
                    + str(tr.stats.endtime)
                )
            print("*   True start: " + str(start))
            print("*   -> Shifting traces to true start")
        delay = [tr.stats.starttime - start for tr in st]
        st = Stream(traces=[traceshift(tr, dt) for tr, dt in zip(st, delay)])

    # Handle non-integer sampling rates first, following RotCorrPy's logic.
    sr = st[0].stats.sampling_rate
    sr_round = float(floor_decimal(sr, 0))
    if sr != sr_round:
        if verbose:
            print("* Sampling rate is not an integer value: ", sr)
            print("* -> Resampling to integer sampling rate: ", sr_round)
        st.resample(sr_round, no_filter=False)

    # Then optionally resample to the target sampling rate requested by ScSDiffPy.
    if new_sr and abs(st[0].stats.sampling_rate - float(new_sr)) > 1.0e-6:
        if verbose:
            print(
                "* Resampling from "
                + str(st[0].stats.sampling_rate)
                + " Hz to "
                + str(new_sr)
                + " Hz"
            )
        st.filter("lowpass", freq=0.5 * float(new_sr), corners=2, zerophase=True)
        st.resample(float(new_sr), no_filter=True)

    # Trim exactly to the requested window.
    try:
        st.trim(start, end)
    except Exception as exc:
        print("* Unable to trim")
        if verbose:
            print("* " + exc.__repr__())
        print("* -> Skipping")
        print("**************************************************")
        return True, None

    # Check final component lengths.
    if not np.allclose([tr.stats.npts for tr in st[1:]], st[0].stats.npts):
        print("* Lengths are incompatible: ")
        for tr in st:
            print("*     " + tr.stats.channel + " " + str(tr.stats.npts))
        print("* -> Skipping")
        print("**************************************************")
        return True, None

    sr = st[0].stats.sampling_rate
    if not np.allclose([st[0].stats.npts], int((end - start) * sr), atol=1):
        print("* Length is too short: ")
        print(
            "*    "
            + str(st[0].stats.npts)
            + " ~= "
            + str(int((end - start) * sr))
        )
        print("* -> Skipping")
        print("**************************************************")
        return True, None

    print("* Waveforms Retrieved...")
    return False, st


def _select_zne(stream: Stream, sta=None, zcomp: str = "Z"):
    """Return Z, N, E traces from a stream.

    If N/E are not present but 1/2/Z are available, use the station azimuth
    correction from StDb to rotate 1/2/Z into Z/N/E, following the RotCorrPy
    approach.
    """
    tr_z = stream.select(component="Z")
    tr_n = stream.select(component="N")
    tr_e = stream.select(component="E")
    if len(tr_z) and len(tr_n) and len(tr_e):
        return tr_z[0].copy(), tr_n[0].copy(), tr_e[0].copy()

    # Try Z12 data.
    tr_z = stream.select(component=zcomp)
    tr_1 = stream.select(component="1")
    tr_2 = stream.select(component="2")
    if len(tr_z) and len(tr_1) and len(tr_2):
        if sta is None or not hasattr(sta, "azcorr"):
            raise ValueError(
                "Found 1/2/Z components, but station azcorr is unavailable; "
                "cannot rotate 1/2 to N/E."
            )

        azim = float(sta.azcorr)
        z_data, n_data, e_data = rotate2zne(
            tr_z[0].data,
            0.0,
            -90.0,
            tr_1[0].data,
            azim,
            0.0,
            tr_2[0].data,
            azim + 90.0,
            0.0,
        )

        out_z = tr_z[0].copy()
        out_n = tr_1[0].copy()
        out_e = tr_2[0].copy()
        out_z.data = z_data
        out_n.data = n_data
        out_e.data = e_data
        out_z.stats.channel = out_z.stats.channel[:-1] + "Z"
        out_n.stats.channel = out_n.stats.channel[:-1] + "N"
        out_e.stats.channel = out_e.stats.channel[:-1] + "E"
        return out_z, out_n, out_e

    available = sorted({tr.stats.channel[-1].upper() for tr in stream})
    raise ValueError(
        "Cannot find complete Z/N/E or Z/1/2 components. "
        f"Available component suffixes: {available}"
    )


def _rotate_to_rt(stream: Stream, baz: float, sta=None, zcomp: str = "Z") -> Stream:
    """Rotate horizontal components to R/T."""
    tr_z, tr_n, tr_e = _select_zne(stream, sta=sta, zcomp=zcomp)
    rt = Stream(traces=[tr_n, tr_e])
    rt.rotate("NE->RT", back_azimuth=baz)
    tr_r = rt.select(component="R")[0]
    tr_t = rt.select(component="T")[0]
    return Stream(traces=[tr_z, tr_r, tr_t])


def _phase_times(
    model: TauPyModel,
    event: ScSDiffEvent,
    gcarc: float,
    phase_list: list[str],
):
    arrivals = model.get_travel_times(
        source_depth_in_km=event.evdp,
        distance_in_degree=gcarc,
        phase_list=phase_list,
    )
    out = {}
    for arr in arrivals:
        if arr.name not in out:
            out[arr.name] = float(arr.time)
    return out


def _data_from_rt(
    rt: Stream,
    before: float,
    meta: ScSDiffMeta,
    processing: dict,
) -> ScSDiffData:
    tr_r = rt.select(component="R")[0]
    tr_t = rt.select(component="T")[0]
    time = tr_r.times() - before
    return ScSDiffData(
        time=np.asarray(time, dtype=np.float64),
        r=np.asarray(tr_r.data, dtype=np.float64).copy(),
        t=np.asarray(tr_t.data, dtype=np.float64).copy(),
        meta=meta,
        processing=processing,
    )


def process_station(
    client,
    sta,
    stkey: str,
    event: ScSDiffEvent,
    event_dir: Path,
    taup_model: TauPyModel,
    phase_ref: str = "S",
    phase_list: Iterable[str] = (
        "S",
        "ScS",
        "SKS",
        "SKKS",
        "SP",
        "PS",
        "SS",
        "ScP",
        "PcS",
        "sS",
        "pS",
    ),
    before: float = 150.0,
    after: float = 250.0,
    sampling_rate: float = 10.0,
    fmin: float | None = 0.01,
    fmax: float | None = 1.0,
    remove_response: bool = True,
    response_output: str = "DISP",
    water_level: float = 60.0,
    pre_filt: tuple[float, float, float, float] | None = None,
    overwrite: bool = False,
    verbose: bool = False,
    zcomp: str = "Z",
) -> bool:
    """Download/process one station and save ScSDiff input files."""
    epi_dist_m, az, baz = gps2dist_azimuth(
        event.evla, event.evlo, sta.latitude, sta.longitude
    )
    epi_dist_km = epi_dist_m / 1000.0
    gcarc = kilometer2degrees(epi_dist_km)

    phases = list(phase_list)
    phase_abs = _phase_times(taup_model, event, gcarc, phases)
    if phase_ref not in phase_abs:
        if verbose:
            print(f"* {stkey}: no {phase_ref} arrival, skipping")
        return False

    ref_time = phase_abs[phase_ref]
    request_start = event.time + ref_time - before
    request_end = event.time + ref_time + after
    rel_phase_times = {name: t - ref_time for name, t in phase_abs.items()}

    for loc in station_locations(sta):
        loc_clean = clean_location(loc)
        out_key = station_label(stkey, sta, loc_clean)
        out_dir = event_dir / out_key
        input_path = out_dir / INPUT_FILE
        raw_input_path = out_dir / RAW_INPUT_FILE

        if input_path.exists() and raw_input_path.exists() and not overwrite:
            if verbose:
                print(f"* {out_key}: existing input, skipping")
            return True

        err, base = download_data(
            client=client,
            sta=sta,
            start=request_start,
            end=request_end,
            new_sr=sampling_rate,
            verbose=verbose,
            remove_response=remove_response,
            zcomp=zcomp,
            location=loc_clean,
            response_output=response_output,
            water_level=water_level,
            pre_filt=pre_filt,
        )
        if err or base is None:
            continue

        try:
            rt_raw = _rotate_to_rt(base, baz=baz, sta=sta, zcomp=zcomp)

            meta = ScSDiffMeta(
                event=event,
                station_key=out_key,
                network=sta.network,
                station=sta.station,
                location=loc_clean,
                stla=float(sta.latitude),
                stlo=float(sta.longitude),
                stel=getattr(sta, "elevation", None),
                gcarc=float(gcarc),
                epi_dist_km=float(epi_dist_km),
                az=float(az),
                baz=float(baz),
                phase_times=rel_phase_times,
                phase_ref=phase_ref,
                sampling_rate=float(rt_raw.select(component="R")[0].stats.sampling_rate),
                extra={
                    "remove_response": bool(remove_response),
                    "response_output": response_output,
                    "water_level": water_level,
                    "pre_filt": pre_filt,
                    "before": before,
                    "after": after,
                },
            )

            raw_data = _data_from_rt(
                rt_raw,
                before=before,
                meta=meta,
                processing={
                    "response_removed": bool(remove_response),
                    "response_output": response_output,
                    "sampling_rate": sampling_rate,
                    "filtered": False,
                },
            )

            if fmin is None and fmax is None:
                filtered_data = raw_data
                rt_filtered = rt_raw
            else:
                filtered_data = filter_scsdiff_data(raw_data, fmin=fmin, fmax=fmax)
                rt_filtered = rt_raw.copy()
                rt_filtered.select(component="R")[0].data = filtered_data.r.copy()
                rt_filtered.select(component="T")[0].data = filtered_data.t.copy()

            save_pickle(sta, out_dir / STATION_FILE)
            save_pickle(meta, out_dir / META_FILE)
            save_pickle(rt_raw, out_dir / RAW_RT_FILE)
            save_pickle(raw_data, raw_input_path)
            save_pickle(rt_filtered, out_dir / RT_FILE)
            save_pickle(filtered_data, input_path)

            if verbose:
                band = "unfiltered" if fmin is None and fmax is None else f"{fmin}-{fmax} Hz"
                print(f"* {out_key}: saved response-corrected raw input and {band} input")
            return True

        except Exception as exc:
            if verbose:
                print(f"* {out_key}: failed after download: {exc}")
            continue

    return False


def run_auto(
    db,
    stkeys: Iterable[str],
    event: ScSDiffEvent,
    output: str | Path = "DATA",
    server: str | None = "EARTHSCOPE",
    local_data: str | None = None,
    **kwargs,
) -> Path:
    """Run the one-event, many-station auto preprocessing workflow."""
    output = Path(output).expanduser().resolve()
    out_event_dir = output / event_key(event.time)
    out_event_dir.mkdir(parents=True, exist_ok=True)
    save_pickle(event, out_event_dir / EVENT_FILE)

    client = _get_client(server=server, local_data=local_data)
    taup_model = TauPyModel(model=kwargs.pop("model", "iasp91"))

    saved = 0
    for stkey in stkeys:
        sta = db[stkey]
        ok = process_station(
            client=client,
            sta=sta,
            stkey=stkey,
            event=event,
            event_dir=out_event_dir,
            taup_model=taup_model,
            **kwargs,
        )
        saved += int(ok)

    print(f"Saved {saved} station datasets in: {out_event_dir}")
    return out_event_dir
