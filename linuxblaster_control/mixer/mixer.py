"""The G6 mixer: read every control, change one, notice changes made elsewhere.

Talks to a backend (backend.PyAlsaBackend, or a fake in tests). ALSA calls
are short, so the UI may call these directly; it watches `fds()` (e.g. with
QSocketNotifier) and calls `handle_events()` when one becomes readable.
"""

import math

from linuxblaster_control.mixer.controls import MIXER_CONTROLS, MixerControl, MixerKind


class MixerError(Exception):
    """The mixer could not be read or changed (e.g. the G6 was unplugged)."""


class Mixer:
    def __init__(self, backend):
        self._backend = backend
        # key -> dB (volumes), bool (switches) or item index (choices)
        self.values: dict[str, float | bool | int] = {}

    def read_all(self) -> set[str]:
        """Read every control. Returns the keys whose value changed."""
        changed: set[str] = set()
        for control in MIXER_CONTROLS.values():
            changed |= self._store(control.key, self._read(control))
        return changed

    def set(self, key: str, value: float | bool | int) -> set[str]:
        """Change a control and read it back. Returns the changed keys (always incl. `key`)."""
        control = MIXER_CONTROLS[key]  # KeyError for unknown keys
        self._write(control, value)
        return self._store(key, self._read(control)) | {key}

    def handle_events(self) -> set[str]:
        """Call when one of `fds()` is readable. Returns the keys that changed."""
        self._call(self._backend.handle_events)
        return self.read_all()

    def fds(self) -> list[int]:
        return self._backend.poll_fds()

    def volume_range(self, key: str) -> tuple[float, float]:
        control = MIXER_CONTROLS[key]
        return self._call(self._backend.volume_range_db, control.element, control.capture)

    def choice_items(self, key: str) -> tuple[str, ...]:
        return self._call(self._backend.choice_items, MIXER_CONTROLS[key].element)

    # --- internals -----------------------------------------------------------

    def _read(self, control: MixerControl):
        if control.kind is MixerKind.VOLUME:
            return self._call(self._backend.read_volume_db, control.element, control.capture)
        if control.kind is MixerKind.SWITCH:
            return self._call(self._backend.read_switch, control.element, control.capture)
        return self._call(self._backend.read_choice, control.element)

    def _write(self, control: MixerControl, value) -> None:
        if control.kind is MixerKind.VOLUME:
            if not math.isfinite(value):
                raise ValueError(f"{control.key}: {value} is not a volume")
            low, high = self.volume_range(control.key)
            self._call(self._backend.write_volume_db, control.element, control.capture, min(max(value, low), high))
        elif control.kind is MixerKind.SWITCH:
            self._call(self._backend.write_switch, control.element, control.capture, bool(value))
        else:
            items = self.choice_items(control.key)
            if value not in range(len(items)):
                raise ValueError(f"{control.key}: {value} is not one of {len(items)} items")
            self._call(self._backend.write_choice, control.element, value)

    def _store(self, key: str, value) -> set[str]:
        if self.values.get(key) == value:
            return set()
        self.values[key] = value
        return {key}

    def _call(self, function, *args):
        try:
            return function(*args)
        except (ValueError, KeyError):
            raise
        except Exception as error:  # pyalsa raises several types (OSError, SystemError, ...)
            raise MixerError(f"{function.__name__}: {error}") from error
