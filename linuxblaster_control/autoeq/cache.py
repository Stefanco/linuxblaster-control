"""Downloaded AutoEq files, kept in ~/.cache/linuxblaster/autoeq/.

File names are a hash of the URL, never a name taken from downloaded data.
"""

import hashlib
import os
from pathlib import Path


def default_cache_dir() -> Path:
    base = os.environ.get("XDG_CACHE_HOME") or str(Path.home() / ".cache")
    return Path(base) / "linuxblaster" / "autoeq"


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
        target = self._file(url)
        temporary = target.with_suffix(".tmp")
        temporary.write_text(text, encoding="utf-8")
        os.replace(temporary, target)  # readers never see a half-written file

    def _file(self, url: str) -> Path:
        return self.directory / (hashlib.sha256(url.encode("utf-8")).hexdigest() + ".txt")
