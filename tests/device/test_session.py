import pytest

from linuxblaster_control.device.session import MAX_DRAIN_FRAMES, DeviceError, Session
from linuxblaster_control.protocol import commands
from linuxblaster_control.protocol.frames import Frame
from linuxblaster_control.protocol.params import Param, read_request, write_request

CRYSTALIZER = Param(0x96, 0x07)
h = bytes.fromhex


class ScriptedDevice:
    """Answers each written request with the scripted replies for it."""

    def __init__(self, script=None, pending=()):
        self.script = script or {}
        self.queue = list(pending)
        self.written = []

    def write_report(self, payload):
        self.written.append(payload)
        self.queue.extend(self.script.get(payload, []))

    def read_report(self, timeout):
        # The real device always sends full 64-byte reports.
        return self.queue.pop(0).ljust(64, b"\x00") if self.queue else None


def test_read_param():
    device = ScriptedDevice({read_request(CRYSTALIZER): [h("5a 11 08 01 00 96 07 00 00 80 3f")]})
    assert Session(device).read_param(CRYSTALIZER) == 1.0


def test_notifications_before_the_answer_are_kept():
    notification = h("5a 11 08 01 00 95 04 00 00 00 00")
    answer = h("5a 11 08 01 00 96 07 00 00 80 3f")
    device = ScriptedDevice({read_request(CRYSTALIZER): [notification, answer]})
    session = Session(device)
    assert session.read_param(CRYSTALIZER) == 1.0
    assert session.notifications == [Frame(0x11, h("01 00 95 04 00 00 00 00"))]


def test_write_param_needs_an_ok_ack():
    request = write_request(CRYSTALIZER, 1.0)
    device = ScriptedDevice({request: [h("5a 02 0a 12 00")]})
    Session(device).write_param(CRYSTALIZER, 1.0)
    assert device.written == [request]


def test_rejected_write_raises():
    request = write_request(CRYSTALIZER, 1.0)
    device = ScriptedDevice({request: [h("5a 02 0a 12 81")]})
    with pytest.raises(DeviceError, match="status 81"):
        Session(device).write_param(CRYSTALIZER, 1.0)


def test_no_answer_raises():
    with pytest.raises(DeviceError, match="no answer"):
        Session(ScriptedDevice(), timeout=0.01).read_param(CRYSTALIZER)


def test_stale_frames_are_drained_before_a_request():
    stale = h("5a 11 08 01 00 96 07 00 00 00 00")  # old value, already waiting
    answer = h("5a 11 08 01 00 96 07 00 00 80 3f")
    device = ScriptedDevice({read_request(CRYSTALIZER): [answer]}, pending=[stale])
    session = Session(device)
    assert session.read_param(CRYSTALIZER) == 1.0
    assert len(session.notifications) == 1


def test_typed_reads():
    device = ScriptedDevice(
        {
            commands.output_read_request(): [h("5a 2c 05 01 02 00 00 00")],
            commands.filter_read_request(): [h("5a 6c 03 01 01 00")],
            commands.status_mask_request(): [h("5a 26 0b 08 ff ff 06 00 00 00 00 00 00 00")],
            commands.ping_request(): [h("5a 06 01 01")],
        }
    )
    session = Session(device)
    assert session.read_output() == 0x02
    assert session.read_filter() == 0x01
    assert session.read_status_mask() == 0x06
    session.ping()


def test_traffic_log_records_both_directions():
    device = ScriptedDevice({read_request(CRYSTALIZER): [h("5a 11 08 01 00 96 07 00 00 80 3f")]})
    session = Session(device)
    session.read_param(CRYSTALIZER)
    assert list(session.traffic) == [
        (">", read_request(CRYSTALIZER)),
        ("<", h("5a 11 08 01 00 96 07 00 00 80 3f").ljust(64, b"\x00")),
    ]


ANSWER = h("5a 11 08 01 00 96 07 00 00 80 3f")


def test_malformed_report_before_the_answer_is_skipped():
    bad = h("5b 11 08 01 00 96 07 00 00 00 00").ljust(64, b"\x00")  # bad magic
    device = ScriptedDevice({read_request(CRYSTALIZER): [bad, ANSWER]})
    session = Session(device)
    assert session.read_param(CRYSTALIZER) == 1.0
    assert session.unparsed == [bad]
    assert ("<", bad) in session.traffic


def test_malformed_report_while_draining_is_skipped():
    bad = h("5b 00 00").ljust(64, b"\x00")
    device = ScriptedDevice({read_request(CRYSTALIZER): [ANSWER]}, pending=[bad])
    session = Session(device)
    assert session.read_param(CRYSTALIZER) == 1.0
    assert session.unparsed == [bad]
    assert ("<", bad) in session.traffic


def test_param_report_with_broken_entries_is_not_an_answer():
    broken = h("5a 11 02 05 00")  # says 5 entries, has none
    device = ScriptedDevice({read_request(CRYSTALIZER): [broken, ANSWER]})
    assert Session(device).read_param(CRYSTALIZER) == 1.0


class AlwaysFrameDevice:
    """A device that never stops sending."""

    def __init__(self):
        self.reads = 0

    def write_report(self, payload):
        pass

    def read_report(self, timeout):
        self.reads += 1
        return h("5a 11 08 01 00 95 04 00 00 00 00").ljust(64, b"\x00")


def test_drain_stops_even_if_the_device_keeps_sending():
    device = AlwaysFrameDevice()
    session = Session(device)
    session.drain()
    assert device.reads == MAX_DRAIN_FRAMES
    assert len(session.notifications) == MAX_DRAIN_FRAMES


def test_take_notifications_returns_and_clears():
    notification = h("5a 11 08 01 00 95 04 00 00 00 00")
    device = ScriptedDevice({read_request(CRYSTALIZER): [notification, ANSWER]})
    session = Session(device)
    session.read_param(CRYSTALIZER)
    assert session.take_notifications() == [Frame(0x11, h("01 00 95 04 00 00 00 00"))]
    assert session.notifications == []
    assert session.take_notifications() == []


def test_notification_before_a_write_ack_is_kept():
    request = write_request(CRYSTALIZER, 1.0)
    notification = h("5a 11 08 01 00 95 04 00 00 00 00")
    device = ScriptedDevice({request: [notification, h("5a 02 0a 12 00")]})
    session = Session(device)
    session.write_param(CRYSTALIZER, 1.0)
    assert len(session.notifications) == 1


def test_ack_for_a_different_command_is_not_the_answer():
    request = write_request(CRYSTALIZER, 1.0)
    device = ScriptedDevice({request: [h("5a 02 0a 2c 00")]})  # ack for command 2c
    with pytest.raises(DeviceError, match="no answer"):
        Session(device, timeout=0.05).write_param(CRYSTALIZER, 1.0)


def test_timeout_fires_while_unrelated_frames_keep_arriving():
    session = Session(AlwaysFrameDevice(), timeout=0.05)
    with pytest.raises(DeviceError, match="no answer"):
        session.read_param(CRYSTALIZER)


def test_traffic_log_is_bounded():
    from linuxblaster_control.device.session import TRAFFIC_LIMIT

    device = ScriptedDevice({read_request(CRYSTALIZER): [h("5a 11 08 01 00 96 07 00 00 80 3f")]})
    session = Session(device)
    for _ in range(TRAFFIC_LIMIT):
        session.read_param(CRYSTALIZER)
    assert len(session.traffic) == TRAFFIC_LIMIT


class TimeoutRecordingDevice:
    def __init__(self):
        self.timeouts = []

    def read_report(self, timeout):
        self.timeouts.append(timeout)
        return None


def test_drain_waits_for_the_sessions_quiet_time():
    device = TimeoutRecordingDevice()
    session = Session(device)
    session.drain_quiet_time = 0.5
    session.drain()
    assert device.timeouts == [0.5]
