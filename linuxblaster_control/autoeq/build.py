"""Build the bundled AutoEq database from a local AutoEq checkout.

Usage:
    python -m linuxblaster_control.autoeq.build CHECKOUT OUTPUT --source TEXT

Only results/INDEX.md and the FixedBandEQ.txt files are read, as data.
Nothing in the checkout is run.
"""

import argparse
import sys
from pathlib import Path

from linuxblaster_control.autoeq.database import Database, Entry, save
from linuxblaster_control.autoeq.fetch import INDEX_MAX_BYTES
from linuxblaster_control.autoeq.index import parse_index
from linuxblaster_control.autoeq.paths import UnsafeLink, fixed_band_eq_file, link_to_path
from linuxblaster_control.autoeq.profile import MAX_TEXT, ProfileError, parse_fixed_band_eq


def build(results_dir: Path) -> tuple[list[Entry], dict[str, int]]:
    stats = {"listed": 0, "built": 0, "invalid": 0, "missing": 0, "unsafe": 0}
    entries = []
    index_file = results_dir / "INDEX.md"
    if index_file.stat().st_size > INDEX_MAX_BYTES:
        raise ValueError(f"{index_file} is larger than {INDEX_MAX_BYTES} bytes")
    index_text = index_file.read_text(encoding="utf-8")
    for item in parse_index(index_text):
        stats["listed"] += 1
        try:
            path = link_to_path(item.link)
            profile_file = fixed_band_eq_file(results_dir, path)
        except UnsafeLink:
            stats["unsafe"] += 1
            continue
        if not profile_file.is_file():
            stats["missing"] += 1
            continue
        try:
            if profile_file.stat().st_size > MAX_TEXT:
                raise ProfileError("file is too large")
            profile = parse_fixed_band_eq(profile_file.read_text(encoding="utf-8"))
        except (ProfileError, UnicodeDecodeError):
            stats["invalid"] += 1
            continue
        entries.append(Entry(item.name, item.tester, item.rig, path, profile))
        stats["built"] += 1
    return entries, stats


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Build the bundled AutoEq database.")
    parser.add_argument("checkout", type=Path, help="AutoEq checkout (with results/INDEX.md)")
    parser.add_argument("output", type=Path, help="where to write autoeq_db.json.gz")
    parser.add_argument("--source", required=True, help='e.g. "jaakkopasanen/AutoEq@1a2b3c4 2026-11-27"')
    args = parser.parse_args(argv)

    entries, stats = build(args.checkout / "results")
    save(Database(entries, source=args.source), args.output)
    print(", ".join(f"{key} {value}" for key, value in stats.items()))
    return 0


if __name__ == "__main__":
    sys.exit(main())
