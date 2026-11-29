"""Tests for persisted dialog directories and app data paths."""

import json
import shutil
from pathlib import Path

import pytest
from imagethemeextractor.core.app_paths import (
    app_data_dir,
    default_presets_dir,
    default_settings_path,
    legacy_data_dir,
    migrate_legacy_data,
)
from imagethemeextractor.core.presets import PresetStore
from imagethemeextractor.core.recent_dirs import EXPORT_DIR, LOAD_DIR, RecentDirs


def test_recent_dirs_round_trip_keeps_keys_independent(tmp_path: Path) -> None:
    load_dir = tmp_path / "photos"
    export_dir = tmp_path / "themes"
    load_dir.mkdir()
    export_dir.mkdir()
    settings = tmp_path / "nested" / "settings.json"

    store = RecentDirs(settings)
    assert store.get(LOAD_DIR) is None
    store.set(LOAD_DIR, load_dir)
    store.set(EXPORT_DIR, export_dir)

    reopened = RecentDirs(settings)
    assert reopened.get(LOAD_DIR) == load_dir
    assert reopened.get(EXPORT_DIR) == export_dir

    reopened.set(LOAD_DIR, export_dir)
    assert reopened.get(EXPORT_DIR) == export_dir


def test_recent_dirs_ignores_missing_dirs_and_preserves_other_keys(tmp_path: Path) -> None:
    settings = tmp_path / "settings.json"
    stale = {LOAD_DIR: str(tmp_path / "gone"), "other": 1}
    settings.write_text(json.dumps(stale), encoding="utf-8")
    store = RecentDirs(settings)
    assert store.get(LOAD_DIR) is None

    store.set(EXPORT_DIR, tmp_path)
    data = json.loads(settings.read_text(encoding="utf-8"))
    assert data["other"] == 1
    assert data[EXPORT_DIR] == str(tmp_path)


@pytest.mark.parametrize("content", ["{not json", "[1, 2]", '{"load_dir": 5}'])
def test_recent_dirs_tolerates_corrupt_files(tmp_path: Path, content: str) -> None:
    settings = tmp_path / "settings.json"
    settings.write_text(content, encoding="utf-8")
    store = RecentDirs(settings)
    assert store.get(LOAD_DIR) is None
    store.set(LOAD_DIR, tmp_path)
    assert store.get(LOAD_DIR) == tmp_path


def test_recent_dirs_swallows_write_errors(tmp_path: Path) -> None:
    blocker = tmp_path / "blocker"
    blocker.write_text("a file, not a directory", encoding="utf-8")
    store = RecentDirs(blocker / "settings.json")
    store.set(LOAD_DIR, tmp_path)  # must not raise
    assert store.get(LOAD_DIR) is None


def test_app_data_dir_uses_xdg_data_home_with_local_share_fallback(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "xdg"))
    assert app_data_dir() == tmp_path / "xdg" / "imagethemeextractor"
    assert default_presets_dir() == tmp_path / "xdg" / "imagethemeextractor" / "presets"
    assert default_settings_path() == tmp_path / "xdg" / "imagethemeextractor" / "settings.json"
    assert PresetStore().directory == default_presets_dir()

    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    for value in ("", "relative/path"):
        monkeypatch.setenv("XDG_DATA_HOME", value)
        assert app_data_dir() == tmp_path / "home" / ".local" / "share" / "imagethemeextractor"
    monkeypatch.delenv("XDG_DATA_HOME")
    assert app_data_dir() == tmp_path / "home" / ".local" / "share" / "imagethemeextractor"
    assert legacy_data_dir() == tmp_path / "home" / ".imagethemeextractor"


def test_migrate_legacy_data_copies_presets_without_overwriting(tmp_path: Path) -> None:
    legacy = tmp_path / "legacy"
    target = tmp_path / "target"
    (legacy / "presets").mkdir(parents=True)
    (legacy / "presets" / "a.json").write_text("legacy-a", encoding="utf-8")
    (legacy / "presets" / "b.json").write_text("legacy-b", encoding="utf-8")
    (target / "presets").mkdir(parents=True)
    (target / "presets" / "b.json").write_text("current-b", encoding="utf-8")

    copied = migrate_legacy_data(legacy, target)

    assert copied == [target / "presets" / "a.json"]
    assert (target / "presets" / "a.json").read_text(encoding="utf-8") == "legacy-a"
    assert (target / "presets" / "b.json").read_text(encoding="utf-8") == "current-b"
    assert (legacy / "presets" / "a.json").exists()  # legacy data left in place
    assert migrate_legacy_data(legacy, target) == []


def test_migrate_legacy_data_without_legacy_dir_is_noop(tmp_path: Path) -> None:
    assert migrate_legacy_data(tmp_path / "missing", tmp_path / "target") == []
    assert not (tmp_path / "target").exists()


def test_recent_dirs_keeps_symlinked_folder_as_picked(tmp_path: Path) -> None:
    real = tmp_path / "real"
    real.mkdir()
    link = tmp_path / "link"
    link.symlink_to(real, target_is_directory=True)
    store = RecentDirs(tmp_path / "settings.json")
    store.set(LOAD_DIR, link)
    assert store.get(LOAD_DIR) == link


def test_recent_dirs_removes_temp_file_when_replace_fails(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    settings = tmp_path / "settings.json"

    def _fail_replace(self: Path, target: Path) -> Path:
        raise OSError("simulated rename failure")

    monkeypatch.setattr(Path, "replace", _fail_replace)
    RecentDirs(settings).set(LOAD_DIR, tmp_path)
    assert not settings.exists()
    assert not (tmp_path / "settings.json.tmp").exists()


def test_migrate_legacy_data_runs_once_so_deleted_presets_stay_deleted(tmp_path: Path) -> None:
    legacy = tmp_path / "legacy"
    target = tmp_path / "target"
    (legacy / "presets").mkdir(parents=True)
    (legacy / "presets" / "a.json").write_text("legacy-a", encoding="utf-8")

    assert migrate_legacy_data(legacy, target) == [target / "presets" / "a.json"]
    (target / "presets" / "a.json").unlink()  # user deletes the preset in the new location

    assert migrate_legacy_data(legacy, target) == []  # next launch
    assert not (target / "presets" / "a.json").exists()


def test_migrate_legacy_data_continues_past_unreadable_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    legacy = tmp_path / "legacy"
    target = tmp_path / "target"
    (legacy / "presets").mkdir(parents=True)
    for name in ("a.json", "b.json", "c.json"):
        (legacy / "presets" / name).write_text(name, encoding="utf-8")

    real_copy2 = shutil.copy2

    def _flaky_copy2(src, dst, *args, **kwargs):
        if Path(src).name == "a.json":
            raise PermissionError("simulated unreadable preset")
        return real_copy2(src, dst, *args, **kwargs)

    monkeypatch.setattr(shutil, "copy2", _flaky_copy2)
    copied = migrate_legacy_data(legacy, target)
    assert copied == [target / "presets" / "b.json", target / "presets" / "c.json"]
