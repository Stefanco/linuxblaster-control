import pytest

from linuxblaster_control.protocol.frames import Frame
from linuxblaster_control.tools.verify_feature import verify
from linuxblaster_control.tools.write_targets import TARGETS, WriteTarget


class FakeSession:
    def __init__(self):
        self.notifications = []


def memory_target(start, clamp_to=None, fail_on=None):
    """A target that stores its value in memory."""
    state = {"value": start}

    def read(session):
        return state["value"]

    def write(session, value):
        if value == fail_on:
            raise RuntimeError("write failed")
        state["value"] = min(value, clamp_to) if clamp_to is not None else value
        session.notifications.append(Frame(0x11, b"\x01\x00"))

    return WriteTarget("memory", read, write, (2.0, 3.0), "test"), state


def test_verify_writes_reads_back_and_restores():
    target, state = memory_target(1.0)
    lines = []
    verify(FakeSession(), target, lines.append)
    assert state["value"] == 1.0
    assert "original: 1" in lines
    assert "write 2 -> read 2  ok" in lines
    assert "write 3 -> read 3  ok" in lines
    assert lines[-1] == "restored: 1"


def test_verify_reports_mismatch():
    target, _ = memory_target(1.0, clamp_to=2.5)
    lines = []
    verify(FakeSession(), target, lines.append)
    assert "write 3 -> read 2.5  MISMATCH" in lines


def test_verify_restores_after_a_failure():
    target, state = memory_target(1.0, fail_on=3.0)
    lines = []
    with pytest.raises(RuntimeError):
        verify(FakeSession(), target, lines.append)
    assert state["value"] == 1.0
    assert lines[-1] == "restored: 1"


def test_verify_lists_notifications():
    target, _ = memory_target(1.0)
    lines = []
    verify(FakeSession(), target, lines.append)
    assert "   notification 11: 01 00" in lines


def test_targets_have_values_and_evidence():
    assert TARGETS
    for name, target in TARGETS.items():
        assert target.name == name
        assert target.test_values
        assert target.evidence
