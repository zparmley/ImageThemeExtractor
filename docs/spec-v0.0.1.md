# ImageThemeExtractor V 0.0.1 Specification

## Overview

`ImageThemeExtractor` is a desktop GUI application built with Python (`>=3.12`) and **PySide6 (Qt 6)** that extracts 2–8 color themes from photographs, lets users tune palettes in perceptual **OKLCH** space in real time, previews them in a progressive miniature UI scene, and exports palettes to the system clipboard.

## Architecture

The codebase separates headless color science from the Qt desktop interface:

- `src/imagethemeextractor/core/` — Zero Qt dependencies; all color math, clustering, modifiers, role assignment, and exporters.
  - `models.py` — Immutable dataclasses (`DistributionWeights`, `ExtractionConfig`, `ModifierConfig`, `PaletteResult`, `ThemeAssignment`).
  - `color_space.py` — Vectorized sRGB ↔ Linear RGB ↔ OKLab ↔ OKLCH conversions, chroma-preserving sRGB gamut mapping, and WCAG 2.1 contrast utilities.
  - `extractor.py` — Image loading/resampling via Pillow, deterministic OKLab K-Means++ over-clustering (`M = max(28, 6 * k)`), and greedy tri-axis selection.
  - `modifiers.py` — Live post-extraction OKLCH adjustments (`warmth`, `saturation`, `lightness`, `depth`).
  - `theme_roles.py` — Deterministic semantic role assignment (`Background`, `Text`, `Accent`, `Surface`, `Accent 2`, `Muted`, `Border`, `Highlight`) for 2–8 colors.
  - `exporters.py` — Clipboard formatters (`JSON_RGB`, `JSON_HEX`, `PYTHON_RGB`, `CSS_VARS`).
- `src/imagethemeextractor/ui/` — PySide6 2×2 layout matching `development_assets/VeryRoughMockup.png`.
  - `main_window.py` — `MainWindow` coordinating controls, image loading, extraction, live modifier refresh, and status feedback.
  - `widgets/ternary_picker.py` — `TernaryPickerWidget` equilateral triangle blending Dominant, Gradient, and Disparate weights.
  - `widgets/image_view.py` — `ImageViewWidget` with aspect-preserving rendering and drag-and-drop image loading.
  - `widgets/example_scene.py` — `ExampleSceneWidget` progressively styling UI elements as color count scales from 2 to 8.
  - `widgets/results_panel.py` — `ResultsPanelWidget` with clickable swatch cards and export dropdown + button.

## Tri-Axis Distribution Model

Extraction blends three normalized weights (`dominant + disparate + gradient = 1.0`) controlled by the ternary triangle picker:

1. **Dominant** — Prioritizes high-pixel-frequency clusters while avoiding near-duplicate shades.
2. **Disparate** — Maximizes pairwise OKLab perceptual separation, lightness contrast, and chroma to surface vivid accents.
3. **Gradient** — Anchors on the richest hue family and selects cohesively hued colors distributed evenly across lightness steps.

## Post-Extraction OKLCH Modifiers

All four sliders operate on extracted colors in `[-1.0, 1.0]` without re-clustering:

- **Warmth** — Shifts OKLab `(a, b)` along a warm-cool axis, attenuated near black/white extremes.
- **Saturation** — Scales OKLCH chroma `C` from neutral (`-1.0` → `0`) to boosted (`+1.0` → `2×`).
- **Lightness** — Smooth non-clipping lightness shift toward light or dark.
- **Depth** — Expands or compresses lightness spread around the palette mean lightness.

After adjustment, each color is chroma-mapped back into the valid sRGB `[0, 255]` gamut via binary search at fixed `(L, H)`.

## Export Formats

- **JSON (RGB)**: `[[R, G, B], ...]`
- **JSON (Hex)**: `["#RRGGBB", ...]`
- **Python (RGB)**: `[(R, G, B), ...]`
- **CSS Variables**: `:root { --color-1: #RRGGBB; ... }`

## Reference Dataset

Palettes in `development_examples/` (`2..8_colors_final.json`) serve solely as an offline test benchmark in `tests/test_reference_benchmark.py` and are not loaded in the desktop UI.
