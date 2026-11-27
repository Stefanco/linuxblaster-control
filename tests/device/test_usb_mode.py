from linuxblaster_control.device.usb_mode import g6_in_fallback_mode


def usb_device(root, name, vendor, product, speed):
    device = root / name
    device.mkdir()
    (device / "idVendor").write_text(vendor + "\n")
    (device / "idProduct").write_text(product + "\n")
    (device / "speed").write_text(speed + "\n")


def test_full_speed_g6_is_the_fallback_mode(tmp_path):
    usb_device(tmp_path, "5-1", "05e3", "0608", "480")
    usb_device(tmp_path, "5-1.1", "041e", "3256", "12")
    assert g6_in_fallback_mode(tmp_path)


def test_high_speed_g6_is_normal(tmp_path):
    usb_device(tmp_path, "5-1.1", "041e", "3256", "480")
    assert not g6_in_fallback_mode(tmp_path)


def test_no_g6_or_no_sysfs(tmp_path):
    (tmp_path / "5-1:1.0").mkdir()  # interfaces have no idVendor
    assert not g6_in_fallback_mode(tmp_path)
    assert not g6_in_fallback_mode(tmp_path / "missing")
