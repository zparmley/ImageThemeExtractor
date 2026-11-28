# ImageThemeExtractor

A PySide6 desktop application for extracting 2–8 color themes from photographs, tuning them live in perceptual OKLCH space, previewing them in a progressive UI scene, and exporting palettes to the clipboard.

## Features

- **Tri-Axis Palette Extraction (V 0.0.1)**: Interactive ternary triangle picker blending **Dominant**, **Gradient**, and **Disparate** color selection in OKLab space.
- **Live OKLCH Modifiers (V 0.0.1)**: Adjust **Warmth**, **Saturation**, **Lightness**, and **Depth** in real time without re-clustering.
- **Progressive Example Scene (V 0.0.1)**: Miniature UI preview that adapts its hierarchy to showcase every color from 2 to 8 swatches.
- **Clipboard Export (V 0.0.1 / V 0.0.2)**: Auto-fill and edit a **Theme Name** (seeded from the image filename) and export named, role-keyed palettes (`{ "<theme_name>": { "background": ..., "text": ... } }`) as JSON RGB, JSON Hex, Python RGB dicts, or `--color-<role>` CSS custom properties, or click any swatch card to copy its hex code.
- **Click-to-Lock Swatches (V 0.0.2)**: Pin favorite swatches at their exact slots while re-extracting or adjusting the ternary picker.
- **Manual Role Swapping (V 0.0.2)**: Reassign `Background`, `Text`, `Accent`, `Surface`, etc. per swatch card (with **Auto Roles** reset) to customize `Example Scene` live.
- **Save & Load Presets (V 0.0.2)**: Persist extraction settings, modifiers, and optional palettes locally in `~/.imagethemeextractor/presets/`.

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
