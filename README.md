# ImageThemeExtractor

A desktop application for extracting 2–16 color themes from photographs, tuning them live in perceptual OKLCH space, and previewing them in a progressive UI scene. Palettes are copied to the clipboard or exported to files as JSON (RGB or hex), Python, or CSS variables, and a command-line tool writes the same files without opening the app.

## Features

- **Exclude Background** under **Image View** detects the main subject locally and marks excluded pixels with a checkerboard. Review the preview, then click **Extract** to sample the subject. Locked swatches stay pinned. Each new photo starts with the full image selected. Fine details and subjects that blend into their surroundings can be hard to separate.
- **Exclude Color** under **Image View**: click **Exclude Color**, then click the photo to pick a color to leave out of extraction (Esc or right-click cancels). Each exclusion has a threshold slider (0–100%, default 10%) for how close a pixel's color must be to be excluded. Click an exclusion's swatch to re-pick it, **×** to remove it, or **Clear** to remove all.
- **Tri-Axis Palette Extraction (V 0.0.1)**: Interactive ternary triangle picker blending **Dominant**, **Gradient**, and **Disparate** color selection in OKLab space.
- **Live OKLCH Modifiers (V 0.0.1)**: Adjust **Warmth**, **Saturation**, **Lightness**, and **Depth** in real time without re-clustering.
- **Progressive Example Scene (V 0.0.1 / V 0.0.2)**: Miniature UI preview that adapts its hierarchy to showcase every color from 2 to 16 swatches.
- **Clipboard Copy & File Export (V 0.0.1 / V 0.0.2)**: Edit the **Theme Name** (seeded from the image filename) and pick a format: **JSON (RGB)**, **JSON (Hex)**, **Python (RGB)**, or **CSS Variables**. **Copy** puts the formatted palette on the clipboard. **Export** saves the same text to a file, suggesting `<theme_name>.json`, `<theme_name>.py`, or `<theme_name>.css`. JSON and Python output is keyed by theme name and role (`{ "<theme_name>": { "background": ..., "text": ... } }`), with `[r, g, b]` lists, `"#RRGGBB"` strings, or `(r, g, b)` tuples. CSS output is a `:root` block of `--color-<role>: #RRGGBB;` variables, with the theme name in a comment. Click a swatch card to copy its hex code.
- **Swatch Locking (V 0.0.2)**: Click **Lock** on a swatch card to pin that color at its slot while re-extracting or adjusting the ternary picker.
- **Manual Role Swapping (V 0.0.2)**: Reassign up to 16 semantic roles (`Background`, `Text`, `Accent`, `Surface`, `Accent 2`, `Muted`, `Border`, `Highlight`, `Accent 3`, `Surface 2`, `Divider`, `Shadow`, `Accent 4`, `Surface 3`, `Muted 2`, `Border 2`) per swatch card (with **Auto Roles** reset) to customize `Example Scene` live.
- **Save & Load Presets (V 0.0.2)**: Persist extraction settings, modifiers, and optional palettes locally in `~/.local/share/imagethemeextractor/presets/` (or `$XDG_DATA_HOME/imagethemeextractor/presets/`). Presets from the old `~/.imagethemeextractor/presets/` folder are copied over once, on first launch.
- **Independent Load & Export Folders**: The **Load Photo** and **Export** dialogs each remember their own last-used folder, across app restarts (stored in `~/.local/share/imagethemeextractor/settings.json`, or `$XDG_DATA_HOME/imagethemeextractor/settings.json`).
- **Theme Mode Bias (V 0.0.2)**: Three-way **Bias** toggle (`Off`, `Light`, `Dark`) to steer extraction and `Background` / `Text` role assignment toward light-mode or dark-mode themes. Choosing `Light` or `Dark` also adds `_light` or `_dark` to the theme name (and `Off` removes it); the CLI does the same for its default name, but uses `--theme-name` exactly as given.

## Setup & Usage

Requires Python `>=3.12` and [uv](https://docs.astral.sh/uv/).

```bash
# Install dependencies
uv sync

# Launch the desktop application
uv run imagethemeextractor
```

`uv sync` installs the dependencies, including the PySide6 (Qt) GUI toolkit, OpenCV, NumPy, and Pillow. In the app, click **Load Photo** or drag an image onto **Image View** (PNG, JPEG, WebP, BMP, TIFF, or GIF), then click **Extract**.

## Command-line extraction

Run from the project directory. The destination is a file path in an existing directory.

```bash
uv run imagethemeextractor.cli --source "photos/gallery.jpg" --destination "gallery.css" --colors 6 --exclude-background
uv run imagethemeextractor.cli --help
```

Select **CLI Command** beside **Export** to view and copy the command for the displayed palette. It uses the suggested export path, which you can edit before running. Commands target a POSIX shell on macOS and Linux and PowerShell on Windows.

The CLI infers CSS and Python output from the destination extension. JSON defaults to RGB. Pass `--format json-hex` for hex strings. Use `--weights` for dominant, disparate, and gradient weights in that order. The four modifier options take values from -1 to 1. For example, `--warmth 0.4` corresponds to 40 on the UI slider.

Defaults: `--colors 4` (or the number of `--palette` colors), `--weights 1 1 1`, `--bias off`, `--seed 42`, and modifiers 0. Pass `--palette RRGGBB ...` instead of `--source` to export saved raw colors without extraction; it cannot be combined with `--exclude-background`, `--exclude-color`, or `--lock`. `--exclude-color RRGGBB[:THRESHOLD]` (threshold 0–1, default 0.1) and `--lock SLOT=RRGGBB` (1-based slot) can be repeated. `--roles` sets the role of each swatch in order and must name each active role once.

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
