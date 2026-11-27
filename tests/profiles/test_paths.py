from pathlib import Path

from linuxblaster_control.profiles.paths import data_dir, last_profile, profiles_dir, remember_last_profile


def test_xdg_data_home(monkeypatch, tmp_path):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    assert data_dir() == tmp_path / "linuxblaster"
    assert profiles_dir() == tmp_path / "linuxblaster" / "profiles"


def test_relative_xdg_data_home_is_ignored(monkeypatch, tmp_path):
    monkeypatch.setenv("XDG_DATA_HOME", "relative/path")
    monkeypatch.setenv("HOME", str(tmp_path))
    assert data_dir() == tmp_path / ".local" / "share" / "linuxblaster"


def test_last_profile_round_trip(monkeypatch, tmp_path):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    assert last_profile() is None
    profile = tmp_path / "x.json"
    profile.write_text("{}")
    remember_last_profile(profile)
    assert last_profile() == profile.resolve()


def test_last_profile_ignores_garbage(monkeypatch, tmp_path):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    (tmp_path / "linuxblaster").mkdir()
    (tmp_path / "linuxblaster" / "last_profile").write_text("  \n")
    assert last_profile() is None


def test_last_profile_must_be_an_existing_absolute_file(monkeypatch, tmp_path):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    (tmp_path / "linuxblaster").mkdir()
    marker = tmp_path / "linuxblaster" / "last_profile"
    marker.write_text(str(tmp_path / "gone.json"))
    assert last_profile() is None
    marker.write_text("relative.json")
    assert last_profile() is None
    marker.write_text(str(tmp_path))  # a directory
    assert last_profile() is None


def test_remember_last_profile_leaves_no_temporary_file(monkeypatch, tmp_path):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    profile = tmp_path / "x.json"
    profile.write_text("{}")
    remember_last_profile(profile)
    assert sorted(path.name for path in (tmp_path / "linuxblaster").iterdir()) == ["last_profile"]
