"""The G6 mixer on the UI thread.

ALSA calls are short, so they run here directly. QSocketNotifiers watch the
mixer's fds for changes made elsewhere (volume knob, other apps). If the G6
disappears, the notifiers are switched off, the mixer is closed, and a timer
looks for the card again.
"""

from __future__ import annotations  # the method `set` would hide the set type in annotations (Python < 3.14)

import logging

from PySide6.QtCore import QObject, QSocketNotifier, QTimer, Signal

from linuxblaster_control.mixer.card import find_g6_card
from linuxblaster_control.mixer.controls import MIXER_CONTROLS, MixerKind
from linuxblaster_control.mixer.mixer import Mixer, MixerError

log = logging.getLogger(__name__)
RETRY_MS = 2000


def open_g6_mixer() -> Mixer | None:
    """The G6 mixer, or None if there is no G6 card (or no python-pyalsa)."""
    card = find_g6_card()
    if card is None:
        return None
    try:
        from linuxblaster_control.mixer.backend import PyAlsaBackend  # optional system package
    except ImportError:
        log.warning("python-pyalsa is not installed: the mixer is not available")
        return None
    try:
        return Mixer(PyAlsaBackend(card))
    except Exception as error:  # pyalsa raises several types
        raise MixerError(f"cannot open the mixer on {card}: {error}") from error


class MixerBridge(QObject):
    values_changed = Signal(object, object)  # frozenset of keys, dict of all values
    available_changed = Signal(bool)

    def __init__(self, open_mixer=open_g6_mixer, retry_ms: int = RETRY_MS):
        super().__init__()
        self._open_mixer = open_mixer
        self._mixer: Mixer | None = None
        self._notifiers: list[QSocketNotifier] = []
        self._retry = QTimer(self)
        self._retry.setInterval(retry_ms)
        self._retry.timeout.connect(self._try_open)

    @property
    def available(self) -> bool:
        return self._mixer is not None

    def start(self) -> None:
        self._try_open()
        if self._mixer is None:
            self._retry.start()

    def stop(self) -> None:
        self._retry.stop()
        self._close()

    def set(self, key: str, value) -> None:
        if self._mixer is None:
            return  # no mixer: the controls are disabled anyway
        try:
            keys = self._mixer.set(key, _typed(key, value))
        except MixerError as error:
            log.warning("mixer lost: %s", error)
            self._lost()
            return
        except ValueError as error:
            log.warning("cannot set %s: %s", key, error)
            return
        self._emit(keys)

    def _try_open(self) -> None:
        mixer = None
        try:
            mixer = self._open_mixer()
            if mixer is None:
                return
            keys = mixer.read_all()
        except Exception as error:  # a timer slot must never raise
            log.warning("cannot open the mixer: %s", error)
            if mixer is not None:
                mixer.close()  # no handle leak on every retry
            return
        self._mixer = mixer
        self._retry.stop()
        for fd in mixer.fds():
            notifier = QSocketNotifier(fd, QSocketNotifier.Type.Read, self)
            notifier.activated.connect(self._on_events)
            self._notifiers.append(notifier)
        self.available_changed.emit(True)
        self._emit(keys)

    def _on_events(self) -> None:
        if self._mixer is None:
            return  # an activation queued before the mixer was lost
        try:
            keys = self._mixer.handle_events()
        except MixerError as error:
            # Seen after a Scout button press (2026-11-27): pyalsa failed while
            # processing an event although the device was fine. Open the mixer
            # again right away; only if that fails is the mixer really gone.
            log.info("mixer events failed (%s); opening the mixer again", error)
            self._close()
            self._try_open()
            if self._mixer is None:
                self._lost()
            return
        self._emit(keys)

    def _lost(self) -> None:
        # The fds stay readable after an unplug: switch the notifiers off first.
        self._close()
        self.available_changed.emit(False)
        self._retry.start()

    def _close(self) -> None:
        for notifier in self._notifiers:
            notifier.setEnabled(False)
            notifier.deleteLater()
        self._notifiers.clear()
        if self._mixer is not None:
            self._mixer.close()
            self._mixer = None

    def _emit(self, keys: set[str]) -> None:
        if keys and self._mixer is not None:
            self.values_changed.emit(frozenset(keys), dict(self._mixer.values))


def _typed(key: str, value):
    """Controls send floats; the mixer wants its own types."""
    kind = MIXER_CONTROLS[key].kind
    if kind is MixerKind.SWITCH:
        return value >= 0.5
    if kind is MixerKind.CHOICE:
        return int(value)
    return float(value)
