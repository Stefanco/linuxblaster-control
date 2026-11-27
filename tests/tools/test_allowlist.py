import pytest

from linuxblaster_control.tools.allowlist import AllowlistError, Query, parse_allowlist, select_queries


def test_parses_entries_and_skips_comments():
    text = """
    # comment
    ping | 5a 06 | sbc_startup-01 #12

    serial | 5a 10 00 | sbc_startup-01 #20
    """
    assert parse_allowlist(text) == [
        Query("ping", b"\x5a\x06", "sbc_startup-01 #12"),
        Query("serial", b"\x5a\x10\x00", "sbc_startup-01 #20"),
    ]


@pytest.mark.parametrize(
    "line, message",
    [
        ("ping | 5a 06", "expected"),
        ("ping | 5a 06 |", "expected"),
        ("ping | zz | ev", "invalid hex"),
        ("ping | " + "00 " * 65 + "| ev", "longer than 64"),
    ],
)
def test_rejects_bad_lines(line, message):
    with pytest.raises(AllowlistError, match=message):
        parse_allowlist(line)


def test_rejects_duplicate_names():
    with pytest.raises(AllowlistError, match="duplicate"):
        parse_allowlist("a | 01 | ev\na | 02 | ev")


def test_select_all_when_no_names_given():
    queries = parse_allowlist("a | 01 | ev\nb | 02 | ev")
    assert select_queries(queries, []) == queries


def test_select_by_name_and_refuse_unknown():
    queries = parse_allowlist("a | 01 | ev\nb | 02 | ev")
    assert [q.name for q in select_queries(queries, ["b"])] == ["b"]
    with pytest.raises(AllowlistError, match="not in the allowlist: c"):
        select_queries(queries, ["c"])
