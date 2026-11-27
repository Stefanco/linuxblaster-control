"""Checks of the real pyalsa backend against a connected G6. Read-only.

Skipped when no G6 sound card (or no python-pyalsa) is present.
"""

import threading

import pytest

from linuxblaster_control.mixer.card import find_g6_card

CARD = find_g6_card()
pytestmark = pytest.mark.skipif(CARD is None, reason="no G6 sound card")


def test_handle_events_returns_when_nothing_happened():
    # Regression: a blocking HControl made handle_events() wait forever in
    # snd_ctl_read, which froze the whole UI (2026-11-27).
    backend_module = pytest.importorskip("linuxblaster_control.mixer.backend")
    backend = backend_module.PyAlsaBackend(CARD)
    finished = threading.Event()

    def call():
        backend.handle_events()
        finished.set()

    threading.Thread(target=call, daemon=True).start()
    try:
        assert finished.wait(timeout=2), "handle_events() blocked without any event"
    finally:
        if finished.is_set():
            backend.close()


def test_choices_still_read_correctly():
    backend_module = pytest.importorskip("linuxblaster_control.mixer.backend")
    backend = backend_module.PyAlsaBackend(CARD)
    try:
        assert backend.choice_items("Speaker Clock Source") == ("DSP Clock", "Stereo Direct")
        assert backend.read_choice("Speaker Clock Source") in (0, 1)
    finally:
        backend.close()
