"""Find the G6's ALSA card by its USB id, not by a fixed card number or name."""

from pathlib import Path

G6_USB_ID = "041e:3256"
PROC_ASOUND = Path("/proc/asound")


def find_g6_card(proc_asound: Path = PROC_ASOUND) -> str | None:
    """ALSA device name like "hw:0", or None if no G6 is present."""
    if not proc_asound.is_dir():
        return None
    for card in sorted(proc_asound.glob("card[0-9]*")):
        try:
            usb_id = (card / "usbid").read_text().strip()
        except OSError:
            continue  # not a USB card
        if usb_id == G6_USB_ID:
            return f"hw:{card.name.removeprefix('card')}"
    return None
