import pytest

from linuxblaster_control.device.session import DeviceError, Session
from linuxblaster_control.protocol import commands
from linuxblaster_control.protocol.frames import ACK_COMMAND, parse_frame
from linuxblaster_control.protocol.params import READ_PARAM, Param, parse_values, write_request

from tests.device.fake_g6 import FakeG6

BASS = Param(0x96, 0x18)


@pytest.fixture
def fake():
    device = FakeG6()
    yield device
    device.close()


def test_param_write_and_read(fake):
    session = Session(fake)
    session.write_param(BASS, 1.0)
    assert session.read_param(BASS) == 1.0


def test_typed_reads(fake):
    session = Session(fake)
    session.ping()
    assert session.read_output() == commands.OUTPUT_SPEAKERS
    assert session.read_filter() == 0x01
    assert session.read_status_mask() == 0x04


def test_sbx_master(fake):
    session = Session(fake)
    session.write(commands.sbx_master_request(True))
    assert session.read_status_mask() & 0x01


def test_rejected_write(fake):
    fake.reject_writes = True
    with pytest.raises(DeviceError, match="status 81"):
        Session(fake).write_param(BASS, 1.0)


def test_button_press_is_a_notification(fake):
    session = Session(fake)
    fake.press_scout()
    session.drain()
    assert [frame.command for frame in session.take_notifications()] == [commands.GLOBAL, READ_PARAM]


def test_unplug(fake):
    fake.unplug()
    with pytest.raises(OSError):
        Session(fake).ping()


SBX_BIT, SCOUT_BIT = 0x01, 0x02
CRYSTALIZER = Param(0x96, 0x07)
EQ_62HZ = Param(0x96, 0x0C)


def queued_commands(fake):
    """The command byte of every report waiting to be read, in order."""
    commands_waiting = []
    while (report := fake.read_report(timeout=0)) is not None:
        commands_waiting.append(parse_frame(report).command)
    return commands_waiting


def test_value_report_comes_after_the_ack_by_default(fake):
    fake.write_report(write_request(EQ_62HZ, 3.0))
    assert queued_commands(fake) == [ACK_COMMAND, READ_PARAM]


def test_value_report_can_come_before_the_ack(fake):
    fake.notify_before_ack = True
    fake.write_report(write_request(EQ_62HZ, 3.0))
    assert queued_commands(fake) == [READ_PARAM, ACK_COMMAND]


def test_sbx_on_clears_scout(fake):
    fake.mask = 0x04 | SCOUT_BIT
    Session(fake).write(commands.sbx_master_request(True))
    assert fake.mask == 0x04 | SBX_BIT


def test_scout_on_clears_sbx(fake):
    fake.mask = 0x04 | SBX_BIT
    fake.press_scout()
    assert fake.mask == 0x04 | SCOUT_BIT
    fake.press_scout()
    assert fake.mask == 0x04


def test_effect_switch_on_while_sbx_is_off_turns_sbx_on(fake):
    fake.mask = 0x04 | SCOUT_BIT
    session = Session(fake)
    session.write_param(CRYSTALIZER, 1.0)
    session.drain()
    assert fake.mask == 0x04 | SBX_BIT
    reported_masks = [f.payload[3] for f in session.take_notifications() if f.command == commands.GLOBAL]
    assert reported_masks == [0x04 | SBX_BIT]


def test_eq_switch_does_not_turn_sbx_on(fake):
    Session(fake).write_param(Param(0x96, 0x09), 1.0)  # EQ is not an SBX effect
    assert fake.mask == 0x04


def test_scout_press_and_output_switch_send_value_batches(fake):
    fake.params[CRYSTALIZER] = 1.0
    fake.press_scout()
    fake.switch_output_on_device(commands.OUTPUT_HEADPHONES)
    session = Session(fake)
    session.drain()
    batches = [parse_values(f) for f in session.take_notifications() if f.command == READ_PARAM]
    assert len(batches) == 2
    assert all(len(batch) > 1 for batch in batches)
    assert all(batch[CRYSTALIZER] == 1.0 for batch in batches)


def test_report_values_sends_an_unsolicited_report(fake):
    fake.params[CRYSTALIZER] = 1.0
    fake.report_values(CRYSTALIZER)
    session = Session(fake)
    session.drain()
    assert [parse_values(f) for f in session.take_notifications()] == [{CRYSTALIZER: 1.0}]
