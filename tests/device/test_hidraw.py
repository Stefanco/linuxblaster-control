import logging
import os
from pathlib import Path

import pytest

from linuxblaster_control.device.hidraw import (
    REPORT_SIZE,
    HidrawDevice,
    find_control_node,
)

G6 = "HID_ID=0003:0000041E:00003256\n"


def fake_hidraw(root: Path, name: str, uevent: str) -> None:
    device = root / name / "device"
    device.mkdir(parents=True)
    (device / "uevent").write_text(uevent)


def test_finds_the_control_interface(tmp_path):
    fake_hidraw(tmp_path, "hidraw0", "HID_ID=0003:0000046D:0000C52B\nHID_PHYS=usb-x/input2\n")
    fake_hidraw(tmp_path, "hidraw1", G6 + "HID_PHYS=usb-0000:10:00.0-1.1/input3\n")
    fake_hidraw(tmp_path, "hidraw2", G6 + "HID_PHYS=usb-0000:10:00.0-1.1/input4\n")
    assert find_control_node(tmp_path, Path("/dev")) == Path("/dev/hidraw2")


def test_hid_id_case_does_not_matter(tmp_path):
    fake_hidraw(tmp_path, "hidraw5", "HID_ID=0003:0000041e:00003256\nHID_PHYS=usb-1/input4\n")
    assert find_control_node(tmp_path, Path("/dev")) == Path("/dev/hidraw5")


def test_returns_none_without_g6(tmp_path):
    fake_hidraw(tmp_path, "hidraw1", G6 + "HID_PHYS=usb-1/input3\n")
    assert find_control_node(tmp_path, Path("/dev")) is None


def test_missing_sysfs_dir_means_not_found(tmp_path):
    assert find_control_node(tmp_path / "missing", Path("/dev")) is None


def test_write_prefixes_report_id_and_pads():
    read_end, write_end = os.pipe()
    with HidrawDevice(write_end) as device:
        device.write_report(b"\x5a\x06")
    assert os.read(read_end, 100) == b"\x00\x5a\x06" + bytes(62)
    os.close(read_end)


def test_write_rejects_oversized_payload():
    read_end, write_end = os.pipe()
    with HidrawDevice(write_end) as device:
        with pytest.raises(ValueError):
            device.write_report(bytes(REPORT_SIZE + 1))
    os.close(read_end)


def test_read_returns_report_or_none_on_timeout():
    read_end, write_end = os.pipe()
    with HidrawDevice(read_end) as device:
        assert device.read_report(timeout=0.01) is None
        os.write(write_end, bytes(range(64)))
        assert device.read_report(timeout=0.1) == bytes(range(64))
    os.close(write_end)


def test_short_write_is_an_error(monkeypatch):
    monkeypatch.setattr(os, "write", lambda fd, data: 10)
    device = HidrawDevice(-1)
    with pytest.raises(OSError, match="short write: 10 of 65 bytes"):
        device.write_report(b"\x01")


def test_find_control_node_skips_entry_without_uevent(tmp_path):
    (tmp_path / "hidraw0" / "device").mkdir(parents=True)  # no uevent file
    fake_hidraw(tmp_path, "hidraw1", G6 + "HID_PHYS=usb-1/input4\n")
    assert find_control_node(tmp_path, Path("/dev")) == Path("/dev/hidraw1")


def test_frames_are_logged_at_debug_level(caplog):
    # --debug shows every frame; trailing zero padding is left out.
    read_end, write_end = os.pipe()
    with caplog.at_level(logging.DEBUG, logger="linuxblaster_control.device.hidraw"):
        with HidrawDevice(write_end) as device:
            device.write_report(b"\x5a\x06\x01\x01")
    os.close(read_end)
    assert "sent 5a 06 01 01" in caplog.text
    assert "sent 5a 06 01 01 00" not in caplog.text


def test_received_frames_are_logged(caplog):
    read_end, write_end = os.pipe()
    with caplog.at_level(logging.DEBUG, logger="linuxblaster_control.device.hidraw"):
        with HidrawDevice(read_end) as device:
            os.write(write_end, b"\x5a\x02\x0a\x12\x00" + bytes(59))
            device.read_report(timeout=0.1)
    os.close(write_end)
    # An ack is 5a 02 LEN=0a + 10 payload bytes: status 00 is kept, the padding isn't.
    assert "received 5a 02 0a 12 00 00 00 00 00 00 00 00\n" in caplog.text
