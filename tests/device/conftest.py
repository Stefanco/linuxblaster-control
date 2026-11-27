import pytest

from linuxblaster_control.device import session


@pytest.fixture(autouse=True)
def short_drain_quiet_time(monkeypatch):
    # The fake answers instantly, so waiting 20 ms per request for stray
    # frames only slows the tests down.
    monkeypatch.setattr(session, "DRAIN_QUIET_TIME", 0.001)
