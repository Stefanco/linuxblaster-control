import pytest

from linuxblaster_control.protocol.frames import Frame
from linuxblaster_control.tools.verify_feature import verify
from linuxblaster_control.tools.write_targets import TARGETS, WriteTarget


class FakeSession:
    def __init__(self):
        self.notifications = []

    def take_notifications(self):
        taken, self.notifications = self.notifications, []
        return taken

    def read_status_mask(self):
        return 0x05


def memory_target(start, clamp_to=None, fail_on=None, manual_check=""):
    """A target that stores its value in memory."""
    state = {"value": start}

    def read(session):
        return state["value"]

    def write(session, value):
        if value == fail_on:
            raise RuntimeError("write failed")
        state["value"] = min(value, clamp_to) if clamp_to is not None else value
        session.notifications.append(Frame(0x11, b"\x01\x00"))

    return WriteTarget("memory", read, write, (2.0, 3.0), "test", manual_check=manual_check), state


def test_verify_writes_reads_back_and_restores():
    target, state = memory_target(1.0)
    lines = []
    assert verify(FakeSession(), target, lines.append) == "ok"
    assert state["value"] == 1.0
    assert "original: 1" in lines
    assert "write 2 -> read 2  ok" in lines
    assert "write 3 -> read 3  ok" in lines
    assert "restored: 1" in lines


def test_verify_reports_mismatch():
    target, _ = memory_target(1.0, clamp_to=2.5)
    lines = []
    result = verify(FakeSession(), target, lines.append)
    assert "write 3 -> read 2.5  MISMATCH" in lines
    assert result == "mismatch"


def test_verify_restores_after_a_failure():
    target, state = memory_target(1.0, fail_on=3.0)
    lines = []
    with pytest.raises(RuntimeError):
        verify(FakeSession(), target, lines.append)
    assert state["value"] == 1.0
    assert "restored: 1" in lines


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


def failing_restore_target():
    """Reads 1, accepts the test writes, but cannot write the original back."""

    def write(session, value):
        if value == 1.0:
            raise RuntimeError("write failed")

    return WriteTarget("stuck", lambda session: 1.0, write, (2.0,), "test")


def test_failed_restore_write_is_loud_and_reraised():
    lines = []
    with pytest.raises(RuntimeError):
        verify(FakeSession(), failing_restore_target(), lines.append)
    assert (
        "NOT RESTORED: write failed, device may be left at a test value; original was 1" in lines
    )


def test_read_back_after_restore_that_differs_is_not_restored():
    state = {"value": 1.0}

    def write(session, value):
        # Only the test value sticks; writing the original does nothing.
        if value != 1.0:
            state["value"] = value

    target = WriteTarget("sticky", lambda session: state["value"], write, (2.0,), "test")
    lines = []
    assert verify(FakeSession(), target, lines.append) == "not_restored"
    assert "NOT RESTORED: read back 2, original 1" in lines


def test_original_read_failure_writes_nothing():
    writes = []

    def read(session):
        raise RuntimeError("read failed")

    target = WriteTarget("unreadable", read, lambda s, v: writes.append(v), (2.0,), "test")
    with pytest.raises(RuntimeError):
        verify(FakeSession(), target, [].append)
    assert writes == []


def test_notifications_after_the_restore_are_reported():
    target, _ = memory_target(1.0)
    lines = []
    verify(FakeSession(), target, lines.append)
    restored_at = lines.index("restored: 1")
    assert "   notification 11: 01 00" in lines[restored_at:]


def test_manual_check_target_prints_notice_and_status_mask():
    target, _ = memory_target(1.0, manual_check="look at it")
    lines = []
    verify(FakeSession(), target, lines.append)
    assert "MANUAL CHECK: look at it" in lines
    mask_lines = [line for line in lines if line.startswith("status mask")]
    assert len(mask_lines) == 4  # before, after each of 2 writes, after restore
    assert all("0x05" in line for line in mask_lines)


def test_target_without_manual_check_prints_no_status_mask():
    target, _ = memory_target(1.0)
    lines = []
    verify(FakeSession(), target, lines.append)
    assert not any(line.startswith(("MANUAL CHECK", "status mask")) for line in lines)
