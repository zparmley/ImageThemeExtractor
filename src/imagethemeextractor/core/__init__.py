"""Core color science, palette extraction, modifiers, roles, and export utilities."""

from imagethemeextractor.core.app_paths import app_data_dir, default_presets_dir, default_settings_path
from imagethemeextractor.core.color_space import (
    contrasting_bw,
    oklab_distance,
    oklab_to_oklch,
    oklab_to_srgb,
    oklch_to_oklab,
    oklch_to_srgb_gamut_mapped,
    relative_luminance,
    rgb_to_hex,
    srgb_to_oklab,
    wcag_contrast_ratio,
)
from imagethemeextractor.core.exporters import (
    ExportFormat,
    default_export_filename,
    export_extension,
    export_file_filter,
    export_palette,
    role_to_css_var,
    role_to_key,
)
from imagethemeextractor.core.extractor import extract_palette, load_image_pixels
from imagethemeextractor.core.models import (
    MAX_COLORS,
    MIN_COLORS,
    RGB,
    DistributionWeights,
    ExtractionConfig,
    ExtractionDriver,
    ModifierConfig,
    PaletteResult,
    ThemeAssignment,
    ThemeBias,
)
from imagethemeextractor.core.modifiers import apply_modifiers
from imagethemeextractor.core.presets import PresetStore, ThemePreset
from imagethemeextractor.core.recent_dirs import RecentDirs
from imagethemeextractor.core.theme_roles import (
    ROLE_ORDER,
    active_roles_for_count,
    assign_theme_roles,
    build_theme_assignment,
    swap_theme_role,
)

__all__ = [
    "DistributionWeights",
    "ExportFormat",
    "ExtractionConfig",
    "ExtractionDriver",
    "MAX_COLORS",
    "MIN_COLORS",
    "ModifierConfig",
    "PaletteResult",
    "PresetStore",
    "RecentDirs",
    "RGB",
    "ROLE_ORDER",
    "ThemeAssignment",
    "ThemeBias",
    "ThemePreset",
    "active_roles_for_count",
    "app_data_dir",
    "apply_modifiers",
    "assign_theme_roles",
    "build_theme_assignment",
    "contrasting_bw",
    "default_export_filename",
    "default_presets_dir",
    "default_settings_path",
    "export_extension",
    "export_file_filter",
    "export_palette",
    "extract_palette",
    "load_image_pixels",
    "oklab_distance",
    "oklab_to_oklch",
    "oklab_to_srgb",
    "oklch_to_oklab",
    "oklch_to_srgb_gamut_mapped",
    "relative_luminance",
    "rgb_to_hex",
    "role_to_css_var",
    "role_to_key",
    "srgb_to_oklab",
    "swap_theme_role",
    "wcag_contrast_ratio",
]
