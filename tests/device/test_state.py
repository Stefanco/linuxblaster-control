from linuxblaster_control.device.state import Connection, DeviceState
from linuxblaster_control.protocol.frames import Frame, parse_frame
from linuxblaster_control.protocol.rules import GlobalStatus

h = bytes.fromhex


def frame(text):
    # The real device always sends full 64-byte reports.
    return parse_frame(h(text).ljust(64, b"\x00"))


def test_value_report_updates_known_features():
    state = DeviceState()
    changed = state.apply(frame("5a 11 08 01 00 96 18 00 00 80 3f"))
    assert changed == {"bass"}
    assert state.values["bass"] == 1.0


def test_unchanged_value_is_not_reported():
    state = DeviceState()
    state.apply(frame("5a 11 08 01 00 96 18 00 00 80 3f"))
    assert state.apply(frame("5a 11 08 01 00 96 18 00 00 80 3f")) == set()


def test_unknown_params_are_ignored():
    # 96:70 appears in output-switch batches but is not a feature
    assert DeviceState().apply(frame("5a 11 08 01 00 96 70 00 00 00 40")) == set()


def test_status_mask_report():
    state = DeviceState()
    assert state.apply(frame("5a 26 0b 08 ff ff 06 00 00 00 00 00 00 00")) == {"status"}
    assert state.status == GlobalStatus(sbx=False, scout=True, noise_reduction=True)


def test_output_and_filter_reports():
    state = DeviceState()
    assert state.apply(frame("5a 2c 05 01 04 00 00 00")) == {"output"}
    assert state.output == 0x04
    assert state.apply(frame("5a 6c 03 01 05 00")) == {"dac_filter"}
    assert state.dac_filter == 0x05


def test_acks_and_damaged_reports_change_nothing():
    state = DeviceState()
    assert state.apply(frame("5a 02 0a 12 00")) == set()
    assert state.apply(Frame(0x11, h("02 00 96 18 00 00 80 3f"))) == set()  # says 2 entries, has 1


def test_setters_report_changes():
    state = DeviceState()
    assert state.set_value("bass", 1.0) == {"bass"}
    assert state.set_value("bass", 1.0) == set()
    assert state.set_output(0x02) == {"output"}


def test_copy_is_independent():
    state = DeviceState()
    state.set_value("bass", 1.0)
    snapshot = state.copy()
    state.set_value("bass", 0.0)
    assert snapshot.values["bass"] == 1.0
    assert snapshot.connection is Connection.NOT_FOUND
