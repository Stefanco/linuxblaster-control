"""A fake ALSA backend with the G6's controls, for tests."""

import os

from linuxblaster_control.mixer.controls import MIXER_CONTROLS, MixerKind

CHOICES = {
    "PCM Capture Source": ("Line In", "External Mic", "S/PDIF In", "What U Hear"),
    "Speaker Clock Source": ("DSP Clock", "Stereo Direct"),
}


class FakeBackend:
    def __init__(self):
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
        self._read_fd, self._write_fd = os.pipe()

    # --- backend interface -----------------------------------------------

    def volume_range_db(self, element, capture):
        if element == "Speaker":
            return (-64.0, 0.0)
        return (-48.0, 9.0) if capture else (-64.0, 9.0)

    def read_volume_db(self, element, capture):
        self._maybe_fail()
        return self.volumes[(element, capture)]

    def write_volume_db(self, element, capture, db):
        self._maybe_fail()
        self.volumes[(element, capture)] = db

    def read_switch(self, element, capture):
        self._maybe_fail()
        return self.switches[(element, capture)]

    def write_switch(self, element, capture, on):
        self._maybe_fail()
        self.switches[(element, capture)] = on

    def choice_items(self, element):
        return CHOICES[element]

    def read_choice(self, element):
        self._maybe_fail()
        return self.choices[element]

    def write_choice(self, element, index):
        self._maybe_fail()
        self.choices[element] = index

    def poll_fds(self):
        return [self._read_fd]

    def handle_events(self):
        while self._pending():
            os.read(self._read_fd, 1)

    def close(self):
        os.close(self._read_fd)
        os.close(self._write_fd)

    # --- test helpers ------------------------------------------------------

    def change_from_outside(self, element, capture, db):
        """Someone turned a knob or used another mixer app."""
        self.volumes[(element, capture)] = db
        os.write(self._write_fd, b"x")

    def _pending(self):
        import select

        return bool(select.select([self._read_fd], [], [], 0)[0])

    def _maybe_fail(self):
        if self.fail:
            raise OSError("device gone")
