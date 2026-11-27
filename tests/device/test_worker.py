import pytest

from linuxblaster_control.device.connection import connect
from linuxblaster_control.device.state import Connection
from linuxblaster_control.device.worker import ConnectionChanged, DeviceWorker, StateChanged, WriteFailed
from linuxblaster_control.protocol import commands
from linuxblaster_control.protocol.features import FEATURES
from linuxblaster_control.protocol.params import WRITE_PARAM, Param

from tests.device.fake_g6 import FakeG6

BASS = Param(0x96, 0x18)
BASS_LEVEL = Param(0x96, 0x19)


@pytest.fixture
def fake():
    device = FakeG6()
    yield device
    device.close()


@pytest.fixture
def events():
    return []


@pytest.fixture
def worker(fake, events):
    worker = DeviceWorker(events.append, connect=lambda: connect(lambda: fake))
    worker.step(timeout=0)  # connect
    events.clear()
    yield worker
    worker.close()


def changed_keys(events):
    keys = set()
    for event in events:
        if isinstance(event, StateChanged):
            keys |= event.keys
    return keys


def param_writes(fake, param):
    return [r for r in fake.written if r[1] == WRITE_PARAM and r[4:6] == bytes([param.family, param.id])]


def test_connecting_reads_everything(fake):
    events = []
    worker = DeviceWorker(events.append, connect=lambda: connect(lambda: fake))
    worker.step(timeout=0)
    assert ConnectionChanged(Connection.CONNECTED) in events
    assert {"output", "status", "bass", "eq_62hz"} <= changed_keys(events)
    worker.close()


def test_set_feature_writes_and_reports(worker, fake, events):
    worker.set_feature("bass", 1.0)
    worker.step(timeout=0)
    assert fake.params[BASS] == 1.0
    assert "bass" in changed_keys(events)


def test_requests_for_the_same_feature_are_coalesced(worker, fake):
    for level in (0.2, 0.5, 0.9):
        worker.set_feature("bass_level", level)
    worker.step(timeout=0)
    assert len(param_writes(fake, BASS_LEVEL)) == 1
    assert fake.params[BASS_LEVEL] == pytest.approx(0.9)


def test_values_are_clamped(worker, fake):
    worker.set_feature("eq_62hz", 20.0)
    worker.step(timeout=0)
    assert fake.params[Param(0x96, 0x0C)] == 12.0


def test_bad_requests_are_refused_immediately(worker):
    with pytest.raises(KeyError):
        worker.set_feature("volume_to_eleven", 1.0)
    with pytest.raises(ValueError):
        worker.set_choice("dac_filter", 0x03)


def test_sbx_and_choices(worker, fake):
    worker.set_sbx(True)
    worker.set_choice("dac_filter", 0x04)
    worker.step(timeout=0)
    assert fake.mask & 0x01
    assert fake.filter == 0x04


def test_rejected_write_is_reported(worker, fake, events):
    fake.reject_writes = True
    worker.set_feature("bass", 1.0)
    worker.step(timeout=0)
    assert any(isinstance(e, WriteFailed) and e.key == "bass" for e in events)


def test_button_press_updates_the_state(worker, fake, events):
    fake.press_scout()
    worker.step(timeout=0)
    state_events = [e for e in events if isinstance(e, StateChanged)]
    assert state_events[-1].state.status.scout is True


def test_output_change_on_the_device_reads_everything_again(worker, fake):
    reads_before = len(fake.written)
    fake.switch_output_on_device(commands.OUTPUT_HEADPHONES)
    worker.step(timeout=0)
    new_requests = fake.written[reads_before:]
    assert sum(1 for r in new_requests if r[1] == 0x11) >= len(FEATURES)  # every feature read again


def test_unplug_disconnects(worker, fake, events):
    fake.unplug()
    worker.step(timeout=0)
    assert ConnectionChanged(Connection.NOT_FOUND) in events


def test_requests_fail_while_not_connected(events):
    worker = DeviceWorker(events.append, connect=lambda: Connection.NOT_FOUND)
    worker.set_feature("bass", 1.0)
    worker.step(timeout=0)
    assert ConnectionChanged(Connection.NOT_FOUND) in events
    assert WriteFailed("bass", "not connected") in events
    worker.close()
