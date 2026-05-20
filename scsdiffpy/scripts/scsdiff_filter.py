# -*- coding: utf-8 -*-
"""Re-filter ScSDiffPy event data without re-downloading waveforms."""

from __future__ import annotations

from argparse import ArgumentParser

from scsdiffpy.project import ScSDiffProject


def _none_if_negative(value: float) -> float | None:
    return None if value < 0 else value


def get_parser() -> ArgumentParser:
    parser = ArgumentParser(
        prog="scsdiff_filter",
        description="Rebuild ScSDiff_input.pkl from ScSDiff_raw_input.pkl using a new filter band.",
    )
    parser.add_argument("event_dir", help="Event directory created by scsdiff_auto.")
    parser.add_argument("--keys", default="", help="Comma-separated station keys/folders to re-filter. Default: all.")
    parser.add_argument("--fmin", default=0.01, type=float, help="High-pass/bandpass low corner in Hz. Use -1 to disable.")
    parser.add_argument("--fmax", default=1.0, type=float, help="Low-pass/bandpass high corner in Hz. Use -1 to disable.")
    parser.add_argument("--corners", default=2, type=int, help="ObsPy filter corners. Default: 2")
    parser.add_argument("--causal", action="store_true", help="Use causal filter instead of zerophase.")
    return parser


def main(argv=None):
    args = get_parser().parse_args(argv)
    project = ScSDiffProject(args.event_dir)
    keys = [x.strip() for x in args.keys.split(",") if x.strip()] or None
    count = project.apply_filter_all(
        fmin=_none_if_negative(args.fmin),
        fmax=_none_if_negative(args.fmax),
        corners=args.corners,
        zerophase=not args.causal,
        keys=keys,
    )
    print(f"Re-filtered {count} station datasets in {project.event_dir}")


if __name__ == "__main__":
    main()
