from linuxblaster_control.device.state import Connection, DeviceState
from linuxblaster_control.device.worker import ConnectionChanged, StateChanged, WriteFailed
from linuxblaster_control.protocol.rules import GlobalStatus
from linuxblaster_control.tools.watch import describe


def test_describe_connection():
    assert describe(ConnectionChanged(Connection.CONNECTED)) == "connection: connected"


def test_describe_state_change():
    state = DeviceState(values={"bass": 1.0}, status=GlobalStatus(sbx=False, scout=True, noise_reduction=True), output=0x02)
    text = describe(StateChanged(frozenset({"bass", "status", "output"}), state))
    assert text == "changed: bass=1, output=Speakers, status=sbx off, scout on, noise reduction on"


def test_describe_write_failed():
    assert describe(WriteFailed("bass", "not connected")) == "write failed: bass: not connected"
