"""Download AutoEq files safely.

- only URLs below one allowed prefix (the AutoEq results folder)
- redirects are refused, because a redirect could lead anywhere
- a size limit, and a timeout for the whole transfer (not just per read)
- a generic User-Agent, no personal data
Blocking: the UI runs this in a background thread.
"""

import http.client
import time
import urllib.error
import urllib.request

from linuxblaster_control.autoeq.paths import BASE_URL

INDEX_MAX_BYTES = 5_000_000  # INDEX.md is about 850 KB
PROFILE_MAX_BYTES = 16_384  # a profile is about 500 bytes
TIMEOUT = 15  # seconds
USER_AGENT = "linuxblaster-control"
CHUNK_BYTES = 65_536


class FetchError(Exception):
    """A download failed or was refused."""


class _RefuseRedirects(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None  # urllib then raises an HTTPError for the 3xx answer


def fetch_text(url: str, max_bytes: int, allowed_prefix: str = BASE_URL, timeout: float = TIMEOUT) -> str:
    _check_url(url, allowed_prefix)
    opener = urllib.request.build_opener(_RefuseRedirects)
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    try:
        with opener.open(request, timeout=timeout) as response:
            data = _read_all(response, url, max_bytes, timeout)
    except (urllib.error.URLError, http.client.HTTPException, OSError, ValueError) as error:
        raise FetchError(f"download failed: {url}: {error}") from error
    try:
        return data.decode("utf-8")
    except UnicodeDecodeError as error:
        raise FetchError(f"{url} is not UTF-8 text") from error


def _check_url(url: str, allowed_prefix: str) -> None:
    if not url.startswith(allowed_prefix):
        raise FetchError(f"refusing to download {url}")
    # Second layer: a server may resolve dot segments and leave the folder.
    # Starting one character early also catches "../" right after the prefix.
    if "/./" in url[len(allowed_prefix) - 1 :] or "/../" in url[len(allowed_prefix) - 1 :]:
        raise FetchError(f"refusing to download {url}")


def _read_all(response, url: str, max_bytes: int, timeout: float) -> bytes:
    """Read in chunks, so size and total time are checked while data arrives.

    The socket timeout only limits each single read; a server dripping one
    byte at a time would never trigger it.
    """
    deadline = time.monotonic() + timeout
    chunks, total = [], 0
    while True:
        chunk = response.read1(CHUNK_BYTES)  # returns what has arrived, does not wait for a full chunk
        if not chunk:
            break
        chunks.append(chunk)
        total += len(chunk)
        if total > max_bytes:
            raise FetchError(f"{url} is larger than {max_bytes} bytes")
        if time.monotonic() > deadline:
            raise FetchError(f"{url} is taking too long")
    promised = response.headers.get("Content-Length")
    if promised is not None and promised.isdigit() and total < int(promised):
        raise FetchError(f"{url}: incomplete download ({total} of {promised} bytes)")
    return b"".join(chunks)
