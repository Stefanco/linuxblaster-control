"""Where profiles live (same place as the reference app, so both apps share them)."""

import os
import tempfile
from pathlib import Path


def data_dir() -> Path:
    base = os.environ.get("XDG_DATA_HOME", "")
    # The XDG spec says to ignore relative paths here.
    if not base or not Path(base).is_absolute():
        base = str(Path.home() / ".local" / "share")  # Path.home() uses $HOME
    return Path(base) / "linuxblaster"


def profiles_dir() -> Path:
    return data_dir() / "profiles"


def _last_profile_file() -> Path:
    return data_dir() / "last_profile"


def last_profile() -> Path | None:
    """The profile loaded or saved last, if it is still there."""
    try:
        text = _last_profile_file().read_text(encoding="utf-8").strip()
    except OSError:
        return None
    path = Path(text)
    return path if text and path.is_absolute() and path.is_file() else None


def remember_last_profile(path: Path) -> None:
    marker = _last_profile_file()
    marker.parent.mkdir(parents=True, exist_ok=True)
    handle, temporary = tempfile.mkstemp(dir=marker.parent, prefix=".last_profile-")
    try:
        with os.fdopen(handle, "w", encoding="utf-8") as file:
            file.write(str(Path(path).resolve()))
        os.replace(temporary, marker)
    except BaseException:
        os.unlink(temporary)
        raise
