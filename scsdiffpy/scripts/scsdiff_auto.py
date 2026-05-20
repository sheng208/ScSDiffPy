# -*- coding: utf-8 -*-
"""Command-line auto downloader/preprocessor for ScSDiffPy."""

from __future__ import annotations

from argparse import ArgumentParser

from obspy import UTCDateTime

from scsdiffpy.classes import ScSDiffEvent
from scsdiffpy.download import run_auto
from scsdiffpy.io import load_stdb


def get_parser() -> ArgumentParser:
    parser = ArgumentParser(
        prog="scsdiff_auto",
        description="Download and preprocess one earthquake for many stdb stations.",
    )
    parser.add_argument("indb", help="Input stdb station database.")
    parser.add_argument("--keys", default="", help="Comma-separated station-key filter.")

    ev = parser.add_argument_group("Earthquake")
    ev.add_argument("--event-time", required=True, help="Origin time, e.g. 2020-01-01T12:34:56")
    ev.add_argument("--evla", required=True, type=float, help="Event latitude in degrees.")
    ev.add_argument("--evlo", required=True, type=float, help="Event longitude in degrees.")
    ev.add_argument("--evdp", required=True, type=float, help="Event depth in km.")
    ev.add_argument("--mag", default=None, type=float, help="Event magnitude.")
    ev.add_argument("--event-id", default=None, help="Optional event id/name.")

    data = parser.add_argument_group("Data source")
    data.add_argument("--server", default="EARTHSCOPE", help="FDSN server name or URL.")
    data.add_argument("--local-data", default=None, help="Path to local SDS archive. Overrides --server.")

    proc = parser.add_argument_group("Processing")
    proc.add_argument("--output", default="DATA", help="Output directory. Default: DATA")
    proc.add_argument("--sampling-rate", default=10.0, type=float, help="Output sampling rate in Hz.")
    proc.add_argument("--fmin", default=0.01, type=float, help="Initial bandpass low corner in Hz.")
    proc.add_argument("--fmax", default=1.0, type=float, help="Initial bandpass high corner in Hz.")
    proc.add_argument("--no-filter", action="store_true", help="Save only unfiltered response-corrected input as the active input.")
    proc.add_argument("--before", default=150.0, type=float, help="Seconds before reference S arrival.")
    proc.add_argument("--after", default=250.0, type=float, help="Seconds after reference S arrival.")
    proc.add_argument("--phase-ref", default="S", help="Reference phase for alignment. Default: S")
    proc.add_argument(
        "--phase-list",
        default="S,ScS,SKS,SKKS,SP,PS,SS,ScP,PcS,sS,pS",
        help="Comma-separated TauP phase list. Default: S,ScS,SKS,SKKS,SP,PS,SS,ScP,PcS,sS,pS",
    )
    proc.add_argument("--model", default="iasp91", help="TauP model. Default: iasp91")
    proc.add_argument("--no-remove-response", action="store_true", help="Do not remove instrument response during download.")
    proc.add_argument("--response-output", default="DISP", choices=["DISP", "VEL", "ACC"], help="Response-removal output unit. Default: VEL")
    proc.add_argument("--water-level", default=60.0, type=float, help="Water level for response removal. Default: 60")
    proc.add_argument("--overwrite", action="store_true", help="Overwrite existing station input files.")
    proc.add_argument("-V", "--verbose", action="store_true", help="Increase verbosity.")
    return parser


def main(argv=None):
    parser = get_parser()
    args = parser.parse_args(argv)

    db, stkeys = load_stdb(args.indb, keys=args.keys)
    event = ScSDiffEvent(
        time=UTCDateTime(args.event_time),
        evla=args.evla,
        evlo=args.evlo,
        evdp=args.evdp,
        mag=args.mag,
        event_id=args.event_id,
    )

    return run_auto(
        db=db,
        stkeys=stkeys,
        event=event,
        output=args.output,
        server=args.server,
        local_data=args.local_data,
        phase_ref=args.phase_ref,
        phase_list=[p.strip() for p in args.phase_list.split(",") if p.strip()],
        before=args.before,
        after=args.after,
        sampling_rate=args.sampling_rate,
        fmin=None if args.no_filter else args.fmin,
        fmax=None if args.no_filter else args.fmax,
        remove_response=not args.no_remove_response,
        response_output=args.response_output,
        water_level=args.water_level,
        overwrite=args.overwrite,
        verbose=args.verbose,
        model=args.model,
    )


if __name__ == "__main__":
    main()
