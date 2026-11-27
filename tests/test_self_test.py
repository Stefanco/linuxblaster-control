from linuxblaster_control import self_test


def test_everything_present_passes(qapp, capsys):
    assert self_test.run() == 0
    output = capsys.readouterr().out
    assert output.count("ok: ") == 4
    assert "FAILED" not in output


def test_a_failing_check_gives_1_and_the_others_still_run(qapp, monkeypatch, capsys):
    def broken():
        raise AssertionError("the icon can't be drawn")

    monkeypatch.setattr(self_test, "check_icon", broken)
    assert self_test.run() == 1
    output = capsys.readouterr().out
    assert "FAILED: the icon can't be drawn" in output
    assert output.count("ok: ") == 3


def test_a_missing_module_is_reported_not_raised(qapp, monkeypatch, capsys):
    def no_pyalsa():
        raise ImportError("No module named 'pyalsa'")

    monkeypatch.setattr(self_test, "check_pyalsa", no_pyalsa)
    assert self_test.run() == 1
    assert "FAILED: No module named 'pyalsa'" in capsys.readouterr().out
