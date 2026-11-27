"""The G6 mixer: read every control, change one, notice changes made elsewhere.

Talks to a backend (backend.PyAlsaBackend, or a fake in tests).

Threading: use a Mixer from one thread only. The UI thread is fine, because
ALSA calls are short. Watch `fds()` with QSocketNotifier and call
`handle_events()` when one becomes readable.

Unplugging: the fds stay readable and `handle_events()` raises MixerError.
On the first MixerError the caller must disable its notifiers and `close()`
the mixer, then look for the card again later.

Errors: `set()` raises MixerError (device problem) or ValueError (bad input),
nothing else (KeyError for an unknown key aside).
"""

from __future__ import annotations  # the method `set` would hide the set type in annotations (Python < 3.14)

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

    def close(self) -> None:
        self._backend.close()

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
            if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
                raise ValueError(f"{control.key}: {value!r} is not a volume")
            low, high = self.volume_range(control.key)
            self._call(self._backend.write_volume_db, control.element, control.capture, min(max(value, low), high))
        elif control.kind is MixerKind.SWITCH:
            if not isinstance(value, bool):
                raise ValueError(f"{control.key}: {value!r} is not a bool")
            self._call(self._backend.write_switch, control.element, control.capture, value)
        else:
            items = self.choice_items(control.key)
            if isinstance(value, bool) or not isinstance(value, int) or not 0 <= value < len(items):
                raise ValueError(f"{control.key}: {value!r} is not an index of {len(items)} items")
            self._call(self._backend.write_choice, control.element, value)

    def _store(self, key: str, value) -> set[str]:
        # Exact comparison is safe: values are integer centi-dB / 100, not computed floats.
        if self.values.get(key) == value:
            return set()
        self.values[key] = value
        return {key}

    def _call(self, function, *args):
        try:
            return function(*args)
        except Exception as error:  # pyalsa raises OSError, KeyError (control gone), ValueError, ...
            raise MixerError(f"{function.__name__}: {error}") from error
