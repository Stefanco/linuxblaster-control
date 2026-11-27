from linuxblaster_control.device.session import DeviceError
from linuxblaster_control.protocol.params import Param
from linuxblaster_control.tools.dump_params import STARTUP_PARAMS, dump


class FakeSession:
    def __init__(self, values):
        self.values = values

    def read_param(self, param):
        if param not in self.values:
            raise DeviceError("no answer")
        return self.values[param]


def test_startup_list_has_51_unique_params():
    assert len(STARTUP_PARAMS) == 51
    assert len(set(STARTUP_PARAMS)) == 51


def test_dump_formats_values_and_errors():
    session = FakeSession({Param(0x96, 0x07): 1.0, Param(0x96, 0x17): 80.0})
    lines = dump(session, [Param(0x96, 0x07), Param(0x96, 0x17), Param(0x97, 0x02)])
    assert lines == ["96:07  1", "96:17  80", "97:02  error: no answer"]
