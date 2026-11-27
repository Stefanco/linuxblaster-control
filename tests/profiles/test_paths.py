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
