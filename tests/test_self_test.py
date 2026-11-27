import pytest

from linuxblaster_control import self_test


@pytest.fixture
def four_good_checks(monkeypatch):
    # The icon and pyalsa checks need a complete desktop install, which a
    # package build environment doesn't have; the package smoke test runs the
    # real ones. Here we test how run() reports.
    for name in ("check_icon", "check_autoeq_database", "check_window", "check_pyalsa"):
        monkeypatch.setattr(self_test, name, lambda name=name: name)


def test_everything_present_passes(qapp, four_good_checks, capsys):
    assert self_test.run() == 0
    output = capsys.readouterr().out
    assert output.count("ok: ") == 4
    assert "FAILED" not in output


def test_a_failing_check_gives_1_and_the_others_still_run(qapp, four_good_checks, monkeypatch, capsys):
    def broken():
        raise AssertionError("the icon can't be drawn")

    monkeypatch.setattr(self_test, "check_icon", broken)
    assert self_test.run() == 1
    output = capsys.readouterr().out
    assert "FAILED: the icon can't be drawn" in output
    assert output.count("ok: ") == 3


def test_a_missing_module_is_reported_not_raised(qapp, four_good_checks, monkeypatch, capsys):
    def no_pyalsa():
        raise ImportError("No module named 'pyalsa'")

    monkeypatch.setattr(self_test, "check_pyalsa", no_pyalsa)
    assert self_test.run() == 1
    assert "FAILED: No module named 'pyalsa'" in capsys.readouterr().out


def test_the_database_and_window_checks_work_for_real(qapp):
    assert "AutoEq database" in self_test.check_autoeq_database()
    assert self_test.check_window() == "window builds"
