import pytest

from linuxblaster_control.autoeq.profile import EqProfile, ProfileError, parse_fixed_band_eq

HD600 = """Preamp: -7.5 dB
Filter 1: ON PK Fc 31 Hz Gain 6.9 dB Q 1.41
Filter 2: ON PK Fc 62 Hz Gain 3.3 dB Q 1.41
Filter 3: ON PK Fc 125 Hz Gain -1.1 dB Q 1.41
Filter 4: ON PK Fc 250 Hz Gain -1.6 dB Q 1.41
Filter 5: ON PK Fc 500 Hz Gain 0.6 dB Q 1.41
Filter 6: ON PK Fc 1000 Hz Gain -0.8 dB Q 1.41
Filter 7: ON PK Fc 2000 Hz Gain 0.1 dB Q 1.41
Filter 8: ON PK Fc 4000 Hz Gain -1.0 dB Q 1.41
Filter 9: ON PK Fc 8000 Hz Gain 3.9 dB Q 1.41
Filter 10: ON PK Fc 16000 Hz Gain -6.5 dB Q 1.41
"""


def test_only_ascii_digits_are_accepted():
    arabic_indic_five = "\u0665"
    with pytest.raises(ProfileError):
        parse_fixed_band_eq(HD600.replace("-7.5", f"-7.{arabic_indic_five}"))


def test_parses_a_real_profile():
    assert parse_fixed_band_eq(HD600) == EqProfile(
        preamp=-7.5,
        gains=(6.9, 3.3, -1.1, -1.6, 0.6, -0.8, 0.1, -1.0, 3.9, -6.5),
    )


def test_blank_lines_and_trailing_spaces_are_fine():
    assert parse_fixed_band_eq("\n" + HD600.replace("\n", "  \n") + "\n\n").preamp == -7.5


@pytest.mark.parametrize(
    "change, message",
    [
        (("Preamp: -7.5 dB", "Preamp: lots"), "preamp"),
        (("Fc 62 Hz", "Fc 63 Hz"), "expected 62 Hz"),
        (("Q 1.41\nFilter 2", "Q 2.0\nFilter 2"), "Q"),
        (("Filter 2:", "Filter 3:"), "order"),
        (("ON PK Fc 31", "OFF PK Fc 31"), "filter line"),
        (("Gain 6.9 dB", "Gain 99 dB"), "out of range"),
        (("Filter 10: ON PK Fc 16000 Hz Gain -6.5 dB Q 1.41\n", ""), "11 lines"),
    ],
)
def test_rejects_anything_unexpected(change, message):
    old, new = change
    with pytest.raises(ProfileError, match=message):
        parse_fixed_band_eq(HD600.replace(old, new, 1))


def test_rejects_huge_text():
    with pytest.raises(ProfileError, match="too long"):
        parse_fixed_band_eq(HD600 + " " * 5000)
