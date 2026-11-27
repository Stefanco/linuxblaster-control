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
