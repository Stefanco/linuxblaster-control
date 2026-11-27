"""Tell the user when the G6 came up in its USB 1.1 fallback mode."""

import logging
from collections.abc import Callable

from linuxblaster_control.device.state import Connection
from linuxblaster_control.device.usb_mode import g6_in_fallback_mode

log = logging.getLogger(__name__)

FALLBACK_NOTE = (
    "The G6 started in its USB 1.1 fallback mode, so there may be no sound. "
    "Unplug it and plug it back in; for a permanent fix see the README, "
    "“No sound after boot”."
)


class UsbFallbackWarning:
    def __init__(self, show_messages: Callable[[list[str]], None], check=g6_in_fallback_mode):
        self._show_messages = show_messages
        self._check = check
        self._warned = False  # for the current connection

    def on_connection(self, connection: Connection) -> None:
        if connection is not Connection.CONNECTED:
            self._warned = False
            return
        if not self._warned and self._check():
            self._warned = True
            log.warning("G6 is in its USB 1.1 fallback mode")
            self._show_messages([FALLBACK_NOTE])
