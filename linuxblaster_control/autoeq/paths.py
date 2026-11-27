"""Turn AutoEq index links into checked paths, download URLs and local files.

Links come from a downloaded file, so they are untrusted: nothing built from
them may leave the AutoEq results folder.
"""

import unicodedata
from pathlib import Path
from urllib.parse import quote, unquote

BASE_URL = "https://raw.githubusercontent.com/jaakkopasanen/AutoEq/master/results/"


ZERO_WIDTH_SPACE = "\u200b"


class UnsafeLink(ValueError):
    """A link or path that could leave the results folder."""


def link_to_path(link: str) -> tuple[str, ...]:
    """Path segments for an index link, e.g. ("oratory1990", "over-ear", "Sennheiser HD 600")."""
    if not link.startswith("./"):
        raise UnsafeLink(f"link is not relative to the index: {link!r}")
    raw = link[2:]
    lowered = raw.lower()
    # Encoded slashes would turn into extra path levels after decoding.
    if "%2f" in lowered or "%5c" in lowered or "\\" in raw:
        raise UnsafeLink(f"link contains an encoded or back slash: {link!r}")
    segments = tuple(unquote(segment) for segment in raw.split("/"))
    check_segments(segments)
    return segments


def check_segments(segments: tuple[str, ...]) -> None:
    if not segments:
        raise UnsafeLink("empty path")
    for segment in segments:
        if segment in ("", ".", ".."):
            raise UnsafeLink(f"bad path segment {segment!r}")
        if "/" in segment or "\\" in segment or any(_is_control(char) for char in segment):
            raise UnsafeLink(f"bad character in path segment {segment!r}")


def _is_control(char: str) -> bool:
    # Category C*: controls (incl. DEL and C1), format characters such as bidi overrides.
    # Exception: one real AutoEq folder ("Bose QuietComfort 35 II Gaming Headset")
    # ends in a zero-width space; it is invisible but harmless, and URLs encode it.
    return unicodedata.category(char).startswith("C") and char != ZERO_WIDTH_SPACE


def fixed_band_eq_url(segments: tuple[str, ...], base: str = BASE_URL) -> str:
    check_segments(segments)
    parts = [*segments, f"{segments[-1]} FixedBandEQ.txt"]
    url = base + "/".join(quote(part, safe="") for part in parts)
    if not url.startswith(base):
        raise UnsafeLink(f"URL left the base: {url}")
    return url


def fixed_band_eq_file(results_dir: Path, segments: tuple[str, ...]) -> Path:
    """The profile file inside a local checkout. Refuses anything outside results_dir."""
    check_segments(segments)
    path = results_dir.joinpath(*segments, f"{segments[-1]} FixedBandEQ.txt")
    # resolve() follows symlinks, so a link pointing out of the checkout is caught too.
    if not path.resolve().is_relative_to(results_dir.resolve()):
        raise UnsafeLink(f"{path} is outside {results_dir}")
    return path
