"""Persisted last-used directories for the app's file dialogs."""

from __future__ import annotations

import contextlib
import json
from pathlib import Path

LOAD_DIR = "load_dir"
EXPORT_DIR = "export_dir"


class RecentDirs:
    """Remembers one directory per dialog key in a small JSON settings file.

    The file holds a JSON object; unknown keys are preserved on write so the file can
    grow other settings later. A missing or corrupt file reads as empty, and write
    failures are ignored: remembering a folder must never break loading or exporting.
    """

    def __init__(self, path: Path) -> None:
        self.path = Path(path)

    def _read(self) -> dict[str, object]:
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}
        return data if isinstance(data, dict) else {}

    def get(self, key: str) -> Path | None:
        """Return the remembered directory for `key` if it still exists."""
        value = self._read().get(key)
        if not isinstance(value, str) or not value:
            return None
        directory = Path(value)
        return directory if directory.is_dir() else None

    def set(self, key: str, directory: str | Path) -> None:
        """Remember `directory` for `key` (best effort)."""
        data = self._read()
        # absolute(), not resolve(): keep the folder as the user reached it (symlinks).
        data[key] = str(Path(directory).absolute())
        tmp = self.path.with_suffix(self.path.suffix + ".tmp")
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            tmp.write_text(json.dumps(data, indent=2), encoding="utf-8")
            tmp.replace(self.path)
        except OSError:
            with contextlib.suppress(OSError):
                tmp.unlink(missing_ok=True)
