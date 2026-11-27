"""Downloaded AutoEq files, kept in ~/.cache/linuxblaster/autoeq/.

File names are a hash of the URL, never a name taken from downloaded data.
"""

import hashlib
import os
import tempfile
from pathlib import Path


def default_cache_dir() -> Path:
    base = Path(os.environ.get("XDG_CACHE_HOME", ""))
    if not base.is_absolute():  # the XDG spec says to ignore relative paths
        base = Path.home() / ".cache"
    return base / "linuxblaster" / "autoeq"


class Cache:
    def __init__(self, directory: Path):
        self.directory = Path(directory)

    def get(self, url: str) -> str | None:
        try:
            return self._file(url).read_text(encoding="utf-8")
        except FileNotFoundError:
            return None

    def put(self, url: str, text: str) -> None:
        self.directory.mkdir(parents=True, exist_ok=True)
        # A temporary file of our own, so two writers never share a name.
        handle, temporary = tempfile.mkstemp(dir=self.directory)
        try:
            with os.fdopen(handle, "w", encoding="utf-8") as file:
                file.write(text)
            os.replace(temporary, self._file(url))  # readers never see a half-written file
        except BaseException:
            os.unlink(temporary)
            raise

    def _file(self, url: str) -> Path:
        return self.directory / (hashlib.sha256(url.encode("utf-8")).hexdigest() + ".txt")
