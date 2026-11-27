import gzip
import json

import pytest

from linuxblaster_control.autoeq.database import Database, DatabaseError, Entry, load, load_bundled, save
from linuxblaster_control.autoeq.index import IndexEntry
from linuxblaster_control.autoeq.profile import EqProfile

PROFILE = EqProfile(-7.5, (6.9, 3.3, -1.1, -1.6, 0.6, -0.8, 0.1, -1.0, 3.9, -6.5))
HD600_ORATORY = Entry("Sennheiser HD 600", "oratory1990", None, ("oratory1990", "over-ear", "Sennheiser HD 600"), PROFILE)
HD600_CRINACLE = Entry(
    "Sennheiser HD 600", "crinacle", "GRAS 43AG-7", ("crinacle", "GRAS 43AG-7 over-ear", "Sennheiser HD 600"), PROFILE
)


def test_label():
    assert HD600_ORATORY.label == "oratory1990"
    assert HD600_CRINACLE.label == "crinacle on GRAS 43AG-7"


def test_names_variants_and_search():
    database = Database([HD600_ORATORY, HD600_CRINACLE])
    assert database.names() == ["Sennheiser HD 600"]
    assert database.variants("Sennheiser HD 600") == [HD600_ORATORY, HD600_CRINACLE]
    assert database.search("hd600") == ["Sennheiser HD 600"]


def test_save_and_load_round_trip(tmp_path):
    path = tmp_path / "db.json.gz"
    save(Database([HD600_ORATORY], source="test"), path)
    loaded = load(path)
    assert loaded.entries == [HD600_ORATORY]
    assert loaded.source == "test"


def test_entries_without_a_profile_are_not_saved(tmp_path):
    path = tmp_path / "db.json.gz"
    unloaded = Entry("New", "t", None, ("t", "x", "New"), None)
    save(Database([HD600_ORATORY, unloaded]), path)
    assert load(path).entries == [HD600_ORATORY]


@pytest.mark.parametrize(
    "bad_entry",
    [
        {"name": "x", "tester": "t", "rig": None, "path": ["t", "..", "x"], "preamp": 0, "gains": [0] * 10},
        {"name": "x", "tester": "t", "rig": None, "path": ["t", "x"], "preamp": 0, "gains": [0] * 9},
        {"name": "x", "tester": "t", "rig": None, "path": ["t", "x"], "preamp": "loud", "gains": [0] * 10},
        {"name": "x", "tester": "t", "rig": None, "path": ["t", "x"], "preamp": 0, "gains": [99] + [0] * 9},
        {"name": "x", "tester": "t", "rig": None, "path": "t/x", "preamp": 0, "gains": [0] * 10},
        {"name": "x", "tester": "t", "rig": None, "path": ["t", "x"], "preamp": 0, "gains": "0123456789"},
        {"name": 5, "tester": "t", "rig": None, "path": ["t", "x"], "preamp": 0, "gains": [0] * 10},
    ],
)
def test_bad_files_are_refused(tmp_path, bad_entry):
    path = tmp_path / "db.json.gz"
    path.write_bytes(gzip.compress(json.dumps({"source": "", "entries": [bad_entry]}).encode()))
    with pytest.raises(DatabaseError):
        load(path)


def test_add_index_adds_new_entries_only():
    database = Database([HD600_ORATORY])
    added = database.add_index(
        [
            IndexEntry("Sennheiser HD 600", "oratory1990", None, "./oratory1990/over-ear/Sennheiser%20HD%20600"),
            IndexEntry("Brand New", "t", "R", "./t/r/Brand%20New"),
            IndexEntry("Evil", "t", None, "./../../etc"),
        ]
    )
    assert added == 1
    new = database.variants("Brand New")[0]
    assert new.profile is None
    assert new.path == ("t", "r", "Brand New")


def test_with_profile_replaces_the_entry():
    unloaded = Entry("New", "t", None, ("t", "x", "New"), None)
    database = Database([unloaded])
    loaded = database.with_profile(unloaded, PROFILE)
    assert loaded.profile == PROFILE
    assert database.variants("New") == [loaded]


def test_with_profile_twice_with_the_same_old_entry():
    unloaded = Entry("New", "t", None, ("t", "x", "New"), None)
    database = Database([unloaded])
    first = database.with_profile(unloaded, PROFILE)
    second = database.with_profile(unloaded, EqProfile(0.0, (1.0,) * 10))  # double click
    assert second == first
    assert database.entries == [first]


def test_search_finds_names_added_by_an_index():
    database = Database([HD600_ORATORY])
    database.add_index([IndexEntry("Brand New", "t", "R", "./t/r/Brand%20New")])
    assert database.search("brandnew") == ["Brand New"]


def test_load_bundled_works_without_a_bundled_file():
    assert isinstance(load_bundled(), Database)
