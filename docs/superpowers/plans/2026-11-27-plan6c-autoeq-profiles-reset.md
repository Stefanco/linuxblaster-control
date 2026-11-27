# Plan 6c: AutoEq Dialog, Profiles and Reset All — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Finish the UI: an AutoEq dialog (search, variants, preview curve with fit notes, apply, update database, download on demand), saving and loading profiles from the sidebar, and a Reset All button.

**Architecture:** Everything below the UI exists (Plans 4 and 5). Downloads run in a background thread through a tiny helper (`ui/background.py`); results are handed back to the UI thread, which alone touches the AutoEq database. Profile save/load logic lives in `ui/profile_actions.py` as plain functions (testable without dialogs); file pickers and confirmations are injectable. Reset All uses device defaults recorded from the never-configured G6.

**Tech Stack:** Python 3.11+, PySide6 6.12, pytest + pytest-qt (offscreen).

**Spec:** §4.7 (Reset All), §6 (AutoEq), §8.1 (profiles). **Evidence:** `docs/evidence/params-speakers-2026-11-27.txt` (defaults), `docs/protocol.md`.

---

## Reset All defaults

Values the G6 reported before it was ever configured (first live dump, 2026-11-27), and SBX off. Not touched: output, DAC filter, mixer, Direct Mode, Scout.

| Setting | Default |
|---|---|
| surround / level / distance | off / 0.12 / 80 |
| dialog_plus / level | off / 0 |
| smart_volume / level | off / 0 |
| crystalizer / level | on / 0.5 |
| bass / level | off / 0.5 |
| eq / preamp / bands | off / 0 / all 0 |
| noise_reduction / level | on / 0 |
| SBX | off |

(Crystalizer "on" is what the device reported; with SBX off it has no effect.)

## File structure

| File | Responsibility |
|---|---|
| `linuxblaster_control/protocol/defaults.py` | Reset All values |
| `linuxblaster_control/autoeq/update.py` | (modify) `download_index` returns parsed entries without touching the database |
| `linuxblaster_control/ui/background.py` | Run a function in a worker thread, deliver the result on the UI thread |
| `linuxblaster_control/ui/autoeq_dialog.py` | The AutoEq dialog |
| `linuxblaster_control/ui/eq_panel.py` | (modify) "AutoEq…" button |
| `linuxblaster_control/ui/profile_actions.py` | Save/load profile logic |
| `linuxblaster_control/ui/panes.py` | (modify) Reset button in the SBX pane |
| `linuxblaster_control/ui/window.py` | (modify) open the AutoEq dialog, profile buttons in the sidebar |

---

### Task 1: Reset All

**Files:**
- Create: `linuxblaster_control/protocol/defaults.py`
- Modify: `linuxblaster_control/ui/panes.py`
- Test: `tests/protocol/test_defaults.py`, `tests/ui/test_panes.py` (add)

- [ ] **Step 1: Write the failing tests**

`tests/protocol/test_defaults.py`:

```python
from linuxblaster_control.protocol.defaults import RESET_CHANGES
from linuxblaster_control.protocol.features import FEATURES
from linuxblaster_control.protocol.rules import SBX, write_order


def test_every_feature_has_a_default_within_its_range():
    for key, feature in FEATURES.items():
        assert key in RESET_CHANGES
        assert feature.minimum <= RESET_CHANGES[key] <= feature.maximum


def test_reset_switches_sbx_off_last():
    assert write_order(RESET_CHANGES)[-1] == (SBX, 0.0)


def test_recorded_defaults():
    assert RESET_CHANGES["surround_level"] == 0.12
    assert RESET_CHANGES["surround_distance"] == 80.0
    assert RESET_CHANGES["eq"] == 0.0
    assert RESET_CHANGES["eq_62hz"] == 0.0
```

Add to `tests/ui/test_panes.py`:

```python
def test_reset_asks_and_applies_the_defaults(qtbot):
    from linuxblaster_control.protocol.defaults import RESET_CHANGES

    controller = FakeController()
    pane = SbxPane(controller, confirm=lambda text: True)
    qtbot.addWidget(pane)
    pane.reset_button.click()
    assert controller.calls == [("apply_changes", RESET_CHANGES)]


def test_reset_can_be_cancelled(qtbot):
    controller = FakeController()
    pane = SbxPane(controller, confirm=lambda text: False)
    qtbot.addWidget(pane)
    pane.reset_button.click()
    assert controller.calls == []
```

- [ ] **Step 2: Run them to see them fail**

Run: `.venv/bin/pytest tests/protocol/test_defaults.py tests/ui/test_panes.py -v`
Expected: FAIL (`ModuleNotFoundError`; `SbxPane` has no `confirm`)

- [ ] **Step 3: Implement**

`linuxblaster_control/protocol/defaults.py`:

```python
"""What Reset All sets: the values the G6 reported before it was ever configured.

Source: the first live dump, docs/evidence/params-speakers-2026-11-27.txt
(spec §4.7). Reset All covers the SBX effects, the EQ and noise reduction,
and switches SBX off last. It does not touch the output, the DAC filter,
the mixer, Direct Mode or Scout Mode.
"""

from linuxblaster_control.protocol.rules import SBX

_EQ_KEYS = ["eq_preamp", "eq_31hz", "eq_62hz", "eq_125hz", "eq_250hz", "eq_500hz",
            "eq_1khz", "eq_2khz", "eq_4khz", "eq_8khz", "eq_16khz"]

DEFAULTS: dict[str, float] = {
    "surround": 0.0,
    "surround_level": 0.12,
    "surround_distance": 80.0,
    "dialog_plus": 0.0,
    "dialog_plus_level": 0.0,
    "smart_volume": 0.0,
    "smart_volume_level": 0.0,
    "crystalizer": 1.0,  # what the device reported; with SBX off it has no effect
    "crystalizer_level": 0.5,
    "bass": 0.0,
    "bass_level": 0.5,
    "eq": 0.0,
    **{key: 0.0 for key in _EQ_KEYS},
    "noise_reduction": 1.0,
    "noise_reduction_level": 0.0,
}

# Everything Reset All writes, SBX included (rules.write_order puts it last).
RESET_CHANGES: dict[str, float] = {**DEFAULTS, SBX: 0.0}
```

In `linuxblaster_control/ui/panes.py`:

- Imports: add `QHBoxLayout, QMessageBox, QPushButton` to the QtWidgets import (keep what's there) and `from linuxblaster_control.protocol.defaults import RESET_CHANGES`.
- Add a module constant and helper:

```python
RESET_QUESTION = (
    "Reset all SBX effects, the equalizer and noise reduction to the G6's own defaults?\n"
    "The output, DAC filter, mixer and Direct Mode stay as they are."
)


def _confirm_with_a_dialog(parent, text: str) -> bool:
    answer = QMessageBox.question(parent, "Reset All", text)
    return answer == QMessageBox.StandardButton.Yes
```

- Change `SbxPane.__init__(self, controller)` to `SbxPane.__init__(self, controller, confirm=None)` and replace `self.add_widget(self.sbx)` with a header row:

```python
        self._confirm = confirm or (lambda text: _confirm_with_a_dialog(self, text))
        self.reset_button = QPushButton("Reset All")
        self.reset_button.clicked.connect(self._reset_all)
        header = QHBoxLayout()
        header.addWidget(self.sbx)
        header.addStretch(1)
        header.addWidget(self.reset_button)
        self._layout.addLayout(header)
```

- Add the method:

```python
    def _reset_all(self) -> None:
        if self._confirm(RESET_QUESTION):
            self._controller.apply_changes(RESET_CHANGES)
```

(the `self._controller` attribute is set by `SettingsPane.__init__`).

- [ ] **Step 4: Run the tests**

Run: `.venv/bin/pytest -q`
Expected: all pass

- [ ] **Step 5: Commit**

```bash
git add linuxblaster_control/protocol/defaults.py linuxblaster_control/ui/panes.py tests/protocol/test_defaults.py tests/ui/test_panes.py
git commit -m "feat: Reset All to the G6's own defaults"
```

---

### Task 2: Download the index without touching the database

The database must only be changed on the UI thread. The download runs in the background and returns parsed entries; the UI thread adds them.

**Files:**
- Modify: `linuxblaster_control/autoeq/update.py`
- Test: `tests/autoeq/test_update.py` (add)

- [ ] **Step 1: Write the failing test**

Add to `tests/autoeq/test_update.py`:

```python
def test_download_index_returns_entries_and_caches(tmp_path):
    from linuxblaster_control.autoeq.update import download_index

    cache = Cache(tmp_path)
    entries = download_index(cache, FakeFetch({INDEX_URL: INDEX_TEXT}))
    assert [entry.name for entry in entries] == ["Brand New"]
    assert cache.get(INDEX_URL) == INDEX_TEXT
```

- [ ] **Step 2: Run it to see it fail**

Run: `.venv/bin/pytest tests/autoeq/test_update.py -v`
Expected: FAIL with `ImportError: cannot import name 'download_index'`

- [ ] **Step 3: Implement**

In `linuxblaster_control/autoeq/update.py`, add (and make `update_index` use it):

```python
def download_index(cache: Cache, fetch=fetch_text) -> list[IndexEntry]:
    """Download the newest index and cache it. Doesn't touch any database,
    so it can run in a background thread."""
    text = fetch(INDEX_URL, INDEX_MAX_BYTES)
    cache.put(INDEX_URL, text)
    return parse_index(text)


def update_index(database: Database, cache: Cache, fetch=fetch_text) -> int:
    """Download the newest index. Returns how many headphones were added."""
    return database.add_index(download_index(cache, fetch))
```

Import `IndexEntry` from `linuxblaster_control.autoeq.index` next to `parse_index`.

- [ ] **Step 4: Run the tests**

Run: `.venv/bin/pytest tests/autoeq -q`
Expected: all pass

- [ ] **Step 5: Commit**

```bash
git add linuxblaster_control/autoeq/update.py tests/autoeq/test_update.py
git commit -m "feat(autoeq): download the index without touching the database"
```

---

### Task 3: Background helper

**Files:**
- Create: `linuxblaster_control/ui/background.py`
- Test: `tests/ui/test_background.py`

- [ ] **Step 1: Write the failing tests**

`tests/ui/test_background.py`:

```python
import threading

from linuxblaster_control.ui.background import run_in_background


def test_result_arrives_on_the_ui_thread(qtbot):
    results, threads = [], []

    def work():
        threads.append(threading.get_ident())
        return 42

    run_in_background(work, on_done=results.append, on_failed=lambda error: None)
    qtbot.waitUntil(lambda: results == [42], timeout=3000)
    assert threads[0] != threading.get_ident()  # the work ran elsewhere


def test_errors_are_delivered(qtbot):
    errors = []

    def work():
        raise ValueError("broken")

    run_in_background(work, on_done=lambda result: None, on_failed=errors.append)
    qtbot.waitUntil(lambda: len(errors) == 1, timeout=3000)
    assert str(errors[0]) == "broken"
```

- [ ] **Step 2: Run them to see them fail**

Run: `.venv/bin/pytest tests/ui/test_background.py -v`
Expected: FAIL with `ModuleNotFoundError`

- [ ] **Step 3: Implement**

`linuxblaster_control/ui/background.py`:

```python
"""Run slow work (downloads) in a thread pool and hand the result to the UI thread.

The callbacks run on the UI thread, so they may touch widgets and the AutoEq
database. The work itself must not touch either.
"""

from collections.abc import Callable

from PySide6.QtCore import QObject, QRunnable, QThreadPool, Signal

# Jobs whose signals are still waiting to be delivered; without a reference
# Python could delete the signal object before Qt delivers the result.
_running: set = set()


class _Signals(QObject):
    done = Signal(object)
    failed = Signal(object)


class _Job(QRunnable):
    def __init__(self, work: Callable[[], object], signals: _Signals):
        super().__init__()
        self._work = work
        self._signals = signals

    def run(self) -> None:  # in a pool thread
        try:
            result = self._work()
        except Exception as error:  # any failure goes back to the UI as a value
            self._signals.failed.emit(error)
        else:
            self._signals.done.emit(result)


def run_in_background(work: Callable[[], object], on_done: Callable[[object], None], on_failed: Callable[[Exception], None]) -> None:
    signals = _Signals()
    _running.add(signals)

    def finish(callback, value):
        _running.discard(signals)
        callback(value)

    signals.done.connect(lambda result: finish(on_done, result))
    signals.failed.connect(lambda error: finish(on_failed, error))
    QThreadPool.globalInstance().start(_Job(work, signals))
```

Note: `_Signals` is created on the UI thread, so its signals are delivered there (queued) even though they are emitted from a pool thread.

- [ ] **Step 4: Run the tests**

Run: `.venv/bin/pytest tests/ui/test_background.py -v`
Expected: 2 passed

- [ ] **Step 5: Commit**

```bash
git add linuxblaster_control/ui/background.py tests/ui/test_background.py
git commit -m "feat(ui): run downloads in the background"
```

---

### Task 4: AutoEq dialog

Revised after code review: see commit bd21fcb.

**Files:**
- Create: `linuxblaster_control/ui/autoeq_dialog.py`
- Test: `tests/ui/test_autoeq_dialog.py`

- [ ] **Step 1: Write the failing tests**

`tests/ui/test_autoeq_dialog.py`:

```python
from linuxblaster_control.autoeq.cache import Cache
from linuxblaster_control.autoeq.database import Database, Entry
from linuxblaster_control.autoeq.fetch import FetchError
from linuxblaster_control.autoeq.fit import device_changes, fit_to_device
from linuxblaster_control.autoeq.paths import fixed_band_eq_url
from linuxblaster_control.autoeq.profile import EqProfile, parse_fixed_band_eq
from linuxblaster_control.autoeq.update import INDEX_URL
from linuxblaster_control.ui.autoeq_dialog import AutoEqDialog

from tests.autoeq.test_profile import HD600 as HD600_TEXT
from tests.ui.test_panes import FakeController

HD600 = parse_fixed_band_eq(HD600_TEXT)
BUNDLED = Entry("Sennheiser HD 600", "oratory1990", None, ("oratory1990", "over-ear", "Sennheiser HD 600"), HD600)
NOT_DOWNLOADED = Entry("Brand New", "t", "R", ("t", "r", "Brand New"), None)


def run_now(work, on_done, on_failed):
    """Run 'background' work immediately, for tests."""
    try:
        result = work()
    except Exception as error:
        on_failed(error)
    else:
        on_done(result)


def make(qtbot, tmp_path, files=None, speakers=False):
    controller = FakeController()

    def fetch(url, max_bytes):
        if files is None or url not in files:
            raise FetchError("offline")
        return files[url]

    dialog = AutoEqDialog(
        controller,
        Database([BUNDLED, NOT_DOWNLOADED]),
        Cache(tmp_path),
        output_is_speakers=speakers,
        fetch=fetch,
        run=run_now,
    )
    qtbot.addWidget(dialog)
    return dialog, controller


def test_search_lists_names_as_plain_text(qtbot, tmp_path):
    dialog, _ = make(qtbot, tmp_path)
    dialog.search.setText("hd600")
    assert [dialog.results.item(i).text() for i in range(dialog.results.count())] == ["Sennheiser HD 600"]


def test_picking_a_variant_previews_the_fitted_profile(qtbot, tmp_path):
    dialog, _ = make(qtbot, tmp_path)
    dialog.search.setText("hd600")
    dialog.results.setCurrentRow(0)
    dialog.variants.setCurrentRow(0)
    assert dialog.apply_button.isEnabled()
    assert "moved -1.5 dB into every band" in dialog.notes.text()


def test_apply_sends_the_fitted_changes(qtbot, tmp_path):
    dialog, controller = make(qtbot, tmp_path)
    dialog.search.setText("hd600")
    dialog.results.setCurrentRow(0)
    dialog.variants.setCurrentRow(0)
    dialog.apply_button.click()
    assert controller.calls == [("apply_changes", device_changes(fit_to_device(HD600)))]


def test_entry_that_is_not_downloaded_is_fetched_when_picked(qtbot, tmp_path):
    url = fixed_band_eq_url(NOT_DOWNLOADED.path)
    dialog, _ = make(qtbot, tmp_path, files={url: HD600_TEXT})
    dialog.search.setText("brand new")
    dialog.results.setCurrentRow(0)
    dialog.variants.setCurrentRow(0)
    assert dialog.apply_button.isEnabled()


def test_download_failure_is_shown(qtbot, tmp_path):
    dialog, _ = make(qtbot, tmp_path)
    dialog.search.setText("brand new")
    dialog.results.setCurrentRow(0)
    dialog.variants.setCurrentRow(0)
    assert not dialog.apply_button.isEnabled()
    assert "offline" in dialog.status.text()


def test_update_database_adds_new_headphones(qtbot, tmp_path):
    index = "# Index\n- [Shiny New](./t/r/Shiny%20New) by t\n"
    dialog, _ = make(qtbot, tmp_path, files={INDEX_URL: index})
    dialog.update_button.click()
    assert "1 new" in dialog.status.text()
    dialog.search.setText("shiny")
    assert dialog.results.count() == 1


def test_speakers_note(qtbot, tmp_path):
    dialog, _ = make(qtbot, tmp_path, speakers=True)
    assert not dialog.speakers_note.isHidden()
    dialog2, _ = make(qtbot, tmp_path, speakers=False)
    assert dialog2.speakers_note.isHidden()
```

- [ ] **Step 2: Run them to see them fail**

Run: `.venv/bin/pytest tests/ui/test_autoeq_dialog.py -v`
Expected: FAIL with `ModuleNotFoundError`

- [ ] **Step 3: Implement**

`linuxblaster_control/ui/autoeq_dialog.py`:

```python
"""Pick a headphone from AutoEq, preview the fitted curve, apply it.

Names, testers and rigs come from a downloaded index: list widgets show them
as plain text. Downloads run in the background; only this (UI) thread
changes the database.
"""

from PySide6.QtWidgets import (
    QDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QPushButton,
    QVBoxLayout,
)

from linuxblaster_control.autoeq.fetch import fetch_text
from linuxblaster_control.autoeq.fit import device_changes, fit_to_device
from linuxblaster_control.autoeq.update import download_index, profile_for
from linuxblaster_control.ui.background import run_in_background
from linuxblaster_control.ui.eq_curve import EqCurve

SEARCH_LIMIT = 100
SPEAKERS_NOTE = "AutoEq corrects headphones. Your G6 output is set to Speakers."


def _note(text: str = "") -> QLabel:
    label = QLabel(text)
    label.setProperty("role", "note")
    label.setWordWrap(True)
    return label


class AutoEqDialog(QDialog):
    def __init__(self, controller, database, cache, output_is_speakers: bool, fetch=fetch_text, run=run_in_background):
        super().__init__()
        self.setWindowTitle("AutoEq")
        self.resize(820, 560)
        self._controller = controller
        self._database = database
        self._cache = cache
        self._fetch = fetch
        self._run = run
        self._entries = []
        self._fitted = None

        self.search = QLineEdit()
        self.search.setPlaceholderText("Search headphones, e.g. hd600")
        self.results = QListWidget()
        self.variants = QListWidget()
        self.curve = EqCurve()
        self.notes = _note()
        self.status = _note()
        self.speakers_note = _note(SPEAKERS_NOTE)
        self.speakers_note.setVisible(output_is_speakers)
        self.update_button = QPushButton("Update database")
        self.apply_button = QPushButton("Apply")
        self.apply_button.setEnabled(False)
        close_button = QPushButton("Close")

        lists = QHBoxLayout()
        lists.addWidget(self.results, 3)
        lists.addWidget(self.variants, 2)
        buttons = QHBoxLayout()
        buttons.addWidget(self.update_button)
        buttons.addStretch(1)
        buttons.addWidget(self.apply_button)
        buttons.addWidget(close_button)
        layout = QVBoxLayout(self)
        for widget in (self.speakers_note, self.search):
            layout.addWidget(widget)
        layout.addLayout(lists, 1)
        layout.addWidget(self.curve)
        layout.addWidget(self.notes)
        layout.addWidget(self.status)
        layout.addLayout(buttons)

        self.search.textChanged.connect(self._search)
        self.results.currentTextChanged.connect(self._show_variants)
        self.variants.currentRowChanged.connect(self._pick_variant)
        self.apply_button.clicked.connect(self._apply)
        self.update_button.clicked.connect(self._update_database)
        close_button.clicked.connect(self.reject)
        self.status.setText(f"{len(database.entries)} headphone profiles ({database.source or 'no bundled database'}).")

    # --- searching and picking -------------------------------------------------

    def _search(self, text: str) -> None:
        self.results.clear()
        self.results.addItems(self._database.search(text, SEARCH_LIMIT))

    def _show_variants(self, name: str) -> None:
        self._entries = self._database.variants(name) if name else []
        self.variants.clear()
        for entry in self._entries:
            self.variants.addItem(entry.label if entry.profile else f"{entry.label} (download)")
        self._show_fitted(None)

    def _pick_variant(self, row: int) -> None:
        if not 0 <= row < len(self._entries):
            self._show_fitted(None)
            return
        entry = self._entries[row]
        if entry.profile is not None:
            self._show_fitted(entry.profile)
            return
        self.status.setText(f"Downloading {entry.name}…")
        self._run(
            lambda: profile_for(entry, self._cache, self._fetch),
            lambda profile: self._downloaded(entry, profile),
            lambda error: self.status.setText(f"Download failed: {error}"),
        )

    def _downloaded(self, entry, profile) -> None:
        self._database.with_profile(entry, profile)
        self.status.setText(f"Downloaded {entry.name}.")
        if self._entries and self.variants.currentRow() >= 0 and self._entries[self.variants.currentRow()].path == entry.path:
            self._show_fitted(profile)

    def _show_fitted(self, profile) -> None:
        if profile is None:
            self._fitted = None
            self.curve.set_curve(0.0, (0.0,) * 10, active=False)
            self.notes.setText("")
            self.apply_button.setEnabled(False)
            return
        self._fitted = fit_to_device(profile)
        self.curve.set_curve(self._fitted.preamp, self._fitted.gains, active=True)
        self.notes.setText("\n".join(self._fitted.notes))
        self.apply_button.setEnabled(True)

    # --- actions ---------------------------------------------------------------

    def _apply(self) -> None:
        if self._fitted is None:
            return
        self._controller.apply_changes(device_changes(self._fitted))
        self.status.setText("Applied to the G6's equalizer.")

    def _update_database(self) -> None:
        self.update_button.setEnabled(False)
        self.status.setText("Downloading the AutoEq index…")
        self._run(lambda: download_index(self._cache, self._fetch), self._index_downloaded, self._update_failed)

    def _index_downloaded(self, entries) -> None:
        added = self._database.add_index(entries)
        self.update_button.setEnabled(True)
        self.status.setText(f"Database updated: {added} new headphones.")
        self._search(self.search.text())

    def _update_failed(self, error) -> None:
        self.update_button.setEnabled(True)
        self.status.setText(f"Update failed: {error}")
```

- [ ] **Step 4: Run the tests**

Run: `.venv/bin/pytest tests/ui/test_autoeq_dialog.py -v`
Expected: 7 passed

- [ ] **Step 5: Commit**

```bash
git add linuxblaster_control/ui/autoeq_dialog.py tests/ui/test_autoeq_dialog.py
git commit -m "feat(ui): AutoEq dialog with search, preview, download and apply"
```

---

### Task 5: Open AutoEq from the EQ card

**Files:**
- Modify: `linuxblaster_control/ui/eq_panel.py`, `linuxblaster_control/ui/window.py`
- Test: `tests/ui/test_eq_panel.py`, `tests/ui/test_window.py` (add)

- [ ] **Step 1: Write the failing tests**

Add to `tests/ui/test_eq_panel.py`:

```python
def test_autoeq_button_asks_for_the_dialog(qtbot, tmp_path):
    panel, _ = make(qtbot, tmp_path)
    asked = []
    panel.autoeq_requested.connect(lambda: asked.append(True))
    panel.autoeq_button.click()
    assert asked == [True]
```

Add to `tests/ui/test_window.py`:

```python
def test_autoeq_dialog_opens_with_the_output(qtbot):
    opened = []
    window = MainWindow(FakeController(), open_autoeq=lambda output_is_speakers: opened.append(output_is_speakers))
    qtbot.addWidget(window)
    window.show_device_state(frozenset(FEATURES) | {"status", "output"}, state())
    window.sbx_pane.eq_panel.autoeq_button.click()
    assert opened == [True]  # the sample state's output is Speakers
```

- [ ] **Step 2: Run them to see them fail**

Run: `.venv/bin/pytest tests/ui/test_eq_panel.py tests/ui/test_window.py -v`
Expected: FAIL (no `autoeq_button` / `open_autoeq`)

- [ ] **Step 3: Implement**

In `linuxblaster_control/ui/eq_panel.py`:
- add `autoeq_requested = Signal()` next to `message`;
- in `__init__`, create `self.autoeq_button = QPushButton("AutoEq…")`, connect `self.autoeq_button.clicked.connect(self.autoeq_requested.emit)`, and add it to the header after `self.delete_button`;
- in `set_available`, also `self.autoeq_button.setEnabled(available)`.

In `linuxblaster_control/ui/window.py`:
- `MainWindow.__init__(self, controller, open_autoeq=None)`; store `self._controller = controller` and `self._open_autoeq = open_autoeq or self._open_autoeq_dialog`;
- after the panes are built: `self.sbx_pane.eq_panel.autoeq_requested.connect(self._autoeq_requested)`;
- add:

```python
    def _autoeq_requested(self) -> None:
        output = self._state.output if self._state is not None else None
        self._open_autoeq(output == OUTPUT_SPEAKERS)

    def _open_autoeq_dialog(self, output_is_speakers: bool) -> None:
        # The database is loaded on first use, so starting the app stays quick.
        if self._autoeq_database is None:
            self._autoeq_cache = Cache(default_cache_dir())
            self._autoeq_database = load_bundled()
            load_cached_index(self._autoeq_database, self._autoeq_cache)
        dialog = AutoEqDialog(self._controller, self._autoeq_database, self._autoeq_cache, output_is_speakers)
        dialog.setParent(self, dialog.windowFlags())
        dialog.exec()
```

- set `self._autoeq_database = None` and `self._autoeq_cache = None` in `__init__`;
- imports: `from linuxblaster_control.autoeq.cache import Cache, default_cache_dir`, `from linuxblaster_control.autoeq.database import load_bundled`, `from linuxblaster_control.autoeq.update import load_cached_index`, `from linuxblaster_control.protocol.commands import OUTPUT_SPEAKERS`, `from linuxblaster_control.ui.autoeq_dialog import AutoEqDialog`.

- [ ] **Step 4: Run the tests**

Run: `.venv/bin/pytest -q`
Expected: all pass

- [ ] **Step 5: Commit**

```bash
git add linuxblaster_control/ui/eq_panel.py linuxblaster_control/ui/window.py tests/ui/test_eq_panel.py tests/ui/test_window.py
git commit -m "feat(ui): open the AutoEq dialog from the equalizer card"
```

---

### Task 6: Save and load profiles

**Files:**
- Create: `linuxblaster_control/ui/profile_actions.py`
- Modify: `linuxblaster_control/ui/window.py`
- Test: `tests/ui/test_profile_actions.py`, `tests/ui/test_window.py` (add)

- [ ] **Step 1: Write the failing tests**

`tests/ui/test_profile_actions.py`:

```python
import json

from linuxblaster_control.device.state import Connection, DeviceState
from linuxblaster_control.mixer.controls import MIXER_CONTROLS, MixerKind
from linuxblaster_control.protocol.features import FEATURES
from linuxblaster_control.protocol.rules import GlobalStatus
from linuxblaster_control.ui.profile_actions import load_profile, save_profile

from tests.ui.test_panes import FakeController


def device_state(scout=False):
    values = {key: 0.0 for key in FEATURES}
    values["surround_distance"] = 80.0
    values["bass"] = 1.0
    return DeviceState(Connection.CONNECTED, values, GlobalStatus(sbx=True, scout=scout, noise_reduction=True), 0x02, 0x01)


def mixer_values():
    values = {}
    for key, control in MIXER_CONTROLS.items():
        values[key] = -10.0 if control.kind is MixerKind.VOLUME else (True if control.kind is MixerKind.SWITCH else 0)
    return values


def test_save_writes_a_profile_and_remembers_it(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    path = tmp_path / "mine.json"
    messages = save_profile(device_state(), mixer_values(), path)
    data = {item["id"]: item["value"] for item in json.loads(path.read_text())["features"]}
    assert data["BassToggle"] == 1.0
    assert any("Saved" in message for message in messages)
    assert (tmp_path / "linuxblaster" / "last_profile").read_text() == str(path.resolve())


def test_save_refused_while_scout_is_on(tmp_path):
    messages = save_profile(device_state(scout=True), mixer_values(), tmp_path / "x.json")
    assert any("Scout" in message for message in messages)
    assert not (tmp_path / "x.json").exists()


def test_load_applies_the_values(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    path = tmp_path / "mine.json"
    save_profile(device_state(), mixer_values(), path)
    controller = FakeController()
    messages = load_profile(path, controller)
    (name, changes), = controller.calls
    assert name == "apply_changes" and changes["bass"] == 1.0
    assert any("Loaded" in message for message in messages)


def test_load_of_a_bad_file_says_why(tmp_path):
    path = tmp_path / "bad.json"
    path.write_text("not json")
    controller = FakeController()
    messages = load_profile(path, controller)
    assert controller.calls == []
    assert messages and "bad.json" in messages[0]
```

Add to `tests/ui/test_window.py`:

```python
def test_profile_buttons_use_the_pickers(qtbot, tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    path = tmp_path / "p.json"
    window = MainWindow(FakeController(), pick_save_path=lambda: path, pick_open_path=lambda: None)
    qtbot.addWidget(window)
    window.show_device_state(frozenset(FEATURES) | {"status", "output", "dac_filter"}, state())
    window.show_mixer_values(frozenset({"capture_source"}), {"capture_source": 0})
    window.save_profile_button.click()
    assert path.exists()
    window.load_profile_button.click()  # picker cancelled: nothing happens
```

- [ ] **Step 2: Run them to see them fail**

Run: `.venv/bin/pytest tests/ui/test_profile_actions.py tests/ui/test_window.py -v`
Expected: FAIL

- [ ] **Step 3: Implement**

`linuxblaster_control/ui/profile_actions.py`:

```python
"""Save the current settings as a profile, or load one. Returns messages for the user.

Plain functions, so they can be tested without file dialogs.
"""

from pathlib import Path

from linuxblaster_control.mixer.controls import MIXER_CONTROLS, MixerKind
from linuxblaster_control.profiles.paths import remember_last_profile
from linuxblaster_control.profiles.profile import ProfileFileError, from_state, load, save

MAX_WARNINGS_SHOWN = 3

# Profiles store mixer volumes as fractions of these ranges (verified, mixer/controls.py).
VOLUME_RANGES = {
    key: control.volume_range for key, control in MIXER_CONTROLS.items() if control.kind is MixerKind.VOLUME
}


def save_profile(state, mixer_values: dict, path: Path) -> list[str]:
    try:
        profile = from_state(state, mixer_values)
        save(profile, path, VOLUME_RANGES)
        remember_last_profile(path)
    except (ProfileFileError, OSError, ValueError) as error:
        return [f"Could not save the profile: {error}"]
    return [f"Saved the profile {Path(path).name} ({len(profile.values)} settings)."] + _some(profile.warnings)


def load_profile(path: Path, controller) -> list[str]:
    try:
        profile = load(path, VOLUME_RANGES)
    except ProfileFileError as error:
        return [f"Could not load the profile: {error}"]
    controller.apply_changes(profile.values)
    try:
        remember_last_profile(path)
    except OSError:
        pass  # only a convenience for "apply the last profile on start"
    return [f"Loaded the profile {Path(path).name} ({len(profile.values)} settings)."] + _some(profile.warnings)


def _some(warnings) -> list[str]:
    shown = list(warnings[:MAX_WARNINGS_SHOWN])
    if len(warnings) > MAX_WARNINGS_SHOWN:
        shown.append(f"… and {len(warnings) - MAX_WARNINGS_SHOWN} more notes.")
    return shown
```

In `linuxblaster_control/ui/window.py`:
- `MainWindow.__init__(self, controller, open_autoeq=None, pick_save_path=None, pick_open_path=None)`;
- store `self._pick_save_path = pick_save_path or self._ask_save_path` and `self._pick_open_path = pick_open_path or self._ask_open_path`, and `self._mixer_values: dict = {}`;
- in the sidebar, before `side.addWidget(self.status_text)`, add two buttons:

```python
        self.save_profile_button = QPushButton("Save profile…")
        self.load_profile_button = QPushButton("Load profile…")
        self.save_profile_button.clicked.connect(self._save_profile)
        self.load_profile_button.clicked.connect(self._load_profile)
        side.addWidget(self.save_profile_button)
        side.addWidget(self.load_profile_button)
```

- in `show_mixer_values`, keep the latest values: `self._mixer_values.update(values)` (first line);
- add:

```python
    def _save_profile(self) -> None:
        if self._state is None:
            self.show_message("The G6's settings haven't been read yet.")
            return
        path = self._pick_save_path()
        if path is not None:
            for text in save_profile(self._state, self._mixer_values, path):
                self.show_message(text)

    def _load_profile(self) -> None:
        path = self._pick_open_path()
        if path is not None:
            for text in load_profile(path, self._controller):
                self.show_message(text)

    def _ask_save_path(self):
        profiles_dir().mkdir(parents=True, exist_ok=True)
        name, _ = QFileDialog.getSaveFileName(self, "Save profile", str(profiles_dir()), "Profiles (*.json)")
        if not name:
            return None
        return Path(name) if name.endswith(".json") else Path(name + ".json")

    def _ask_open_path(self):
        name, _ = QFileDialog.getOpenFileName(self, "Load profile", str(profiles_dir()), "Profiles (*.json)")
        return Path(name) if name else None
```

- imports: `from pathlib import Path`; add `QFileDialog, QPushButton` to the QtWidgets import; `from linuxblaster_control.profiles.paths import profiles_dir`; `from linuxblaster_control.ui.profile_actions import load_profile, save_profile`.

The status bar shows only the last message; several messages in a row are fine (the last one stays visible, the others are in quick succession). Keep it simple.

- [ ] **Step 4: Run the tests**

Run: `.venv/bin/pytest -q`
Expected: all pass

- [ ] **Step 5: Commit**

```bash
git add linuxblaster_control/ui/profile_actions.py linuxblaster_control/ui/window.py tests/ui/test_profile_actions.py tests/ui/test_window.py
git commit -m "feat(ui): save and load profiles from the sidebar"
```

---

### Task 7: Look review and live check

- [ ] **Step 1: Screenshot** — render the SBX pane (`tools/screenshot.py --pane 0`) and look at the header (Reset All) and the EQ card (AutoEq… button) and the sidebar (profile buttons). Fix obvious layout problems, small commits.

- [ ] **Step 2: Live check with the user** (ask first; the user listens on speakers at ~25 %):
  1. EQ card → AutoEq… → search "hd600" → pick a variant → curve and notes appear; the dialog says AutoEq is for headphones (output is Speakers). Optionally Apply and then pick Flat to undo.
  2. Sidebar → Save profile… → save as `test.json`; change something; Load profile… → `test.json` → the change is undone.
  3. Reset All → confirm → effects off, EQ off, SBX off.
  Record answers in `docs/evidence/ui-live-2026-11-27.txt` and commit.

---

## Done when

- `.venv/bin/pytest` passes.
- AutoEq search, preview, download-on-demand, update and apply work; profiles save and load; Reset All works; user has seen it live.
