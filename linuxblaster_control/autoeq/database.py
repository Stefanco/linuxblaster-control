"""The AutoEq database: bundled profiles, plus entries from a newer index.

File format (gzip-compressed JSON, written by build.py):
    {"source": "jaakkopasanen/AutoEq@<commit> <date>",
     "entries": [{"name": "...", "tester": "...", "rig": "..." or null,
                  "path": ["tester", "rig folder", "name"],
                  "preamp": -7.5, "gains": [10 numbers]}]}
"""

import gzip
import json
import math
from dataclasses import dataclass, replace
from importlib import resources
from pathlib import Path

from linuxblaster_control.autoeq.index import IndexEntry
from linuxblaster_control.autoeq.paths import UnsafeLink, check_segments, link_to_path
from linuxblaster_control.autoeq.profile import BAND_FREQUENCIES, MAX_ABS_DB, EqProfile
from linuxblaster_control.autoeq.search import prepare, search_prepared

BUNDLED_FILE = "autoeq_db.json.gz"


class DatabaseError(ValueError):
    """A database file that is not in the expected format."""


@dataclass(frozen=True)
class Entry:
    name: str
    tester: str
    rig: str | None
    path: tuple[str, ...]  # checked path segments below AutoEq's results folder
    profile: EqProfile | None  # None: listed in a newer index, not downloaded yet

    @property
    def label(self) -> str:
        return f"{self.tester} on {self.rig}" if self.rig else self.tester


class Database:
    def __init__(self, entries: list[Entry], source: str = ""):
        self.entries = list(entries)
        self.source = source
        self._position = {entry.path: number for number, entry in enumerate(self.entries)}
        # Names are normalized once here, not on every keystroke.
        self._prepared = {entry.name: prepare(entry.name) for entry in self.entries}

    def names(self) -> list[str]:
        return sorted({entry.name for entry in self.entries})

    def variants(self, name: str) -> list[Entry]:
        return [entry for entry in self.entries if entry.name == name]

    def search(self, query: str, limit: int = 50) -> list[str]:
        return search_prepared(self._prepared.values(), query, limit)

    def add_index(self, index_entries: list[IndexEntry]) -> int:
        """Add entries we don't know yet (without a profile). Returns how many."""
        added = 0
        for item in index_entries:
            try:
                path = link_to_path(item.link)
            except UnsafeLink:
                continue  # never follow a link that could leave the results folder
            if path in self._position:
                continue
            self._position[path] = len(self.entries)
            self.entries.append(Entry(item.name, item.tester, item.rig, path, None))
            self._prepared.setdefault(item.name, prepare(item.name))
            added += 1
        return added

    def with_profile(self, entry: Entry, profile: EqProfile) -> Entry:
        """Store a downloaded profile for `entry`; returns the updated entry.

        `entry` may be an old copy (a double click): entries are found by path,
        and a profile that is already stored is kept.
        """
        number = self._position[entry.path]
        stored = self.entries[number]
        if stored.profile is not None:
            return stored
        self.entries[number] = replace(stored, profile=profile)
        return self.entries[number]


def save(database: Database, path: Path) -> None:
    entries = [
        {
            "name": entry.name,
            "tester": entry.tester,
            "rig": entry.rig,
            "path": list(entry.path),
            "preamp": entry.profile.preamp,
            "gains": list(entry.profile.gains),
        }
        for entry in database.entries
        if entry.profile is not None
    ]
    data = json.dumps({"source": database.source, "entries": entries}, separators=(",", ":"))
    Path(path).write_bytes(gzip.compress(data.encode("utf-8")))


def load(path: Path) -> Database:
    try:
        data = json.loads(gzip.decompress(Path(path).read_bytes()))
        return Database([_entry(item) for item in data["entries"]], source=str(data.get("source", "")))
    except (OSError, ValueError, KeyError, TypeError) as error:
        raise DatabaseError(f"{path}: {error}") from error


def load_bundled() -> Database:
    """The database shipped with the app; empty if it hasn't been built."""
    bundled = resources.files("linuxblaster_control.autoeq") / "data" / BUNDLED_FILE
    if not bundled.is_file():
        return Database([])
    with resources.as_file(bundled) as path:
        return load(path)


def _entry(item: dict) -> Entry:
    for key in ("name", "tester"):
        if not isinstance(item[key], str):
            raise DatabaseError(f"{key} is not text")
    rig = item["rig"]
    if rig is not None and not isinstance(rig, str):
        raise DatabaseError("rig is not text")
    if not isinstance(item["path"], list) or not isinstance(item["gains"], list):
        raise DatabaseError("path and gains must be lists")
    path = tuple(item["path"])
    if not all(isinstance(segment, str) for segment in path):
        raise DatabaseError("path is not text")
    try:
        check_segments(path)
    except UnsafeLink as error:
        raise DatabaseError(str(error)) from error
    gains = tuple(_decibels(value) for value in item["gains"])
    if len(gains) != len(BAND_FREQUENCIES):
        raise DatabaseError(f"expected {len(BAND_FREQUENCIES)} gains, got {len(gains)}")
    return Entry(item["name"], item["tester"], rig, path, EqProfile(_decibels(item["preamp"]), gains))


def _decibels(value) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise DatabaseError(f"{value!r} is not a number")
    if not math.isfinite(value) or abs(value) > MAX_ABS_DB:
        raise DatabaseError(f"{value} dB is out of range")
    return float(value)
