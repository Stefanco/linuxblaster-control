import pytest

from linuxblaster_control.device.connection import Connected, NotFound, connect
from linuxblaster_control.device.state import Connection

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


def test_connect_closes_the_device_on_an_unexpected_error():
    fake = FakeG6()

    def broken_write(payload):
        raise ValueError("bug")

    fake.write_report = broken_write
    with pytest.raises(ValueError):
        connect(lambda: fake)
    assert fake.closed


def test_connect_stops_between_ping_attempts_when_asked():
    opened = []

    def silent_device():
        fake = FakeG6()
        fake.silent = True
        opened.append(fake)
        return fake

    result = connect(silent_device, timeout=0.05, retry_delay=0, should_stop=lambda: True)
    assert result is Connection.NOT_ANSWERING
    assert len(opened) == 1  # no second attempt
    assert opened[0].closed
