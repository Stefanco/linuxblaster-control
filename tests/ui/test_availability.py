from linuxblaster_control.protocol.rules import GlobalStatus
from linuxblaster_control.ui.availability import effect_availability


def status(sbx=True, scout=False):
    return GlobalStatus(sbx=sbx, scout=scout, noise_reduction=False)


def test_normal():
    availability = effect_availability(status(), direct_mode=False)
    assert availability.effects and availability.note == ""


def test_sbx_off_is_usable_with_a_note():
    availability = effect_availability(status(sbx=False), direct_mode=False)
    assert availability.effects and "switches SBX on" in availability.note


def test_scout_disables_with_a_note():
    availability = effect_availability(status(scout=True), direct_mode=False)
    assert not availability.effects and "Scout button" in availability.note


def test_direct_mode_disables_first():
    availability = effect_availability(status(scout=True), direct_mode=True)
    assert not availability.effects and "Direct Mode" in availability.note


def test_unknown_status():
    assert not effect_availability(None, direct_mode=False).effects
