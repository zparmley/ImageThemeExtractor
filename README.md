# ImageThemeExtractor

A PySide6 desktop application for extracting 2–16 color themes from photographs, tuning them live in perceptual OKLCH space, previewing them in a progressive UI scene, and exporting palettes to the clipboard.

## Features

- **Exclude Background** under **Image View** detects the main subject locally and marks excluded pixels with a checkerboard. Review the preview, then click **Extract** to sample the subject. Locked swatches stay pinned. Each new photo starts with the full image selected. Fine details and subjects that blend into their surroundings can be hard to separate.
- **Tri-Axis Palette Extraction (V 0.0.1)**: Interactive ternary triangle picker blending **Dominant**, **Gradient**, and **Disparate** color selection in OKLab space.
- **Live OKLCH Modifiers (V 0.0.1)**: Adjust **Warmth**, **Saturation**, **Lightness**, and **Depth** in real time without re-clustering.
- **Progressive Example Scene (V 0.0.1 / V 0.0.2)**: Miniature UI preview that adapts its hierarchy to showcase every color from 2 to 16 swatches.
- **Clipboard Copy & File Export (V 0.0.1 / V 0.0.2)**: Auto-fill and edit a **Theme Name** (seeded from the image filename), click **Copy** to copy named, role-keyed palettes (`{ "<theme_name>": { "background": ..., "text": ... } }`) to the clipboard, or click **Export** to save as `<theme_name>.json`, `<theme_name>.py`, or `<theme_name>.css`. Individual swatch cards can also be clicked to copy their hex code.
- **Click-to-Lock Swatches (V 0.0.2)**: Pin favorite swatches at their exact slots while re-extracting or adjusting the ternary picker.
- **Manual Role Swapping (V 0.0.2)**: Reassign up to 16 semantic roles (`Background`, `Text`, `Accent`, `Surface`, `Accent 2`, `Muted`, `Border`, `Highlight`, `Accent 3`, `Surface 2`, `Divider`, `Shadow`, `Accent 4`, `Surface 3`, `Muted 2`, `Border 2`) per swatch card (with **Auto Roles** reset) to customize `Example Scene` live.
- **Save & Load Presets (V 0.0.2)**: Persist extraction settings, modifiers, and optional palettes locally in `~/.local/share/imagethemeextractor/presets/` (or `$XDG_DATA_HOME/imagethemeextractor/presets/`). Presets from the old `~/.imagethemeextractor/presets/` folder are copied over once, on first launch.
- **Independent Load & Export Folders**: The **Load Image** and **Export** dialogs each remember their own last-used folder, across app restarts (stored in `~/.local/share/imagethemeextractor/settings.json`).
- **Theme Mode Bias (V 0.0.2)**: Three-way **Bias** toggle (`Off`, `Light`, `Dark`) to steer extraction and `Background` / `Text` role assignment toward light-mode or dark-mode themes. Choosing `Light` or `Dark` also adds `_light` or `_dark` to the theme name (and `Off` removes it); the CLI does the same for its default name, but uses `--theme-name` exactly as given.

## Setup & Usage

Requires Python `>=3.12` and [uv](https://docs.astral.sh/uv/).

```bash
# Install dependencies
uv sync

# Launch the desktop application
uv run imagethemeextractor
```

## Command-line extraction

Run from the project directory. The destination is a file path in an existing directory.

```bash
uv run imagethemeextractor.cli --source "photos/gallery.jpg" --destination "gallery.css" --colors 6 --exclude-background
uv run imagethemeextractor.cli --help
```

Select **CLI Command** beside **Export** to view and copy the command for the displayed palette. It uses the suggested export path, which you can edit before running. Commands target a POSIX shell on macOS and Linux and PowerShell on Windows.

The CLI infers CSS and Python output from the destination extension. JSON defaults to RGB. Pass `--format json-hex` for hex strings. Use `--weights` for dominant, disparate, and gradient weights in that order. The four modifier options take values from -1 to 1. For example, `--warmth 0.4` corresponds to 40 on the UI slider.

## Running Tests

```bash
QT_QPA_PLATFORM=offscreen uv run pytest -v
```

## Documentation

- [Integration Guide](INTEGRATE.md) — How other projects parse, validate, and extend exported themes.
- [V 0.0.1 Specification](docs/spec-v0.0.1.md)
- [V 0.0.2 Specification](docs/spec-v0.0.2.md)
- [Build Log](BuildLog.md)

## License

Released under the [MIT License](LICENSE).
