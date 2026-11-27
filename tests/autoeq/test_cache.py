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


def test_default_dir_uses_xdg_cache_home(monkeypatch, tmp_path):
    monkeypatch.setenv("XDG_CACHE_HOME", str(tmp_path))
    assert default_cache_dir() == tmp_path / "linuxblaster" / "autoeq"
