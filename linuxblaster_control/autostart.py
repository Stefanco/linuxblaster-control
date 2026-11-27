"""Start the app at log-in, hidden in the tray, via an XDG autostart entry.

Desktops (KDE, GNOME, …) start every entry in ~/.config/autostart/ at
log-in. Removing the file turns it off again.
"""

import os
import re
import shutil
import sys
import tempfile
from pathlib import Path

FILE_NAME = "linuxblaster-control.desktop"
ARGUMENTS = ("--tray", "--apply-last")
# Arguments made only of these characters need no quoting in an Exec line.
PLAIN = re.compile(r"[A-Za-z0-9_@+=:,./-]+")
# These would need escaping (and % is a field code); refuse them instead.
NEEDS_ESCAPING = set('"`$\\%\n')


def autostart_dir() -> Path:
    base = os.environ.get("XDG_CONFIG_HOME", "")
    if not base or not Path(base).is_absolute():  # the XDG spec says to ignore relative paths
        base = str(Path.home() / ".config")
    return Path(base) / "autostart"


def is_enabled() -> bool:
    return (autostart_dir() / FILE_NAME).is_file()


def app_command() -> list[str]:
    """How to start this app: the AppImage, the installed launcher, or this Python with -m."""
    # The AppImage runtime sets $APPIMAGE to the .AppImage file; sys.executable
    # would point into its temporary mount, which is gone after log-out.
    appimage = os.environ.get("APPIMAGE")
    if appimage and _runs_inside_appdir():
        return [appimage]
    installed = shutil.which("linuxblaster-control")
    if installed:
        return [installed]
    return [sys.executable, "-m", "linuxblaster_control"]


def _runs_inside_appdir() -> bool:
    """True if this Python is the one bundled in the AppImage that set $APPDIR.

    $APPIMAGE and $APPDIR are inherited by child processes: a .deb copy started
    from a terminal inside another AppImage must not autostart that AppImage.
    """
    appdir = os.environ.get("APPDIR")
    return bool(appdir) and Path(sys.executable).is_relative_to(appdir)


def enable(command: list[str] | None = None) -> None:
    exec_line = " ".join(_exec_argument(part) for part in [*(command or app_command()), *ARGUMENTS])
    text = (
        "[Desktop Entry]\n"
        "Type=Application\n"
        "Name=Linuxblaster Control\n"
        "Comment=Sound BlasterX G6 control, started in the tray\n"
        f"Exec={exec_line}\n"
        "Icon=linuxblaster-control\n"
        "Terminal=false\n"
        "X-GNOME-Autostart-enabled=true\n"
    )
    directory = autostart_dir()
    directory.mkdir(parents=True, exist_ok=True)
    handle, temporary = tempfile.mkstemp(dir=directory, prefix=".linuxblaster-")
    try:
        with os.fdopen(handle, "w", encoding="utf-8") as file:
            file.write(text)
        os.chmod(temporary, 0o644)
        os.replace(temporary, directory / FILE_NAME)  # never a half-written entry
    except BaseException:
        os.unlink(temporary)
        raise


def disable() -> None:
    (autostart_dir() / FILE_NAME).unlink(missing_ok=True)


def _exec_argument(argument: str) -> str:
    if PLAIN.fullmatch(argument):
        return argument
    if NEEDS_ESCAPING & set(argument):
        raise ValueError(f"This path can't be used for autostart: {argument}")
    return f'"{argument}"'
