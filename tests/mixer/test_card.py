from linuxblaster_control.mixer.card import find_g6_card


def fake_card(root, number, usbid):
    card = root / f"card{number}"
    card.mkdir()
    if usbid is not None:
        (card / "usbid").write_text(usbid + "\n")


def test_finds_the_g6_by_usb_id(tmp_path):
    fake_card(tmp_path, 0, None)  # not a USB card
    fake_card(tmp_path, 1, "046d:0a8f")
    fake_card(tmp_path, 2, "041e:3256")
    assert find_g6_card(tmp_path) == "hw:2"


def test_no_g6(tmp_path):
    fake_card(tmp_path, 0, "046d:0a8f")
    assert find_g6_card(tmp_path) is None


def test_missing_proc(tmp_path):
    assert find_g6_card(tmp_path / "missing") is None
