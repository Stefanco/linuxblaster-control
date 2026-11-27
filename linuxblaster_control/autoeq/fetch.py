"""Download AutoEq files safely.

- only URLs below one allowed prefix (the AutoEq results folder)
- redirects are refused, because a redirect could lead anywhere
- a size limit and a timeout
- a generic User-Agent, no personal data
Blocking: the UI runs this in a background thread.
"""

import urllib.error
import urllib.request

from linuxblaster_control.autoeq.paths import BASE_URL

INDEX_MAX_BYTES = 5_000_000  # INDEX.md is about 850 KB
PROFILE_MAX_BYTES = 16_384  # a profile is about 500 bytes
TIMEOUT = 15  # seconds
USER_AGENT = "linuxblaster-control"


class FetchError(Exception):
    """A download failed or was refused."""


class _RefuseRedirects(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None  # urllib then raises an HTTPError for the 3xx answer


def fetch_text(url: str, max_bytes: int, allowed_prefix: str = BASE_URL, timeout: float = TIMEOUT) -> str:
    if not url.startswith(allowed_prefix):
        raise FetchError(f"refusing to download {url}")
    opener = urllib.request.build_opener(_RefuseRedirects)
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    try:
        with opener.open(request, timeout=timeout) as response:
            data = response.read(max_bytes + 1)
    except (urllib.error.URLError, OSError, ValueError) as error:
        raise FetchError(f"download failed: {url}: {error}") from error
    if len(data) > max_bytes:
        raise FetchError(f"{url} is larger than {max_bytes} bytes")
    try:
        return data.decode("utf-8")
    except UnicodeDecodeError as error:
        raise FetchError(f"{url} is not UTF-8 text") from error
