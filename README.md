# ImageThemeExtractor

A PySide6 desktop application for extracting 2–8 color themes from photographs, tuning them live in perceptual OKLCH space, previewing them in a progressive UI scene, and exporting palettes to the clipboard.

## Features (V 0.0.1)

- **Tri-Axis Palette Extraction**: Interactive ternary triangle picker blending **Dominant**, **Gradient**, and **Disparate** color selection in OKLab space.
- **Live OKLCH Modifiers**: Adjust **Warmth**, **Saturation**, **Lightness**, and **Depth** in real time without re-clustering.
- **Progressive Example Scene**: Miniature UI preview that adapts its hierarchy to showcase every color from 2 to 8 swatches.
- **Clipboard Export**: Export palettes as JSON RGB arrays, JSON Hex strings, Python RGB tuples, or CSS custom properties, or click any swatch card to copy its hex code.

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
- [Build Log](BuildLog.md)
