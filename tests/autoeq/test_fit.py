import pytest

from linuxblaster_control.autoeq.fit import BAND_KEYS, DeviceEq, device_changes, fit_to_device
from linuxblaster_control.autoeq.profile import EqProfile
from linuxblaster_control.protocol.rules import write_order

HD600 = EqProfile(-7.5, (6.9, 3.3, -1.1, -1.6, 0.6, -0.8, 0.1, -1.0, 3.9, -6.5))


def test_band_keys_match_the_feature_table():
    assert BAND_KEYS == (
        "eq_31hz", "eq_62hz", "eq_125hz", "eq_250hz", "eq_500hz",
        "eq_1khz", "eq_2khz", "eq_4khz", "eq_8khz", "eq_16khz",
    )


def test_low_preamp_moves_into_the_bands_and_rounds():
    fitted = fit_to_device(HD600)
    assert fitted.preamp == -6.0
    # every band -1.5 dB, then rounded to 0.5 dB
    assert fitted.gains == (5.5, 2.0, -2.5, -3.0, -1.0, -2.5, -1.5, -2.5, 2.5, -8.0)
    assert any("moved -1.5 dB into every band" in note for note in fitted.notes)
    assert any("rounded" in note for note in fitted.notes)


def test_profile_that_fits_has_no_notes():
    fitted = fit_to_device(EqProfile(-3.0, (1.0,) * 10))
    assert fitted == DeviceEq(-3.0, (1.0,) * 10, ())


def test_bands_are_clamped_with_a_note():
    fitted = fit_to_device(EqProfile(-6.0, (13.0,) + (0.0,) * 9))
    assert fitted.gains[0] == 12.0
    assert any("31 Hz" in note and "12" in note for note in fitted.notes)


def test_positive_preamp_is_clamped():
    assert fit_to_device(EqProfile(8.0, (0.0,) * 10)).preamp == 6.0


def test_halves_round_up():
    assert fit_to_device(EqProfile(0.0, (0.25, -0.25) + (0.0,) * 8)).gains[:2] == (0.5, 0.0)


def test_device_changes_turn_the_eq_on_last():
    changes = device_changes(fit_to_device(HD600))
    assert changes["eq_preamp"] == -6.0
    assert changes["eq_16khz"] == -8.0
    assert write_order(changes)[-1] == ("eq", 1.0)
    assert len(changes) == 12


def test_float_noise_in_the_preamp_is_not_reported_as_rounding():
    eq = fit_to_device(EqProfile(-5.0 + 1e-12, (0.0,) * 10))
    assert eq.notes == ()
