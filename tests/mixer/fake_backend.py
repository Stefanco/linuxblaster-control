"""A fake ALSA backend with the G6's controls, for tests."""

import os

from linuxblaster_control.mixer.controls import MIXER_CONTROLS, MixerKind

CHOICES = {
    "PCM Capture Source": ("Line In", "External Mic", "S/PDIF In", "What U Hear"),
    "Speaker Clock Source": ("DSP Clock", "Stereo Direct"),
}


class FakeBackend:
    def __init__(self, step_db=None):
        self.step_db = step_db  # like ALSA, round written volumes to this step
        self.removed = set()  # elements that are "gone" (unplugged)
        self.volumes = {}  # (element, capture) -> dB
        self.switches = {}  # (element, capture) -> bool
        self.choices = {element: 0 for element in CHOICES}
        for control in MIXER_CONTROLS.values():
            side = (control.element, control.capture)
            if control.kind is MixerKind.VOLUME:
                self.volumes[side] = 0.0
            elif control.kind is MixerKind.SWITCH:
                self.switches[side] = True
        self.fail = False
        self.fail_next_events = False
        self.closed = False
        self._read_fd, self._write_fd = os.pipe()

    # --- backend interface -----------------------------------------------

    def volume_range_db(self, element, capture):
        self._maybe_fail(element)
        if element == "Speaker":
            return (-64.0, 0.0)
        return (-48.0, 9.0) if capture else (-64.0, 9.0)

    def read_volume_db(self, element, capture):
        self._maybe_fail(element)
        return self.volumes[(element, capture)]

    def write_volume_db(self, element, capture, db):
        self._maybe_fail(element)
        if self.step_db:
            low, high = self.volume_range_db(element, capture)
            db = min(max(round(db / self.step_db) * self.step_db, low), high)
        self.volumes[(element, capture)] = db

    def read_switch(self, element, capture):
        self._maybe_fail(element)
        return self.switches[(element, capture)]

    def write_switch(self, element, capture, on):
        self._maybe_fail(element)
        self.switches[(element, capture)] = on

    def choice_items(self, element):
        self._maybe_fail(element)
        return CHOICES[element]

    def read_choice(self, element):
        self._maybe_fail(element)
        return self.choices[element]

    def write_choice(self, element, index):
        self._maybe_fail(element)
        self.choices[element] = index

    def poll_fds(self):
        return [self._read_fd]

    def handle_events(self):
        while self._pending():
            os.read(self._read_fd, 1)
        if self.fail_next_events:
            # Like pyalsa after a Scout button press: processing fails once
            # although the device is fine.
            self.fail_next_events = False
            raise SystemError("handle_events returned a result with an exception set")

    def close(self):
        if not self.closed:
            os.close(self._read_fd)
            os.close(self._write_fd)
            self.closed = True

    # --- test helpers ------------------------------------------------------

    def remove(self, element):
        """Simulate unplug: reads and writes of this element raise KeyError."""
        self.removed.add(element)

    def change_from_outside(self, element, capture, db):
        """Someone turned a knob or used another mixer app."""
        self.volumes[(element, capture)] = db
        os.write(self._write_fd, b"x")

    def _pending(self):
        import select

        return bool(select.select([self._read_fd], [], [], 0)[0])

    def _maybe_fail(self, element):
        if element in self.removed:
            raise KeyError(element)
        if self.fail:
            raise OSError("device gone")
