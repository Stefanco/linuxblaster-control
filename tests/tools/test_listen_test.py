import pytest

from linuxblaster_control.protocol import commands
from linuxblaster_control.protocol.params import Param
from linuxblaster_control.tools.listen_test import EFFECTS, Effect, run


class FakeSession:
    """Remembers parameter values and the SBX master state."""

    def __init__(self, values, sbx_on=False, fail_on_write=None):
        self.values = dict(values)
        self.sbx_on = sbx_on
        self.fail_on_write = fail_on_write
        self.writes = []

    def read_param(self, param):
        return self.values[param]

    def write_param(self, param, value):
        if (param, value) == self.fail_on_write:
            raise RuntimeError("write failed")
        self.writes.append((param, value))
        self.values[param] = value

    def read_status_mask(self):
        return 0x01 if self.sbx_on else 0x00

    def write(self, request):
        self.writes.append(request)
        self.sbx_on = request == commands.sbx_master_request(True)

    def take_notifications(self):
        return []


TOGGLE = Param(0x96, 0x18)
LEVEL = Param(0x96, 0x19)
BASS = Effect("bass", TOGGLE, LEVEL, 1.0, "hint")


def test_alternates_toggle_with_level_at_maximum_then_restores():
    session = FakeSession({TOGGLE: 0.0, LEVEL: 0.5})
    lines = []
    run(session, BASS, rounds=2, hold=0, out=lines.append)
    param_writes = [write for write in session.writes if isinstance(write, tuple)]
    toggle_writes = [value for param, value in param_writes if param == TOGGLE]
    assert toggle_writes == [1.0, 0.0, 1.0, 0.0, 0.0]  # 2 rounds, then the original
    assert session.values == {TOGGLE: 0.0, LEVEL: 0.5}
    assert "EFFECT ON" in lines
    assert "effect off" in lines


def test_sbx_master_is_put_back():
    session = FakeSession({TOGGLE: 0.0, LEVEL: 0.5}, sbx_on=False)
    run(session, BASS, rounds=1, hold=0, out=lambda line: None)
    assert session.writes[-1] == commands.sbx_master_request(False)
    assert session.sbx_on is False


def test_restores_after_a_failure():
    session = FakeSession({TOGGLE: 0.0, LEVEL: 0.5}, fail_on_write=(TOGGLE, 0.0))
    lines = []
    with pytest.raises(RuntimeError):
        run(session, BASS, rounds=1, hold=0, out=lines.append)
    assert session.values[LEVEL] == 0.5
    assert any(line.startswith("NOT RESTORED") for line in lines)


def test_effect_without_level():
    toggle = Param(0x96, 0x00)
    session = FakeSession({toggle: 0.0})
    run(session, Effect("x", toggle, None, None, "hint"), rounds=1, hold=0, out=lambda line: None)
    assert session.values == {toggle: 0.0}


def test_effects_are_playback_dsp_params():
    assert EFFECTS
    for name, effect in EFFECTS.items():
        assert effect.name == name
        assert effect.toggle.family == 0x96
        assert effect.evidence
