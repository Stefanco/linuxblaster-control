"""Everything verify_feature is allowed to write, with its test values.

This list is reviewed by the user before the first write test. Test values
stay inside the ranges seen in the captures (`15` range table, set_* captures).
"""

from collections.abc import Callable
from dataclasses import dataclass

from linuxblaster_control.protocol import commands
from linuxblaster_control.protocol.params import Param


@dataclass(frozen=True)
class WriteTarget:
    name: str
    read: Callable[[object], float]
    write: Callable[[object, float], None]
    test_values: tuple[float, ...]
    evidence: str
    param: Param | None = None  # set for plain parameter targets
    manual_check: str = ""  # what the user must confirm by hand, if anything


def param_target(name: str, param: Param, test_values: tuple[float, ...], evidence: str) -> WriteTarget:
    return WriteTarget(
        name=name,
        read=lambda session: session.read_param(param),
        write=lambda session, value: session.write_param(param, value),
        test_values=test_values,
        evidence=f"{param}; {evidence}",
        param=param,
    )


def _code(value: float) -> int:
    """A test value as a device code. Codes are whole numbers."""
    if value != int(value):
        raise ValueError(f"expected a whole number, got {value}")
    return int(value)


def _read_sbx_master(session) -> float:
    # Experimental: bit 0 of the status mask seems to follow SBX.
    return float(session.read_status_mask() & 0x01)


def _write_sbx_master(session, value: float) -> None:
    session.write(commands.sbx_master_request(value >= 0.5))


def _read_filter(session) -> float:
    return float(session.read_filter())


def _write_filter(session, value: float) -> None:
    session.write(commands.filter_write_request(_code(value)))


def _read_output(session) -> float:
    return float(session.read_output())


def _write_output(session, value: float) -> None:
    session.write(commands.output_write_request(_code(value)))


_ALL = [
    param_target("crystalizer", Param(0x96, 0x07), (0.0, 1.0), "set_crystalizer_on/off #6"),
    param_target("crystalizer_level", Param(0x96, 0x08), (0.25, 0.75), "next to 96:07, 0.5 at startup #411"),
    param_target("eq_switch", Param(0x96, 0x09), (1.0, 0.0), "set_eq_on/off #6"),
    param_target("eq_preamp", Param(0x96, 0x0A), (-3.0, 6.0, -6.0), "range ±6 step 0.5 from 15 table"),
    param_target("eq_62hz", Param(0x96, 0x0C), (3.0, -3.0, 12.0, -12.0), "set_eq_62hz_0db #6; range ±12"),
    param_target("param_96_17", Param(0x96, 0x17), (40.0, 10.0, 300.0), "range 10..300 step 0.5 from 15 table"),
    param_target("noise_reduction", Param(0x95, 0x04), (0.0, 1.0), "set_noise_reduction_on/off-01 #6"),
    param_target("noise_reduction_level", Param(0x95, 0x05), (0.19, 0.5, 1.0), "set_mic_noise_reduction_level-01..03 #6"),
    WriteTarget(
        "sbx_master",
        _read_sbx_master,
        _write_sbx_master,
        (1.0, 0.0),
        "26 07; set_sbx_on/off #6",
        manual_check=(
            "status-mask bit 0 as SBX state is experimental; "
            "check the raw mask lines and confirm SBX state by ear/notifications"
        ),
    ),
    WriteTarget("dac_filter", _read_filter, _write_filter, (2.0, 4.0, 5.0, 1.0), "6c 00; set_filter_* #6"),
    WriteTarget(
        "output",
        _read_output,
        _write_output,
        (float(commands.OUTPUT_HEADPHONES), float(commands.OUTPUT_SPEAKERS)),
        "2c 00; set_output_speakers #6. Moves audio to the other output while it runs",
    ),
]


def _by_name(targets: list[WriteTarget]) -> dict[str, WriteTarget]:
    """Index targets by name. A repeated name is a mistake in the list above."""
    by_name = {}
    for target in targets:
        if target.name in by_name:
            raise ValueError(f"duplicate write target name: {target.name}")
        by_name[target.name] = target
    return by_name


TARGETS: dict[str, WriteTarget] = _by_name(_ALL)
