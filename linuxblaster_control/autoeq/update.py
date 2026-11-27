"""Keep the AutoEq database fresh.

- "Update database": download INDEX.md, add the new headphones to search.
- Picking a headphone that isn't bundled: download its profile once, then
  use the cached copy.
Blocking: the UI runs these in a background thread.

Errors: callers catch (FetchError, ValueError, OSError). FetchError is for
downloads; ProfileError, UnsafeLink, DatabaseError and UnicodeDecodeError are
ValueErrors; unreadable cache files raise OSError.
"""

from linuxblaster_control.autoeq.cache import Cache
from linuxblaster_control.autoeq.database import Database, Entry
from linuxblaster_control.autoeq.fetch import INDEX_MAX_BYTES, PROFILE_MAX_BYTES, fetch_text
from linuxblaster_control.autoeq.index import IndexEntry, parse_index
from linuxblaster_control.autoeq.paths import BASE_URL, fixed_band_eq_url
from linuxblaster_control.autoeq.profile import EqProfile, ProfileError, parse_fixed_band_eq

INDEX_URL = BASE_URL + "INDEX.md"


def download_index(cache: Cache, fetch=fetch_text) -> list[IndexEntry]:
    """Download the newest index and cache it. Doesn't touch any database,
    so it can run in a background thread."""
    text = fetch(INDEX_URL, INDEX_MAX_BYTES)
    cache.put(INDEX_URL, text)
    return parse_index(text)


def update_index(database: Database, cache: Cache, fetch=fetch_text) -> int:
    """Download the newest index. Returns how many headphones were added."""
    return database.add_index(download_index(cache, fetch))


def load_cached_index(database: Database, cache: Cache) -> int:
    """Add the entries from an index downloaded earlier, if any."""
    text = cache.get(INDEX_URL)
    if text is None:
        return 0
    return database.add_index(parse_index(text))


def profile_for(entry: Entry, cache: Cache, fetch=fetch_text) -> EqProfile:
    """The entry's profile: bundled, cached, or downloaded now."""
    if entry.profile is not None:
        return entry.profile
    url = fixed_band_eq_url(entry.path)
    cached = cache.get(url)
    if cached is not None:
        try:
            return parse_fixed_band_eq(cached)
        except ProfileError:
            pass  # a damaged cache file: download it again
    text = fetch(url, PROFILE_MAX_BYTES)
    profile = parse_fixed_band_eq(text)  # raises before anything invalid is cached
    cache.put(url, text)
    return profile
