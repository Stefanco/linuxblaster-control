# Plan 4: AutoEq — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Everything AutoEq needs below the UI: parse AutoEq's index and fixed-band EQ files strictly, build and load a bundled database, search it fuzzily, download newer entries safely, and fit a profile to the G6 (preamp redistribution, 0.5 dB steps, ranges) as a list of feature changes for the device worker.

**Architecture:** A Qt-free package `linuxblaster_control/autoeq/`. Downloaded text is untrusted: links become path segments that are checked before any URL or file path is built; downloads go only to one pinned base URL, refuse redirects, and have size limits. Downloads use `urllib` (the UI will run them in a thread) instead of Qt's network manager, so this package stays testable without Qt.

**Tech Stack:** Python 3.11+, stdlib (`urllib`, `gzip`, `json`, `hashlib`, `http.server` for tests), pytest.

**Spec:** `docs/superpowers/specs/2026-11-27-g6-control-design.md` §6. **Device facts:** `docs/protocol.md` (preamp ±6 dB, bands ±12 dB, 0.5 dB steps, all verified by write tests).

---

## Facts checked on 2026-11-27 (real AutoEq files)

`results/INDEX.md` (851 KB, 8850 entries):

```
- [Sennheiser HD 600](./oratory1990/over-ear/Sennheiser%20HD%20600) by oratory1990
- [1MORE Aero (ANC Off)](./HypetheSonics/GRAS%20RA0045%20in-ear/1MORE%20Aero%20(ANC%20Off)) by HypetheSonics on GRAS RA0045
```

Links can contain literal parentheses, so a link ends at the **last** `) by `. The EQ file lives at `results/<link path>/<last segment> FixedBandEQ.txt`.

`results/oratory1990/over-ear/Sennheiser HD 600/Sennheiser HD 600 FixedBandEQ.txt`:

```
Preamp: -7.5 dB
Filter 1: ON PK Fc 31 Hz Gain 6.9 dB Q 1.41
Filter 2: ON PK Fc 62 Hz Gain 3.3 dB Q 1.41
Filter 3: ON PK Fc 125 Hz Gain -1.1 dB Q 1.41
Filter 4: ON PK Fc 250 Hz Gain -1.6 dB Q 1.41
Filter 5: ON PK Fc 500 Hz Gain 0.6 dB Q 1.41
Filter 6: ON PK Fc 1000 Hz Gain -0.8 dB Q 1.41
Filter 7: ON PK Fc 2000 Hz Gain 0.1 dB Q 1.41
Filter 8: ON PK Fc 4000 Hz Gain -1.0 dB Q 1.41
Filter 9: ON PK Fc 8000 Hz Gain 3.9 dB Q 1.41
Filter 10: ON PK Fc 16000 Hz Gain -6.5 dB Q 1.41
```

The 10 frequencies match the G6 band labels (31 Hz … 16 kHz). The G6 band order itself is still `EXPERIMENTAL` except 62 Hz (`docs/protocol.md`); applying a profile does not change that.

## Safety rules for this plan

- Never run anything from `reference/` or from the AutoEq checkout. The checkout is read as data only.
- Downloads: only `https://raw.githubusercontent.com/jaakkopasanen/AutoEq/master/results/`, no redirects, 15 s timeout, 5 MB (index) / 16 KB (profile) limits, generic User-Agent `linuxblaster-control` (no personal data).
- Cache file names are a hash of the URL.
- No device access in this plan.

## File structure

| File | Responsibility |
|---|---|
| `linuxblaster_control/autoeq/__init__.py` | Package marker |
| `linuxblaster_control/autoeq/profile.py` | `EqProfile` + strict FixedBandEQ parser |
| `linuxblaster_control/autoeq/index.py` | INDEX.md line parser |
| `linuxblaster_control/autoeq/paths.py` | Untrusted link → checked path segments → URL / local file |
| `linuxblaster_control/autoeq/fit.py` | Fit a profile to the G6; feature changes for the worker |
| `linuxblaster_control/autoeq/search.py` | Fuzzy name search |
| `linuxblaster_control/autoeq/database.py` | `Entry`, `Database`, gzip JSON load/save, bundled DB |
| `linuxblaster_control/autoeq/fetch.py` | Safe downloads |
| `linuxblaster_control/autoeq/cache.py` | Hash-named download cache |
| `linuxblaster_control/autoeq/update.py` | Newer index; download a profile when picked |
| `linuxblaster_control/autoeq/build.py` | Build the bundled DB from a checkout |
| `linuxblaster_control/autoeq/data/` | Bundled `autoeq_db.json.gz` + `README.md` (source, license) |
| `linuxblaster_control/tools/autoeq.py` | CLI: search and show a fitted profile |
| `tests/autoeq/...` | One test file per module |

---

### Task 1: Profile parser

**Files:**
- Create: `linuxblaster_control/autoeq/__init__.py`, `linuxblaster_control/autoeq/profile.py`
- Test: `tests/autoeq/__init__.py` (empty), `tests/autoeq/test_profile.py`

- [ ] **Step 1: Write the failing tests**

`tests/autoeq/test_profile.py`:

```python
import pytest

from linuxblaster_control.autoeq.profile import EqProfile, ProfileError, parse_fixed_band_eq

HD600 = """Preamp: -7.5 dB
Filter 1: ON PK Fc 31 Hz Gain 6.9 dB Q 1.41
Filter 2: ON PK Fc 62 Hz Gain 3.3 dB Q 1.41
Filter 3: ON PK Fc 125 Hz Gain -1.1 dB Q 1.41
Filter 4: ON PK Fc 250 Hz Gain -1.6 dB Q 1.41
Filter 5: ON PK Fc 500 Hz Gain 0.6 dB Q 1.41
Filter 6: ON PK Fc 1000 Hz Gain -0.8 dB Q 1.41
Filter 7: ON PK Fc 2000 Hz Gain 0.1 dB Q 1.41
Filter 8: ON PK Fc 4000 Hz Gain -1.0 dB Q 1.41
Filter 9: ON PK Fc 8000 Hz Gain 3.9 dB Q 1.41
Filter 10: ON PK Fc 16000 Hz Gain -6.5 dB Q 1.41
"""


def test_parses_a_real_profile():
    assert parse_fixed_band_eq(HD600) == EqProfile(
        preamp=-7.5,
        gains=(6.9, 3.3, -1.1, -1.6, 0.6, -0.8, 0.1, -1.0, 3.9, -6.5),
    )


def test_blank_lines_and_trailing_spaces_are_fine():
    assert parse_fixed_band_eq("\n" + HD600.replace("\n", "  \n") + "\n\n").preamp == -7.5


@pytest.mark.parametrize(
    "change, message",
    [
        (("Preamp: -7.5 dB", "Preamp: lots"), "preamp"),
        (("Fc 62 Hz", "Fc 63 Hz"), "expected 62 Hz"),
        (("Q 1.41\nFilter 2", "Q 2.0\nFilter 2"), "Q"),
        (("Filter 2:", "Filter 3:"), "order"),
        (("ON PK Fc 31", "OFF PK Fc 31"), "filter line"),
        (("Gain 6.9 dB", "Gain 99 dB"), "out of range"),
        (("Filter 10: ON PK Fc 16000 Hz Gain -6.5 dB Q 1.41\n", ""), "11 lines"),
    ],
)
def test_rejects_anything_unexpected(change, message):
    old, new = change
    with pytest.raises(ProfileError, match=message):
        parse_fixed_band_eq(HD600.replace(old, new, 1))


def test_rejects_huge_text():
    with pytest.raises(ProfileError, match="too long"):
        parse_fixed_band_eq(HD600 + " " * 5000)
```

- [ ] **Step 2: Run them to see them fail**

Run: `.venv/bin/pytest tests/autoeq/test_profile.py -v`
Expected: FAIL with `ModuleNotFoundError`

- [ ] **Step 3: Implement**

`linuxblaster_control/autoeq/__init__.py`:

```python
"""AutoEq integration: database, search, safe downloads, fitting to the G6."""
```

`linuxblaster_control/autoeq/profile.py`:

```python
"""An AutoEq fixed-band EQ profile and its strict parser.

Format (checked against real AutoEq files, e.g. oratory1990 Sennheiser HD 600):
    Preamp: -7.5 dB
    Filter 1: ON PK Fc 31 Hz Gain 6.9 dB Q 1.41
    ...
    Filter 10: ON PK Fc 16000 Hz Gain -6.5 dB Q 1.41
The text may come from a download, so anything unexpected is rejected.
"""

import math
import re
from dataclasses import dataclass

BAND_FREQUENCIES = (31, 62, 125, 250, 500, 1000, 2000, 4000, 8000, 16000)
FILTER_Q = 1.41
MAX_ABS_DB = 30.0  # beyond this it is not a real EQ profile
MAX_TEXT = 4096  # a real file is about 500 bytes

_PREAMP = re.compile(r"Preamp: (-?\d+(?:\.\d+)?) dB")
_FILTER = re.compile(r"Filter (\d+): ON PK Fc (\d+) Hz Gain (-?\d+(?:\.\d+)?) dB Q (\d+(?:\.\d+)?)")


class ProfileError(ValueError):
    """Text that is not a valid fixed-band EQ profile."""


@dataclass(frozen=True)
class EqProfile:
    preamp: float
    gains: tuple[float, ...]  # dB, one per BAND_FREQUENCIES


def parse_fixed_band_eq(text: str) -> EqProfile:
    if len(text) > MAX_TEXT:
        raise ProfileError("profile text is too long")
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    if len(lines) != 1 + len(BAND_FREQUENCIES):
        raise ProfileError(f"expected 11 lines, got {len(lines)}")
    preamp = _parse_preamp(lines[0])
    gains = tuple(_parse_filter(number, line) for number, line in enumerate(lines[1:], start=1))
    return EqProfile(preamp, gains)


def _parse_preamp(line: str) -> float:
    match = _PREAMP.fullmatch(line)
    if not match:
        raise ProfileError(f"bad preamp line: {line!r}")
    return _decibels(match.group(1))


def _parse_filter(number: int, line: str) -> float:
    match = _FILTER.fullmatch(line)
    if not match:
        raise ProfileError(f"bad filter line: {line!r}")
    index, frequency, gain, q = match.groups()
    expected_frequency = BAND_FREQUENCIES[number - 1]
    if int(index) != number:
        raise ProfileError(f"filter {index} is out of order (expected {number})")
    if int(frequency) != expected_frequency:
        raise ProfileError(f"filter {number} is at {frequency} Hz, expected {expected_frequency} Hz")
    if float(q) != FILTER_Q:
        raise ProfileError(f"filter {number} has Q {q}, expected {FILTER_Q}")
    return _decibels(gain)


def _decibels(text: str) -> float:
    value = float(text)
    if not math.isfinite(value) or abs(value) > MAX_ABS_DB:
        raise ProfileError(f"{text} dB is out of range")
    return value
```

- [ ] **Step 4: Run the tests**

Run: `.venv/bin/pytest tests/autoeq/test_profile.py -v`
Expected: 10 passed

- [ ] **Step 5: Commit**

```bash
git add linuxblaster_control/autoeq tests/autoeq
git commit -m "feat(autoeq): strict fixed-band EQ parser"
```

---

### Task 2: Index parser

**Files:**
- Create: `linuxblaster_control/autoeq/index.py`
- Test: `tests/autoeq/test_index.py`

- [ ] **Step 1: Write the failing tests**

`tests/autoeq/test_index.py`:

```python
from linuxblaster_control.autoeq.index import IndexEntry, parse_index, parse_index_line


def test_entry_without_rig():
    line = "- [Sennheiser HD 600](./oratory1990/over-ear/Sennheiser%20HD%20600) by oratory1990"
    assert parse_index_line(line) == IndexEntry(
        name="Sennheiser HD 600",
        tester="oratory1990",
        rig=None,
        link="./oratory1990/over-ear/Sennheiser%20HD%20600",
    )


def test_entry_with_rig_and_parentheses_in_the_link():
    line = (
        "- [1MORE Aero (ANC Off)](./HypetheSonics/GRAS%20RA0045%20in-ear/1MORE%20Aero%20(ANC%20Off))"
        " by HypetheSonics on GRAS RA0045"
    )
    entry = parse_index_line(line)
    assert entry.name == "1MORE Aero (ANC Off)"
    assert entry.link == "./HypetheSonics/GRAS%20RA0045%20in-ear/1MORE%20Aero%20(ANC%20Off)"
    assert entry.tester == "HypetheSonics"
    assert entry.rig == "GRAS RA0045"


def test_other_lines_are_skipped():
    for line in ["# Index", "", "This is a list", "- [no link] by x", "- [x](./a) by "]:
        assert parse_index_line(line) is None


def test_parse_index():
    text = "# Index\n\n- [A](./t/r/A) by t\n- [B](./t/r/B) by t on R\n"
    assert [entry.name for entry in parse_index(text)] == ["A", "B"]
```

- [ ] **Step 2: Run them to see them fail**

Run: `.venv/bin/pytest tests/autoeq/test_index.py -v`
Expected: FAIL with `ModuleNotFoundError`

- [ ] **Step 3: Implement**

`linuxblaster_control/autoeq/index.py`:

```python
"""Parse AutoEq's results/INDEX.md.

Each profile is one line, for example:
    - [Sennheiser HD 600](./oratory1990/over-ear/Sennheiser%20HD%20600) by oratory1990
    - [1MORE Aero (ANC Off)](./HypetheSonics/GRAS%20RA0045%20in-ear/1MORE%20Aero%20(ANC%20Off)) by HypetheSonics on GRAS RA0045
Links can contain parentheses, so a link ends at the LAST ") by ".
Links are untrusted; see paths.py before using one.
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class IndexEntry:
    name: str  # the name shown in the index
    tester: str
    rig: str | None
    link: str  # exactly as written, e.g. "./oratory1990/over-ear/Sennheiser%20HD%20600"


def parse_index(text: str) -> list[IndexEntry]:
    entries = []
    for line in text.splitlines():
        entry = parse_index_line(line)
        if entry is not None:
            entries.append(entry)
    return entries


def parse_index_line(line: str) -> IndexEntry | None:
    """The entry on this line, or None if the line is not an entry."""
    if not line.startswith("- ["):
        return None
    name, separator, rest = line[3:].partition("](")
    if not separator or not name:
        return None
    link, separator, attribution = rest.rpartition(") by ")
    if not separator or not link:
        return None
    tester, _, rig = attribution.partition(" on ")
    if not tester.strip():
        return None
    return IndexEntry(name=name, tester=tester.strip(), rig=rig.strip() or None, link=link)
```

- [ ] **Step 4: Run the tests**

Run: `.venv/bin/pytest tests/autoeq/test_index.py -v`
Expected: 4 passed

- [ ] **Step 5: Commit**

```bash
git add linuxblaster_control/autoeq/index.py tests/autoeq/test_index.py
git commit -m "feat(autoeq): index parser"
```

---

### Task 3: Safe paths and URLs

**Files:**
- Create: `linuxblaster_control/autoeq/paths.py`
- Test: `tests/autoeq/test_paths.py`

- [ ] **Step 1: Write the failing tests**

`tests/autoeq/test_paths.py`:

```python
import pytest

from linuxblaster_control.autoeq.paths import (
    BASE_URL,
    UnsafeLink,
    check_segments,
    fixed_band_eq_file,
    fixed_band_eq_url,
    link_to_path,
)

HD600 = ("oratory1990", "over-ear", "Sennheiser HD 600")


def test_link_to_path():
    assert link_to_path("./oratory1990/over-ear/Sennheiser%20HD%20600") == HD600


def test_parentheses_are_fine():
    path = link_to_path("./HypetheSonics/GRAS%20RA0045%20in-ear/1MORE%20Aero%20(ANC%20Off)")
    assert path[-1] == "1MORE Aero (ANC Off)"


@pytest.mark.parametrize(
    "link",
    [
        "oratory1990/x/y",  # not relative to the index
        "./../secrets/x",
        "./a/%2e%2e/b",  # encoded ..
        "./a%2Fb/c",  # encoded slash
        "./a%5Cb/c",  # encoded backslash
        "./a\\b/c",
        "./a//b",  # empty segment
        "./a/./b",
        "./a/b%0a/c",  # control character
        "./",
    ],
)
def test_unsafe_links_are_refused(link):
    with pytest.raises(UnsafeLink):
        link_to_path(link)


def test_check_segments_refuses_bad_segments():
    with pytest.raises(UnsafeLink):
        check_segments(("a", ".."))
    with pytest.raises(UnsafeLink):
        check_segments(())


def test_url():
    assert fixed_band_eq_url(HD600) == (
        BASE_URL + "oratory1990/over-ear/Sennheiser%20HD%20600/Sennheiser%20HD%20600%20FixedBandEQ.txt"
    )


def test_url_encodes_special_characters():
    url = fixed_band_eq_url(("t", "r", "A?b#c"))
    assert url == BASE_URL + "t/r/A%3Fb%23c/A%3Fb%23c%20FixedBandEQ.txt"


def test_local_file(tmp_path):
    expected = tmp_path / "oratory1990" / "over-ear" / "Sennheiser HD 600" / "Sennheiser HD 600 FixedBandEQ.txt"
    assert fixed_band_eq_file(tmp_path, HD600) == expected


def test_local_file_refuses_symlinks_out_of_the_checkout(tmp_path):
    results = tmp_path / "results"
    (results / "t").mkdir(parents=True)
    (results / "t" / "evil").symlink_to(tmp_path)
    with pytest.raises(UnsafeLink):
        fixed_band_eq_file(results, ("t", "evil"))
```

- [ ] **Step 2: Run them to see them fail**

Run: `.venv/bin/pytest tests/autoeq/test_paths.py -v`
Expected: FAIL with `ModuleNotFoundError`

- [ ] **Step 3: Implement**

`linuxblaster_control/autoeq/paths.py`:

```python
"""Turn AutoEq index links into checked paths, download URLs and local files.

Links come from a downloaded file, so they are untrusted: nothing built from
them may leave the AutoEq results folder.
"""

from pathlib import Path
from urllib.parse import quote, unquote

BASE_URL = "https://raw.githubusercontent.com/jaakkopasanen/AutoEq/master/results/"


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
        if "/" in segment or "\\" in segment or any(ord(char) < 0x20 for char in segment):
            raise UnsafeLink(f"bad character in path segment {segment!r}")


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
```

- [ ] **Step 4: Run the tests**

Run: `.venv/bin/pytest tests/autoeq/test_paths.py -v`
Expected: 17 passed

- [ ] **Step 5: Commit**

```bash
git add linuxblaster_control/autoeq/paths.py tests/autoeq/test_paths.py
git commit -m "feat(autoeq): checked paths and URLs for untrusted index links"
```

---

### Task 4: Fit a profile to the G6

**Files:**
- Create: `linuxblaster_control/autoeq/fit.py`
- Test: `tests/autoeq/test_fit.py`

- [ ] **Step 1: Write the failing tests**

`tests/autoeq/test_fit.py`:

```python
import pytest

from linuxblaster_control.autoeq.fit import BAND_KEYS, DeviceEq, device_changes, fit_to_device
from linuxblaster_control.autoeq.profile import EqProfile
from linuxblaster_control.protocol.rules import write_order

HD600 = EqProfile(-7.5, (6.9, 3.3, -1.1, -1.6, 0.6, -0.8, 0.1, -1.0, 3.9, -6.5))


def test_band_keys_match_the_feature_table():
    assert BAND_KEYS == (
        "eq_31hz", "eq_62hz", "eq_125hz", "eq_250hz", "eq_500hz",
        "eq_1khz", "eq_2khz", "eq_4khz", "eq_8khz", "eq_16khz",
    )


def test_low_preamp_moves_into_the_bands_and_rounds():
    fitted = fit_to_device(HD600)
    assert fitted.preamp == -6.0
    # every band -1.5 dB, then rounded to 0.5 dB
    assert fitted.gains == (5.5, 2.0, -2.5, -3.0, -1.0, -2.5, -1.5, -2.5, 2.5, -8.0)
    assert any("moved -1.5 dB into every band" in note for note in fitted.notes)
    assert any("rounded" in note for note in fitted.notes)


def test_profile_that_fits_has_no_notes():
    fitted = fit_to_device(EqProfile(-3.0, (1.0,) * 10))
    assert fitted == DeviceEq(-3.0, (1.0,) * 10, ())


def test_bands_are_clamped_with_a_note():
    fitted = fit_to_device(EqProfile(-6.0, (13.0,) + (0.0,) * 9))
    assert fitted.gains[0] == 12.0
    assert any("31 Hz" in note and "12" in note for note in fitted.notes)


def test_positive_preamp_is_clamped():
    assert fit_to_device(EqProfile(8.0, (0.0,) * 10)).preamp == 6.0


def test_halves_round_up():
    assert fit_to_device(EqProfile(0.0, (0.25, -0.25) + (0.0,) * 8)).gains[:2] == (0.5, 0.0)


def test_device_changes_turn_the_eq_on_last():
    changes = device_changes(fit_to_device(HD600))
    assert changes["eq_preamp"] == -6.0
    assert changes["eq_16khz"] == -8.0
    assert write_order(changes)[-1] == ("eq", 1.0)
    assert len(changes) == 12
```

- [ ] **Step 2: Run them to see them fail**

Run: `.venv/bin/pytest tests/autoeq/test_fit.py -v`
Expected: FAIL with `ModuleNotFoundError`

- [ ] **Step 3: Implement**

`linuxblaster_control/autoeq/fit.py`:

```python
"""Fit an AutoEq profile to what the G6 can do.

The G6's preamp goes down to -6 dB and its bands to ±12 dB, in 0.5 dB steps
(verified by write tests, docs/protocol.md). AutoEq preamps are often lower
(HD 600: -7.5 dB). Moving the rest of the preamp into every band keeps the
overall level the same, so nothing clips.
"""

import math
from dataclasses import dataclass

from linuxblaster_control.autoeq.profile import EqProfile
from linuxblaster_control.protocol.features import EQ_BAND_LABELS, FEATURES

PREAMP = FEATURES["eq_preamp"]
BAND_KEYS = tuple("eq_" + label.replace(" ", "").lower() for label in EQ_BAND_LABELS)


@dataclass(frozen=True)
class DeviceEq:
    preamp: float
    gains: tuple[float, ...]
    notes: tuple[str, ...]  # what had to be changed, in plain words


def fit_to_device(profile: EqProfile) -> DeviceEq:
    notes: list[str] = []
    preamp, shift = profile.preamp, 0.0
    if preamp < PREAMP.minimum:
        shift = preamp - PREAMP.minimum
        notes.append(
            f"Preamp {preamp:g} dB is below the G6's {PREAMP.minimum:g} dB: "
            f"moved {shift:g} dB into every band."
        )
        preamp = PREAMP.minimum
    elif preamp > PREAMP.maximum:
        notes.append(f"Preamp {preamp:g} dB is above the G6's {PREAMP.maximum:g} dB: set to {PREAMP.maximum:g} dB.")
        preamp = PREAMP.maximum

    rounded_preamp = _round_to_step(preamp, PREAMP.step)
    was_rounded = rounded_preamp != preamp
    gains = []
    for key, gain in zip(BAND_KEYS, profile.gains):
        band = FEATURES[key]
        wanted = gain + shift
        rounded = _round_to_step(wanted, band.step)
        was_rounded = was_rounded or not math.isclose(rounded, wanted, abs_tol=1e-9)
        fitted = band.clamp(rounded)
        if fitted != rounded:
            notes.append(f"{band.label}: {rounded:g} dB is outside ±{band.maximum:g} dB, set to {fitted:g} dB.")
        gains.append(fitted)
    if was_rounded:
        notes.append("Values were rounded to the G6's 0.5 dB steps.")
    return DeviceEq(rounded_preamp, tuple(gains), tuple(notes))


def _round_to_step(value: float, step: float) -> float:
    # Halves round up (0.25 -> 0.5, -0.25 -> 0.0), the same in both directions.
    return math.floor(value / step + 0.5) * step


def device_changes(eq: DeviceEq) -> dict[str, float]:
    """Feature changes for the device worker.

    Includes switching the EQ on; rules.write_order() puts that last, so the
    old curve isn't heard while the new one is being written.
    """
    changes = {PREAMP.key: eq.preamp}
    changes.update(zip(BAND_KEYS, eq.gains))
    changes["eq"] = 1.0
    return changes
```

- [ ] **Step 4: Run the tests**

Run: `.venv/bin/pytest tests/autoeq/test_fit.py -v`
Expected: 7 passed

- [ ] **Step 5: Commit**

```bash
git add linuxblaster_control/autoeq/fit.py tests/autoeq/test_fit.py
git commit -m "feat(autoeq): fit profiles to the G6 (preamp move, steps, ranges)"
```

---

### Task 5: Fuzzy search

**Files:**
- Create: `linuxblaster_control/autoeq/search.py`
- Test: `tests/autoeq/test_search.py`

- [ ] **Step 1: Write the failing tests**

`tests/autoeq/test_search.py`:

```python
from linuxblaster_control.autoeq.search import normalize, score, search

NAMES = [
    "Sennheiser HD 600",
    "Sennheiser HD 650",
    "Sennheiser HD 6XX",
    "Sony WH-1000XM4",
    "HiFiMAN HE400se",
]


def test_normalize():
    assert normalize("Sennheiser HD-600 (2020)") == "sennheiserhd6002020"


def test_compact_query_finds_spaced_name():
    assert search(NAMES, "hd600")[0] == "Sennheiser HD 600"


def test_whole_match_beats_scattered_letters():
    # "Hyperdyne 6 bass 0 0" has h, d, 6, 0, 0 in order, but not "hd600" together
    assert score("hd600", "Hyperdyne 6 bass 0 0") is not None
    assert score("hd600", "Sennheiser HD 600") > score("hd600", "Hyperdyne 6 bass 0 0")


def test_letters_in_order_still_match():
    assert "Sony WH-1000XM4" in search(NAMES, "wh1000")
    assert "Sony WH-1000XM4" in search(NAMES, "sywh")


def test_no_match():
    assert score("zzz", "Sennheiser HD 600") is None
    assert search(NAMES, "zzz") == []


def test_empty_query_lists_everything_sorted():
    assert search(NAMES, "") == sorted(NAMES)


def test_limit_and_duplicates():
    assert search(NAMES + NAMES, "sennheiser", limit=2) == ["Sennheiser HD 600", "Sennheiser HD 650"]
```

- [ ] **Step 2: Run them to see them fail**

Run: `.venv/bin/pytest tests/autoeq/test_search.py -v`
Expected: FAIL with `ModuleNotFoundError`

- [ ] **Step 3: Implement**

`linuxblaster_control/autoeq/search.py`:

```python
"""Fuzzy search over headphone names: "hd600" finds "Sennheiser HD 600"."""

from collections.abc import Iterable


def normalize(text: str) -> str:
    """Lowercase letters and digits only, so spaces and dashes don't matter."""
    return "".join(char for char in text.lower() if char.isalnum())


def score(query: str, name: str) -> int | None:
    """Higher is better; None means no match."""
    wanted, candidate = normalize(query), normalize(name)
    if not wanted:
        return 0
    position = candidate.find(wanted)
    if position >= 0:
        # The whole query appears: the best kind of match.
        # Earlier and shorter names first.
        return 10_000 - 10 * position - len(candidate)
    # The query's letters appear in order, with gaps: a weaker match.
    gaps, last = 0, -1
    for char in wanted:
        found = candidate.find(char, last + 1)
        if found < 0:
            return None
        gaps += found - last - 1
        last = found
    return 5_000 - 10 * gaps - len(candidate)


def search(names: Iterable[str], query: str, limit: int = 50) -> list[str]:
    scored = []
    for name in set(names):
        name_score = score(query, name)
        if name_score is not None:
            scored.append((name_score, name))
    scored.sort(key=lambda item: (-item[0], item[1]))
    return [name for _, name in scored[:limit]]
```

- [ ] **Step 4: Run the tests**

Run: `.venv/bin/pytest tests/autoeq/test_search.py -v`
Expected: 7 passed

- [ ] **Step 5: Commit**

```bash
git add linuxblaster_control/autoeq/search.py tests/autoeq/test_search.py
git commit -m "feat(autoeq): fuzzy name search"
```

---

### Task 6: Database

**Files:**
- Create: `linuxblaster_control/autoeq/database.py`
- Test: `tests/autoeq/test_database.py`

- [ ] **Step 1: Write the failing tests**

`tests/autoeq/test_database.py`:

```python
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


def test_load_bundled_works_without_a_bundled_file():
    assert isinstance(load_bundled(), Database)
```

- [ ] **Step 2: Run them to see them fail**

Run: `.venv/bin/pytest tests/autoeq/test_database.py -v`
Expected: FAIL with `ModuleNotFoundError`

- [ ] **Step 3: Implement**

`linuxblaster_control/autoeq/database.py`:

```python
"""The AutoEq database: bundled profiles, plus entries from a newer index.

File format (gzip-compressed JSON, written by build.py):
    {"source": "jaakkopasanen/AutoEq@<commit> <date>",
     "entries": [{"name": "...", "tester": "...", "rig": "..." or null,
                  "path": ["tester", "rig folder", "name"],
                  "preamp": -7.5, "gains": [10 numbers]}]}
"""

import gzip
import json
import math
from dataclasses import dataclass, replace
from importlib import resources
from pathlib import Path

from linuxblaster_control.autoeq.index import IndexEntry
from linuxblaster_control.autoeq.paths import UnsafeLink, check_segments, link_to_path
from linuxblaster_control.autoeq.profile import BAND_FREQUENCIES, MAX_ABS_DB, EqProfile
from linuxblaster_control.autoeq.search import search

BUNDLED_FILE = "autoeq_db.json.gz"


class DatabaseError(ValueError):
    """A database file that is not in the expected format."""


@dataclass(frozen=True)
class Entry:
    name: str
    tester: str
    rig: str | None
    path: tuple[str, ...]  # checked path segments below AutoEq's results folder
    profile: EqProfile | None  # None: listed in a newer index, not downloaded yet

    @property
    def label(self) -> str:
        return f"{self.tester} on {self.rig}" if self.rig else self.tester


class Database:
    def __init__(self, entries: list[Entry], source: str = ""):
        self.entries = list(entries)
        self.source = source

    def names(self) -> list[str]:
        return sorted({entry.name for entry in self.entries})

    def variants(self, name: str) -> list[Entry]:
        return [entry for entry in self.entries if entry.name == name]

    def search(self, query: str, limit: int = 50) -> list[str]:
        return search((entry.name for entry in self.entries), query, limit)

    def add_index(self, index_entries: list[IndexEntry]) -> int:
        """Add entries we don't know yet (without a profile). Returns how many."""
        known = {entry.path for entry in self.entries}
        added = 0
        for item in index_entries:
            try:
                path = link_to_path(item.link)
            except UnsafeLink:
                continue  # never follow a link that could leave the results folder
            if path in known:
                continue
            self.entries.append(Entry(item.name, item.tester, item.rig, path, None))
            known.add(path)
            added += 1
        return added

    def with_profile(self, entry: Entry, profile: EqProfile) -> Entry:
        """Store a downloaded profile for `entry`; returns the updated entry."""
        updated = replace(entry, profile=profile)
        self.entries[self.entries.index(entry)] = updated
        return updated


def save(database: Database, path: Path) -> None:
    entries = [
        {
            "name": entry.name,
            "tester": entry.tester,
            "rig": entry.rig,
            "path": list(entry.path),
            "preamp": entry.profile.preamp,
            "gains": list(entry.profile.gains),
        }
        for entry in database.entries
        if entry.profile is not None
    ]
    data = json.dumps({"source": database.source, "entries": entries}, separators=(",", ":"))
    Path(path).write_bytes(gzip.compress(data.encode("utf-8")))


def load(path: Path) -> Database:
    try:
        data = json.loads(gzip.decompress(Path(path).read_bytes()))
        return Database([_entry(item) for item in data["entries"]], source=str(data.get("source", "")))
    except (OSError, ValueError, KeyError, TypeError) as error:
        raise DatabaseError(f"{path}: {error}") from error


def load_bundled() -> Database:
    """The database shipped with the app; empty if it hasn't been built."""
    bundled = resources.files("linuxblaster_control.autoeq") / "data" / BUNDLED_FILE
    if not bundled.is_file():
        return Database([])
    with resources.as_file(bundled) as path:
        return load(path)


def _entry(item: dict) -> Entry:
    for key in ("name", "tester"):
        if not isinstance(item[key], str):
            raise DatabaseError(f"{key} is not text")
    rig = item["rig"]
    if rig is not None and not isinstance(rig, str):
        raise DatabaseError("rig is not text")
    path = tuple(item["path"])
    if not all(isinstance(segment, str) for segment in path):
        raise DatabaseError("path is not text")
    try:
        check_segments(path)
    except UnsafeLink as error:
        raise DatabaseError(str(error)) from error
    gains = tuple(_decibels(value) for value in item["gains"])
    if len(gains) != len(BAND_FREQUENCIES):
        raise DatabaseError(f"expected {len(BAND_FREQUENCIES)} gains, got {len(gains)}")
    return Entry(item["name"], item["tester"], rig, path, EqProfile(_decibels(item["preamp"]), gains))


def _decibels(value) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise DatabaseError(f"{value!r} is not a number")
    if not math.isfinite(value) or abs(value) > MAX_ABS_DB:
        raise DatabaseError(f"{value} dB is out of range")
    return float(value)
```

- [ ] **Step 4: Run the tests**

Run: `.venv/bin/pytest tests/autoeq/test_database.py -v`
Expected: 12 passed

- [ ] **Step 5: Commit**

```bash
git add linuxblaster_control/autoeq/database.py tests/autoeq/test_database.py
git commit -m "feat(autoeq): database with strict load/save"
```

---

### Task 7: Cache and safe downloads

**Files:**
- Create: `linuxblaster_control/autoeq/cache.py`, `linuxblaster_control/autoeq/fetch.py`
- Test: `tests/autoeq/test_cache.py`, `tests/autoeq/test_fetch.py`

- [ ] **Step 1: Write the failing tests**

`tests/autoeq/test_cache.py`:

```python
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
```

`tests/autoeq/test_fetch.py`:

```python
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from linuxblaster_control.autoeq.fetch import FetchError, fetch_text


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path == "/redirect":
            self.send_response(302)
            self.send_header("Location", "/ok")
            self.end_headers()
            return
        if self.path == "/missing":
            self.send_error(404)
            return
        body = {"/ok": b"hello", "/big": b"x" * 100, "/binary": b"\xff\xfe"}[self.path]
        self.send_response(200)
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


@pytest.fixture(scope="module")
def server():
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    yield f"http://127.0.0.1:{httpd.server_address[1]}/"
    httpd.shutdown()


def test_download(server):
    assert fetch_text(server + "ok", 100, allowed_prefix=server) == "hello"


def test_size_limit(server):
    with pytest.raises(FetchError, match="larger"):
        fetch_text(server + "big", 10, allowed_prefix=server)


def test_redirects_are_refused(server):
    with pytest.raises(FetchError):
        fetch_text(server + "redirect", 100, allowed_prefix=server)


def test_http_errors(server):
    with pytest.raises(FetchError):
        fetch_text(server + "missing", 100, allowed_prefix=server)


def test_text_must_be_utf8(server):
    with pytest.raises(FetchError, match="UTF-8"):
        fetch_text(server + "binary", 100, allowed_prefix=server)


def test_only_the_allowed_prefix(server):
    with pytest.raises(FetchError, match="refusing"):
        fetch_text("https://example.com/x", 100)
    with pytest.raises(FetchError, match="refusing"):
        fetch_text(server + "ok", 100)  # default prefix is the AutoEq base URL
```

- [ ] **Step 2: Run them to see them fail**

Run: `.venv/bin/pytest tests/autoeq/test_cache.py tests/autoeq/test_fetch.py -v`
Expected: FAIL with `ModuleNotFoundError`

- [ ] **Step 3: Implement**

`linuxblaster_control/autoeq/cache.py`:

```python
"""Downloaded AutoEq files, kept in ~/.cache/linuxblaster/autoeq/.

File names are a hash of the URL, never a name taken from downloaded data.
"""

import hashlib
import os
from pathlib import Path


def default_cache_dir() -> Path:
    base = os.environ.get("XDG_CACHE_HOME") or str(Path.home() / ".cache")
    return Path(base) / "linuxblaster" / "autoeq"


class Cache:
    def __init__(self, directory: Path):
        self.directory = Path(directory)

    def get(self, url: str) -> str | None:
        try:
            return self._file(url).read_text(encoding="utf-8")
        except FileNotFoundError:
            return None

    def put(self, url: str, text: str) -> None:
        self.directory.mkdir(parents=True, exist_ok=True)
        target = self._file(url)
        temporary = target.with_suffix(".tmp")
        temporary.write_text(text, encoding="utf-8")
        os.replace(temporary, target)  # readers never see a half-written file

    def _file(self, url: str) -> Path:
        return self.directory / (hashlib.sha256(url.encode("utf-8")).hexdigest() + ".txt")
```

`linuxblaster_control/autoeq/fetch.py`:

```python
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
```

- [ ] **Step 4: Run the tests**

Run: `.venv/bin/pytest tests/autoeq/test_cache.py tests/autoeq/test_fetch.py -v`
Expected: 9 passed

- [ ] **Step 5: Commit**

```bash
git add linuxblaster_control/autoeq/cache.py linuxblaster_control/autoeq/fetch.py tests/autoeq/test_cache.py tests/autoeq/test_fetch.py
git commit -m "feat(autoeq): hash-named cache and safe downloads"
```

---

### Task 8: Update the index; download a picked profile

**Files:**
- Create: `linuxblaster_control/autoeq/update.py`
- Test: `tests/autoeq/test_update.py`

- [ ] **Step 1: Write the failing tests**

`tests/autoeq/test_update.py`:

```python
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


def test_bundled_profile_needs_no_download(tmp_path):
    from linuxblaster_control.autoeq.profile import parse_fixed_band_eq

    bundled = Entry("X", "t", None, ("t", "r", "X"), parse_fixed_band_eq(HD600_TEXT))
    fetch = FakeFetch({})
    assert profile_for(bundled, Cache(tmp_path), fetch) == bundled.profile
    assert fetch.calls == []
```

- [ ] **Step 2: Run them to see them fail**

Run: `.venv/bin/pytest tests/autoeq/test_update.py -v`
Expected: FAIL with `ModuleNotFoundError`

- [ ] **Step 3: Implement**

`linuxblaster_control/autoeq/update.py`:

```python
"""Keep the AutoEq database fresh.

- "Update database": download INDEX.md, add the new headphones to search.
- Picking a headphone that isn't bundled: download its profile once, then
  use the cached copy.
Blocking: the UI runs these in a background thread.
"""

from linuxblaster_control.autoeq.cache import Cache
from linuxblaster_control.autoeq.database import Database, Entry
from linuxblaster_control.autoeq.fetch import INDEX_MAX_BYTES, PROFILE_MAX_BYTES, fetch_text
from linuxblaster_control.autoeq.index import parse_index
from linuxblaster_control.autoeq.paths import BASE_URL, fixed_band_eq_url
from linuxblaster_control.autoeq.profile import EqProfile, parse_fixed_band_eq

INDEX_URL = BASE_URL + "INDEX.md"


def update_index(database: Database, cache: Cache, fetch=fetch_text) -> int:
    """Download the newest index. Returns how many headphones were added."""
    text = fetch(INDEX_URL, INDEX_MAX_BYTES)
    cache.put(INDEX_URL, text)
    return database.add_index(parse_index(text))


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
        return parse_fixed_band_eq(cached)
    text = fetch(url, PROFILE_MAX_BYTES)
    profile = parse_fixed_band_eq(text)  # raises before anything invalid is cached
    cache.put(url, text)
    return profile
```

- [ ] **Step 4: Run the tests**

Run: `.venv/bin/pytest tests/autoeq/test_update.py -v`
Expected: 5 passed

- [ ] **Step 5: Commit**

```bash
git add linuxblaster_control/autoeq/update.py tests/autoeq/test_update.py
git commit -m "feat(autoeq): index update and on-demand profile download"
```

---

### Task 9: Database builder

**Files:**
- Create: `linuxblaster_control/autoeq/build.py`
- Test: `tests/autoeq/test_build.py`

- [ ] **Step 1: Write the failing tests**

`tests/autoeq/test_build.py`:

```python
from linuxblaster_control.autoeq.build import build, main
from linuxblaster_control.autoeq.database import load

from tests.autoeq.test_profile import HD600 as HD600_TEXT


def make_checkout(root):
    results = root / "results"
    good = results / "oratory1990" / "over-ear" / "Sennheiser HD 600"
    good.mkdir(parents=True)
    (good / "Sennheiser HD 600 FixedBandEQ.txt").write_text(HD600_TEXT)
    bad = results / "t" / "r" / "Broken"
    bad.mkdir(parents=True)
    (bad / "Broken FixedBandEQ.txt").write_text("nonsense")
    (results / "INDEX.md").write_text(
        "# Index\n"
        "- [Sennheiser HD 600](./oratory1990/over-ear/Sennheiser%20HD%20600) by oratory1990\n"
        "- [Broken](./t/r/Broken) by t\n"
        "- [Missing](./t/r/Missing) by t on R\n"
        "- [Evil](./../outside) by t\n"
    )
    return results


def test_build_counts_everything(tmp_path):
    entries, stats = build(make_checkout(tmp_path))
    assert [entry.name for entry in entries] == ["Sennheiser HD 600"]
    assert stats == {"listed": 4, "built": 1, "invalid": 1, "missing": 1, "unsafe": 1}


def test_main_writes_the_database(tmp_path, capsys):
    make_checkout(tmp_path)
    output = tmp_path / "db.json.gz"
    assert main([str(tmp_path), str(output), "--source", "test@abc"]) == 0
    database = load(output)
    assert database.source == "test@abc"
    assert len(database.entries) == 1
    assert "built 1" in capsys.readouterr().out
```

- [ ] **Step 2: Run them to see them fail**

Run: `.venv/bin/pytest tests/autoeq/test_build.py -v`
Expected: FAIL with `ModuleNotFoundError`

- [ ] **Step 3: Implement**

`linuxblaster_control/autoeq/build.py`:

```python
"""Build the bundled AutoEq database from a local AutoEq checkout.

Usage:
    python -m linuxblaster_control.autoeq.build CHECKOUT OUTPUT --source TEXT

Only results/INDEX.md and the FixedBandEQ.txt files are read, as data.
Nothing in the checkout is run.
"""

import argparse
import sys
from pathlib import Path

from linuxblaster_control.autoeq.database import Database, Entry, save
from linuxblaster_control.autoeq.index import parse_index
from linuxblaster_control.autoeq.paths import UnsafeLink, fixed_band_eq_file, link_to_path
from linuxblaster_control.autoeq.profile import MAX_TEXT, ProfileError, parse_fixed_band_eq


def build(results_dir: Path) -> tuple[list[Entry], dict[str, int]]:
    stats = {"listed": 0, "built": 0, "invalid": 0, "missing": 0, "unsafe": 0}
    entries = []
    index_text = (results_dir / "INDEX.md").read_text(encoding="utf-8")
    for item in parse_index(index_text):
        stats["listed"] += 1
        try:
            path = link_to_path(item.link)
            profile_file = fixed_band_eq_file(results_dir, path)
        except UnsafeLink:
            stats["unsafe"] += 1
            continue
        if not profile_file.is_file():
            stats["missing"] += 1
            continue
        try:
            if profile_file.stat().st_size > MAX_TEXT:
                raise ProfileError("file is too large")
            profile = parse_fixed_band_eq(profile_file.read_text(encoding="utf-8"))
        except (ProfileError, UnicodeDecodeError):
            stats["invalid"] += 1
            continue
        entries.append(Entry(item.name, item.tester, item.rig, path, profile))
        stats["built"] += 1
    return entries, stats


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Build the bundled AutoEq database.")
    parser.add_argument("checkout", type=Path, help="AutoEq checkout (with results/INDEX.md)")
    parser.add_argument("output", type=Path, help="where to write autoeq_db.json.gz")
    parser.add_argument("--source", required=True, help='e.g. "jaakkopasanen/AutoEq@1a2b3c4 2026-11-27"')
    args = parser.parse_args(argv)

    entries, stats = build(args.checkout / "results")
    save(Database(entries, source=args.source), args.output)
    print(", ".join(f"{key} {value}" for key, value in stats.items()))
    return 0


if __name__ == "__main__":
    sys.exit(main())
```

- [ ] **Step 4: Run the tests**

Run: `.venv/bin/pytest tests/autoeq/test_build.py -v`
Expected: 2 passed

- [ ] **Step 5: Commit**

```bash
git add linuxblaster_control/autoeq/build.py tests/autoeq/test_build.py
git commit -m "feat(autoeq): build the bundled database from a checkout"
```

---

### Task 10: Search CLI

Revised after code review: see commit 7a3ea90.

**Files:**
- Create: `linuxblaster_control/tools/autoeq.py`
- Test: `tests/tools/test_autoeq_cli.py`

- [ ] **Step 1: Write the failing tests**

`tests/tools/test_autoeq_cli.py`:

```python
from linuxblaster_control.autoeq.database import Database, Entry
from linuxblaster_control.autoeq.profile import EqProfile
from linuxblaster_control.tools.autoeq import describe_entry, run

PROFILE = EqProfile(-7.5, (6.9, 3.3, -1.1, -1.6, 0.6, -0.8, 0.1, -1.0, 3.9, -6.5))
DATABASE = Database([Entry("Sennheiser HD 600", "oratory1990", None, ("o", "x", "Sennheiser HD 600"), PROFILE)])


def test_search_lists_names():
    assert run(DATABASE, "hd600", show=False) == ["Sennheiser HD 600"]


def test_show_prints_the_fitted_values():
    lines = run(DATABASE, "hd600", show=True)
    assert "Sennheiser HD 600 — oratory1990" in lines
    assert any(line.startswith("  preamp -6 dB") for line in lines)
    assert any("16 kHz -8" in line for line in lines)


def test_entry_without_profile():
    entry = Entry("New", "t", None, ("t", "x", "New"), None)
    assert describe_entry(entry) == ["New — t", "  (not downloaded yet)"]
```

- [ ] **Step 2: Run them to see them fail**

Run: `.venv/bin/pytest tests/tools/test_autoeq_cli.py -v`
Expected: FAIL with `ModuleNotFoundError`

- [ ] **Step 3: Implement**

`linuxblaster_control/tools/autoeq.py`:

```python
"""Search the bundled AutoEq database and show profiles fitted to the G6.

Usage (from anywhere; no device access, no network):
    python -m linuxblaster_control.tools.autoeq QUERY [--show]
"""

import argparse
import sys

from linuxblaster_control.autoeq.database import Database, Entry, load_bundled
from linuxblaster_control.autoeq.fit import fit_to_device
from linuxblaster_control.protocol.features import EQ_BAND_LABELS


def describe_entry(entry: Entry) -> list[str]:
    lines = [f"{entry.name} — {entry.label}"]
    if entry.profile is None:
        return lines + ["  (not downloaded yet)"]
    fitted = fit_to_device(entry.profile)
    bands = ", ".join(f"{label} {gain:g}" for label, gain in zip(EQ_BAND_LABELS, fitted.gains))
    lines.append(f"  preamp {fitted.preamp:g} dB; {bands}")
    lines.extend(f"  note: {note}" for note in fitted.notes)
    return lines


def run(database: Database, query: str, show: bool, limit: int = 10) -> list[str]:
    names = database.search(query, limit)
    if not show:
        return names
    lines = []
    for name in names:
        for entry in database.variants(name):
            lines.extend(describe_entry(entry))
    return lines


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Search the bundled AutoEq database.")
    parser.add_argument("query")
    parser.add_argument("--show", action="store_true", help="show the profiles fitted to the G6")
    args = parser.parse_args(argv)

    database = load_bundled()
    print(f"database: {len(database.entries)} entries ({database.source or 'not built'})")
    for line in run(database, args.query, args.show):
        print(line)
    return 0


if __name__ == "__main__":
    sys.exit(main())
```

- [ ] **Step 4: Run the tests**

Run: `.venv/bin/pytest -q`
Expected: all pass

- [ ] **Step 5: Commit**

```bash
git add linuxblaster_control/tools/autoeq.py tests/tools/test_autoeq_cli.py
git commit -m "feat(tools): AutoEq search CLI"
```

---

### Task 11: Build the bundled database

Network: clones only the AutoEq files we need (sparse, no checkout of other files). Nothing in the checkout is run; `build.py` reads it as data.

**Files:**
- Create: `linuxblaster_control/autoeq/data/autoeq_db.json.gz` (generated)
- Create: `linuxblaster_control/autoeq/data/README.md`
- Modify: `pyproject.toml`

- [ ] **Step 1: Sparse clone into the scratchpad**

```bash
SCRATCH=/tmp/claude-1000/-home-user-Workspace-fun-linuxblaster-control/300e14a3-d286-46e1-9fee-a6f53f7d5613/scratchpad
git clone --depth 1 --filter=blob:none --sparse https://github.com/jaakkopasanen/AutoEq.git "$SCRATCH/AutoEq"
git -C "$SCRATCH/AutoEq" sparse-checkout set --no-cone '/results/INDEX.md' '/results/**/*FixedBandEQ.txt'
git -C "$SCRATCH/AutoEq" rev-parse --short HEAD
find "$SCRATCH/AutoEq/results" -name '*FixedBandEQ.txt' | wc -l
```

Expected: a commit hash, and several thousand profile files.

- [ ] **Step 2: Build**

```bash
mkdir -p linuxblaster_control/autoeq/data
.venv/bin/python -m linuxblaster_control.autoeq.build "$SCRATCH/AutoEq" \
  linuxblaster_control/autoeq/data/autoeq_db.json.gz \
  --source "jaakkopasanen/AutoEq@<hash from step 1> 2026-11-27"
ls -l linuxblaster_control/autoeq/data/autoeq_db.json.gz
```

Expected: `listed 8850, built …` with `unsafe 0` and few `invalid`/`missing`; file well under 2 MB.

- [ ] **Step 3: Write `linuxblaster_control/autoeq/data/README.md`**

```markdown
# Bundled AutoEq database

`autoeq_db.json.gz` is generated by `python -m linuxblaster_control.autoeq.build`
from the AutoEq project's `results/` folder (fixed-band EQ profiles only).

- Source: https://github.com/jaakkopasanen/AutoEq (MIT License, © Jaakko Pasanen)
- Version: see the `source` field inside the file.

To rebuild, see Plan 4, Task 11.
```

- [ ] **Step 4: Ship the data in the package**

Append to `pyproject.toml`:

```toml
[tool.setuptools.package-data]
linuxblaster_control = ["autoeq/data/*.json.gz", "autoeq/data/README.md"]
```

- [ ] **Step 5: Check it**

```bash
.venv/bin/python -m linuxblaster_control.tools.autoeq hd600 --show | head -20
.venv/bin/pytest -q
```

Expected: `database: <N> entries (jaakkopasanen/AutoEq@…)`, Sennheiser HD 600 variants, the oratory1990 one with `preamp -6 dB; 31 Hz 5.5, 62 Hz 2, …`; all tests pass.

- [ ] **Step 6: Commit**

```bash
git add linuxblaster_control/autoeq/data pyproject.toml
git commit -m "feat(autoeq): bundled database built from AutoEq"
```

---

## Done when

- `.venv/bin/pytest` passes.
- The bundled database loads and `tools/autoeq.py hd600 --show` prints the fitted HD 600 profile (preamp -6 dB, bands shifted by -1.5 dB and rounded).
- No device access happened in this plan. Applying a profile to the G6 is part of the UI (Plan 6), through `device_changes()` and the device worker.
