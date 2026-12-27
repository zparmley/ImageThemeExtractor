# ImageThemeExtractor

A desktop application for extracting 2–16 color themes from photographs, tuning them live in perceptual OKLCH space, and previewing them in a progressive UI scene. Palettes are copied to the clipboard or exported to files as JSON (RGB or hex), Python, or CSS variables, and a command-line tool writes the same files without opening the app.

## Features

- **Exclude Background** under **Image View** detects the main subject locally and marks excluded pixels with a checkerboard. Review the preview, then click **Extract** to sample the subject. Locked swatches stay pinned. Each new photo starts with the full image selected. Fine details and subjects that blend into their surroundings can be hard to separate.
- **Exclude Color** under **Image View**: click **Exclude Color**, then click the photo to pick a color to leave out of extraction (Esc or right-click cancels). Each exclusion has a threshold slider (0–100%, default 10%) for how close a pixel's color must be to be excluded. Click an exclusion's swatch to re-pick it, **×** to remove it, or **Clear** to remove all.
- **Tri-Axis Palette Extraction (V 0.0.1)**: Interactive ternary triangle picker blending **Dominant**, **Gradient**, and **Disparate** color selection in OKLab space.
- **Live OKLCH Modifiers (V 0.0.1)**: Adjust **Warmth**, **Saturation**, **Lightness**, and **Depth** in real time without re-clustering.
- **Progressive Example Scene (V 0.0.1 / V 0.0.2)**: Miniature UI preview that adapts its hierarchy to showcase every color from 2 to 16 swatches.
- **Stale preview**: Changing a setting that **Extract** depends on (color count, triangle, Bias, Driver, Exclude Background, excluded colors) clears the Example Scene or Terminal Preview until the next **Extract**. Changing the setting back restores the preview. The swatches stay, so their locks apply to the next extraction. Modifiers and role swaps update the preview immediately. Saved palettes opened from a preset or recipe without an image are not cleared.
- **Clipboard Copy & File Export (V 0.0.1 / V 0.0.2)**: Edit the **Theme Name** (seeded from the image filename) and pick a format: **JSON (RGB)**, **JSON (Hex)**, **Python (RGB)**, **CSS Variables**, **Ghostty Theme**, **Kitty Theme**, **Neovim Colorscheme**, or **Halloy Theme**. **Copy** puts the formatted palette on the clipboard. **Export** saves the same text to a file, suggesting `<theme_name>.json`, `<theme_name>.py`, or `<theme_name>.css`. JSON and Python output is keyed by theme name and role (`{ "<theme_name>": { "background": ..., "text": ... } }`), with `[r, g, b]` lists, `"#RRGGBB"` strings, or `(r, g, b)` tuples. CSS output is a `:root` block of `--color-<role>: #RRGGBB;` variables, with the theme name in a comment. Ghostty output is a terminal theme (16 ANSI `palette` colors plus background, foreground, cursor, and selection colors) saved without an extension; put it in `~/.config/ghostty/themes/` and set `theme = <theme_name>`. Kitty output is a `.conf` theme with the same terminal colors plus Kitty's URL, border, and tab bar colors; put it in `~/.config/kitty/themes/` and pick it with `kitten themes`. Neovim output is a Lua colorscheme covering the editor UI, syntax, Tree-sitter, diagnostics, diffs, and the built-in terminal; its default file name is the theme name in lowercase with hyphens (for example `moth-on-deck.lua`). Put it in `~/.config/nvim/colors/` and run `:colorscheme moth-on-deck`. Use the **Terminal** driver for the most image-driven syntax colors. Halloy output is a TOML theme for the Halloy IRC client with the same colors, also named as a hyphenated file name. Put it in the `themes` folder of Halloy's config folder and set `theme = "moth-on-deck"` at the top of `config.toml`. Click a swatch card to copy its hex code.
- **Swatch Locking (V 0.0.2)**: Click **Lock** on a swatch card to pin that color at its slot while re-extracting or adjusting the ternary picker.
- **Manual Role Swapping (V 0.0.2)**: Reassign up to 16 semantic roles (`Background`, `Text`, `Accent`, `Surface`, `Accent 2`, `Muted`, `Border`, `Highlight`, `Accent 3`, `Surface 2`, `Divider`, `Shadow`, `Accent 4`, `Surface 3`, `Muted 2`, `Border 2`) per swatch card (with **Auto Roles** reset) to customize `Example Scene` live.
- **Save & Load Presets (V 0.0.2)**: Persist extraction settings, modifiers, and optional palettes locally in `~/.local/share/imagethemeextractor/presets/` (or `$XDG_DATA_HOME/imagethemeextractor/presets/`). Presets from the old `~/.imagethemeextractor/presets/` folder are copied over once, on first launch.
- **Independent Load & Export Folders**: The **Load Photo** and **Export** dialogs each remember their own last-used folder, across app restarts (stored in `~/.local/share/imagethemeextractor/settings.json`, or `$XDG_DATA_HOME/imagethemeextractor/settings.json`).
- **Extraction Driver**: **Balance** (default) picks colors for the image's overall balance and then assigns roles to them. **Slots** fills each role (`Background`, `Text`, `Accent`, …) directly from the image: each role takes the image color that needs the least change to meet its constraint (for example `Text` at 10:1 against `Background`, accents at 3:1), and only its lightness is nudged, so hue and tint stay the photo's. The triangle ranks candidates within each role. In Slots mode a lock pins that role's color, and **Auto Roles** restores the slot roles. **Terminal** fills the 22 terminal slots (`Background`, `Foreground`, the 16 ANSI colors from `Black` to `Bright White`, `Cursor`, `Cursor Text`, `Selection Background`, `Selection Foreground`) directly from the image for the Ghostty and Kitty exports. Each ANSI color is the image color nearest its hue, nudged toward it only as far as needed, and kept readable on the background. The cursor is the image's most salient vivid color. The color count does not apply, the slots cannot be reassigned, and the Example Scene becomes a Terminal Preview. A lock pins that slot, and the other slots are fitted around it. Changing the driver takes effect on the next **Extract**.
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

The CLI infers CSS and Python output from the destination extension. JSON defaults to RGB. Pass `--format json-hex` for hex strings, or `--format ghostty` for a Ghostty terminal theme. A `.conf` destination writes a Kitty theme, a `.lua` destination writes a Neovim colorscheme, and a `.toml` destination writes a Halloy theme. Use `--weights` for dominant, disparate, and gradient weights in that order. The four modifier options take values from -1 to 1. For example, `--warmth 0.4` corresponds to 40 on the UI slider.

Defaults: `--colors 4` (or the number of `--palette` colors), `--weights 1 1 1`, `--bias off`, `--driver balance` (`--driver terminal` ignores `--colors`), `--seed 42`, and modifiers 0. Pass `--palette RRGGBB ...` instead of `--source` to export saved raw colors without extraction; it cannot be combined with `--exclude-background`, `--exclude-color`, or `--lock`. `--exclude-color RRGGBB[:THRESHOLD]` (threshold 0–1, default 0.1) and `--lock SLOT=RRGGBB` (1-based slot) can be repeated. `--roles` sets the role of each swatch in order and must name each active role once.

### Recipes

A **recipe** is a JSON file that fully describes one theme run: the source photo (or a raw palette), extraction settings, exclusions, locks, modifiers, roles, theme name, export format, and output path. Keep it next to your photos or in git to regenerate or edit a theme later. Recipes are separate from presets: presets store reusable settings inside the app, without an image or output path.

- **Save Recipe…** (beside **Open Recipe…** under **Extract Settings**) saves the displayed export, the same state **CLI Command** describes. The default file name is `<theme name>.recipe.json` in the Export folder.
- **Open Recipe…** loads the photo, restores the controls, exclusions, Exclude Background, and locks, extracts again, then restores roles, modifiers, theme name, format, and export path. If the photo has moved, you are asked to locate it. The theme name is used exactly as stored.

```json
{
  "kind": "imagethemeextractor.recipe",
  "schema_version": 1,
  "source": "../alpine.png",
  "num_colors": 6,
  "seed": 42,
  "theme_bias": "dark",
  "weights": {"dominant": 0.5, "disparate": 0.3, "gradient": 0.2},
  "exclude_background": false,
  "exclude_colors": [{"color": "#DC2828", "threshold": 0.08}],
  "locks": {"1": "#23272C"},
  "modifiers": {"warmth": 0.2, "saturation": 0.0, "lightness": -0.1, "depth": 0.0},
  "roles": ["Background", "Text", "Accent", "Surface", "Accent 2", "Muted"],
  "theme_name": "alpine_dark",
  "format": "css",
  "destination": "../themes/alpine_dark.css"
}
```

| Key | Meaning | Default when missing |
| --- | --- | --- |
| `kind`, `schema_version` | Required. A newer `schema_version` is rejected with an error. | — |
| `source` or `palette` | Exactly one: a photo path, or a list of `#RRGGBB` swatches. A palette cannot use `exclude_background`, `exclude_colors`, or `locks`. | — |
| `num_colors`, `seed`, `theme_bias`, `weights`, `driver` | Extraction settings (`theme_bias`: `off`, `light`, `dark`; `driver`: `balance`, `slots`, `terminal`). | 4 (or the palette length), 42, `off`, 1/1/1, `balance` |
| `exclude_background`, `exclude_colors` | Background detection and color exclusions (`threshold` 0..1). | `false`, none (threshold 0.10) |
| `locks` | 1-based slot → `#RRGGBB`, like `--lock`. | none |
| `modifiers` | `warmth`, `saturation`, `lightness`, `depth`, each -1..1. | 0 |
| `roles` | Role names in swatch order. | automatic roles |
| `theme_name`, `format` | Used exactly as given; `format` is `json-rgb`, `json-hex`, `python`, `css`, `ghostty`, `kitty`, `nvim`, or `halloy`. | source stem (or `theme`) plus the `_light`/`_dark` bias suffix; from the destination extension |
| `destination` | Output file. | — (required) |
| `result` | Informational only: `created_at` and the resulting role → hex colors. Replay ignores it. | — |

Paths are stored relative to the recipe file when possible, and resolve against the recipe's folder (not the current directory); `~` is expanded. Unknown keys are ignored. The GUI's modifier sliders have 0.01 steps, so a hand-written `0.333` opens as `0.33`.

Replay a recipe with `--recipe`. Any other flag you pass overrides the recipe's value:

```bash
uv run imagethemeextractor.cli --recipe photos/recipes/alpine_dark.recipe.json
uv run imagethemeextractor.cli --recipe alpine_dark.recipe.json --colors 8 --destination other.css
```

- `--exclude-color` and `--lock` replace the recipe's lists. `--no-exclude-background` turns off a recipe's background detection.
- A different color count (from `--colors` or `--palette`) drops the recipe's roles and any locks beyond the new count, as the app does. `--palette` also drops the recipe's image-only settings, and `--source` replaces a recipe's palette.
- `--format` always wins. Otherwise a new `--destination` ending in `.css` or `.py` selects that format; a `.json` destination keeps the recipe's JSON variant; any other extension keeps the recipe's format.

Processing many recipes or images in one run is a possible follow-up.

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
