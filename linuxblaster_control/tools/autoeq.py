"""Search the bundled AutoEq database and show profiles fitted to the G6.

Usage (from anywhere; no device access, no network):
    python -m linuxblaster_control.tools.autoeq QUERY [--show]
"""

import argparse
import sys

from linuxblaster_control.autoeq.database import Database, Entry, load_bundled
from linuxblaster_control.autoeq.fit import fit_to_device
from linuxblaster_control.protocol.features import EQ_BAND_LABELS


def describe_entry(entry: Entry) -> list[str]:
    lines = [f"{entry.name} — {entry.label}"]
    if entry.profile is None:
        return lines + ["  (not downloaded yet)"]
    fitted = fit_to_device(entry.profile)
    bands = ", ".join(f"{label} {gain:g}" for label, gain in zip(EQ_BAND_LABELS, fitted.gains))
    lines.append(f"  preamp {fitted.preamp:g} dB; {bands}")
    lines.extend(f"  note: {note}" for note in fitted.notes)
    return lines


def run(database: Database, query: str, show: bool, limit: int = 10) -> list[str]:
    names = database.search(query, limit)
    if not show:
        return names
    lines = []
    for name in names:
        for entry in database.variants(name):
            lines.extend(describe_entry(entry))
    return lines


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Search the bundled AutoEq database.")
    parser.add_argument("query")
    parser.add_argument("--show", action="store_true", help="show the profiles fitted to the G6")
    args = parser.parse_args(argv)

    database = load_bundled()
    print(f"database: {len(database.entries)} entries ({database.source or 'not built'})")
    for line in run(database, args.query, args.show):
        print(line)
    return 0


if __name__ == "__main__":
    sys.exit(main())
