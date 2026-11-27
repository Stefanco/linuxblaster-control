from pathlib import Path

import pytest

from linuxblaster_control.cli import Options, parse_args

NO_LAST = lambda: None  # noqa: E731


def test_defaults():
    assert parse_args([], last_profile=NO_LAST, environ={}) == Options(
        apply_profile=None, start_hidden=False, minimize_to_tray=False, tray=True, debug=False, notes=(), self_test=False
    )


def test_apply_last_uses_the_remembered_profile(tmp_path):
    remembered = tmp_path / "mine.json"
    options = parse_args(["--apply-last"], last_profile=lambda: remembered, environ={})
    assert options.apply_profile == remembered


def test_apply_last_without_a_remembered_profile_says_so():
    options = parse_args(["--apply-last"], last_profile=NO_LAST, environ={})
    assert options.apply_profile is None
    assert "no profile" in options.notes[0]


def test_apply_profile():
    options = parse_args(["--apply-profile", "x.json"], last_profile=NO_LAST, environ={})
    assert options.apply_profile == Path("x.json")


@pytest.mark.parametrize("flag", ["--tray", "--minimized"])
def test_start_hidden(flag):
    assert parse_args([flag], last_profile=NO_LAST, environ={}).start_hidden


def test_no_tray():
    options = parse_args(["--no-tray"], last_profile=NO_LAST, environ={})
    assert not options.tray


@pytest.mark.parametrize("argv", [["--tray", "--no-tray"], ["--apply-last", "--apply-profile", "x.json"]])
def test_contradicting_flags_are_refused(argv):
    with pytest.raises(SystemExit):
        parse_args(argv, last_profile=NO_LAST, environ={})


def test_debug_from_flag_or_environment():
    assert parse_args(["--debug"], last_profile=NO_LAST, environ={}).debug
    assert parse_args([], last_profile=NO_LAST, environ={"LINUXBLASTER_LOG": "debug"}).debug


def test_self_test_flag_is_off_by_default_and_hidden_from_help(capsys):
    assert parse_args([], last_profile=NO_LAST, environ={}).self_test is False
    assert parse_args(["--self-test"], last_profile=NO_LAST, environ={}).self_test is True
    with pytest.raises(SystemExit):
        parse_args(["--help"], last_profile=NO_LAST, environ={})
    assert "self-test" not in capsys.readouterr().out
