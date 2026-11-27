import pytest

from linuxblaster_control.device.connection import connect
from linuxblaster_control.device.reads import read_all
from linuxblaster_control.device.session import DeviceError
from linuxblaster_control.device.state import DeviceState
from linuxblaster_control.protocol.features import FEATURES
from linuxblaster_control.protocol.params import READ_PARAM, Param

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


MIDDLE_FEATURE = FEATURES[list(FEATURES)[len(FEATURES) // 2]].param


def param_reads(fake):
    return [r for r in fake.written if r[1] == READ_PARAM]


def test_read_all_reads_each_feature_once():
    fake = FakeG6()
    read_all(connect(lambda: fake).session, DeviceState(), set())
    assert len(param_reads(fake)) == len(FEATURES)
    fake.close()


def test_read_all_reads_the_features_again_when_scout_changes_midway():
    fake = FakeG6()
    session = connect(lambda: fake).session
    state = DeviceState()
    fake.press_scout_on_read = MIDDLE_FEATURE
    read_all(session, state, set())
    assert state.status.scout is True
    # The features read before the press may show the old mode: all are read once more.
    assert len(param_reads(fake)) == 2 * len(FEATURES)
    fake.close()
