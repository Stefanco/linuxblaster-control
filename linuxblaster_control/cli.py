"""The command line.

    linuxblaster-control [--apply-last | --apply-profile FILE]
                         [--tray | --minimized] [--minimize-to-tray] [--no-tray] [--debug]
"""

import argparse
import os
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from pathlib import Path

from linuxblaster_control.profiles.paths import last_profile as remembered_profile


@dataclass(frozen=True)
class Options:
    apply_profile: Path | None  # applied once the G6 is connected (only what differs)
    start_hidden: bool  # start in the tray
    minimize_to_tray: bool  # minimising hides the window (X11 only)
    tray: bool  # show a tray icon
    debug: bool
    notes: tuple[str, ...]  # things to tell the user at start
    self_test: bool  # check the installation and exit (used by the package tests)


def parse_args(
    argv: list[str],
    last_profile: Callable[[], Path | None] = remembered_profile,
    environ: Mapping[str, str] = os.environ,
) -> Options:
    parser = argparse.ArgumentParser(prog="linuxblaster-control", description="Control the Sound BlasterX G6.")
    profile = parser.add_mutually_exclusive_group()
    profile.add_argument("--apply-last", action="store_true", help="apply the profile loaded or saved last")
    profile.add_argument("--apply-profile", type=Path, metavar="FILE", help="apply this profile")
    parser.add_argument("--tray", "--minimized", dest="start_hidden", action="store_true", help="start hidden in the tray")
    parser.add_argument("--minimize-to-tray", action="store_true", help="minimising hides the window in the tray (X11 only)")
    parser.add_argument("--no-tray", action="store_true", help="no tray icon; closing the window quits")
    parser.add_argument("--debug", action="store_true", help="detailed log, incl. device frames")
    # Hidden: for the package build scripts, not for users.
    parser.add_argument("--self-test", action="store_true", help=argparse.SUPPRESS)
    args = parser.parse_args(argv)
    if args.no_tray and (args.start_hidden or args.minimize_to_tray):
        parser.error("--no-tray can't be combined with --tray, --minimized or --minimize-to-tray")

    notes = []
    apply_profile = args.apply_profile
    if args.apply_last:
        apply_profile = last_profile()
        if apply_profile is None:
            notes.append("--apply-last: no profile has been loaded or saved yet, nothing to apply.")

    return Options(
        apply_profile=apply_profile,
        start_hidden=args.start_hidden,
        minimize_to_tray=args.minimize_to_tray,
        tray=not args.no_tray,
        debug=args.debug or environ.get("LINUXBLASTER_LOG", "").lower() == "debug",
        notes=tuple(notes),
        self_test=args.self_test,
    )
