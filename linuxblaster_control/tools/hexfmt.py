"""Readable hex for HID reports."""


def format_report(data: bytes) -> str:
    """Hex bytes separated by spaces, with trailing zeros summarised.

    Reports are fixed-size and padded with zeros, so printing the padding
    only adds noise.
    """
    if not data:
        return "(empty)"
    trimmed = data.rstrip(b"\x00")
    zeros = len(data) - len(trimmed)
    if not trimmed:
        return f"({zeros} zeros)"
    text = trimmed.hex(" ")
    if zeros:
        text += f" (+{zeros} zeros)"
    return text
