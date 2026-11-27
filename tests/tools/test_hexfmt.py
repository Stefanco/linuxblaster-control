from linuxblaster_control.tools.hexfmt import format_report


def test_trailing_zeros_are_summarised():
    assert format_report(b"\x5a\x06" + bytes(62)) == "5a 06 (+62 zeros)"


def test_no_trailing_zeros():
    assert format_report(b"\x01\x02") == "01 02"


def test_inner_zeros_are_kept():
    assert format_report(b"\x01\x00\x02\x00") == "01 00 02 (+1 zeros)"


def test_all_zeros():
    assert format_report(bytes(4)) == "(4 zeros)"


def test_empty():
    assert format_report(b"") == "(empty)"
