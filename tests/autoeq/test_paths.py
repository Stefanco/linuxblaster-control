import pytest

from linuxblaster_control.autoeq.paths import (
    BASE_URL,
    UnsafeLink,
    check_segments,
    fixed_band_eq_file,
    fixed_band_eq_url,
    link_to_path,
)

HD600 = ("oratory1990", "over-ear", "Sennheiser HD 600")


def test_link_to_path():
    assert link_to_path("./oratory1990/over-ear/Sennheiser%20HD%20600") == HD600


def test_parentheses_are_fine():
    path = link_to_path("./HypetheSonics/GRAS%20RA0045%20in-ear/1MORE%20Aero%20(ANC%20Off)")
    assert path[-1] == "1MORE Aero (ANC Off)"


@pytest.mark.parametrize(
    "link",
    [
        "oratory1990/x/y",  # not relative to the index
        "./../secrets/x",
        "./a/%2e%2e/b",  # encoded ..
        "./a%2Fb/c",  # encoded slash
        "./a%5Cb/c",  # encoded backslash
        "./a\\b/c",
        "./a//b",  # empty segment
        "./a/./b",
        "./a/b%0a/c",  # control character
        "./",
    ],
)
def test_unsafe_links_are_refused(link):
    with pytest.raises(UnsafeLink):
        link_to_path(link)


def test_check_segments_refuses_bad_segments():
    with pytest.raises(UnsafeLink):
        check_segments(("a", ".."))
    with pytest.raises(UnsafeLink):
        check_segments(())


@pytest.mark.parametrize("bad", ["a\x7fb", "a\u202eb", "a\x85b", "a\x00b"])
def test_control_and_format_characters_are_refused(bad):
    with pytest.raises(UnsafeLink):
        check_segments(("t", bad))


def test_zero_width_space_is_refused_too():
    # One real AutoEq folder ends in one; it is left out of the bundled database.
    with pytest.raises(UnsafeLink):
        check_segments(("Rtings", "HMS II.3 over-ear", "Bose QuietComfort 35 II Gaming Headset\u200b"))


def test_url():
    assert fixed_band_eq_url(HD600) == (
        BASE_URL + "oratory1990/over-ear/Sennheiser%20HD%20600/Sennheiser%20HD%20600%20FixedBandEQ.txt"
    )


def test_url_encodes_special_characters():
    url = fixed_band_eq_url(("t", "r", "A?b#c"))
    assert url == BASE_URL + "t/r/A%3Fb%23c/A%3Fb%23c%20FixedBandEQ.txt"


def test_local_file(tmp_path):
    expected = tmp_path / "oratory1990" / "over-ear" / "Sennheiser HD 600" / "Sennheiser HD 600 FixedBandEQ.txt"
    assert fixed_band_eq_file(tmp_path, HD600) == expected


def test_local_file_refuses_symlinks_out_of_the_checkout(tmp_path):
    results = tmp_path / "results"
    (results / "t").mkdir(parents=True)
    (results / "t" / "evil").symlink_to(tmp_path)
    with pytest.raises(UnsafeLink):
        fixed_band_eq_file(results, ("t", "evil"))
