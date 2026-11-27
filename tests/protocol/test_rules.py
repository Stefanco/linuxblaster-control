import pytest

from linuxblaster_control.protocol.rules import (
    SBX,
    GlobalStatus,
    decode_status_mask,
    user_values_readable,
    write_order,
)


def test_decode_status_mask():
    # docs/protocol.md: bit 0 SBX, bit 1 Scout, bit 2 noise reduction
    assert decode_status_mask(0x06) == GlobalStatus(sbx=False, scout=True, noise_reduction=True)
    assert decode_status_mask(0x05) == GlobalStatus(sbx=True, scout=False, noise_reduction=True)
    assert decode_status_mask(0x00) == GlobalStatus(sbx=False, scout=False, noise_reduction=False)


def test_user_values_readable_only_with_sbx_on_and_scout_off():
    assert user_values_readable(GlobalStatus(sbx=True, scout=False, noise_reduction=False))
    assert not user_values_readable(GlobalStatus(sbx=False, scout=False, noise_reduction=False))
    assert not user_values_readable(GlobalStatus(sbx=False, scout=True, noise_reduction=False))


def test_write_order_levels_then_switches_then_sbx():
    changes = {SBX: 0.0, "bass": 1.0, "bass_level": 0.5, "eq": 1.0, "eq_62hz": 3.0}
    assert write_order(changes) == [
        ("bass_level", 0.5),
        ("eq_62hz", 3.0),
        ("bass", 1.0),
        ("eq", 1.0),
        (SBX, 0.0),
    ]


def test_write_order_refuses_unknown_keys():
    with pytest.raises(KeyError):
        write_order({"volume_to_eleven": 11.0})
