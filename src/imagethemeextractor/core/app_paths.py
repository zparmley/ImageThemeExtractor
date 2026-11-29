"""Locations of ImageThemeExtractor's per-user data on disk."""

from __future__ import annotations

import contextlib
import os
import shutil
from pathlib import Path

APP_DIR_NAME = "imagethemeextractor"
LEGACY_MIGRATION_MARKER = ".legacy-migrated"


def app_data_dir() -> Path:
    """Return the per-user data directory (``$XDG_DATA_HOME/imagethemeextractor``).

    Falls back to ``~/.local/share/imagethemeextractor`` when ``XDG_DATA_HOME`` is
    unset or not an absolute path. Resolved on each call so tests can redirect it.
    """
    xdg = os.environ.get("XDG_DATA_HOME", "").strip()
    base = Path(xdg) if xdg and Path(xdg).is_absolute() else Path.home() / ".local" / "share"
    return base / APP_DIR_NAME


def legacy_data_dir() -> Path:
    """Return the pre-V 0.0.3 data directory (``~/.imagethemeextractor``)."""
    return Path.home() / f".{APP_DIR_NAME}"


def default_presets_dir() -> Path:
    """Return the default directory for saved preset JSON files."""
    return app_data_dir() / "presets"


def default_settings_path() -> Path:
    """Return the default path of the app settings JSON file."""
    return app_data_dir() / "settings.json"


def migrate_legacy_data(
    legacy_dir: Path | None = None, target_dir: Path | None = None
) -> list[Path]:
    """Copy presets from the legacy data directory into the current one, once.

    Non-destructive: files already present in the target are left untouched and the
    legacy directory is never modified. After a pass, a marker file is written in the
    target directory so later launches skip the migration; otherwise presets the user
    deletes in the new location would be copied back on the next launch.
    Returns the list of newly copied files. Errors (permissions, races) are swallowed
    per file so one unreadable preset neither stops the rest nor breaks startup.
    """
    target_root = target_dir or app_data_dir()
    marker = target_root / LEGACY_MIGRATION_MARKER
    legacy_presets = (legacy_dir or legacy_data_dir()) / "presets"
    target_presets = target_root / "presets"
    copied: list[Path] = []
    try:
        if marker.exists() or not legacy_presets.is_dir():
            return copied
        sources = sorted(p for p in legacy_presets.glob("*.json") if p.is_file())
        target_presets.mkdir(parents=True, exist_ok=True)
    except OSError:
        return copied
    for src in sources:
        dest = target_presets / src.name
        try:
            if dest.exists():
                continue
            shutil.copy2(src, dest)
            copied.append(dest)
        except OSError:
            continue
    with contextlib.suppress(OSError):
        marker.write_text("Presets copied from ~/.imagethemeextractor/presets\n", encoding="utf-8")
    return copied
