"""Unit tests for ThemePreset serialization and PresetStore persistence."""

from pathlib import Path

import pytest

from imagethemeextractor.core.models import (
    DistributionWeights,
    ExtractionConfig,
    ModifierConfig,
    ThemeBias,
)
from imagethemeextractor.core.presets import PresetStore, ThemePreset


def test_theme_preset_roundtrip_with_and_without_palette() -> None:
    preset_settings = ThemePreset(
        name="High Contrast",
        extraction=ExtractionConfig(
            num_colors=5,
            weights=DistributionWeights(0.2, 0.7, 0.1),
            seed=99,
            theme_bias=ThemeBias.DARK,
        ),
        modifiers=ModifierConfig(warmth=0.25, saturation=0.4, lightness=-0.1, depth=0.6),
    )
    reloaded = ThemePreset.from_dict(preset_settings.to_dict())
    assert reloaded == preset_settings
    assert reloaded.extraction.theme_bias is ThemeBias.DARK

    # Legacy payloads missing theme_bias default cleanly to ThemeBias.OFF
    legacy_payload = preset_settings.to_dict()
    del legacy_payload["extraction"]["theme_bias"]
    assert ThemePreset.from_dict(legacy_payload).extraction.theme_bias is ThemeBias.OFF

    preset_full = ThemePreset(
        name="Lake Kayak",
        extraction=ExtractionConfig(num_colors=4),
        modifiers=ModifierConfig(warmth=-0.2),
        colors=[(10, 20, 30), (240, 240, 240), (200, 220, 40), (45, 75, 55)],
        role_by_index=["Background", "Text", "Accent", "Surface"],
    )
    reloaded_full = ThemePreset.from_dict(preset_full.to_dict())
    assert reloaded_full == preset_full


def test_preset_store_crud_and_corrupt_file_resilience(tmp_path: Path) -> None:
    store = PresetStore(tmp_path)
    assert store.list_presets() == []

    p_b = ThemePreset(
        name="Warm Earth",
        extraction=ExtractionConfig(num_colors=4),
        modifiers=ModifierConfig(warmth=0.5),
    )
    p_a = ThemePreset(
        name="Cool Slate",
        extraction=ExtractionConfig(num_colors=3),
        modifiers=ModifierConfig(warmth=-0.4),
    )
    store.save_preset(p_b)
    store.save_preset(p_a)

    # Write a corrupt JSON file to verify list_presets skips it safely
    (tmp_path / "broken.json").write_text("{not valid json", encoding="utf-8")

    listed = store.list_presets()
    assert [p.name for p in listed] == ["Cool Slate", "Warm Earth"]

    loaded = store.load_preset("Warm Earth")
    assert loaded == p_b

    # Overwrite existing preset
    updated = ThemePreset(
        name="Warm Earth",
        extraction=ExtractionConfig(num_colors=6),
        modifiers=ModifierConfig(warmth=0.8),
    )
    store.save_preset(updated)
    assert store.load_preset("Warm Earth") == updated

    assert store.delete_preset("Warm Earth") is True
    assert store.delete_preset("Warm Earth") is False
    with pytest.raises(FileNotFoundError):
        store.load_preset("Warm Earth")
