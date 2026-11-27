from linuxblaster_control.autoeq.index import IndexEntry, parse_index, parse_index_line


def test_entry_without_rig():
    line = "- [Sennheiser HD 600](./oratory1990/over-ear/Sennheiser%20HD%20600) by oratory1990"
    assert parse_index_line(line) == IndexEntry(
        name="Sennheiser HD 600",
        tester="oratory1990",
        rig=None,
        link="./oratory1990/over-ear/Sennheiser%20HD%20600",
    )


def test_entry_with_rig_and_parentheses_in_the_link():
    line = (
        "- [1MORE Aero (ANC Off)](./HypetheSonics/GRAS%20RA0045%20in-ear/1MORE%20Aero%20(ANC%20Off))"
        " by HypetheSonics on GRAS RA0045"
    )
    entry = parse_index_line(line)
    assert entry.name == "1MORE Aero (ANC Off)"
    assert entry.link == "./HypetheSonics/GRAS%20RA0045%20in-ear/1MORE%20Aero%20(ANC%20Off)"
    assert entry.tester == "HypetheSonics"
    assert entry.rig == "GRAS RA0045"


def test_other_lines_are_skipped():
    for line in ["# Index", "", "This is a list", "- [no link] by x", "- [x](./a) by "]:
        assert parse_index_line(line) is None


def test_parse_index():
    text = "# Index\n\n- [A](./t/r/A) by t\n- [B](./t/r/B) by t on R\n"
    assert [entry.name for entry in parse_index(text)] == ["A", "B"]
