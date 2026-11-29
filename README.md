# ImageThemeExtractor

A PySide6 desktop application for extracting 2–16 color themes from photographs, tuning them live in perceptual OKLCH space, previewing them in a progressive UI scene, and exporting palettes to the clipboard.

## Features

- **Tri-Axis Palette Extraction (V 0.0.1)**: Interactive ternary triangle picker blending **Dominant**, **Gradient**, and **Disparate** color selection in OKLab space.
- **Live OKLCH Modifiers (V 0.0.1)**: Adjust **Warmth**, **Saturation**, **Lightness**, and **Depth** in real time without re-clustering.
- **Progressive Example Scene (V 0.0.1 / V 0.0.2)**: Miniature UI preview that adapts its hierarchy to showcase every color from 2 to 16 swatches.
- **Clipboard Copy & File Export (V 0.0.1 / V 0.0.2)**: Auto-fill and edit a **Theme Name** (seeded from the image filename), click **Copy** to copy named, role-keyed palettes (`{ "<theme_name>": { "background": ..., "text": ... } }`) to the clipboard, or click **Export** to save as `<theme_name>.json`, `<theme_name>.py`, or `<theme_name>.css`. Individual swatch cards can also be clicked to copy their hex code.
- **Click-to-Lock Swatches (V 0.0.2)**: Pin favorite swatches at their exact slots while re-extracting or adjusting the ternary picker.
- **Manual Role Swapping (V 0.0.2)**: Reassign up to 16 semantic roles (`Background`, `Text`, `Accent`, `Surface`, `Accent 2`, `Muted`, `Border`, `Highlight`, `Accent 3`, `Surface 2`, `Divider`, `Shadow`, `Accent 4`, `Surface 3`, `Muted 2`, `Border 2`) per swatch card (with **Auto Roles** reset) to customize `Example Scene` live.
- **Save & Load Presets (V 0.0.2)**: Persist extraction settings, modifiers, and optional palettes locally in `~/.local/share/imagethemeextractor/presets/` (or `$XDG_DATA_HOME/imagethemeextractor/presets/`). Presets from the old `~/.imagethemeextractor/presets/` folder are copied over once, on first launch.
- **Independent Load & Export Folders**: The **Load Image** and **Export** dialogs each remember their own last-used folder, across app restarts (stored in `~/.local/share/imagethemeextractor/settings.json`).
- **Theme Mode Bias (V 0.0.2)**: Three-way **Bias** toggle (`Off`, `Light`, `Dark`) to steer extraction and `Background` / `Text` role assignment toward light-mode or dark-mode themes.

## Setup & Usage

Requires Python `>=3.12` and [uv](https://docs.astral.sh/uv/).

```bash
# Install dependencies
uv sync

# Launch the desktop application
uv run imagethemeextractor
```

## Running Tests

```bash
QT_QPA_PLATFORM=offscreen uv run pytest -v
```

## Documentation

- [V 0.0.1 Specification](docs/spec-v0.0.1.md)
- [V 0.0.2 Specification](docs/spec-v0.0.2.md)
- [Build Log](BuildLog.md)

## License

Released under the [MIT License](LICENSE).
