# ImageThemeExtractor V 0.0.2 Specification

## Overview

V 0.0.2 builds on [V 0.0.1](spec-v0.0.1.md) with three interactive workflow enhancements while preserving the headless `core/` vs. PySide6 `ui/` separation.

## 1. Click-to-Lock Swatches

- Each swatch card in `ResultsPanelWidget` provides a checkable **Lock / Locked** toggle (`ColorCardWidget.lock_button`).
- Locking a swatch pins its raw extracted RGB color at its exact slot index (`_locked_raw_colors: dict[int, RGB]`).
- During re-extraction (`extract_palette(..., locked_colors=...)`):
  - Locked colors seed the OKLab reference set (`ref_lab`, `ref_L`) so unlocked candidates are selected with full awareness of perceptual distance and lightness contrast against pinned swatches.
  - In **Gradient** mode, the first locked swatch serves as the hue-family anchor so newly extracted colors extend that tonal ramp.
  - Locked swatches stay at their exact indices; unlocked indices receive newly chosen colors.
- Post-extraction OKLCH modifiers still apply uniformly to the full palette for visual harmony, while the underlying raw locked colors remain pinned across ternary changes and re-extractions.

## 2. Manual Role Swapping & 16-Color Palettes

- Extraction and role assignment support `2..16` colors (`MIN_COLORS = 2`, `MAX_COLORS = 16` in `core/models.py`).
- Each swatch card displays an interactive role selector (`ColorCardWidget.role_combo`) containing the active roles for the current color count (`2..16`):
  `Background`, `Text`, `Accent`, `Surface`, `Accent 2`, `Muted`, `Border`, `Highlight`, `Accent 3`, `Surface 2`, `Divider`, `Shadow`, `Accent 4`, `Surface 3`, `Muted 2`, `Border 2`.
- Choosing a different role invokes `swap_theme_role(assignment, colors, index, new_role)` in `core/theme_roles.py`, swapping roles 1-to-1 with the current holder and immediately updating `ExampleSceneWidget` and `ResultsPanelWidget`.
- `ExampleSceneWidget` progressively reveals additional UI elements for palettes of `9..16` colors:
  - `9` (`Accent 3`): tertiary accent badge and 5th palette bar
  - `10` (`Surface 2`): nested elevated inner panel
  - `11` (`Divider`): dedicated 1px separator rules
  - `12` (`Shadow`): card drop shadow (`QGraphicsDropShadowEffect`)
  - `13` (`Accent 4`): quaternary accent badge and 6th palette bar
  - `14` (`Surface 3`): tertiary surface tile inside the nested panel
  - `15` (`Muted 2`): secondary muted caption inside the nested panel
  - `16` (`Border 2`): inner panel and tile border accent
- Swapped role assignments persist across live modifier slider adjustments and re-extractions (when `num_colors` matches).
- Clicking **Auto Roles** clears custom swaps and restores `assign_theme_roles()`.

## 3. Save & Load Presets

- `core/presets.py` defines `ThemePreset` (schema v1 JSON) and `PresetStore` storing `.json` files in `~/.local/share/imagethemeextractor/presets/` (`$XDG_DATA_HOME` honoured; injectable `preset_dir` for testing). On launch, presets from the legacy `~/.imagethemeextractor/presets/` folder are copied once (never overwritten or deleted) into the new folder by `core/app_paths.migrate_legacy_data()`; a `.legacy-migrated` marker in the data folder stops later launches from restoring presets the user has deleted.
- Each preset persists:
  - `name`
  - `extraction`: `num_colors`, normalized `weights` (`dominant`, `disparate`, `gradient`), and `seed`
  - `modifiers`: `warmth`, `saturation`, `lightness`, `depth`
  - Optional `colors` (raw extracted RGBs) and `role_by_index` when a palette is currently active
- The **Preset** bar in `Extract Settings` supports **Apply**, **Save**, and **Delete**:
  - **Apply** with an image loaded restores extraction settings and modifiers and re-extracts from the active photograph (preserving saved role ordering if counts match).
  - **Apply** with no image loaded restores saved `colors`, `modifiers`, and `role_by_index` directly into `Example Scene` and `Extract Results`.

## 4. Named, Role-Keyed Palette Exports

- `ResultsPanelWidget` includes an editable **Theme Name** input (`theme_name_edit`) auto-filled from the loaded image's filename stem (`Path.stem`) or saved preset name, updating the `Example Scene` headline live.
- **Copy** writes the formatted theme directly to the system clipboard, while **Export** opens a file-save dialog pre-populated with `<theme_name>.json` (JSON RGB/Hex), `<theme_name>.py` (Python RGB), or `<theme_name>.css` (CSS Variables).
- The **Load Image** and **Export** dialogs remember their last-used folders independently via `core/recent_dirs.RecentDirs` (`load_dir` / `export_dir` in `~/.local/share/imagethemeextractor/settings.json`, injectable `settings_path` for testing). Load starts in the last image folder (else Pictures, else home). Export starts in the last export folder; until the first export it suggests the loaded image's folder (else home). Loading an image never changes the remembered export folder, and exporting never changes the load folder.
- `export_palette(colors, fmt, roles=..., theme_name=...)` in `core/exporters.py` wraps exported palettes under `theme_name` (defaulting to `"theme"` when blank) and keys inner entries by semantic role names in canonical `ROLE_ORDER` (`background`, `text`, `accent`, `surface`, `accent_2`, `muted`, `border`, `highlight`, `accent_3`, `surface_2`, `divider`, `shadow`, `accent_4`, `surface_3`, `muted_2`, `border_2`):
  - **JSON (RGB)**: `{ "<theme_name>": { "background": [R, G, B], ... } }`
  - **JSON (Hex)**: `{ "<theme_name>": { "background": "#RRGGBB", ... } }`
  - **Python (RGB)**: `{ "<theme_name>": { "background": (R, G, B), ... } }`
  - **CSS Variables**: `/* <theme_name> */\n:root { --color-background: #RRGGBB; ... }`
- When `roles` is omitted (`None`), inner entries fall back to positional keys (`color_1`, `color_2`, ... and `--color-1`, `--color-2`, ...).

## 5. Theme Mode Bias (Off / Light / Dark)

- `ExtractionConfig` includes `theme_bias: ThemeBias` (`ThemeBias.OFF` default, `ThemeBias.LIGHT`, `ThemeBias.DARK`), persisted in `ThemePreset` JSON files (defaulting legacy files to `off`).
- In `Extract Settings`, a three-way segmented **Bias** control (`Off`, `Light`, `Dark`) immediately refreshes `Example Scene` and role badges when toggled and biases subsequent extractions:
  - **Off**: Unbiased extraction and contrast-driven `Background` selection (V 0.0.1/V 0.0.2 default).
  - **Light**: Biases extraction toward light canvas/surface tones (while preserving a dark contrasting text swatch) and selects a calm bright swatch as `Background`.
  - **Dark**: Biases extraction toward dark canvas/surface tones (while preserving a bright contrasting text swatch) and selects a calm dark swatch as `Background`.
