from linuxblaster_control.device.state import Connection
from linuxblaster_control.ui.usb_warning import FALLBACK_NOTE, UsbFallbackWarning


def make(in_fallback):
    shown = []
    return UsbFallbackWarning(shown.append, check=lambda: in_fallback), shown


def test_warns_once_per_connection_in_fallback_mode():
    warning, shown = make(True)
    warning.on_connection(Connection.CONNECTED)
    warning.on_connection(Connection.CONNECTED)
    assert shown == [[FALLBACK_NOTE]]
    warning.on_connection(Connection.NOT_FOUND)  # unplugged …
    warning.on_connection(Connection.CONNECTED)  # … and back, still in fallback mode
    assert len(shown) == 2


def test_quiet_in_normal_mode_or_without_connection():
    warning, shown = make(False)
    warning.on_connection(Connection.CONNECTED)
    warning, shown_too = make(True)
    warning.on_connection(Connection.NOT_ANSWERING)
    assert shown == [] and shown_too == []
