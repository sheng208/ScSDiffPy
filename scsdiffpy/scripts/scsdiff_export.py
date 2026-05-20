# -*- coding: utf-8 -*-
"""Export ScSDiffPy results."""

from __future__ import annotations

import csv
from argparse import ArgumentParser
from pathlib import Path

from obspy.taup import TauPyModel

from scsdiffpy.project import ScSDiffProject


def calc_scs_reflection(evdp: float, evla: float, evlo: float, stla: float, stlo: float):
    """Compute the ScS CMB reflection point using TauP pierce points."""
    model = TauPyModel(model="iasp91")
    arrivals = model.get_pierce_points_geo(
        source_depth_in_km=evdp,
        source_latitude_in_deg=evla,
        source_longitude_in_deg=evlo,
        receiver_latitude_in_deg=stla,
        receiver_longitude_in_deg=stlo,
        phase_list=["ScS"],
    )
    cmb_depth = 2889.0
    for arrival in arrivals:
        if arrival.name != "ScS":
            continue
        for point in arrival.pierce:
            if abs(point[3] - cmb_depth) < 1.0:
                return float(point[4]), float(point[5])
    return None, None


def export_csv(event_dir: str | Path, output: str | Path, cc_threshold: float = 0.0):
    project = ScSDiffProject(event_dir)
    rows = []
    for stkey, result in project.iter_results():
        if result.cc_r < cc_threshold or result.cc_t < cc_threshold:
            continue
        row = result.to_export_row()
        row["station"] = stkey
        if result.meta is not None:
            refl_lat, refl_lon = calc_scs_reflection(
                result.meta.event.evdp,
                result.meta.event.evla,
                result.meta.event.evlo,
                result.meta.stla,
                result.meta.stlo,
            )
            row["scs_refl_lat"] = refl_lat
            row["scs_refl_lon"] = refl_lon
        rows.append(row)

    if not rows:
        print("No results to export.")
        return

    output = Path(output)
    output.parent.mkdir(parents=True, exist_ok=True)
    fieldnames = list(rows[0].keys())
    with output.open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)
    print(f"Exported {len(rows)} rows to {output}")


def export_reflection_txt(event_dir: str | Path, output: str | Path, cc_threshold: float = 0.0):
    project = ScSDiffProject(event_dir)
    count = 0
    output = Path(output)
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("w") as f:
        for stkey, result in project.iter_results():
            if result.meta is None:
                continue
            if result.cc_r < cc_threshold or result.cc_t < cc_threshold:
                continue
            refl_lat, refl_lon = calc_scs_reflection(
                result.meta.event.evdp,
                result.meta.event.evla,
                result.meta.event.evlo,
                result.meta.stla,
                result.meta.stlo,
            )
            if refl_lat is None or refl_lon is None:
                continue
            f.write(f"{refl_lon:.3f} {refl_lat:.3f} {result.diff_dt:.3f} {stkey}\n")
            count += 1
    print(f"Exported {count} reflection rows to {output}")


def get_parser() -> ArgumentParser:
    parser = ArgumentParser(prog="scsdiff_export", description="Export ScSDiffPy results.")
    parser.add_argument("event_dir", help="Event directory created by scsdiff_auto.")
    parser.add_argument("--output", default="ScSDiff_results.csv", help="Output filename.")
    parser.add_argument("--cc-threshold", default=0.0, type=float, help="Minimum cc for both R and T results.")
    parser.add_argument(
        "--reflection-txt",
        action="store_true",
        help="Write lon lat diff_dt station text file for ScS reflection points.",
    )
    return parser


def main(argv=None):
    args = get_parser().parse_args(argv)
    if args.reflection_txt:
        export_reflection_txt(args.event_dir, args.output, cc_threshold=args.cc_threshold)
    else:
        export_csv(args.event_dir, args.output, cc_threshold=args.cc_threshold)


if __name__ == "__main__":
    main()
