"""Where profiles live (same place as the reference app, so both apps share them)."""

import os
from pathlib import Path


def data_dir() -> Path:
    base = os.environ.get("XDG_DATA_HOME", "")
    # The XDG spec says to ignore relative paths here.
    if not base or not Path(base).is_absolute():
        base = str(Path(os.environ.get("HOME", str(Path.home()))) / ".local" / "share")
    return Path(base) / "linuxblaster"


def profiles_dir() -> Path:
    return data_dir() / "profiles"


def _last_profile_file() -> Path:
    return data_dir() / "last_profile"


def last_profile() -> Path | None:
    """The profile loaded or saved last, if any."""
    try:
        text = _last_profile_file().read_text(encoding="utf-8").strip()
    except OSError:
        return None
    return Path(text) if text else None


def remember_last_profile(path: Path) -> None:
    _last_profile_file().parent.mkdir(parents=True, exist_ok=True)
    _last_profile_file().write_text(str(Path(path).resolve()), encoding="utf-8")
