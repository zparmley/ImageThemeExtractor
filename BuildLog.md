# ImageThemeExtractor Build Log

This is the build log for ImageThemeExtractor.

**Stop!** Before contributing to this file, **read and understand**
`BuildLogGuidelines.md`. Reading `BuildLogGuidelines.md` also explains how to
interpret this file.

## Current State

### Living Docs

- [README.md](README.md) — Setup, usage, and test commands.
- [docs/spec-v0.0.1.md](docs/spec-v0.0.1.md) — V 0.0.1 architecture, extraction model, OKLCH modifiers, role mapping, and export formats.

### Active Open Questions

None open from V 0.0.1.

### Next Steps

- Run interactive manual QA on `uv run imagethemeextractor` with diverse photographs across all ternary corners and modifier ranges.
- Evaluate V 0.0.2 enhancements: click-to-lock individual swatches during re-extraction, manual role swapping in `Example Scene`, and optional preset saving.

## 2026-11-25.0 Initial session

Author: zparmley
Areas: project-setup, this document

### Summary

Initialized the `ImageThemeExtractor` project directory, ran `uv init --package`
and created this file to track development across sessions.

### Outcomes

- Initialized the `ImageThemeExtractor` project directory.
- Created the build log (`BuildLog.md`), see guidelines (`BuildLogGuidelines.md`).
- Documented the initial `ImageThemeExtractor` concept and first exploratory user story.
- Verification: Project scaffolding and documentation only; no application code
  or tests exist yet.

### Decisions

- **D-001**: Use Python as the implementation language.

### Open Questions

### Changelog

- `BuildLogGuidelines.md` — Created / copied into root directory for reference.
- `BuildLog.md` — Created the `ImageThemeExtractor` build log and recorded the initial session.

### Additional Details

#### Initial Concept

`ImageThemeExtractor` will be a simple GUI application.  It's primary function
will be extracting color sets from photographs and allowing the export of those
colorsets in a few formats.  The colorsets can be thought of as `themes` and
should be optimized for that purpose.  There should be some extraction-level
configuration i.e. clustering, contrast targets, gradient vs. disparate colors,
things like that.  There should also be some post-extraction modifiers
available, i.e. warmer/cooler, heavier/lighter if that makes sense, etc.  The
extracted colors should demo'd as a theme in a very minor way, and the colors
should be exportable in several formats.

#### User Story 1

The exploratory user story below illustrates the intended utility of
`ImageThemeExtractor` as envisioned during this first session. Do not treat this
user story as a fixed specification.

1. The user clicks a 'load photo' button or is prompted with a file open
   dialogue on application startup.  A photograph file is selected and loaded.
2. The loaded photo is visible in the app.
3. The user adjusts extraction modifiers in the extraction modifiers section of
   the application, only setting the number of colors to 4, the other options
   left with their default values.
4. The user clicks an `Extract` button.
5. 4 Colors are extracted from the photograph.  The colors appear as cards in a
   extracted-colors section of the app.
6. The user clicks 'Export' and a json-array of the colors is copied to the
   clipboard.

#### Modifiers

A few modifier concepts should exist.  Firstly around distrobution of the colors
- I envision this as being a scale where on one side colors are selected to be
  as disparate from eachother as possible - highest contrast perhaps?  On the
  other end of the scale, something like a gradient of colors is extracted -
  does this make sense?  Is there a term for this type of scalar?  Also, should
  this be a three-axis scale insted of 2, where the third axis is 'the most
  dominant colors in the photograph' ?
- I envision some post-extraction modifiers - not too many, but maybe warmth,
  saturation etc...  Does this make sense?

## 2026-11-25.1 Define V 0.0.1 specs and implement PySide6 application

Author: antigravity/gemini-4
Areas: specs, core, ui, tests, docs

### Summary

Locked V 0.0.1 specifications with the user and implemented the full `ImageThemeExtractor` desktop application in Python and PySide6. Built the headless OKLab/OKLCH extraction engine, four live post-extraction modifiers, semantic role assignment, clipboard exporters, custom 2×2 GUI widgets, living documentation, and a 29-test automated suite.

### Outcomes

- Defined V 0.0.1 specifications in `docs/spec-v0.0.1.md` and `README.md`.
- Implemented headless core modules under `src/imagethemeextractor/core/` covering OKLab/OKLCH color math, tri-axis K-Means++ palette extraction, live OKLCH modifiers, semantic UI role assignment, and four clipboard export formats.
- Implemented the PySide6 desktop GUI (`src/imagethemeextractor/ui/`) matching `development_assets/VeryRoughMockup.png`, including `TernaryPickerWidget`, drag-and-drop `ImageViewWidget`, progressive `ExampleSceneWidget` (2–8 colors), and `ResultsPanelWidget`.
- Verification: `QT_QPA_PLATFORM=offscreen uv run pytest -v` passes (29 passed, 0 failed); `uv run python -c "import imagethemeextractor"` succeeds; offscreen rendered screenshot (`ui_preview.png`) verified clean layout and contrast.

### Decisions

- **D-002**: Lower `pyproject.toml` `requires-python` from `>=3.15` to `>=3.12` — Matches `.python-version` (`3.12`) and installed Python `3.12.11` / `3.14.6` runtimes so `uv sync` and binary wheels resolve cleanly. (Rejected: keeping `>=3.15`)
- **D-003**: Use PySide6 (Qt 6) + Pillow + NumPy as the V 0.0.1 desktop stack — Provides native macOS HiDPI rendering, built-in clipboard access, and rich styling for `ExampleSceneWidget`. (Rejected: CustomTkinter, local FastAPI web UI; Resolves V 0.0.1 tech stack Next Step)
- **D-004**: Use an interactive ternary triangle picker (`TernaryPickerWidget`) to blend **Dominant**, **Disparate**, and **Gradient** extraction axes — Collapses the three-axis scale from session `2026-11-25.0` into one intuitive 2D control. (Rejected: two separate sliders, preset dropdown + intensity slider)
- **D-005**: Implement four post-extraction modifiers (**Warmth**, **Saturation**, **Lightness**, **Depth**) in perceptual OKLCH space with chroma-preserving sRGB gamut mapping — Enables real-time slider updates without re-clustering or HSL hue distortion. (Rejected: HSL/HSV post-processing)
- **D-006**: Support four clipboard export formats (`JSON (RGB)`, `JSON (Hex)`, `Python (RGB)`, `CSS Variables`) via `ResultsPanelWidget` — Covers common developer theme handoff workflows. (Rejected: JSON-only export)
- **D-007**: Treat `development_examples/` strictly as an offline test benchmark (`tests/test_reference_benchmark.py`) — Evaluates perceptual separation and lightness span without cluttering the desktop UI. (Rejected: loading reference palettes into the app UI)

### Findings

- Homebrew Python `3.14.6` on this machine lacked `_tkinter`, while `uv` managed Python `3.12.11` cleanly alongside `PySide6 6.12.0`, `numpy 2.5.5`, and `pillow 13.0.0`.
- Initial gradient-mode anchor scoring over-weighted chroma on multi-hue images, selecting isolated high-chroma accents over the dominant hue family; scoring anchors by hue-family cluster weight (`hue_family_weights`) fixed gradient cohesion (`src/imagethemeextractor/core/extractor.py`).
- Initial `BALANCED` extraction at `k=2` on `development_assets/VeryRoughMockup.png` picked two light grays (`L=0.885` and `L=0.970`) because a fixed `0.03` lightness-slot tolerance failed to mark the upper slot as covered; scaling slot coverage tolerance with palette span (`cover_tol`) and widening `score_dom` separation restored high-contrast `k=2` output.
- Human-curated reference palettes in `development_examples/` exhibit median minimum pairwise OKLab distance down to `0.0444` at `k=7`.

### Next Steps

- Perform interactive manual testing on `uv run imagethemeextractor` with varied real-world photographs to tune extraction weights if needed.
- Plan V 0.0.2 features (e.g., click-to-lock swatches during re-extraction, manual role swapping in `Example Scene`, preset persistence).

### Changelog

- `pyproject.toml` — Set `requires-python = ">=3.12"` and added `numpy`, `pillow`, `PySide6`, and `pytest` dependencies.
- `src/imagethemeextractor/core/` — Added `models.py`, `color_space.py`, `extractor.py`, `modifiers.py`, `theme_roles.py`, and `exporters.py`.
- `src/imagethemeextractor/ui/` — Added `main_window.py` and widgets (`ternary_picker.py`, `image_view.py`, `example_scene.py`, `results_panel.py`).
- `src/imagethemeextractor/__init__.py`, `__main__.py` — Wired `QApplication` Fusion theme, stylesheet, and CLI entry point.
- `tests/` — Added 7 test modules (`test_color_space.py`, `test_modifiers.py`, `test_extractor.py`, `test_reference_benchmark.py`, `test_exporters.py`, `test_theme_roles.py`, `test_ui_smoke.py`).
- `docs/spec-v0.0.1.md`, `README.md` — Documented V 0.0.1 architecture, specs, setup, and test usage.
