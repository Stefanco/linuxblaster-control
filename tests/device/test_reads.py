import pytest

from linuxblaster_control.device.connection import connect
from linuxblaster_control.device.reads import read_all
from linuxblaster_control.device.session import DeviceError
from linuxblaster_control.device.state import DeviceState
from linuxblaster_control.protocol.features import FEATURES
from linuxblaster_control.protocol.params import Param

from tests.device.fake_g6 import FakeG6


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
