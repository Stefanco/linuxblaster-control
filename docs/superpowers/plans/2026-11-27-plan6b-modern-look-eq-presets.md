# Plan 6b: Modern Look, EQ Panel and Presets — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Give the app a modern dark look with a teal accent (user's choice), and an equalizer card with a response curve, vertical band sliders, built-in presets for the user's music (Flat, Rock, Alternative, Punk, Metal, Loudness) and their own saved presets.

**Architecture:** Pure logic stays Qt-free: `eq/presets.py` (built-ins, user preset files, matching) and `eq/response.py` (curve math). The look is one place: `ui/theme.py` (palette + style sheet + colours). Widgets: `SwitchButton` paints itself as a toggle; `ValueSlider` gets a vertical variant; new `EqCurve`, `EqPanel` and `EffectCard`. Applying a preset uses the existing `profiles.apply.apply_changes` (verified write order: values, then the EQ switch). A screenshot tool renders the window offscreen so the look can be reviewed without the device.

**Tech Stack:** Python 3.11+, PySide6 6.12, pytest + pytest-qt (offscreen).

**Decided with the user (2026-11-27):** dark audio-app look, teal accent, presets Flat/Rock/Alternative/Punk/Metal/Loudness (curves below; our own, not Creative's) plus saving your own. User listens to alternative rock, punk, rock and metal on speakers at ~25 % volume.

**Next (Plan 6c):** AutoEq dialog, profiles (save/load), Reset All.

---

## Built-in presets (dB; preamp lowered by the largest boost so nothing clips)

> **Revised after the live check (cf2bc78):** the ±4 dB curves below were too subtle; the shipped presets are ~1.5x stronger (Rock 6/5/3/0/-2/-2/0/3/5/5 pre -6, Alternative 4/4/2/0/-2/0/2/4/4/2 pre -4, Punk 3/5/2/0/0/2/4/5/3/2 pre -5, Metal 6/6/3/-2/-4/-2/2/5/5/3 pre -6, Loudness 6/5/2/0/0/0/0/2/5/5 pre -6). Layout fixes from the look review: 347e46a.

| Preset | 31 | 62 | 125 | 250 | 500 | 1k | 2k | 4k | 8k | 16k | Preamp |
|---|---|---|---|---|---|---|---|---|---|---|---|
| Flat | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| Rock | 3 | 3 | 2 | 0 | -1 | -1 | 0 | 2 | 3 | 3 | -3 |
| Alternative | 2 | 2 | 1 | 0 | -1 | 0 | 1 | 2 | 2 | 1 | -2 |
| Punk | 2 | 3 | 1 | 0 | 0 | 1 | 2 | 3 | 2 | 1 | -3 |
| Metal | 4 | 4 | 2 | -1 | -2 | -1 | 1 | 3 | 3 | 2 | -4 |
| Loudness | 4 | 3 | 1 | 0 | 0 | 0 | 0 | 1 | 3 | 3 | -4 |

## File structure

| File | Responsibility |
|---|---|
| `linuxblaster_control/eq/__init__.py` | Package marker |
| `linuxblaster_control/eq/presets.py` | Built-in presets, user preset files, changes, matching |
| `linuxblaster_control/eq/response.py` | Frequency response for the curve |
| `linuxblaster_control/ui/theme.py` | Colours, palette, style sheet |
| `linuxblaster_control/ui/controls.py` | (modify) toggle-look `SwitchButton`, vertical `ValueSlider` |
| `linuxblaster_control/ui/eq_curve.py` | The response curve widget |
| `linuxblaster_control/ui/eq_panel.py` | EQ card: switch, presets, curve, sliders |
| `linuxblaster_control/ui/effect_card.py` | One SBX effect as a card |
| `linuxblaster_control/ui/controller.py` | (modify) `apply_changes` |
| `linuxblaster_control/ui/panes.py` | (modify) cards, new SBX pane layout |
| `linuxblaster_control/ui/window.py` | (modify) sidebar with title, navigation and status |
| `linuxblaster_control/ui/app.py` | (modify) apply the theme |
| `linuxblaster_control/tools/screenshot.py` | Render the window offscreen to a PNG |

---

### Task 1: EQ presets (pure)

**Files:**
- Create: `linuxblaster_control/eq/__init__.py`, `linuxblaster_control/eq/presets.py`
- Test: `tests/eq/__init__.py` (empty), `tests/eq/test_presets.py`

- [ ] **Step 1: Write the failing tests**

`tests/eq/test_presets.py`:

```python
import json

import pytest

from linuxblaster_control.eq.presets import (
    BUILT_IN,
    EqPreset,
    PresetError,
    current_preset,
    delete_user_preset,
    load_user_presets,
    preset_changes,
    save_user_preset,
)
from linuxblaster_control.protocol.rules import write_order

METAL = next(preset for preset in BUILT_IN if preset.name == "Metal")


def test_built_ins():
    assert [preset.name for preset in BUILT_IN] == ["Flat", "Rock", "Alternative", "Punk", "Metal", "Loudness"]
    assert METAL.gains == (4.0, 4.0, 2.0, -1.0, -2.0, -1.0, 1.0, 3.0, 3.0, 2.0)
    for preset in BUILT_IN:
        assert preset.built_in
        assert preset.preamp == -max(0.0, *preset.gains)  # nothing clips


def test_changes_set_everything_and_switch_the_eq_on_last():
    changes = preset_changes(METAL)
    assert changes["eq_preamp"] == -4.0
    assert changes["eq_31hz"] == 4.0
    assert write_order(changes)[-1] == ("eq", 1.0)


def test_save_load_delete_round_trip(tmp_path):
    saved = save_user_preset("My Metal", -4.0, (4.5,) + (0.0,) * 9, tmp_path)
    assert saved == EqPreset("My Metal", -4.0, (4.5,) + (0.0,) * 9, built_in=False)
    presets, warnings = load_user_presets(tmp_path)
    assert presets == [saved] and warnings == []
    delete_user_preset("My Metal", tmp_path)
    assert load_user_presets(tmp_path) == ([], [])


def test_file_names_do_not_come_from_the_name(tmp_path):
    save_user_preset("../../evil", 0.0, (0.0,) * 10, tmp_path)
    assert [path.parent for path in tmp_path.iterdir()] == [tmp_path]


@pytest.mark.parametrize(
    "name, preamp, gains, message",
    [
        ("", 0.0, (0.0,) * 10, "name"),
        ("x" * 41, 0.0, (0.0,) * 10, "name"),
        ("bad\x07name", 0.0, (0.0,) * 10, "name"),
        ("metal", 0.0, (0.0,) * 10, "built-in"),
        ("ok", -7.0, (0.0,) * 10, "Preamp"),
        ("ok", 0.0, (13.0,) + (0.0,) * 9, "31 Hz"),
        ("ok", 0.0, (0.25,) + (0.0,) * 9, "0.5 dB"),
        ("ok", 0.0, (0.0,) * 9, "10"),
    ],
)
def test_invalid_presets_are_refused(tmp_path, name, preamp, gains, message):
    with pytest.raises(PresetError, match=message):
        save_user_preset(name, preamp, gains, tmp_path)


def test_broken_files_are_skipped_with_a_warning(tmp_path):
    (tmp_path / "a.json").write_text("not json")
    (tmp_path / "b.json").write_text(json.dumps({"name": "x", "preamp": 0, "gains": [99] * 10}))
    presets, warnings = load_user_presets(tmp_path)
    assert presets == [] and len(warnings) == 2


def test_missing_folder_means_no_user_presets(tmp_path):
    assert load_user_presets(tmp_path / "missing") == ([], [])


def test_current_preset():
    values = {"eq": 1.0, **preset_changes(METAL)}
    assert current_preset(values, BUILT_IN) == METAL
    assert current_preset({**values, "eq_62hz": 0.0}, BUILT_IN) is None
    assert current_preset({**values, "eq": 0.0}, BUILT_IN) is None
```

- [ ] **Step 2: Run them to see them fail**

Run: `.venv/bin/pytest tests/eq/test_presets.py -v`
Expected: FAIL with `ModuleNotFoundError`

- [ ] **Step 3: Implement**

`linuxblaster_control/eq/__init__.py`:

```python
"""Equalizer presets and the response curve."""
```

`linuxblaster_control/eq/presets.py`:

```python
"""Equalizer presets: built-in starting points and the user's own.

A preset sets the preamp and the 10 bands (dB), then switches the EQ on.
The built-in curves are our own suggestions for guitar-driven music, not
Creative's presets; each lowers the preamp by its largest boost so nothing
clips. User presets are JSON files in ~/.local/share/linuxblaster/eq-presets/,
named by a hash of the preset name (never by the name itself).
"""

import hashlib
import json
import math
import os
import tempfile
import unicodedata
from dataclasses import dataclass
from pathlib import Path

from linuxblaster_control.autoeq.fit import BAND_KEYS
from linuxblaster_control.profiles.paths import data_dir
from linuxblaster_control.protocol.features import FEATURES

MAX_NAME = 40
MAX_FILE_BYTES = 65_536
PREAMP = FEATURES["eq_preamp"]


class PresetError(ValueError):
    """A preset that can't be saved or loaded."""


@dataclass(frozen=True)
class EqPreset:
    name: str
    preamp: float
    gains: tuple[float, ...]  # dB, one per band from 31 Hz to 16 kHz
    built_in: bool = False


def _built_in(name: str, preamp: float, gains: tuple) -> EqPreset:
    return EqPreset(name, float(preamp), tuple(float(gain) for gain in gains), built_in=True)


BUILT_IN = (
    _built_in("Flat", 0, (0, 0, 0, 0, 0, 0, 0, 0, 0, 0)),
    _built_in("Rock", -3, (3, 3, 2, 0, -1, -1, 0, 2, 3, 3)),
    _built_in("Alternative", -2, (2, 2, 1, 0, -1, 0, 1, 2, 2, 1)),
    _built_in("Punk", -3, (2, 3, 1, 0, 0, 1, 2, 3, 2, 1)),
    _built_in("Metal", -4, (4, 4, 2, -1, -2, -1, 1, 3, 3, 2)),
    _built_in("Loudness", -4, (4, 3, 1, 0, 0, 0, 0, 1, 3, 3)),
)


def presets_dir() -> Path:
    return data_dir() / "eq-presets"


def preset_changes(preset: EqPreset) -> dict[str, float]:
    """Feature changes for the device: preamp, bands, and the EQ switched on.

    rules.write_order() puts the switch last, so the new curve is complete
    before it is heard.
    """
    changes = {PREAMP.key: preset.preamp}
    changes.update(zip(BAND_KEYS, preset.gains))
    changes["eq"] = 1.0
    return changes


def current_preset(values: dict, presets) -> EqPreset | None:
    """The preset the device's EQ matches right now, if any."""
    if values.get("eq") != 1.0:
        return None
    for preset in presets:
        wanted = preset_changes(preset)
        if all(math.isclose(values.get(key, math.nan), value, abs_tol=0.01) for key, value in wanted.items()):
            return preset
    return None


def save_user_preset(name: str, preamp: float, gains, directory: Path | None = None) -> EqPreset:
    preset = EqPreset(name.strip(), float(preamp), tuple(float(gain) for gain in gains))
    _check(preset)
    directory = Path(directory or presets_dir())
    directory.mkdir(parents=True, exist_ok=True)
    text = json.dumps({"name": preset.name, "preamp": preset.preamp, "gains": list(preset.gains)}, indent=2)
    handle, temporary = tempfile.mkstemp(dir=directory, prefix=".preset-")
    try:
        with os.fdopen(handle, "w", encoding="utf-8") as file:
            file.write(text)
        os.replace(temporary, directory / _file_name(preset.name))
    except BaseException:
        os.unlink(temporary)
        raise
    return preset


def load_user_presets(directory: Path | None = None) -> tuple[list[EqPreset], list[str]]:
    """The user's presets, sorted by name, and warnings for files that were skipped."""
    directory = Path(directory or presets_dir())
    if not directory.is_dir():
        return [], []
    presets, warnings = [], []
    for path in sorted(directory.glob("*.json")):
        try:
            presets.append(_read(path))
        except (OSError, ValueError) as error:  # PresetError and JSON errors are ValueErrors
            warnings.append(f"Preset file {path.name} was skipped: {error}")
    return sorted(presets, key=lambda preset: preset.name.lower()), warnings


def delete_user_preset(name: str, directory: Path | None = None) -> None:
    path = Path(directory or presets_dir()) / _file_name(name.strip())
    path.unlink(missing_ok=True)


def _read(path: Path) -> EqPreset:
    if path.stat().st_size > MAX_FILE_BYTES:
        raise PresetError("file is too large")
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict) or not isinstance(data.get("name"), str) or not isinstance(data.get("gains"), list):
        raise PresetError("not a preset")
    numbers = [data.get("preamp"), *data["gains"]]
    if not all(isinstance(value, (int, float)) and not isinstance(value, bool) for value in numbers):
        raise PresetError("values are not numbers")
    preset = EqPreset(data["name"].strip(), float(data["preamp"]), tuple(float(gain) for gain in data["gains"]))
    _check(preset)
    return preset


def _check(preset: EqPreset) -> None:
    name = preset.name
    if not name or len(name) > MAX_NAME or any(unicodedata.category(char).startswith("C") for char in name):
        raise PresetError(f"The name must be 1 to {MAX_NAME} visible characters.")
    if name.lower() in {built_in.name.lower() for built_in in BUILT_IN}:
        raise PresetError(f"{name!r} is a built-in preset name.")
    if len(preset.gains) != len(BAND_KEYS):
        raise PresetError(f"A preset needs {len(BAND_KEYS)} bands.")
    _check_value(PREAMP.label, preset.preamp, PREAMP)
    for key, gain in zip(BAND_KEYS, preset.gains):
        _check_value(FEATURES[key].label, gain, FEATURES[key])


def _check_value(label: str, value: float, feature) -> None:
    if not math.isfinite(value) or not feature.minimum <= value <= feature.maximum:
        raise PresetError(f"{label} {value:g} dB is outside {feature.minimum:g}..{feature.maximum:g} dB.")
    if not math.isclose(value / feature.step, round(value / feature.step), abs_tol=1e-9):
        raise PresetError(f"{label} {value:g} dB is not a multiple of {feature.step:g} dB.")


def _file_name(name: str) -> str:
    return hashlib.sha256(name.encode("utf-8")).hexdigest()[:16] + ".json"
```

- [ ] **Step 4: Run the tests**

Run: `.venv/bin/pytest tests/eq/test_presets.py -v`
Expected: 15 passed

- [ ] **Step 5: Commit**

```bash
git add linuxblaster_control/eq tests/eq
git commit -m "feat(eq): built-in and user equalizer presets"
```

---

### Task 2: Response curve math (pure)

**Files:**
- Create: `linuxblaster_control/eq/response.py`
- Test: `tests/eq/test_response.py`

- [ ] **Step 1: Write the failing tests**

`tests/eq/test_response.py`:

```python
import pytest

from linuxblaster_control.eq.response import band_db, log_frequencies, response_db

FLAT = (0.0,) * 10


def test_flat_is_zero_everywhere():
    for frequency in log_frequencies(50):
        assert response_db(frequency, 0.0, FLAT) == pytest.approx(0.0, abs=1e-9)


def test_band_gain_at_its_centre():
    assert band_db(1000, 1000, 6.0) == pytest.approx(6.0, abs=0.01)


def test_band_has_little_effect_far_away():
    assert abs(band_db(20, 1000, 6.0)) < 0.1


def test_preamp_shifts_everything():
    assert response_db(1000, -4.0, FLAT) == pytest.approx(-4.0)


def test_log_frequencies():
    frequencies = log_frequencies(3)
    assert frequencies == pytest.approx([20.0, 632.4555, 20000.0], rel=1e-4)
```

- [ ] **Step 2: Run them to see them fail**

Run: `.venv/bin/pytest tests/eq/test_response.py -v`
Expected: FAIL with `ModuleNotFoundError`

- [ ] **Step 3: Implement**

`linuxblaster_control/eq/response.py`:

```python
"""The equalizer's frequency response, for drawing the curve.

Each band is drawn as a peaking filter (the "RBJ audio EQ cookbook" formula)
with Q 1.41 — the filter AutoEq's fixed-band profiles assume. The G6's own
filter shapes are not known, so the curve is an approximation.
"""

import cmath
import math

from linuxblaster_control.autoeq.profile import BAND_FREQUENCIES

SAMPLE_RATE = 48_000
Q = 1.41


def band_db(frequency: float, centre: float, gain_db: float, q: float = Q) -> float:
    """Gain in dB of one peaking filter at `frequency`."""
    if gain_db == 0:
        return 0.0
    amplitude = 10 ** (gain_db / 40)
    w0 = 2 * math.pi * centre / SAMPLE_RATE
    alpha = math.sin(w0) / (2 * q)
    cos_w0 = math.cos(w0)
    b0, b1, b2 = 1 + alpha * amplitude, -2 * cos_w0, 1 - alpha * amplitude
    a0, a1, a2 = 1 + alpha / amplitude, -2 * cos_w0, 1 - alpha / amplitude
    z = cmath.exp(-1j * 2 * math.pi * frequency / SAMPLE_RATE)
    response = (b0 + b1 * z + b2 * z * z) / (a0 + a1 * z + a2 * z * z)
    return 20 * math.log10(abs(response))


def response_db(frequency: float, preamp: float, gains) -> float:
    """Total gain in dB of the preamp and all bands at `frequency`."""
    return preamp + sum(band_db(frequency, centre, gain) for centre, gain in zip(BAND_FREQUENCIES, gains))


def log_frequencies(count: int = 200, low: float = 20.0, high: float = 20_000.0) -> list[float]:
    """`count` frequencies spread evenly on a log scale."""
    ratio = high / low
    return [low * ratio ** (index / (count - 1)) for index in range(count)]
```

- [ ] **Step 4: Run the tests**

Run: `.venv/bin/pytest tests/eq/test_response.py -v`
Expected: 5 passed

- [ ] **Step 5: Commit**

```bash
git add linuxblaster_control/eq/response.py tests/eq/test_response.py
git commit -m "feat(eq): frequency response for the curve"
```

---

### Task 3: Theme

**Files:**
- Create: `linuxblaster_control/ui/theme.py`
- Test: `tests/ui/test_theme.py`

- [ ] **Step 1: Write the failing tests**

`tests/ui/test_theme.py`:

```python
from PySide6.QtGui import QPalette
from PySide6.QtWidgets import QApplication

from linuxblaster_control.ui import theme


def test_apply_theme(qtbot):
    app = QApplication.instance()
    theme.apply_theme(app)
    assert theme.ACCENT in app.styleSheet()
    assert app.palette().color(QPalette.ColorRole.Window).name() == theme.BACKGROUND
    assert app.style().name().lower() == "fusion"


def test_roles_are_styled():
    sheet = theme.style_sheet()
    for selector in ('QFrame#card', 'QLabel[role="heading"]', 'QLabel[role="note"]', "QListWidget#nav"):
        assert selector in sheet
```

- [ ] **Step 2: Run them to see them fail**

Run: `.venv/bin/pytest tests/ui/test_theme.py -v`
Expected: FAIL with `ImportError`

- [ ] **Step 3: Implement**

`linuxblaster_control/ui/theme.py`:

```python
"""The app's look: a dark audio-app theme with a teal accent (chosen by the user).

All colours live here. Widgets set an object name ("card", "nav") or a
"role" property ("heading", "note") and the style sheet does the rest.
"""

from PySide6.QtGui import QColor, QPalette
from PySide6.QtWidgets import QApplication, QStyleFactory

BACKGROUND = "#14161a"
SURFACE = "#1b1e23"
CARD = "#22262d"
BORDER = "#2e333b"
TEXT = "#e7e9ec"
MUTED = "#9aa1ab"
DISABLED = "#5b616b"
ACCENT = "#22c7c7"
ACCENT_DARK = "#168f8f"


def apply_theme(app: QApplication) -> None:
    # Fusion draws the same on every desktop, so the style sheet looks the same too.
    app.setStyle(QStyleFactory.create("Fusion"))
    app.setPalette(palette())
    app.setStyleSheet(style_sheet())


def palette() -> QPalette:
    colours = QPalette()
    roles = {
        QPalette.ColorRole.Window: BACKGROUND,
        QPalette.ColorRole.Base: SURFACE,
        QPalette.ColorRole.AlternateBase: CARD,
        QPalette.ColorRole.Button: SURFACE,
        QPalette.ColorRole.Text: TEXT,
        QPalette.ColorRole.WindowText: TEXT,
        QPalette.ColorRole.ButtonText: TEXT,
        QPalette.ColorRole.Highlight: ACCENT_DARK,
        QPalette.ColorRole.HighlightedText: "#ffffff",
        QPalette.ColorRole.ToolTipBase: CARD,
        QPalette.ColorRole.ToolTipText: TEXT,
        QPalette.ColorRole.PlaceholderText: MUTED,
    }
    for role, colour in roles.items():
        colours.setColor(role, QColor(colour))
    for role in (QPalette.ColorRole.Text, QPalette.ColorRole.WindowText, QPalette.ColorRole.ButtonText):
        colours.setColor(QPalette.ColorGroup.Disabled, role, QColor(DISABLED))
    return colours


def style_sheet() -> str:
    return f"""
QWidget {{ background: {BACKGROUND}; color: {TEXT}; font-size: 10pt; }}
QFrame#card {{ background: {CARD}; border: 1px solid {BORDER}; border-radius: 12px; }}
QFrame#card QLabel, QFrame#card QCheckBox, QFrame#card QWidget#plain {{ background: transparent; }}
QLabel[role="heading"] {{ font-size: 12pt; font-weight: 600; background: transparent; }}
QLabel[role="title"] {{ font-size: 15pt; font-weight: 700; color: {ACCENT}; }}
QLabel[role="note"] {{ color: {MUTED}; font-style: italic; background: transparent; }}
QLabel[role="muted"] {{ color: {MUTED}; background: transparent; }}
QListWidget#nav {{ background: {SURFACE}; border: none; border-radius: 10px; padding: 6px; }}
QListWidget#nav::item {{ padding: 9px 12px; border-radius: 8px; }}
QListWidget#nav::item:selected {{ background: {ACCENT_DARK}; color: #ffffff; }}
QSlider {{ background: transparent; }}
QSlider::groove:horizontal {{ height: 4px; background: {BORDER}; border-radius: 2px; }}
QSlider::sub-page:horizontal {{ background: {ACCENT}; border-radius: 2px; }}
QSlider::handle:horizontal {{ background: {ACCENT}; width: 14px; height: 14px; margin: -6px 0; border-radius: 7px; }}
QSlider::groove:vertical {{ width: 4px; background: {BORDER}; border-radius: 2px; }}
QSlider::add-page:vertical {{ background: {ACCENT}; border-radius: 2px; }}
QSlider::handle:vertical {{ background: {ACCENT}; width: 14px; height: 14px; margin: 0 -6px; border-radius: 7px; }}
QSlider::handle:disabled, QSlider::sub-page:horizontal:disabled, QSlider::add-page:vertical:disabled {{ background: {DISABLED}; }}
QComboBox, QPushButton {{ background: {SURFACE}; border: 1px solid {BORDER}; border-radius: 8px; padding: 5px 10px; }}
QComboBox:hover, QPushButton:hover {{ border-color: {ACCENT}; }}
QComboBox:disabled, QPushButton:disabled {{ color: {DISABLED}; }}
QComboBox QAbstractItemView {{ background: {SURFACE}; selection-background-color: {ACCENT_DARK}; }}
QScrollArea {{ border: none; }}
QStatusBar {{ color: {MUTED}; }}
QToolTip {{ background: {CARD}; color: {TEXT}; border: 1px solid {BORDER}; }}
"""
```

- [ ] **Step 4: Run the tests**

Run: `.venv/bin/pytest tests/ui/test_theme.py -v`
Expected: 2 passed

- [ ] **Step 5: Commit**

```bash
git add linuxblaster_control/ui/theme.py tests/ui/test_theme.py
git commit -m "feat(ui): dark theme with teal accent"
```

---

### Task 4: Toggle look and vertical sliders

**Files:**
- Modify: `linuxblaster_control/ui/controls.py`
- Test: `tests/ui/test_controls.py` (add)

- [ ] **Step 1: Write the failing tests**

Add to `tests/ui/test_controls.py`:

```python
def test_switch_is_drawn_as_a_toggle_and_clickable_everywhere(qtbot):
    from PySide6.QtCore import QPoint

    switch = SwitchButton("Bass")
    qtbot.addWidget(switch)
    switch.set_value(0.0)
    switch.resize(switch.sizeHint())
    assert switch.sizeHint().width() > 36  # the track plus the text
    assert switch.hitButton(QPoint(switch.width() - 2, switch.height() // 2))
    switch.grab()  # painting must not fail


def test_vertical_slider(qtbot):
    from PySide6.QtCore import Qt

    slider = ValueSlider("62", -12.0, 12.0, 0.5, decibels, vertical=True)
    qtbot.addWidget(slider)
    assert slider.slider.orientation() == Qt.Orientation.Vertical
    slider.set_value(0.0)
    chosen = []
    slider.value_chosen.connect(chosen.append)
    slider.slider.setValue(slider.slider.value() + 2)
    assert chosen == [1.0]
```

- [ ] **Step 2: Run them to see them fail**

Run: `.venv/bin/pytest tests/ui/test_controls.py -v`
Expected: FAIL (`vertical` is an unexpected keyword; the toggle size test fails)

- [ ] **Step 3: Implement**

In `linuxblaster_control/ui/controls.py`:

Extend the imports:

```python
from PySide6.QtCore import QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import QCheckBox, QComboBox, QHBoxLayout, QLabel, QSlider, QVBoxLayout, QWidget

from linuxblaster_control.ui import theme
```

In `ValueSlider.__init__`, add a keyword parameter `vertical: bool = False` (after `describe`) and replace the widget creation and layout part with:

```python
        self.label = _plain_label(label)
        orientation = Qt.Orientation.Vertical if vertical else Qt.Orientation.Horizontal
        self.slider = QSlider(orientation)
        self.slider.setRange(0, round((maximum - minimum) / step))
        self.value_text = _plain_label("—")
        if vertical:
            # A band of a hardware-style EQ: value on top, slider, name below.
            self.slider.setMinimumHeight(140)
            layout = QVBoxLayout(self)
            for text in (self.value_text, self.label):
                text.setAlignment(Qt.AlignmentFlag.AlignHCenter)
            layout.addWidget(self.value_text)
            layout.addWidget(self.slider, 1, Qt.AlignmentFlag.AlignHCenter)
            layout.addWidget(self.label)
        else:
            self.value_text.setMinimumWidth(70)
            layout = QHBoxLayout(self)
            layout.addWidget(self.label, 2)
            layout.addWidget(self.slider, 5)
            layout.addWidget(self.value_text, 1)
        layout.setContentsMargins(0, 0, 0, 0)
```

(keep the signal connections and `self._update_enabled()` that follow).

Replace the `SwitchButton` class with:

```python
class SwitchButton(QCheckBox, _DeviceValue):
    """An on/off control drawn as a toggle switch. Emits 1.0 (on) or 0.0 (off)."""

    value_chosen = Signal(float)
    TRACK_WIDTH = 36
    TRACK_HEIGHT = 20
    GAP = 8

    def __init__(self, label: str):
        super().__init__(label)
        # clicked is only sent for the user's clicks, not for setChecked().
        self.clicked.connect(self._on_clicked)
        self._update_enabled()

    def set_value(self, value: float) -> None:
        self.setChecked(value >= 0.5)
        self._mark_known()

    def sizeHint(self) -> QSize:
        text_width = self.fontMetrics().horizontalAdvance(self.text())
        height = max(self.TRACK_HEIGHT, self.fontMetrics().height()) + 4
        return QSize(self.TRACK_WIDTH + self.GAP + text_width + 2, height)

    def hitButton(self, pos) -> bool:
        return self.rect().contains(pos)  # the whole widget, not just Qt's checkbox square

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        enabled, on = self.isEnabled(), self.isChecked()
        top = (self.height() - self.TRACK_HEIGHT) / 2
        if not enabled:
            track = theme.BORDER
        elif on:
            track = theme.ACCENT
        else:
            track = theme.DISABLED
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(track))
        painter.drawRoundedRect(QRectF(0, top, self.TRACK_WIDTH, self.TRACK_HEIGHT), 10, 10)
        knob = self.TRACK_HEIGHT - 4
        knob_left = self.TRACK_WIDTH - knob - 2 if on else 2
        painter.setBrush(QColor("#ffffff" if enabled else theme.MUTED))
        painter.drawEllipse(QRectF(knob_left, top + 2, knob, knob))
        painter.setPen(QColor(theme.TEXT if enabled else theme.DISABLED))
        text_area = QRectF(self.TRACK_WIDTH + self.GAP, 0, self.width() - self.TRACK_WIDTH - self.GAP, self.height())
        painter.drawText(text_area, Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, self.text())

    def _on_clicked(self, checked: bool) -> None:
        self.value_chosen.emit(1.0 if checked else 0.0)
```

- [ ] **Step 4: Run the tests**

Run: `.venv/bin/pytest tests/ui -q`
Expected: all pass

- [ ] **Step 5: Commit**

```bash
git add linuxblaster_control/ui/controls.py tests/ui/test_controls.py
git commit -m "feat(ui): toggle switches and vertical sliders"
```

---

### Task 5: EQ curve widget

**Files:**
- Create: `linuxblaster_control/ui/eq_curve.py`
- Test: `tests/ui/test_eq_curve.py`

- [ ] **Step 1: Write the failing tests**

`tests/ui/test_eq_curve.py`:

```python
import pytest

from linuxblaster_control.ui.eq_curve import DB_RANGE, EqCurve


def test_mapping(qtbot):
    curve = EqCurve()
    qtbot.addWidget(curve)
    assert curve.x_for(20, 200) == pytest.approx(0)
    assert curve.x_for(20_000, 200) == pytest.approx(200)
    assert curve.y_for(0, 100) == pytest.approx(50)
    assert curve.y_for(DB_RANGE, 100) == pytest.approx(0)


def test_points_follow_the_values(qtbot):
    curve = EqCurve()
    qtbot.addWidget(curve)
    curve.set_curve(-4.0, (4.0,) * 10, active=True)
    points = curve.points(300, 120)
    assert len(points) > 50
    assert all(0 <= point.y() <= 120 for point in points)
    curve.resize(300, 160)
    curve.grab()  # painting must not fail


def test_inactive_curve_paints(qtbot):
    curve = EqCurve()
    qtbot.addWidget(curve)
    curve.set_curve(0.0, (0.0,) * 10, active=False)
    curve.resize(300, 160)
    curve.grab()
```

- [ ] **Step 2: Run them to see them fail**

Run: `.venv/bin/pytest tests/ui/test_eq_curve.py -v`
Expected: FAIL with `ModuleNotFoundError`

- [ ] **Step 3: Implement**

`linuxblaster_control/ui/eq_curve.py`:

```python
"""The equalizer's response curve (an approximation, see eq/response.py)."""

import math

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QWidget

from linuxblaster_control.eq.response import log_frequencies, response_db
from linuxblaster_control.ui import theme

LOW, HIGH = 20.0, 20_000.0
DB_RANGE = 18.0  # the view shows -18..+18 dB
GRID_DB = (-12, -6, 0, 6, 12)
GRID_HZ = ((100, "100"), (1000, "1k"), (10_000, "10k"))


class EqCurve(QWidget):
    def __init__(self):
        super().__init__()
        self.setObjectName("plain")
        self.setMinimumHeight(150)
        self.setToolTip("Approximate response: the G6's own filter shapes are not published.")
        self._preamp = 0.0
        self._gains = (0.0,) * 10
        self._active = False

    def set_curve(self, preamp: float, gains, active: bool) -> None:
        self._preamp, self._gains, self._active = preamp, tuple(gains), active
        self.update()

    # --- mapping (public for tests) ----------------------------------------------

    def x_for(self, frequency: float, width: float) -> float:
        return width * math.log(frequency / LOW) / math.log(HIGH / LOW)

    def y_for(self, db: float, height: float) -> float:
        clipped = max(-DB_RANGE, min(DB_RANGE, db))
        return height * (DB_RANGE - clipped) / (2 * DB_RANGE)

    def points(self, width: float, height: float) -> list[QPointF]:
        return [
            QPointF(self.x_for(frequency, width), self.y_for(response_db(frequency, self._preamp, self._gains), height))
            for frequency in log_frequencies(120)
        ]

    # --- painting --------------------------------------------------------------------

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        width, height = self.width(), self.height()
        painter.fillRect(QRectF(0, 0, width, height), QColor(theme.SURFACE))
        self._paint_grid(painter, width, height)
        path = QPainterPath()
        for index, point in enumerate(self.points(width, height)):
            if index == 0:
                path.moveTo(point)
            else:
                path.lineTo(point)
        colour = theme.ACCENT if self._active else theme.DISABLED
        painter.setPen(QPen(QColor(colour), 2.5))
        painter.drawPath(path)

    def _paint_grid(self, painter: QPainter, width: float, height: float) -> None:
        painter.setPen(QPen(QColor(theme.BORDER), 1))
        for db in GRID_DB:
            y = self.y_for(db, height)
            painter.drawLine(QPointF(0, y), QPointF(width, y))
        for frequency, _ in GRID_HZ:
            x = self.x_for(frequency, width)
            painter.drawLine(QPointF(x, 0), QPointF(x, height))
        painter.setPen(QColor(theme.MUTED))
        for frequency, label in GRID_HZ:
            painter.drawText(QPointF(self.x_for(frequency, width) + 4, height - 4), label)
        for db in (-12, 0, 12):
            painter.drawText(QPointF(4, self.y_for(db, height) - 3), f"{db:+d} dB" if db else "0 dB")
```

- [ ] **Step 4: Run the tests**

Run: `.venv/bin/pytest tests/ui/test_eq_curve.py -v`
Expected: 3 passed

- [ ] **Step 5: Commit**

```bash
git add linuxblaster_control/ui/eq_curve.py tests/ui/test_eq_curve.py
git commit -m "feat(ui): equalizer response curve"
```

---

### Task 6: Controller can apply a set of changes

**Files:**
- Modify: `linuxblaster_control/ui/controller.py`
- Test: `tests/ui/test_controller.py` (add)

- [ ] **Step 1: Write the failing test**

Add to `tests/ui/test_controller.py`:

```python
def test_apply_changes_uses_the_verified_order(qtbot):
    controller, worker, mixer = make()
    messages = []
    controller.message.connect(messages.append)
    controller.apply_changes({"eq": 1.0, "eq_preamp": -4.0, "eq_31hz": 4.0, "scout": True})
    assert worker.calls == [("set_feature", "eq_preamp", -4.0), ("set_feature", "eq_31hz", 4.0), ("set_feature", "eq", 1.0)]
    assert any("Scout button" in message for message in messages)
```

- [ ] **Step 2: Run it to see it fail**

Run: `.venv/bin/pytest tests/ui/test_controller.py -v`
Expected: FAIL with `AttributeError: ... 'apply_changes'`

- [ ] **Step 3: Implement**

In `linuxblaster_control/ui/controller.py` add the import

```python
from linuxblaster_control.profiles.apply import apply_changes
```

and the method:

```python
    def apply_changes(self, changes: dict) -> None:
        """Apply several settings at once (a preset, a profile) in the verified order."""
        for note in apply_changes(changes, self._device.worker, self._mixer):
            self.message.emit(note)
```

- [ ] **Step 4: Run the tests**

Run: `.venv/bin/pytest tests/ui/test_controller.py -v`
Expected: all pass

- [ ] **Step 5: Commit**

```bash
git add linuxblaster_control/ui/controller.py tests/ui/test_controller.py
git commit -m "feat(ui): controller applies several changes in order"
```

---

### Task 7: EQ panel and effect cards

Revised after code review: see commit 364edc8.

**Files:**
- Create: `linuxblaster_control/ui/eq_panel.py`, `linuxblaster_control/ui/effect_card.py`
- Test: `tests/ui/test_eq_panel.py`

- [ ] **Step 1: Write the failing tests**

`tests/ui/test_eq_panel.py`:

```python
from linuxblaster_control.eq.presets import BUILT_IN, preset_changes, save_user_preset
from linuxblaster_control.protocol.features import FEATURES
from linuxblaster_control.ui.effect_card import EffectCard
from linuxblaster_control.ui.eq_panel import CUSTOM, EqPanel

from tests.ui.test_panes import FakeController

METAL = next(preset for preset in BUILT_IN if preset.name == "Metal")


def device_values(**changes):
    values = {key: 0.0 for key in FEATURES}
    values.update(changes)
    return values


def make(qtbot, tmp_path, ask_name=lambda: None):
    controller = FakeController()
    panel = EqPanel(controller, presets_dir=tmp_path, ask_name=ask_name)
    qtbot.addWidget(panel)
    return panel, controller


def test_lists_built_in_and_user_presets(qtbot, tmp_path):
    save_user_preset("My Metal", -4.0, (4.5,) + (0.0,) * 9, tmp_path)
    panel, _ = make(qtbot, tmp_path)
    names = [panel.presets.itemText(index) for index in range(panel.presets.count())]
    assert names[:6] == ["Flat", "Rock", "Alternative", "Punk", "Metal", "Loudness"]
    assert names[6:] == ["My Metal"]


def test_picking_a_preset_applies_it(qtbot, tmp_path):
    panel, controller = make(qtbot, tmp_path)
    panel.presets.activated.emit(4)  # Metal
    assert controller.calls == [("apply_changes", preset_changes(METAL))]


def test_device_values_select_the_matching_preset(qtbot, tmp_path):
    panel, _ = make(qtbot, tmp_path)
    panel.show_values(device_values(**preset_changes(METAL)))
    assert panel.presets.currentText() == "Metal"
    assert panel.controls["eq_31hz"].value_text.text() == "+4.0 dB"
    panel.show_values(device_values(**{**preset_changes(METAL), "eq_62hz": 0.5}))
    assert panel.presets.currentIndex() == -1
    assert panel.presets.placeholderText() == CUSTOM


def test_save_current_as_a_preset(qtbot, tmp_path):
    panel, controller = make(qtbot, tmp_path, ask_name=lambda: "Quiet Metal")
    panel.show_values(device_values(eq=1.0, eq_preamp=-2.0, eq_31hz=2.0))
    panel.save_button.click()
    assert "Quiet Metal" in [panel.presets.itemText(index) for index in range(panel.presets.count())]


def test_save_with_a_bad_name_says_why(qtbot, tmp_path):
    panel, controller = make(qtbot, tmp_path, ask_name=lambda: "Metal")
    messages = []
    panel.message.connect(messages.append)
    panel.show_values(device_values())
    panel.save_button.click()
    assert messages and "built-in" in messages[0]


def test_delete_only_for_user_presets(qtbot, tmp_path):
    save_user_preset("Mine", 0.0, (0.0,) * 10, tmp_path)
    panel, _ = make(qtbot, tmp_path)
    panel.presets.setCurrentIndex(0)  # Flat
    assert not panel.delete_button.isEnabled()
    panel.presets.setCurrentIndex(6)  # Mine
    assert panel.delete_button.isEnabled()
    panel.delete_button.click()
    assert panel.presets.count() == 6


def test_effect_card(qtbot):
    controller = FakeController()
    card = EffectCard("bass", ["bass_level"], controller)
    qtbot.addWidget(card)
    assert set(card.controls) == {"bass", "bass_level"}
    card.controls["bass"].set_value(0.0)
    card.controls["bass"].click()
    assert controller.calls == [("set_feature", "bass", 1.0)]
```

- [ ] **Step 2: Run them to see them fail**

Run: `.venv/bin/pytest tests/ui/test_eq_panel.py -v`
Expected: FAIL with `ModuleNotFoundError`

- [ ] **Step 3: Implement**

`linuxblaster_control/ui/effect_card.py`:

```python
"""One SBX effect as a card: its switch as the header, its settings below."""

from functools import partial

from PySide6.QtWidgets import QFrame, QVBoxLayout

from linuxblaster_control.ui.feature_controls import feature_control


class EffectCard(QFrame):
    def __init__(self, switch_key: str, setting_keys: list[str], controller):
        super().__init__()
        self.setObjectName("card")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 12, 14, 12)
        self.controls = {}
        for key in [switch_key, *setting_keys]:
            control = feature_control(key)
            control.value_chosen.connect(partial(controller.set_feature, key))
            self.controls[key] = control
            layout.addWidget(control)
```

`linuxblaster_control/ui/eq_panel.py`:

```python
"""The equalizer card: switch, presets, response curve, preamp and band sliders."""

from functools import partial

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QComboBox, QFrame, QHBoxLayout, QInputDialog, QLabel, QPushButton, QVBoxLayout

from linuxblaster_control.autoeq.fit import BAND_KEYS
from linuxblaster_control.eq.presets import (
    BUILT_IN,
    PresetError,
    current_preset,
    delete_user_preset,
    load_user_presets,
    preset_changes,
    save_user_preset,
)
from linuxblaster_control.protocol.features import FEATURES
from linuxblaster_control.ui.controls import ValueSlider
from linuxblaster_control.ui.eq_curve import EqCurve
from linuxblaster_control.ui.feature_controls import decibels, feature_control

CUSTOM = "Custom"  # shown when the EQ matches no preset
SHORT_LABELS = {"eq_preamp": "Pre"} | {key: FEATURES[key].label.replace(" Hz", "").replace(" kHz", "k") for key in BAND_KEYS}


def _ask_name_with_a_dialog(parent) -> str | None:
    name, ok = QInputDialog.getText(parent, "Save preset", "Name for this equalizer preset:")
    return name if ok else None


class EqPanel(QFrame):
    message = Signal(str)  # something to tell the user briefly

    def __init__(self, controller, presets_dir=None, ask_name=None):
        super().__init__()
        self.setObjectName("card")
        self._controller = controller
        self._presets_dir = presets_dir
        self._ask_name = ask_name or (lambda: _ask_name_with_a_dialog(self))
        self._values: dict = {}
        self._user_presets = []
        self.controls: dict = {}

        title = QLabel("Equalizer")
        title.setProperty("role", "heading")
        self.switch = feature_control("eq")
        self.switch.setText("")
        self.switch.value_chosen.connect(partial(controller.set_feature, "eq"))
        self.controls["eq"] = self.switch
        self.presets = QComboBox()
        self.presets.setPlaceholderText(CUSTOM)
        self.presets.setMinimumWidth(150)
        self.presets.activated.connect(self._apply_preset)
        self.presets.currentIndexChanged.connect(self._update_delete_button)
        self.save_button = QPushButton("Save as…")
        self.save_button.clicked.connect(self._save_current)
        self.delete_button = QPushButton("Delete")
        self.delete_button.clicked.connect(self._delete_selected)

        header = QHBoxLayout()
        header.addWidget(self.switch)
        header.addWidget(title)
        header.addStretch(1)
        for widget in (self.presets, self.save_button, self.delete_button):
            header.addWidget(widget)

        self.curve = EqCurve()
        bands = QHBoxLayout()
        for key in ["eq_preamp", *BAND_KEYS]:
            feature = FEATURES[key]
            slider = ValueSlider(SHORT_LABELS[key], feature.minimum, feature.maximum, feature.step, decibels, vertical=True)
            slider.value_chosen.connect(partial(controller.set_feature, key))
            self.controls[key] = slider
            bands.addWidget(slider)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 14, 16, 14)
        layout.addLayout(header)
        layout.addWidget(self.curve)
        layout.addLayout(bands)
        self.reload_presets()

    # --- presets ---------------------------------------------------------------

    def reload_presets(self, select: str | None = None) -> None:
        self._user_presets, warnings = load_user_presets(self._presets_dir)
        for warning in warnings:
            self.message.emit(warning)
        self.presets.clear()
        for preset in [*BUILT_IN, *self._user_presets]:
            self.presets.addItem(preset.name, preset)
        if select is not None:
            self.presets.setCurrentIndex(self.presets.findText(select))
        else:
            self._select_matching()
        self._update_delete_button()

    def _apply_preset(self, index: int) -> None:
        self._controller.apply_changes(preset_changes(self.presets.itemData(index)))

    def _save_current(self) -> None:
        name = self._ask_name()
        if not name:
            return
        preamp = self._values.get("eq_preamp", 0.0)
        gains = [self._values.get(key, 0.0) for key in BAND_KEYS]
        try:
            preset = save_user_preset(name, preamp, gains, self._presets_dir)
        except (PresetError, OSError) as error:
            self.message.emit(f"Could not save the preset: {error}")
            return
        self.reload_presets(select=preset.name)
        self.message.emit(f"Saved the preset {preset.name!r}.")

    def _delete_selected(self) -> None:
        preset = self.presets.currentData()
        if preset is None or preset.built_in:
            return
        delete_user_preset(preset.name, self._presets_dir)
        self.reload_presets()

    def _update_delete_button(self, *_) -> None:
        preset = self.presets.currentData()
        self.delete_button.setEnabled(preset is not None and not preset.built_in)

    # --- values from the device ------------------------------------------------

    def show_values(self, values: dict) -> None:
        self._values = dict(values)
        for key, control in self.controls.items():
            if key in values:
                control.set_value(values[key])
        gains = [values.get(key, 0.0) for key in BAND_KEYS]
        self.curve.set_curve(values.get("eq_preamp", 0.0), gains, active=values.get("eq") == 1.0)
        self._select_matching()

    def _select_matching(self) -> None:
        match = current_preset(self._values, [*BUILT_IN, *self._user_presets])
        self.presets.setCurrentIndex(self.presets.findText(match.name) if match else -1)

    def set_available(self, available: bool) -> None:
        for control in self.controls.values():
            control.set_available(available)
        for widget in (self.presets, self.save_button):
            widget.setEnabled(available)
        if available:
            self._update_delete_button()
        else:
            self.delete_button.setEnabled(False)
```

- [ ] **Step 4: Run the tests**

Run: `.venv/bin/pytest tests/ui/test_eq_panel.py -v`
Expected: 7 passed

- [ ] **Step 5: Commit**

```bash
git add linuxblaster_control/ui/eq_panel.py linuxblaster_control/ui/effect_card.py tests/ui/test_eq_panel.py
git commit -m "feat(ui): equalizer card with presets and effect cards"
```

---

### Task 8: Panes as cards, SBX pane with the EQ card

**Files:**
- Modify: `linuxblaster_control/ui/panes.py`
- Test: `tests/ui/test_panes.py` (adapt)

- [ ] **Step 1: Write the failing test**

Add to `tests/ui/test_panes.py`:

```python
def test_sbx_pane_has_the_eq_card_and_effect_cards(qtbot):
    from linuxblaster_control.ui.effect_card import EffectCard
    from linuxblaster_control.ui.eq_panel import EqPanel

    pane = SbxPane(FakeController())
    qtbot.addWidget(pane)
    assert isinstance(pane.eq_panel, EqPanel)
    assert len(pane.findChildren(EffectCard)) == 5
    assert {"eq", "eq_62hz", "bass", "surround_distance"} <= set(pane.device_controls)
    pane.show_device(frozenset(FEATURES), state())
    assert pane.eq_panel.controls["eq_62hz"].value_text.text() == "+3.0 dB"


def test_other_panes_use_cards(qtbot):
    from PySide6.QtWidgets import QFrame

    pane = MixerPane(FakeController())
    qtbot.addWidget(pane)
    assert [frame for frame in pane.findChildren(QFrame) if frame.objectName() == "card"]
```

- [ ] **Step 2: Run them to see them fail**

Run: `.venv/bin/pytest tests/ui/test_panes.py -v`
Expected: FAIL (`SbxPane` has no `eq_panel`)

- [ ] **Step 3: Implement**

In `linuxblaster_control/ui/panes.py`:

1. Imports: add `QFrame, QGridLayout` to the QtWidgets import; add

```python
from linuxblaster_control.ui.effect_card import EffectCard
from linuxblaster_control.ui.eq_panel import EqPanel
```

and remove the now unused `QFont` and `BAND_KEYS` imports if nothing else uses them.

2. Replace `_heading` with a role-styled label:

```python
def _heading(text: str) -> QLabel:
    label = QLabel(text)
    label.setTextFormat(Qt.TextFormat.PlainText)
    label.setProperty("role", "heading")
    return label
```

3. In `SettingsPane.__init__`, set `self.note.setProperty("role", "note")`, give the layout comfortable spacing (`self._layout.setContentsMargins(18, 16, 18, 16)`, `self._layout.setSpacing(12)`) and add `self._target = self._layout` as the last line.

4. Add to `SettingsPane`:

```python
    def begin_card(self, title: str) -> None:
        """Following controls go into a new card with this title."""
        card = QFrame()
        card.setObjectName("card")
        layout = QVBoxLayout(card)
        layout.setContentsMargins(16, 14, 16, 14)
        layout.addWidget(_heading(title))
        self._layout.addWidget(card)
        self._target = layout
```

and change `add_widget`, `add_feature` and `add_mixer` to add to `self._target` instead of `self._layout`. `add_heading` stays on `self._layout` (it is not used by the panes any more after this task, but keep it).

5. Replace `SbxPane.__init__` with:

```python
    def __init__(self, controller):
        super().__init__("SBX effects and equalizer", controller)
        self.sbx = SwitchButton("SBX")
        self.sbx.value_chosen.connect(lambda value: controller.set_sbx(value >= 0.5))
        self.add_widget(self.sbx)
        self.eq_panel = EqPanel(controller)
        self.eq_panel.message.connect(controller.message.emit)
        self.add_widget(self.eq_panel)
        self.device_controls.update(self.eq_panel.controls)
        grid = QGridLayout()
        grid.setSpacing(12)
        for index, (switch, settings) in enumerate(EFFECTS):
            card = EffectCard(switch, settings, controller)
            self.device_controls.update(card.controls)
            grid.addWidget(card, index // 3, index % 3)
        self._layout.addLayout(grid)
        self.finish()
```

and add to `SbxPane`:

```python
    def show_device(self, keys, state) -> None:
        super().show_device(keys, state)
        if keys & EQ_KEYS:
            self.eq_panel.show_values(state.values)
```

with the module constant (next to `EFFECTS`):

```python
EQ_KEYS = frozenset({"eq", "eq_preamp", *BAND_KEYS})
```

(keep the `BAND_KEYS` import for this). In `show_availability`, after setting the controls, also call `self.eq_panel.set_available(availability.effects)`.

6. In `PlaybackPane`, `RecordingPane` and `MixerPane`, replace `add_heading(...)` calls with `begin_card(...)` and start each pane with a card:
   - Playback: `self.begin_card("Output")` before adding output, DAC filter and Direct Mode.
   - Recording: `self.begin_card("Microphone")` before noise reduction; `self.begin_card("Recording source and levels")` where the heading was.
   - Mixer: `self.begin_card("Output")` before the speaker controls; `self.begin_card("Monitoring (hear an input on the output)")` where the heading was.

`FakeController` in the tests has no `message` signal: give it one by changing the test helper to

```python
class FakeController:
    def __init__(self):
        self.calls = []

    class _Signal:
        def __init__(self):
            self.emitted = []

        def emit(self, text):
            self.emitted.append(text)

    def __getattr__(self, name):
        if name == "message":
            value = FakeController._Signal()
            self.__dict__["message"] = value
            return value
        return lambda *args: self.calls.append((name, *args))
```

- [ ] **Step 4: Run the tests**

Run: `.venv/bin/pytest tests/ui -q`
Expected: all pass (adjust no assertions; if an existing pane test fails because a control moved into a card, it still finds it through `device_controls` / `mixer_controls`)

- [ ] **Step 5: Commit**

```bash
git add linuxblaster_control/ui/panes.py tests/ui/test_panes.py
git commit -m "feat(ui): panes as cards, SBX pane with the equalizer card"
```

---

### Task 9: Sidebar, theme on start, screenshot tool

**Files:**
- Modify: `linuxblaster_control/ui/window.py`, `linuxblaster_control/ui/app.py`
- Create: `linuxblaster_control/tools/screenshot.py`
- Test: `tests/ui/test_window.py` (add), `tests/tools/test_screenshot.py`

- [ ] **Step 1: Write the failing tests**

Add to `tests/ui/test_window.py`:

```python
def test_sidebar_has_title_navigation_and_status(qtbot):
    window = make(qtbot)
    assert window.title.text() == "Linuxblaster"
    assert window.nav.objectName() == "nav"
    assert window.status_text.parent() is window.sidebar
```

`tests/tools/test_screenshot.py`:

```python
from linuxblaster_control.tools.screenshot import render


def test_render_writes_a_png(qtbot, tmp_path):
    path = tmp_path / "window.png"
    render(path, pane=0)
    assert path.read_bytes()[:8] == b"\x89PNG\r\n\x1a\n"
```

- [ ] **Step 2: Run them to see them fail**

Run: `.venv/bin/pytest tests/ui/test_window.py tests/tools/test_screenshot.py -v`
Expected: FAIL

- [ ] **Step 3: Implement**

In `linuxblaster_control/ui/window.py`:

- In `MainWindow.__init__`, replace the `main = QWidget()` … `layout.addWidget(self.stack, 1)` block with a sidebar:

```python
        self.nav.setObjectName("nav")
        self.title = QLabel("Linuxblaster")
        self.title.setProperty("role", "title")
        self.status_text = QLabel()
        self.status_text.setTextFormat(Qt.TextFormat.PlainText)
        self.status_text.setProperty("role", "muted")
        self.status_text.setWordWrap(True)
        self.sidebar = QWidget()
        self.sidebar.setFixedWidth(190)
        side = QVBoxLayout(self.sidebar)
        side.setContentsMargins(12, 16, 8, 16)
        side.addWidget(self.title)
        side.addSpacing(12)
        side.addWidget(self.nav, 1)
        side.addWidget(self.status_text)
        self.status_text.setParent(self.sidebar)

        main = QWidget()
        layout = QHBoxLayout(main)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.sidebar)
        layout.addWidget(self.stack, 1)
```

- Remove `self.nav.setFixedWidth(150)` (the sidebar has the width), and remove the later block that created `self.status_text` and added it to the status bar (it lives in the sidebar now; the status bar stays for messages).
- Add `QVBoxLayout` to the QtWidgets import.
- Join the status parts with line breaks instead of " · " so they fit the sidebar: `self.status_text.setText("\n".join(parts))`. Update the existing window test that checks for "Speakers" — it still passes.
- `self.resize(1100, 760)` instead of `900, 650`.

In `linuxblaster_control/ui/app.py`, in `main()`, call `apply_theme(app)` right after creating the `QApplication` (import `from linuxblaster_control.ui.theme import apply_theme`).

`linuxblaster_control/tools/screenshot.py`:

```python
"""Render the main window offscreen to a PNG, with sample values. No device needed.

Usage:
    QT_QPA_PLATFORM=offscreen python -m linuxblaster_control.tools.screenshot OUT.png [--pane N]
"""

import argparse
import sys
from pathlib import Path

from PySide6.QtWidgets import QApplication

from linuxblaster_control.device.state import Connection, DeviceState
from linuxblaster_control.eq.presets import BUILT_IN, preset_changes
from linuxblaster_control.mixer.controls import MIXER_CONTROLS, MixerKind
from linuxblaster_control.protocol.features import FEATURES
from linuxblaster_control.protocol.rules import GlobalStatus
from linuxblaster_control.ui.theme import apply_theme
from linuxblaster_control.ui.window import MainWindow


class _NoController:
    """Accepts every request and does nothing: the screenshot only shows values."""

    class _Signal:
        def emit(self, *args):
            pass

        def connect(self, *args):
            pass

    message = _Signal()

    def __getattr__(self, name):
        return lambda *args: None


def sample_state() -> DeviceState:
    values = {key: 0.0 for key in FEATURES}
    values.update(surround=1.0, surround_level=0.4, surround_distance=80.0, crystalizer_level=0.5, bass=1.0, bass_level=0.6)
    values.update(preset_changes(next(preset for preset in BUILT_IN if preset.name == "Metal")))
    return DeviceState(Connection.CONNECTED, values, GlobalStatus(sbx=True, scout=False, noise_reduction=True), 0x02, 0x01)


def sample_mixer() -> dict:
    values = {}
    for key, control in MIXER_CONTROLS.items():
        if control.kind is MixerKind.VOLUME:
            values[key] = -20.0
        elif control.kind is MixerKind.SWITCH:
            values[key] = True
        else:
            values[key] = 0
    return values


def render(path: Path, pane: int = 0) -> None:
    app = QApplication.instance() or QApplication([])
    apply_theme(app)
    window = MainWindow(_NoController())
    state = sample_state()
    window.show_connection(Connection.CONNECTED)
    window.show_device_state(frozenset(FEATURES) | {"status", "output", "dac_filter"}, state)
    mixer = sample_mixer()
    window.show_mixer_values(frozenset(mixer), mixer)
    window.nav.setCurrentRow(pane)
    window.resize(1100, 760)
    window.show()
    app.processEvents()
    window.grab().save(str(path))
    window.close()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Render the main window to a PNG.")
    parser.add_argument("output", type=Path)
    parser.add_argument("--pane", type=int, default=0, help="0 SBX & EQ, 1 Playback, 2 Recording, 3 Mixer")
    args = parser.parse_args(argv)
    render(args.output, args.pane)
    return 0


if __name__ == "__main__":
    sys.exit(main())
```

- [ ] **Step 4: Run the tests**

Run: `.venv/bin/pytest -q`
Expected: all pass

- [ ] **Step 5: Commit**

```bash
git add linuxblaster_control/ui/window.py linuxblaster_control/ui/app.py linuxblaster_control/tools/screenshot.py tests/ui/test_window.py tests/tools/test_screenshot.py
git commit -m "feat(ui): sidebar, theme on start, screenshot tool"
```

---

### Task 10: Look review and live check

- [ ] **Step 1: Screenshots**

```bash
S=/tmp/claude-1000/-home-user-Workspace-fun-linuxblaster-control/300e14a3-d286-46e1-9fee-a6f53f7d5613/scratchpad
for pane in 0 1 2 3; do QT_QPA_PLATFORM=offscreen .venv/bin/python -m linuxblaster_control.tools.screenshot "$S/look-$pane.png" --pane $pane; done
```

Look at the four PNGs (controller). Fix obvious layout problems (cut-off text, overlapping widgets, unreadable contrast) before showing the user; keep each fix small and committed.

- [ ] **Step 2: Live check with the user**

Ask first, then start `.venv/bin/python -m linuxblaster_control`. Ask the user:

1. Does the new look work for them?
2. EQ presets: pick Metal → curve and sliders show it, sound changes; pick Flat → back.
3. Save the current EQ as their own preset, pick another, pick theirs again.
4. Anything they'd change in the preset curves for their speakers?

Record answers in `docs/evidence/ui-live-2026-11-27.txt` and commit.

---

## Done when

- `.venv/bin/pytest` passes.
- The app has the dark teal look, the EQ card with curve, vertical bands and presets, and user presets can be saved, applied and deleted.
- The user has seen it live and is OK with the look (or their changes are noted for a follow-up).
