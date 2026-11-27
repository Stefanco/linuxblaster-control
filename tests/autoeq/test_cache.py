import hashlib

from linuxblaster_control.autoeq.cache import Cache, default_cache_dir


def test_put_and_get(tmp_path):
    cache = Cache(tmp_path / "autoeq")
    assert cache.get("https://example/x") is None
    cache.put("https://example/x", "hello")
    assert cache.get("https://example/x") == "hello"


def test_file_names_are_hashes(tmp_path):
    cache = Cache(tmp_path)
    url = "https://example/../../etc/passwd"
    cache.put(url, "x")
    assert [p.name for p in tmp_path.iterdir()] == [hashlib.sha256(url.encode()).hexdigest() + ".txt"]


def test_no_temporary_files_are_left_behind(tmp_path):
    cache = Cache(tmp_path)
    cache.put("a", "1")
    cache.put("a", "2")
    assert len(list(tmp_path.iterdir())) == 1


def test_relative_xdg_cache_home_is_ignored(monkeypatch, tmp_path):
    monkeypatch.setenv("XDG_CACHE_HOME", "relative/dir")
    monkeypatch.setenv("HOME", str(tmp_path))
    assert default_cache_dir() == tmp_path / ".cache" / "linuxblaster" / "autoeq"


def test_default_dir_uses_xdg_cache_home(monkeypatch, tmp_path):
    monkeypatch.setenv("XDG_CACHE_HOME", str(tmp_path))
    assert default_cache_dir() == tmp_path / "linuxblaster" / "autoeq"
