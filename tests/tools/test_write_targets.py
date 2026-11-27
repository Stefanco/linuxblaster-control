import pytest

from linuxblaster_control.protocol import commands
from linuxblaster_control.protocol.params import Param, write_request
from linuxblaster_control.tools import write_targets
from linuxblaster_control.tools.write_targets import TARGETS, _ALL, _code

h = bytes.fromhex


class RecordingSession:
    """Records the bytes a target would send. Reads return 0."""

    def __init__(self):
        self.sent = []

    def write(self, request):
        self.sent.append(request)

    def write_param(self, param, value):
        self.sent.append(write_request(param, value))

    def read_param(self, param):
        return 0

    def read_status_mask(self):
        return 0

    def read_filter(self):
        return 0

    def read_output(self):
        return 0


PARAM_ADDRESSES = {
    "crystalizer": Param(0x96, 0x07),
    "crystalizer_level": Param(0x96, 0x08),
    "eq_switch": Param(0x96, 0x09),
    "eq_preamp": Param(0x96, 0x0A),
    "eq_62hz": Param(0x96, 0x0C),
    "param_96_17": Param(0x96, 0x17),
    "noise_reduction": Param(0x95, 0x04),
    "noise_reduction_level": Param(0x95, 0x05),
}


def sent_by(target, value):
    session = RecordingSession()
    target.write(session, value)
    assert len(session.sent) == 1
    return session.sent[0]


@pytest.mark.parametrize("name", PARAM_ADDRESSES)
def test_param_targets_send_a_param_write(name):
    target = TARGETS[name]
    assert target.param == PARAM_ADDRESSES[name]
    for value in target.test_values:
        assert sent_by(target, value) == write_request(PARAM_ADDRESSES[name], value)


def test_sbx_master_bytes():
    assert sent_by(TARGETS["sbx_master"], 1.0) == h("5a 26 05 07 01 00 01 00")
    assert sent_by(TARGETS["sbx_master"], 0.0) == h("5a 26 05 07 01 00 00 00")


def test_dac_filter_bytes():
    target = TARGETS["dac_filter"]
    for value in target.test_values:
        assert int(value) in commands.DAC_FILTERS
        assert sent_by(target, value) == h(f"5a 6c 03 00 {int(value):02x} 00")


def test_output_bytes():
    target = TARGETS["output"]
    for value in target.test_values:
        assert int(value) in {commands.OUTPUT_SPEAKERS, commands.OUTPUT_HEADPHONES}
        assert sent_by(target, value) == h(f"5a 2c 05 00 {int(value):02x} 00 00 00")


def test_every_target_is_checked_here():
    assert set(PARAM_ADDRESSES) | {"sbx_master", "dac_filter", "output"} == set(TARGETS)


def test_code_accepts_whole_numbers_only():
    assert _code(4.0) == 4
    with pytest.raises(ValueError):
        _code(4.5)


def test_target_names_are_unique():
    assert len(TARGETS) == len({target.name for target in _ALL})


def test_duplicate_target_names_are_refused():
    with pytest.raises(ValueError, match="crystalizer"):
        write_targets._by_name([_ALL[0], _ALL[0]])


def test_only_sbx_master_needs_a_manual_check():
    assert [t.name for t in TARGETS.values() if t.manual_check] == ["sbx_master"]
