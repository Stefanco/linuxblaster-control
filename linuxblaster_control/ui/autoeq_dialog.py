"""Pick a headphone from AutoEq, preview the fitted curve, apply it.

Names, testers and rigs come from a downloaded index: list widgets show them
as plain text. Downloads run in the background; only this (UI) thread
changes the database.
"""

from PySide6.QtCore import Qt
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
from linuxblaster_control.ui.availability import EFFECTS_UNAVAILABLE
from linuxblaster_control.ui.background import run_in_background
from linuxblaster_control.ui.eq_curve import EqCurve

SEARCH_LIMIT = 100
SPEAKERS_NOTE = "AutoEq corrects headphones. Your G6 output is set to Speakers."


def _note(text: str = "") -> QLabel:
    label = QLabel(text)
    label.setProperty("role", "note")
    label.setWordWrap(True)
    label.setTextFormat(Qt.TextFormat.PlainText)  # downloaded names are never HTML
    return label


class AutoEqDialog(QDialog):
    def __init__(
        self,
        controller,
        database,
        cache,
        output_is_speakers: bool,
        fetch=fetch_text,
        run=run_in_background,
        can_apply=lambda: True,
        parent=None,
    ):
        super().__init__(parent)
        self.setWindowTitle("AutoEq")
        self.resize(820, 560)
        self._controller = controller
        self._database = database
        self._cache = cache
        self._fetch = fetch
        self._run = run
        self._can_apply = can_apply
        self._closed = False  # background results that arrive later are dropped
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

    def done(self, result: int) -> None:
        self._closed = True
        super().done(result)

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
        if self._entries:
            # Preview right away (live test: with nothing selected, Apply stayed grey).
            # Prefer a variant that is already in the database: no download needed.
            bundled = [row for row, entry in enumerate(self._entries) if entry.profile is not None]
            self.variants.setCurrentRow(bundled[0] if bundled else 0)

    def _selected_entry(self):
        row = self.variants.currentRow()
        return self._entries[row] if 0 <= row < len(self._entries) else None

    def _pick_variant(self, row: int) -> None:
        entry = self._selected_entry()
        if entry is None:
            self._show_fitted(None)
            return
        if entry.profile is not None:
            self._show_fitted(entry.profile)
            return
        self.status.setText(f"Downloading {entry.name}…")
        self._run(
            lambda: profile_for(entry, self._cache, self._fetch),
            lambda profile: self._downloaded(entry, profile),
            lambda error: self._download_failed(entry, error),
        )

    def _download_failed(self, entry, error) -> None:
        if self._closed:
            return
        self.status.setText(f"Download of {entry.name} failed: {error}")

    def _downloaded(self, entry, profile) -> None:
        if self._closed:
            return
        stored = self._database.with_profile(entry, profile)
        self.status.setText(f"Downloaded {entry.name}.")
        for row, shown in enumerate(self._entries):
            if shown.path == entry.path:
                self._entries[row] = stored
                self.variants.item(row).setText(stored.label)
        selected = self._selected_entry()
        if selected is not None and selected.path == entry.path:
            self._show_fitted(selected.profile)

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
        if not self._can_apply():
            self.status.setText(EFFECTS_UNAVAILABLE)
            return
        self._controller.apply_changes(device_changes(self._fitted))
        self.status.setText("Applied to the G6's equalizer.")

    def _update_database(self) -> None:
        self.update_button.setEnabled(False)
        self.status.setText("Downloading the AutoEq index…")
        self._run(lambda: download_index(self._cache, self._fetch), self._index_downloaded, self._update_failed)

    def _index_downloaded(self, entries) -> None:
        if self._closed:
            return
        added = self._database.add_index(entries)
        self.update_button.setEnabled(True)
        self.status.setText(f"Database updated: {added} new headphones.")
        self._search(self.search.text())

    def _update_failed(self, error) -> None:
        if self._closed:
            return
        self.update_button.setEnabled(True)
        self.status.setText(f"Update failed: {error}")
