# -*- coding: utf-8 -*-
"""Command-line manual GUI for ScSDiffPy."""

from __future__ import annotations

import sys
from argparse import ArgumentParser

from PyQt5.QtWidgets import QApplication

from scsdiffpy.gui import ScSDiffGUI
from scsdiffpy.io import load_stdb


def get_parser() -> ArgumentParser:
    parser = ArgumentParser(
        prog="scsdiff_manual",
        description="Open an ScSDiffPy event directory and manually measure S-ScS differential shifts.",
    )
    parser.add_argument("indb", help="Input stdb station database.")
    parser.add_argument("event_dir", help="Event directory created by scsdiff_auto.")
    parser.add_argument("--keys", default="", help="Comma-separated station-key filter.")
    return parser


def main(argv=None):
    parser = get_parser()
    args = parser.parse_args(argv)

    db, stkeys = load_stdb(args.indb, keys=args.keys)
    app = QApplication(sys.argv[:1])
    window = ScSDiffGUI(event_dir=args.event_dir, db=db, stkeys=stkeys)
    window.show()
    return app.exec_()


if __name__ == "__main__":
    raise SystemExit(main())
