import pytest

from linuxblaster_control.device.session import DeviceError, Session
from linuxblaster_control.protocol import commands
from linuxblaster_control.protocol.params import Param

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
    assert [frame.command for frame in session.take_notifications()] == [commands.GLOBAL]


def test_unplug(fake):
    fake.unplug()
    with pytest.raises(OSError):
        Session(fake).ping()
