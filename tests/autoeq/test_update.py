import pytest

from linuxblaster_control.autoeq.cache import Cache
from linuxblaster_control.autoeq.database import Database, Entry
from linuxblaster_control.autoeq.fetch import INDEX_MAX_BYTES, PROFILE_MAX_BYTES
from linuxblaster_control.autoeq.paths import fixed_band_eq_url
from linuxblaster_control.autoeq.profile import ProfileError
from linuxblaster_control.autoeq.update import INDEX_URL, load_cached_index, profile_for, update_index

from tests.autoeq.test_profile import HD600 as HD600_TEXT

INDEX_TEXT = "# Index\n- [Brand New](./t/r/Brand%20New) by t\n"
NEW = Entry("Brand New", "t", None, ("t", "r", "Brand New"), None)


class FakeFetch:
    def __init__(self, files):
        self.files = files
        self.calls = []

    def __call__(self, url, max_bytes):
        self.calls.append((url, max_bytes))
        return self.files[url]


def test_update_index_adds_entries_and_caches_the_index(tmp_path):
    cache = Cache(tmp_path)
    fetch = FakeFetch({INDEX_URL: INDEX_TEXT})
    database = Database([])
    assert update_index(database, cache, fetch) == 1
    assert fetch.calls == [(INDEX_URL, INDEX_MAX_BYTES)]
    assert cache.get(INDEX_URL) == INDEX_TEXT


def test_cached_index_is_used_at_startup(tmp_path):
    cache = Cache(tmp_path)
    cache.put(INDEX_URL, INDEX_TEXT)
    database = Database([])
    assert load_cached_index(database, cache) == 1
    assert load_cached_index(Database([]), Cache(tmp_path / "empty")) == 0


def test_profile_is_downloaded_once_then_cached(tmp_path):
    cache = Cache(tmp_path)
    url = fixed_band_eq_url(NEW.path)
    fetch = FakeFetch({url: HD600_TEXT})
    assert profile_for(NEW, cache, fetch).preamp == -7.5
    assert profile_for(NEW, cache, fetch).preamp == -7.5
    assert fetch.calls == [(url, PROFILE_MAX_BYTES)]


def test_invalid_download_is_not_cached(tmp_path):
    cache = Cache(tmp_path)
    url = fixed_band_eq_url(NEW.path)
    with pytest.raises(ProfileError):
        profile_for(NEW, cache, FakeFetch({url: "not a profile"}))
    assert cache.get(url) is None


def test_damaged_cache_file_is_downloaded_again(tmp_path):
    cache = Cache(tmp_path)
    url = fixed_band_eq_url(NEW.path)
    cache.put(url, "damaged")
    fetch = FakeFetch({url: HD600_TEXT})
    assert profile_for(NEW, cache, fetch).preamp == -7.5
    assert cache.get(url) == HD600_TEXT


def test_damaged_cache_is_kept_when_the_new_download_is_invalid(tmp_path):
    cache = Cache(tmp_path)
    url = fixed_band_eq_url(NEW.path)
    cache.put(url, "damaged")
    with pytest.raises(ProfileError):
        profile_for(NEW, cache, FakeFetch({url: "also bad"}))
    assert cache.get(url) == "damaged"


def test_bundled_profile_needs_no_download(tmp_path):
    from linuxblaster_control.autoeq.profile import parse_fixed_band_eq

    bundled = Entry("X", "t", None, ("t", "r", "X"), parse_fixed_band_eq(HD600_TEXT))
    fetch = FakeFetch({})
    assert profile_for(bundled, Cache(tmp_path), fetch) == bundled.profile
    assert fetch.calls == []


def test_download_index_returns_entries_and_caches(tmp_path):
    from linuxblaster_control.autoeq.update import download_index

    cache = Cache(tmp_path)
    entries = download_index(cache, FakeFetch({INDEX_URL: INDEX_TEXT}))
    assert [entry.name for entry in entries] == ["Brand New"]
    assert cache.get(INDEX_URL) == INDEX_TEXT
