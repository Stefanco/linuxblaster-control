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


def make(qtbot, tmp_path, files=None, speakers=False, run=run_now, entries=None, can_apply=lambda: True):
    controller = FakeController()

    def fetch(url, max_bytes):
        if files is None or url not in files:
            raise FetchError("offline")
        return files[url]

    dialog = AutoEqDialog(
        controller,
        Database(entries or [BUNDLED, NOT_DOWNLOADED]),
        Cache(tmp_path),
        output_is_speakers=speakers,
        fetch=fetch,
        run=run,
        can_apply=can_apply,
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


def pick(dialog, text, row=0):
    dialog.search.setText(text)
    dialog.results.setCurrentRow(0)
    dialog.variants.setCurrentRow(row)


def test_downloaded_names_are_shown_as_plain_text(qtbot, tmp_path):
    from PySide6.QtCore import Qt

    evil = Entry("<b>Bold</b>", "t", "R", ("t", "r", "Bold"), None)
    url = fixed_band_eq_url(evil.path)
    dialog, _ = make(qtbot, tmp_path, files={url: HD600_TEXT}, entries=[evil])
    pick(dialog, "bold")
    assert "<b>Bold</b>" in dialog.status.text()
    for label in (dialog.status, dialog.notes, dialog.speakers_note):
        assert label.textFormat() == Qt.TextFormat.PlainText


def test_callbacks_after_closing_do_nothing(qtbot, tmp_path):
    pending = []
    url = fixed_band_eq_url(NOT_DOWNLOADED.path)
    dialog, _ = make(qtbot, tmp_path, files={url: HD600_TEXT, INDEX_URL: "# Index\n"}, run=lambda *job: pending.append(job))
    pick(dialog, "brand new")
    dialog.update_button.click()
    dialog.reject()
    for work, on_done, on_failed in pending:
        on_done(work())
        on_failed(FetchError("late"))
    assert "late" not in dialog.status.text()
    assert not dialog.update_button.isEnabled()


def test_apply_is_refused_while_effects_are_unavailable(qtbot, tmp_path):
    dialog, controller = make(qtbot, tmp_path, can_apply=lambda: False)
    pick(dialog, "hd600")
    dialog.apply_button.click()
    assert controller.calls == []
    assert "Effects are not available right now (Scout or Direct Mode)." in dialog.status.text()


def test_download_failure_names_the_headphone(qtbot, tmp_path):
    dialog, _ = make(qtbot, tmp_path)
    pick(dialog, "brand new")
    assert "Download of Brand New failed: offline" in dialog.status.text()


def test_downloaded_row_loses_its_marker_and_is_not_fetched_again(qtbot, tmp_path):
    url = fixed_band_eq_url(NOT_DOWNLOADED.path)
    fetched = []

    def counting_run(work, on_done, on_failed):
        fetched.append(1)
        run_now(work, on_done, on_failed)

    dialog, _ = make(qtbot, tmp_path, files={url: HD600_TEXT}, run=counting_run)
    pick(dialog, "brand new")
    assert "(download)" not in dialog.variants.item(0).text()
    dialog.variants.setCurrentRow(-1)
    dialog.variants.setCurrentRow(0)
    assert fetched == [1]
    assert dialog.apply_button.isEnabled()


def test_picking_a_headphone_previews_its_first_variant(qtbot, tmp_path):
    # Live test 2026-11-27: the user picked a headphone, no variant was selected,
    # so there was no preview and Apply stayed grey.
    dialog, _ = make(qtbot, tmp_path)
    dialog.search.setText("hd600")
    dialog.results.setCurrentRow(0)
    assert dialog.variants.currentRow() == 0
    assert dialog.apply_button.isEnabled()
