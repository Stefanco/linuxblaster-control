import pytest

from linuxblaster_control.device.connection import Connected, NotFound, connect, read_all
from linuxblaster_control.device.session import DeviceError
from linuxblaster_control.device.state import Connection, DeviceState
from linuxblaster_control.protocol.features import FEATURES
from linuxblaster_control.protocol.params import Param

from tests.device.fake_g6 import FakeG6


def test_connect_success():
    fake = FakeG6()
    result = connect(lambda: fake)
    assert isinstance(result, Connected)
    assert result.device is fake
    fake.close()


def test_connect_not_found():
    def missing():
        raise NotFound()

    assert connect(missing) is Connection.NOT_FOUND


def test_connect_no_permission():
    def denied():
        raise PermissionError()

    assert connect(denied) is Connection.NO_PERMISSION


def test_connect_not_answering_retries_then_gives_up():
    opened = []

    def silent_device():
        fake = FakeG6()
        fake.silent = True
        opened.append(fake)
        return fake

    assert connect(silent_device, timeout=0.05, retry_delay=0) is Connection.NOT_ANSWERING
    assert len(opened) == 3


def test_read_all_fills_the_state():
    fake = FakeG6()
    fake.params[Param(0x96, 0x18)] = 1.0
    state = DeviceState()
    changed = set()
    read_all(connect(lambda: fake).session, state, changed)
    assert state.values["bass"] == 1.0
    assert len(state.values) == len(FEATURES)
    assert {"output", "dac_filter", "status", "bass"} <= changed
    fake.close()


def test_read_all_reports_what_changed_before_it_failed():
    fake = FakeG6()
    session = connect(lambda: fake, timeout=0.05).session
    fake.params[FEATURES["surround"].param] = 1.0  # the first feature read
    state = DeviceState(values={key: 0.0 for key in FEATURES})
    changed = set()
    original_respond = fake._respond
    fake._respond = lambda frame: [] if frame.payload[:3] == bytes([0x01, 0x96, 0x01]) else original_respond(frame)
    with pytest.raises(DeviceError):
        read_all(session, state, changed)
    assert {"output", "status", "surround"} <= changed
    fake.close()


def test_connect_closes_the_device_on_an_unexpected_error():
    fake = FakeG6()

    def broken_write(payload):
        raise ValueError("bug")

    fake.write_report = broken_write
    with pytest.raises(ValueError):
        connect(lambda: fake)
    assert fake.closed
