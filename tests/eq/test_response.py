import pytest

from linuxblaster_control.eq.response import band_db, log_frequencies, response_db

FLAT = (0.0,) * 10


def test_flat_is_zero_everywhere():
    for frequency in log_frequencies(50):
        assert response_db(frequency, 0.0, FLAT) == pytest.approx(0.0, abs=1e-9)


def test_band_gain_at_its_centre():
    assert band_db(1000, 1000, 6.0) == pytest.approx(6.0, abs=0.01)


def test_band_has_little_effect_far_away():
    assert abs(band_db(20, 1000, 6.0)) < 0.1


def test_preamp_shifts_everything():
    assert response_db(1000, -4.0, FLAT) == pytest.approx(-4.0)


def test_log_frequencies():
    frequencies = log_frequencies(3)
    assert frequencies == pytest.approx([20.0, 632.4555, 20000.0], rel=1e-4)
