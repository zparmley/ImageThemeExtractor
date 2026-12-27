# ImageThemeExtractor Build Log

This is the build log for ImageThemeExtractor.

**Stop!** Before contributing to this file, **read and understand**
`BuildLogGuidelines.md`. Reading `BuildLogGuidelines.md` also explains how to
interpret this file.

## Current State

### Living Docs

- [README.md](README.md) — Setup, usage, and test commands.
- [LICENSE](LICENSE) — MIT License.
- [docs/spec-v0.0.1.md](docs/spec-v0.0.1.md) — V 0.0.1 architecture, extraction model, OKLCH modifiers, role mapping, and export formats.
- [docs/spec-v0.0.2.md](docs/spec-v0.0.2.md) — V 0.0.2 swatch locking, manual role swapping, JSON preset persistence, and named exports.

### Active Open Questions

None open.

### Next Steps

- Create GitHub remote, push `main`, and verify fresh clone setup via `uv sync` and `pytest`.
- Evaluate V 0.0.3 enhancements: eyedropper color picking on `Image View`, drag-and-drop swatch reordering, or additional export formats (Tailwind/SCSS).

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

## 2026-11-27.0 Commit V 0.0.1 baseline and implement V 0.0.2 locking, role swapping, and presets

Author: antigravity/gemini-4
Areas: git, core, ui, tests, docs

### Summary

Ignored local manual test photos (`test_photos/`), committed the verified V 0.0.1 baseline, and implemented V 0.0.2 features: click-to-lock swatches across re-extractions, manual 1-to-1 semantic role swapping with live `Example Scene` updates, and local JSON preset persistence. Verified the full codebase with 35 passing automated tests and an offscreen UI render check.

### Outcomes

- Added `test_photos/` to `.gitignore` and committed the V 0.0.1 baseline (`bfbc12b`).
- Extended `extract_palette` (`src/imagethemeextractor/core/extractor.py`) to pin locked swatches at their exact indices while seeding OKLab distance/lightness selection and Gradient anchoring for unlocked slots.
- Added `ROLE_ORDER`, `active_roles_for_count`, `build_theme_assignment`, and `swap_theme_role` (`src/imagethemeextractor/core/theme_roles.py`) plus per-card role dropdowns, lock buttons, and **Auto Roles** reset in `ResultsPanelWidget`.
- Implemented `ThemePreset` and `PresetStore` (`src/imagethemeextractor/core/presets.py`) wired to a Preset bar (**Apply**, **Save**, **Delete**) in `MainWindow`.
- Verification: `QT_QPA_PLATFORM=offscreen uv run pytest -v` passes (35 passed, 0 failed); offscreen screenshot (`ui_preview_v002.png`) confirmed clean layout with locked card, swapped roles, and preset bar.

### Decisions

- **D-008**: Add `test_photos/` to `.gitignore` — Keeps 20.5 MB of personal manual QA JPGs local instead of committing binary assets to git. (Rejected: committing `test_photos/`)
- **D-009**: Pin locked swatches by raw RGB index while seeding the extractor's OKLab reference set (`ref_lab`, `ref_L`) — Prevents unlocked picks from colliding with locked colors and lets Gradient mode extend a locked swatch's hue family. (Rejected: post-hoc replacement of extracted slots)
- **D-010**: Implement manual role reassignment as a deterministic 1-to-1 swap (`swap_theme_role`) — Guarantees every active semantic role remains uniquely assigned across 2–8 swatches without leaving orphan roles. (Rejected: allowing duplicate role assignments)
- **D-011**: Store presets as individual UTF-8 JSON files in `~/.imagethemeextractor/presets/` via `PresetStore` (with injectable `preset_dir`) — Human-readable, resilient to individual corrupt files, and cleanly isolated from user home state during tests. (Rejected: single monolithic JSON file or SQLite DB)

### Findings

- `DistributionWeights.normalized()` previously divided `(0.2, 0.7, 0.1)` by IEEE-754 sum `1.0000000000000002`, causing `ThemePreset` round-trip equality drift; guarding `abs(total - 1.0) <= 1e-12` preserves exact weights (`src/imagethemeextractor/core/models.py`).
- Calling `qapp.processEvents()` after closing windows in `tests/test_ui_smoke.py` flushes deferred `deleteLater()` card cleanups cleanly under `QT_QPA_PLATFORM=offscreen` on macOS.

### Next Steps

- Run interactive manual QA on `uv run imagethemeextractor` against `test_photos/` to verify locking, role swapping, and preset flows.
- Evaluate V 0.0.3 enhancements (eyedropper picking on `Image View`, swatch drag reordering, or additional export formats).

### Changelog

- `.gitignore` — Added `test_photos/`.
- `src/imagethemeextractor/core/models.py` — Preserved unit-sum float weights in `DistributionWeights.normalized()`.
- `src/imagethemeextractor/core/extractor.py` — Added `locked_colors` support to `extract_palette`.
- `src/imagethemeextractor/core/theme_roles.py` — Added `ROLE_ORDER`, `active_roles_for_count`, `build_theme_assignment`, and `swap_theme_role`.
- `src/imagethemeextractor/core/presets.py`, `__init__.py` — Added `ThemePreset`, `PresetStore`, and `DEFAULT_PRESETS_DIR`.
- `src/imagethemeextractor/ui/widgets/results_panel.py` — Added `role_combo`, `lock_button`, and `auto_roles_button`.
- `src/imagethemeextractor/ui/main_window.py` — Added Preset bar and wired lock/swap/preset handlers.
- `tests/test_presets.py`, `test_extractor.py`, `test_theme_roles.py`, `test_ui_smoke.py` — Added V 0.0.2 unit and UI smoke tests.
- `docs/spec-v0.0.2.md`, `README.md` — Documented V 0.0.2 features and architecture.

## 2026-11-27.1 Key exported palettes by semantic role names

Author: antigravity/gemini-4
Areas: core, ui, tests, docs

### Summary

Updated `export_palette` and `ResultsPanelWidget` so all clipboard export formats emit semantic role keys (`background`, `text`, `accent`, `surface`, `accent_2`, `muted`, `border`, `highlight`) instead of positional lists. Exported structures follow canonical `ROLE_ORDER` and reflect manual role swaps immediately.

### Outcomes

- Added `role_to_key` and `role_to_css_var` helpers and updated `export_palette(colors, fmt, roles=...)` in `src/imagethemeextractor/core/exporters.py` to output role-keyed JSON objects, Python dicts, and `--color-<role>` CSS custom properties.
- Wired active roles (`ResultsPanelWidget.current_roles`) from `ThemeAssignment.role_by_index` into `export_to_clipboard()`.
- Updated unit and UI smoke tests in `tests/test_exporters.py` and `tests/test_ui_smoke.py` to verify canonical key ordering, positional fallback when `roles=None`, and reflection of swapped roles in clipboard exports.
- Verification: `QT_QPA_PLATFORM=offscreen uv run pytest -v` passes (37 passed, 0 failed).

### Decisions

- **D-012**: Key all palette exports (`JSON (RGB)`, `JSON (Hex)`, `Python (RGB)`, `CSS Variables`) by normalized semantic role names ordered by `ROLE_ORDER`, falling back to `color_1..color_N` when `roles=None` — Gives downstream apps and CSS themes stable named tokens while reflecting manual role swaps. (Rejected: exporting positional arrays without role names, adding separate "Keyed" export format variants; Supersedes D-006)

### Changelog

- `src/imagethemeextractor/core/exporters.py`, `__init__.py` — Added `role_to_key`, `role_to_css_var`, and role-keyed `export_palette`.
- `src/imagethemeextractor/ui/widgets/results_panel.py` — Tracked `current_roles` and passed active roles to `export_palette`.
- `tests/test_exporters.py`, `tests/test_ui_smoke.py` — Updated and expanded exporter and clipboard tests for role-keyed outputs.
- `docs/spec-v0.0.2.md`, `README.md` — Documented role-keyed export formats.

## 2026-11-27.2 Add editable theme name to exported palettes

Author: antigravity/gemini-4
Areas: core, ui, tests, docs

### Summary

Added an editable `Theme Name` field in `ResultsPanelWidget` that auto-fills from the loaded image filename stem and updates `Example Scene`'s headline live. Updated `export_palette` so JSON, Python, and CSS exports carry the theme name (`{"<theme_name>": {"background": ..., "text": ...}}`).

### Outcomes

- Added `theme_name` parameter (defaulting to `"theme"` when blank) to `export_palette` in `src/imagethemeextractor/core/exporters.py`, wrapping JSON and Python dict exports under `{theme_name: {...}}` and adding a `/* <theme_name> */` header to CSS exports.
- Added `theme_name_edit` (`QLineEdit`) in `ResultsPanelWidget`, wired `load_image`, `reset_settings`, and `apply_preset_by_name` in `MainWindow` to populate it, and connected live edits to `ExampleSceneWidget.set_title`.
- Updated `tests/test_exporters.py` and `tests/test_ui_smoke.py` to test auto-filling from `VeryRoughMockup.png`, live editing, preset loading, and all four named export formats.
- Verification: `QT_QPA_PLATFORM=offscreen uv run pytest -v` passes (37 passed, 0 failed); offscreen UI render (`ui_preview_v002_named.png`) confirmed clean layout.

### Decisions

- **D-013**: Wrap exported JSON and Python theme dictionaries under `{theme_name: role_dict}` and emit `/* theme_name */` for CSS custom properties, auto-seeding `theme_name` from the loaded image's filename stem (`Path.stem`) — Satisfies downstream consumers expecting named theme objects while keeping CSS valid. (Rejected: adding a `"name"` sibling key inside the role dictionary; Supersedes D-012)

### Changelog

- `src/imagethemeextractor/core/exporters.py` — Added `theme_name` wrapper to `export_palette`.
- `src/imagethemeextractor/__init__.py` — Styled `QLineEdit` consistently with `QComboBox` and `QSpinBox`.
- `src/imagethemeextractor/ui/widgets/results_panel.py`, `example_scene.py`, `ui/main_window.py` — Added editable `Theme Name` field, auto-fill from image stem/preset, and live `Example Scene` title sync.
- `tests/test_exporters.py`, `tests/test_ui_smoke.py` — Verified named exports and UI wiring.
- `docs/spec-v0.0.2.md`, `README.md` — Documented named, role-keyed export structure.

## 2026-11-28.0 Prepare repository for public GitHub release

Author: antigravity/gemini-4
Areas: git, tests, docs, licensing

### Summary

Prepared the repository for public GitHub release by rewriting git history to remove `BuildLogGuidelines.md`, `development_assets/`, `development_examples/`, and the legacy template heading in `BuildLog.md`. Added an MIT `LICENSE`, hardened `.gitignore`, and replaced all external test assets with deterministic synthetic generators.

### Outcomes

- Rewrote git history (`2ad1b87`, `12712ef`, `f36175f`) to purge `BuildLogGuidelines.md`, `development_assets/`, and `development_examples/` from all commits and garbage-collected unreachable objects.
- Preserved `BuildLogGuidelines.md` locally on disk while adding it, cache directories, `.env*`, `.DS_Store`, and `test_photos/` to `.gitignore`.
- Added MIT `LICENSE` (`Copyright (c) 2026 Zachary Parmley`).
- Created `tests/synthetic_data.py` (`make_synthetic_landscape`, `make_synthetic_sunset`, `make_synthetic_reference_palettes`) and migrated `tests/test_extractor.py`, `tests/test_reference_benchmark.py`, and `tests/test_ui_smoke.py` to synthetic-only test data.
- Verification: `QT_QPA_PLATFORM=offscreen uv run pytest -v` passes (37 passed, 0 failed); git history audit confirms zero remaining blobs or references to deleted assets or the legacy template heading.

### Decisions

- **D-014**: Purge `BuildLogGuidelines.md`, `development_assets/`, and `development_examples/` from git history and replace external test assets with deterministic synthetic generators (`tests/synthetic_data.py`) — Removes uncleared reference datasets and private project references prior to public release while keeping local guidelines intact and gitignored. (Supersedes D-007)
- **D-015**: Release under the MIT License (`LICENSE`) and harden `.gitignore` for Python/macOS caches and `.env` files — Provides standard open-source licensing and protects against accidental local artifact commits.

### Changelog

- `.gitignore` — Hardened rules and ignored local `BuildLogGuidelines.md` and `test_photos/`.
- `LICENSE` — Added MIT License.
- `tests/synthetic_data.py` — Added deterministic synthetic image and OKLCH palette generators.
- `tests/test_extractor.py`, `tests/test_reference_benchmark.py`, `tests/test_ui_smoke.py` — Replaced external asset paths with synthetic test helpers.
- `docs/spec-v0.0.1.md`, `README.md` — Updated benchmark and license documentation.

## 2026-11-28.1 Add three-way light/dark/off theme bias

Author: antigravity/gemini-4
Areas: core, ui, tests, docs

### Summary

Added a three-way `ThemeBias` (`Off`, `Light`, `Dark`, defaulting to `Off`) across extraction, semantic role assignment, preset persistence, and the `Extract Settings` UI. Light and Dark bias steer both palette extraction and `Background`/`Text` role selection toward light-mode or dark-mode themes while keeping `Off` identical to prior behavior.

### Outcomes

- Added `ThemeBias` enum (`off`, `light`, `dark`) to `ExtractionConfig`, `ThemePreset` serialization (backward-compatible default `off`), `extract_palette`, and `assign_theme_roles`.
- Added a three-way segmented **Bias** control (`Off`, `Light`, `Dark`) in `MainWindow`, updating role assignments live on toggle and resetting to `Off` via `Reset`.
- Added unit and UI smoke tests covering `ThemeBias` extraction, role assignment, preset round-trip, and `MainWindow` interactions.
- Verification: `QT_QPA_PLATFORM=offscreen uv run pytest -v` passes (40 passed, 0 failed); offscreen render (`ui_preview_bias.png`) confirmed clean layout and Light-mode `Example Scene` preview.

### Decisions

- **D-016**: Apply `ThemeBias` symmetrically in both `extract_palette` (anchor + greedy scoring) and `assign_theme_roles` (`Background` scoring), defaulting to `ThemeBias.OFF` — Ensures images yield genuinely bright/dark canvases with a contrasting text peer while letting toggling update existing palettes immediately. (Rejected: post-hoc lightness shifting alone, role-only biasing without extraction awareness)

### Findings

- Multiplying `cand_L` by `(1.0 - 0.5 * norm_chroma)` during `ThemeBias.LIGHT` anchor scoring suppressed bright saturated regions (such as the golden horizon in `make_synthetic_sunset()`); switching to additive `0.65 * cand_L - 0.10 * norm_chroma` with a `max(ref_L) < 0.70` bright-canvas threshold resolved symmetry cleanly (`src/imagethemeextractor/core/extractor.py`).

### Changelog

- `src/imagethemeextractor/core/models.py`, `__init__.py` — Added `ThemeBias` enum and `ExtractionConfig.theme_bias`.
- `src/imagethemeextractor/core/extractor.py` — Added `ThemeBias.LIGHT` / `ThemeBias.DARK` anchor and greedy selection terms.
- `src/imagethemeextractor/core/theme_roles.py` — Added `theme_bias` parameter to `assign_theme_roles`.
- `src/imagethemeextractor/core/presets.py` — Persisted `theme_bias` in `ThemePreset` JSON with `off` fallback.
- `src/imagethemeextractor/ui/main_window.py` — Added 3-way segmented **Bias** control (`Off`, `Light`, `Dark`).
- `tests/test_extractor.py`, `test_theme_roles.py`, `test_presets.py`, `test_ui_smoke.py` — Added `ThemeBias` test coverage.
- `docs/spec-v0.0.2.md`, `README.md` — Documented the three-way theme bias option.

## 2026-11-28.2 Split clipboard Copy and file-dialog Export buttons

Author: antigravity/gemini-4
Areas: core, ui, tests, docs

### Summary

Split clipboard copying and file saving in `ResultsPanelWidget` into dedicated **Copy** and **Export** buttons. **Copy** copies the formatted theme to the clipboard, while **Export** opens a save-file dialog pre-populated with `<theme_name>.json`, `<theme_name>.py`, or `<theme_name>.css` and writes the formatted output to disk.

### Outcomes

- Added `export_extension`, `export_file_filter`, and `default_export_filename` to `src/imagethemeextractor/core/exporters.py`.
- Added `copy_button` (`copy_to_clipboard` + `paletteCopied` signal) and updated `export_button` (`export_to_file_dialog` / `export_to_file` + `paletteExported` signal) in `ResultsPanelWidget`, defaulting the save directory to the loaded image's parent folder.
- Fixed `ResultsPanelWidget.selected_format()` so `str(Enum)` values returned as plain `str` by PySide6 `QComboBox.currentData()` convert back to `ExportFormat` instead of falling back to `ExportFormat.JSON_RGB`.
- Verification: `QT_QPA_PLATFORM=offscreen uv run pytest -v` passes (42 passed, 0 failed); offscreen render (`ui_preview_copy_export.png`) confirmed clean bottom-bar alignment.

### Decisions

- **D-017**: Separate `Copy` (clipboard) and `Export` (OS save-file dialog defaulting to `<theme_name>.json|py|css` in the loaded photo's directory) in `ResultsPanelWidget` — Preserves one-click clipboard copy while enabling direct file export without altering existing format options. (Rejected: replacing clipboard copy without a `Copy` button, auto-saving without confirmation dialog)

### Findings

- In PySide6 6.12, passing a `str(Enum)` (`ExportFormat`) to `QComboBox.addItem(label, userData)` causes `QVariant` to store it as a plain `str`, so `isinstance(currentData(), ExportFormat)` evaluated to `False` and silently fell back to `ExportFormat.JSON_RGB` (`src/imagethemeextractor/ui/widgets/results_panel.py`). Storing `fmt.value` and coercing via `ExportFormat(...)` resolved the bug across all 4 formats.

### Changelog

- `src/imagethemeextractor/core/exporters.py`, `__init__.py` — Added `export_extension`, `export_file_filter`, and `default_export_filename`.
- `src/imagethemeextractor/ui/widgets/results_panel.py`, `ui/main_window.py` — Split `Copy` and `Export` handlers, added default export directory wiring, and fixed `selected_format()` `QVariant` coercion.
- `tests/test_exporters.py`, `tests/test_ui_smoke.py` — Added filename/filter tests, distinct `ExportFormat` coverage, and `QFileDialog.getSaveFileName` export tests.
- `docs/spec-v0.0.2.md`, `README.md` — Documented separate `Copy` and `Export` buttons.

## 2026-11-28.3 Independent Load and Export folders; move data to ~/.local/share

Author: minear worker-1 (claude-code/claude-opus-5-5)
Areas: core, ui, tests, docs

### Summary

The **Load Image** and **Export** file dialogs now remember their own last-used folders independently and across restarts. App data moved from `~/.imagethemeextractor/` to `~/.local/share/imagethemeextractor/` (developer request), with a non-destructive copy of legacy presets.

### Outcomes

- Added `core/app_paths.py` (`app_data_dir`, `default_presets_dir`, `default_settings_path`, `migrate_legacy_data`) and `core/recent_dirs.py` (`RecentDirs`, JSON-backed, tolerant of missing/corrupt files and write errors).
- `MainWindow` passes an explicit start folder to the Open dialog and persists `load_dir` on every successful image load; `export_dir` is persisted on every successful export. Loading an image no longer overwrites the export folder.
- Verification: `QT_QPA_PLATFORM=offscreen uv run pytest -q` passes (56 passed, 0 failed).
- PR #1 review: migration is one-time (`.legacy-migrated` marker) and per-file fault tolerant; stored folders use `absolute()` (not `resolve()`) to keep symlinked paths as picked; Export folder is computed when the dialog opens; tests enable `QStandardPaths` test mode.

### Decisions

- **D-018**: Persist dialog folders in `~/.local/share/imagethemeextractor/settings.json` (honouring `$XDG_DATA_HOME`) and move presets to `~/.local/share/imagethemeextractor/presets/` — Developer direction on plan P1. Legacy presets are copied, not moved, so nothing is lost if the user downgrades. (Rejected: Qt `QSettings`, keeping `~/.imagethemeextractor/`)
- **D-019**: Before the first export, the Export dialog suggests the loaded image's folder; after any export it sticks to the last export folder — Keeps the old first-run behaviour while making the folders independent.

### Findings

- Passing `""` as the Open dialog's start folder let the native macOS panel reuse the app-wide last folder, which it shares with the save panel; that, plus `load_image` calling `set_default_export_dir(image.parent)`, coupled the two dialogs (`src/imagethemeextractor/ui/main_window.py`).

### Changelog

- `src/imagethemeextractor/core/app_paths.py`, `core/recent_dirs.py` — New.
- `src/imagethemeextractor/core/presets.py`, `core/__init__.py` — Replaced `DEFAULT_PRESETS_DIR` constant with `default_presets_dir()`; exported new helpers.
- `src/imagethemeextractor/ui/main_window.py` — `settings_path` parameter, `default_open_dir()`, separate load/export folder persistence.
- `src/imagethemeextractor/ui/widgets/results_panel.py` — Export falls back to the home folder instead of a bare filename.
- `src/imagethemeextractor/__init__.py` — Run `migrate_legacy_data()` at startup.
- `tests/conftest.py` — Autouse fixture isolating `HOME` / `XDG_DATA_HOME` so tests never write real user data.
- `tests/test_recent_dirs.py`, `tests/test_ui_smoke.py` — New store, path, migration, and dialog-independence tests.
- `README.md`, `docs/spec-v0.0.2.md` — Documented new data location and independent dialog folders.

## 2026-11-28.4 Increase maximum extracted colors from 8 to 16

Author: antigravity/gemini-4 (Minear worker-2)
Areas: core, ui, tests, docs

### Summary

Raised the maximum extracted palette size from 8 to 16 colors (`MIN_COLORS = 2`, `MAX_COLORS = 16`), introducing 8 additional non-status semantic roles (`Accent 3`, `Surface 2`, `Divider`, `Shadow`, `Accent 4`, `Surface 3`, `Muted 2`, `Border 2`), joint minimum-cost bipartite matching for roles 9–16, progressive `ExampleSceneWidget` tiers for 9–16 colors, capped K-Means++ oversampling with distinct low-color padding, and expanded unit/benchmark/UI tests. Preserved byte-identical role assignments for palettes of 2–8 colors.

### Outcomes

- Defined `MIN_COLORS = 2` and `MAX_COLORS = 16` in `src/imagethemeextractor/core/models.py` (re-exported in `core/__init__.py`) and extended `ThemeAssignment` with 8 optional fields (`accent_tertiary`, `surface_secondary`, `divider`, `shadow`, `accent_quaternary`, `surface_tertiary`, `muted_secondary`, `border_secondary`).
- Extended `ROLE_ORDER`, `active_roles_for_count`, `build_theme_assignment`, and `assign_theme_roles` in `src/imagethemeextractor/core/theme_roles.py` to support 2–16 colors while keeping 2–8 role outputs identical, and assigned roles 9–16 jointly via exact bitmask DP (`_min_cost_assignment`).
- Updated `src/imagethemeextractor/core/extractor.py` to cap over-clustering at `min(64, max(28, num_colors * 6))` and ensure `_pad_palette_colors` generates distinct RGB colors up to 16 swatches on low-color images.
- Updated `MainWindow` slider/spinbox ranges, `ResultsPanelWidget` role dropdown gating, and `ExampleSceneWidget` progressive hierarchy (Accent 3 badge, Surface 2 nested panel, Divider rules, card drop shadow, Accent 4 badge, Surface 3 tile, Muted 2 caption, Border 2 framing).
- Added unit, benchmark, exporter, preset, invariant, and UI smoke tests covering 2–16 colors and regression-locking 2–8 assignments; `QT_QPA_PLATFORM=offscreen uv run pytest -v` passes (74 passed, 0 failed).

### Decisions

- **D-020**: Raise the palette cap to 16 with numbered non-status semantic roles (`Accent 3`, `Surface 2`, `Divider`, `Shadow`, `Accent 4`, `Surface 3`, `Muted 2`, `Border 2`) assigned jointly via exact minimum-cost bipartite matching for roles 9–16 while keeping 2–8 behavior unchanged — Aligns with developer guidance (Q2) and PR #2 review feedback without adding external solver dependencies or inventing unreliable image-derived status colors. (Rejected: capping at 12, adding semantic status roles, greedy sequential assignment for roles 9–16)

### Changelog

- `src/imagethemeextractor/core/models.py`, `theme_roles.py`, `__init__.py` — Added `MIN_COLORS`/`MAX_COLORS`, extended `ThemeAssignment`, `ROLE_ORDER`, and joint `assign_theme_roles` for 2–16 colors.
- `src/imagethemeextractor/core/extractor.py` — Capped K-Means++ clusters at 64 and fixed low-color padding beyond 12 swatches.
- `src/imagethemeextractor/ui/main_window.py`, `widgets/results_panel.py`, `widgets/example_scene.py` — Updated ranges to `2..16` and added progressive Example Scene elements for tiers 9–16.
- `tests/` — Extended `synthetic_data.py`, `test_theme_roles.py`, `test_extractor.py`, `test_reference_benchmark.py`, `test_exporters.py`, `test_presets.py`, and `test_ui_smoke.py` to cover 2–16 colors and role invariants.
- `README.md`, `docs/spec-v0.0.2.md`, `BuildLog.md` — Documented 16-color support, semantic roles, and progressive scene tiers.

## 2026-11-29.0 Define background exclusion for three example photos

Author: codex/gpt-6
Areas: planning, extraction, ui

### Summary

Reviewed the photos and descriptions in `dev/` to establish what the user expects automatic background exclusion to preserve. The user also identified color exclusion with adjustable tolerance as a possible future feature.

### Decisions

- **D-021**: Treat the framed artwork in `dev/picture_on_wall.jpg` as the subject. The gold frame belongs to the photographed object and can contribute colors to the palette. Exclude the gallery surroundings, including the wall and details plate.

### Findings

- In `dev/insect_on_deck.jpg`, keep the insect and exclude the deck boards.
- In `dev/us_on_beach.jpg`, keep the whole family and exclude the beach and sky. Blue appears in both clothing and sky, so excluding blue by color alone would also remove wanted pixels.

## 2026-11-29.1 Implement background exclusion before theme extraction

Author: codex/gpt-6
Areas: core, ui, tests, docs

### Summary

Added an `Exclude Background` checkbox to Image View. Detection runs locally in a worker and displays excluded pixels on a checkerboard. The user reviews the mask and clicks `Extract` to sample the subject.

### Outcomes

- The preview and extractor share a foreground mask. The app caches the mask for the loaded image and discards stale worker results when the user loads another photo.
- Verified the preview and extraction on all three local examples. The full suite passed with `.venv/bin/pytest -q` (79 tests).

### Decisions

- **D-022**: Use edge color estimates to locate a prominent subject and OpenCV GrabCut to refine it. This supports local detection without downloading model weights. Use a display-oriented inclusion mask in the extractor so future color exclusions can use the same sampling path.

### Findings

- The gallery preview retained the gold frame and excluded the wall and label. The insect and beach examples retained their main subjects, with some lost fine detail and residual background near the subjects.
- A rectangular initial guess for GrabCut retained a large patch of deck. Seeding GrabCut from the subject's contrast with nearby background colors reduced this error.

### Changelog

- `src/imagethemeextractor/core/background.py`, `core/extractor.py` — Detect the foreground and sample included source pixels before downsampling.
- `src/imagethemeextractor/ui/main_window.py`, `ui/widgets/image_view.py` — Run detection, show the mask, and handle image changes and failed detection.
- `pyproject.toml`, `uv.lock`, `README.md` — Add headless OpenCV and document the workflow.
- `tests/test_background.py`, `tests/test_ui_smoke.py` — Cover segmentation, sampled colors, orientation, asynchronous state changes, and failure recovery.

## 2026-11-29.2 Add headless extraction and copyable CLI commands

Author: codex/gpt-6
Areas: cli, ui, tests, docs

### Summary

Added the `imagethemeextractor.cli` entry point and a `CLI Command` dialog beside Export. The dialog generates a command for the displayed palette and copies it to the clipboard.

### Outcomes

- The CLI supports source images, saved raw palettes, background exclusion, weights, bias, locks, role assignments, modifiers, theme naming, and all four export formats.
- Verified the full suite with `.venv/bin/pytest -q` (80 passed). Ran the generated commands for the masked gallery photo and compared all four output files with the UI formatter.

### Decisions

- **D-023**: Capture locks and background exclusion when extraction runs. Generate the command using that snapshot, the extracted configuration, and the displayed roles and modifiers. Pending UI edits can otherwise reproduce a different palette.

### Changelog

- `src/imagethemeextractor/cli.py`, `pyproject.toml` — Added the CLI and console entry point.
- `src/imagethemeextractor/ui/main_window.py`, `ui/widgets/results_panel.py` — Added command generation and the copy dialog.
- `tests/test_ui_smoke.py`, `README.md` — Added an export reproduction test and command-line usage.

## 2026-12-04.0 Theme name follows the Bias setting

Author: claude-code/claude-opus-5-5
Areas: ui, cli, tests, docs

### Summary

The theme name now carries a `_light` or `_dark` suffix that follows the **Bias** toggle. One pure helper rewrites the suffix. The GUI uses it on Bias clicks, image load, reset, and preset load. The CLI uses it for the default name only.

### Outcomes

- Added `apply_bias_suffix(name, bias)`: strips all trailing `_light`/`_dark` groups (case-insensitive), then adds the suffix for the bias. Off adds nothing. Names with nothing left after stripping are returned unchanged.
- The Theme Name field, the Example Scene title, and the default export file name follow Bias changes in the GUI.
- The CLI default name (source stem or `theme`) gets the `--bias` suffix. An explicit `--theme-name` is used exactly as given.
- Verification: `QT_QPA_PLATFORM=offscreen uv run pytest` passes (145 passed).

### Decisions

- **D-024**: `MainWindow.set_theme_bias` also rewrites the name suffix. As a result, applying a preset while an image is loaded keeps the image-based name and changes only its suffix, and **Reset** removes the suffix. — The name must follow the Bias buttons on every path that changes them. (Rejected: rewriting only the no-image preset path.)
- **D-025**: Rewrite the name only when the bias actually changes (`MainWindow._applied_bias`). — `QButtonGroup.buttonClicked` also fires for the already-checked button, and that click must not change a hand-typed name.
- **D-026**: Bias clicks also rewrite hand-typed names, but only the trailing suffix changes. — This follows the task's stated default.

### Findings

- An image file whose name already ends in `_dark`/`_light` is seeded without that suffix while Bias is Off (for example `sunset_dark.jpg` gives `sunset`). This follows from "Off gives the base name".
- `MainWindow.cli_command` always passes `--theme-name`, so copied CLI commands still reproduce the displayed export exactly.

### Changelog

- `src/imagethemeextractor/core/theme_names.py` — New `apply_bias_suffix` and `BIAS_SUFFIXES`.
- `src/imagethemeextractor/ui/main_window.py` — `_applied_bias`, `_apply_bias_to_theme_name`, the `_on_bias_changed` guard, `set_theme_bias`, and the name seeding in `load_image`, `reset_settings`, and `apply_preset_by_name`.
- `src/imagethemeextractor/cli.py` — The default theme name gets the bias suffix; updated the `--theme-name` help.
- `tests/test_theme_names.py`, `tests/test_cli.py`, `tests/test_ui_smoke.py` — Helper, CLI, and GUI tests.
- `README.md` — One sentence on the suffix under **Theme Mode Bias**.

## 2026-12-04.1 Add recipe files (Save/Open Recipe, CLI --recipe)

Author: claude-code/claude-opus-5-5
Areas: core, cli, ui, tests, docs

### Summary

Added **recipes**: portable JSON files that describe one complete theme run (source or palette, extraction settings, exclusions, locks, modifiers, roles, theme name, format, destination). The CLI replays them with `--recipe`, where explicit flags override recipe values. The GUI saves and reopens them. CLI Command and Save Recipe now share one state builder, so they cannot drift.

### Outcomes

- `Recipe` model with validation, `schema_version` 1, and `kind` `imagethemeextractor.recipe`. Paths are written relative to the recipe file and resolved against its folder.
- CLI `--recipe` with override rules. `--exclude-background` is now `--exclude-background/--no-exclude-background`.
- GUI **Open Recipe…** and **Save Recipe…** next to **Load Photo** in Extract Settings. Opening a recipe waits for background detection when needed, offers to locate a missing photo, and restores the export path.
- Merged `main` after the Bias-suffix change (2026-12-04.0). A recipe without `theme_name` uses `apply_bias_suffix` through `Recipe.effective_theme_name`. A stored `theme_name` is used exactly, in the CLI and when opening in the GUI.
- Verification: `QT_QPA_PLATFORM=offscreen uv run pytest` passes (209 passed).

### Decisions

- **D-027**: Recipes are a separate model (`core/recipes.py`), and presets are unchanged. — Decided in intake. (Rejected: extending `ThemePreset`.)
- **D-028**: `MainWindow.current_recipe()` is the single source for CLI Command (`recipe_cli_args`) and Save Recipe; `render_recipe` is the single CLI pipeline. — Keeps the copied command, the recipe file, and replay in step. The existing CLI-command tests guard the argument order.
- **D-029**: A new color count during replay (from `--colors` or `--palette`) drops recipe roles and out-of-range locks, and `--palette` drops image-only settings. — Matches `extract_current_image`; otherwise these overrides could never run.
- **D-030**: When only `--destination` is overridden, a `.css`/`.py` extension selects that format, `.json` keeps the recipe's JSON variant, and other extensions keep the recipe's format. `--format` always wins. — Developer answer to task question Q1 (option a). (Rejected: always keeping the recipe's format.)
- **D-031**: Save Recipe… sits beside Open Recipe… instead of in the export bar. — An extra export-bar button raised the window's minimum width to 1115 px and clipped the ternary caption. The results panel still enables the button together with CLI Command.
- **D-032**: The GUI keeps an explicit extraction seed (`MainWindow._seed`, default 42) so recipes with another seed reproduce. Load Photo and Reset set it back to 42. Presets do not touch it.

### Findings

- The theme-name `textChanged` and format `currentIndexChanged` signals clear the export path override, so `ResultsPanelWidget.set_export_path_override` must run **after** the format and theme name are set (`MainWindow._finish_open_recipe`).
- Opening a recipe with Exclude Background has to wait for the asynchronous `_DetectBackground` job. `MainWindow._pending_recipe` is finished in `_mask_ready`, and cleared by Load Photo and Reset.

### Next Steps

- Possible follow-up: batch processing (many recipes or images in one run).

### Changelog

- `src/imagethemeextractor/core/recipes.py` — New `Recipe`, `save_recipe`, `load_recipe`, `default_recipe_filename`, `recipe_cli_args`, `render_recipe`, `parse_hex`.
- `src/imagethemeextractor/cli.py` — `--recipe`, `None` defaults for override detection, `_recipe_from_args`, `_effective_format`.
- `src/imagethemeextractor/ui/main_window.py` — `current_recipe`, `cli_command` via `recipe_cli_args`, `save_recipe_to`, `open_recipe`, `_finish_open_recipe`, `_unload_image`, `_locate_missing_image`, `_seed`.
- `src/imagethemeextractor/ui/widgets/results_panel.py` — `save_recipe_button`, `set_export_path_override`, `set_selected_format`.
- `tests/test_recipes.py`, `tests/test_cli_recipe.py`, `tests/test_ui_smoke.py` — Model, CLI, and GUI recipe tests.
- `README.md` — New `### Recipes` subsection.

## 2026-12-04.2 Add INTEGRATE.md guide for consuming exported themes

Author: antigravity/gemini-4
Areas: docs

### Summary

Added `INTEGRATE.md` at the repository root as a self-contained specification for projects and coding agents consuming ImageThemeExtractor themes without access to this codebase. Linked `INTEGRATE.md` from `README.md` under `Documentation` with a single-line edit to avoid merge conflicts with the parallel README audit.

### Outcomes

- Authored `INTEGRATE.md` covering all four export formats (`JSON (RGB)`, `JSON (Hex)`, `Python (RGB)`, `CSS Variables`), clipboard payload differences, all 16 semantic roles across counts 2–16, OKLCH fallback chains, shade and contrast-repair recipes, the pending `_light`/`_dark` naming convention, validation checklists, known format limitations, a copy-paste integration prompt, and reproducible CLI commands.
- Generated and verified all six CLI example outputs (`alpine_dark` at 6 colors across all four formats, plus 2-color and 16-color JSON Hex) directly against `imagethemeextractor.cli` on commit `1f41718`.
- Extracted and executed the embedded Python (`resolve_theme`, `parse_theme`) and TypeScript (`resolveTheme`, `parseTheme`, OKLab/OKLCH helpers, shade recipes) code blocks from `INTEGRATE.md` across 30 real CLI exports (counts 2–16, light and dark bias) plus a grayscale theme; Python and TypeScript outputs matched with 0 channel difference and met all contrast and invariance assertions.
- Added a one-line link to `INTEGRATE.md` under `## Documentation` in `README.md`.
- Later in the session: merged `main` after the Bias-suffix change (2026-12-04.0) and updated `INTEGRATE.md` Section 5 to describe the merged rules (`core/theme_names.py` `apply_bias_suffix`). Renumbered this entry from `2026-12-04.0` / `D-024` to `2026-12-04.2` / `D-033`, because `main` already uses `.0` / `D-024`, and the recipes PR (#5) uses `.1` / `D-027`–`D-032`.
- Verification after the merge: `QT_QPA_PLATFORM=offscreen uv run pytest` passes (145 passed); repo is green.

### Decisions

- **D-033**: Document the OKLCH fallback constants (0.04 lightness steps, `t = 0.3` borders, `+120°` hue shift, 4.5:1 AA bisection for fallback `muted`) as recommended defaults rather than format invariants, and document `_light`/`_dark` bias suffixes as new (task #3 merged during this session; Section 5 now matches `apply_bias_suffix`) — Keeps `INTEGRATE.md` accurate to `origin/main` while still giving consumers a complete, tested reference implementation.

### Changelog

- `INTEGRATE.md` — Created self-contained theme integration specification with verified CLI examples and tested Python and TypeScript reference code.
- `README.md` — Added a link to `INTEGRATE.md` under `Documentation`.
- `BuildLog.md` — Recorded this session entry.

## 2026-12-24.0 Add Ghostty Theme export format

Author: claude-code/claude-opus-5-5
Areas: core, cli, ui, tests, docs

### Summary

Added a fifth export format, `Ghostty Theme` (`--format ghostty`), that writes a Ghostty terminal theme: 16 ANSI `palette` colors plus `background`, `foreground`, `cursor-color`, `cursor-text`, `selection-background`, and `selection-foreground`.

### Outcomes

- `core/ghostty.py` maps the semantic roles onto terminal slots. The GUI format list, recipes, the CLI, and the CLI Command dialog pick up the format through `ExportFormat` and `FORMAT_KEYS`.
- Verification: `QT_QPA_PLATFORM=offscreen uv run pytest -q` passes. Rendered CLI exports of a test photo at 2, 6, and 16 colors with Light and Dark bias and checked them visually.

### Decisions

- **D-034**: Ghostty ANSI colors 1–6 reuse a palette color within 30° OKLCH hue of the slot, else are made at the slot hue. Every ANSI hue color reaches 4.5:1 against the background, and bright variants sit further from the background. Background and Text are excluded from hue matching because they already supply black, white, and the foreground. In one test export the pale pink Text color was matched as magenta before this rule.
- **D-035**: Ghostty Theme files have no extension, because Ghostty resolves `theme = <name>` to a file of that exact name in `~/.config/ghostty/themes/`. The CLI never infers the format from the destination.

### Findings

- On a 2-color palette with a saturated Light background, the 4.5:1 rule pushes ANSI 1–6 and the bright variants close to black. The output stays legible, but hue is weak. A palette with more colors or Dark bias gives better terminal themes.

### Changelog

- `src/imagethemeextractor/core/ghostty.py` — New role-to-terminal mapping and formatter.
- `src/imagethemeextractor/core/exporters.py`, `core/recipes.py` — Added `ExportFormat.GHOSTTY` and the `ghostty` format key; extensionless default filename.
- `tests/test_ghostty.py` — Output shape, role use, legibility across scenes and biases, synthesized hues, hue reuse, and file naming.
- `README.md`, `INTEGRATE.md` — Documented the format and its color choices.

## 2026-12-26.0 Slot-driven extraction and the Driver control

Author: claude-code/claude-opus-5-5
Areas: core, cli, ui, tests, docs

### Summary

Added a second extraction driver. `Balance` is the existing extraction. `Slots` fills each semantic role directly from the image. The user selects the driver with a new **Driver** row (Balance | Slots) under **Bias**. The driver travels through presets, recipes, the CLI (`--driver`), and the CLI Command dialog. The terminal slot prototype (`extract_terminal_slots`) is committed but not wired into the app.

### Outcomes

- `core/slot_extraction.py`: `extract_terminal_slots` (Ghostty slots, prototype) and `extract_ui_slots` (the 16 UI roles). `ExtractionDriver` and `ExtractionConfig.driver` in `core/models.py`. `PaletteResult.roles` holds slot roles. `core/extractor.py` `run_extraction` dispatches on the driver.
- Rendered side-by-side comparisons of the app's Example Scene for Balance and Slots on 8 photos (8 and 16 colors, Light and Dark). Slots kept the photos' tints and found accents that Balance missed (for example the insect's orange on a grey deck).
- Verification: `QT_QPA_PLATFORM=offscreen uv run pytest -q` passes (268 tests).

### Decisions

- **D-036**: The export format never changes or suggests the driver. The user chooses it explicitly. The developer expects to make Slots the default if results stay better.
- **D-037**: A slot role takes the image cluster that needs the least change to meet its constraint, then moves only lightness (chroma is capped for neutral roles). Hue stays the image's. Accent roles accept larger lightness changes in exchange for chroma.
- **D-038**: A missing terminal hue is nudged: the nearest populated image hue is rotated in OKLCH to within 5° of the slot hue, keeping its lightness and chroma, with a chroma floor at the image's 60th percentile. Inventing a color from the image's median lightness and chroma looked flatter.
- **D-039**: In Slots mode the slots define the roles. Extract clears custom roles, Auto Roles restores slot roles, and a lock pins a role's color. A Bias change does not reassign roles; the status bar asks for a new Extract.
- **D-040**: Slot `Shadow` is always darker than `Background`. Balance role assignment still uses the lightest leftover color under Dark bias.

### Findings

- K-Means splits a small vivid subject across several clusters below the 0.15% noise floor. Slot extraction keeps vivid clusters (chroma ≥ 0.08) down to 0.05%.
- In Light mode, scoring by distance from the background picked near-black colors that lost their hue. ANSI colors are now capped at 0.10 L past the 4.5:1 point.
- The Extract Results swatch cards overlap at 8 or more colors when the window is 720 px tall. This happens with or without this change.

### Changelog

- `src/imagethemeextractor/core/slot_extraction.py` — Terminal and UI slot extraction.
- `src/imagethemeextractor/core/models.py`, `core/extractor.py`, `core/presets.py`, `core/recipes.py`, `cli.py` — Driver field, `run_extraction`, persistence, and `--driver`.
- `src/imagethemeextractor/ui/main_window.py` — Driver control, slot roles, locks, bias and status handling.
- `tests/test_slot_extraction.py`, `tests/test_driver.py` — Slot behavior and driver wiring.
- `README.md` — Driver feature, CLI default, and recipe field.

## 2026-12-26.1 Add Kitty Theme export format

Author: claude-code/claude-opus-5-5
Areas: core, cli, tests, docs

### Summary

Added a sixth export format, `Kitty Theme` (`--format kitty`, or a `.conf` destination). The format writes the `.conf` theme format that `kitten themes` reads. The developer uses Kitty as their main terminal.

### Outcomes

- `core/kitty.py` reuses the Ghostty terminal mapping (`ghostty_colors`) for the 16 ANSI colors, foreground, background, cursor, and selection. The module derives Kitty's URL, border, and tab bar colors from that mapping. `kitty_colors_from_terminal` takes any mapping with that shape, so `TerminalSlots.as_ghostty_colors()` output can feed the module later.
- Checked rendered mock Kitty windows (tabs, `ls` colors, a warning, a URL, a selection, the cursor, a split border) for Light and Dark exports of an example photo.
- Verification: `QT_QPA_PLATFORM=offscreen uv run pytest -q` passes.

### Decisions

- **D-041**: Kitty's extra colors are derived from the shared terminal mapping, not chosen separately. `url_color` is ANSI blue. The active border and active tab use the cursor color. The inactive border is ANSI 8. The bell border is ANSI 3.
- **D-042**: Terminal `selection-background` must reach 1.25:1 against the background before the Surface role is used. Slot-driven Surface is a deliberately small step from Background, which made selections invisible. This rule also changes Ghostty output.
- **D-043**: On dark backgrounds, ANSI 8 is lifted until it reaches 3:1 against the background, because shells use ANSI 8 for comments and autosuggestions. The color was about 1.4:1 before. This rule also changes Ghostty output and `extract_terminal_slots`.

### Changelog

- `src/imagethemeextractor/core/kitty.py` — New Kitty mapping and formatter.
- `src/imagethemeextractor/core/ghostty.py` — `_blend_until`, `bright_black`, and the selection visibility rule.
- `src/imagethemeextractor/core/exporters.py`, `core/recipes.py`, `cli.py` — `ExportFormat.KITTY`, the `kitty` format key, and `.conf` inference.
- `src/imagethemeextractor/core/slot_extraction.py` — ANSI 8 uses `bright_black`.
- `tests/test_kitty.py` — Layout, metadata, shared mapping, UI color legibility across drivers and biases, file naming, and CLI inference.
- `README.md`, `INTEGRATE.md` — Documented the Kitty format and the Ghostty rule changes.

## 2026-12-26.2 Add the Terminal extraction driver

Author: claude-code/claude-opus-5-5
Areas: core, ui, cli, tests, docs

### Summary

Added a third extraction driver, **Terminal** (`--driver terminal`). The driver fills the 22 terminal slots directly from the image with the `extract_terminal_slots` prototype, so Ghostty and Kitty exports no longer go through the UI roles. The app shows a painted Terminal Preview for terminal palettes in place of the Example Scene.

### Outcomes

- `run_extraction` returns 22 colors in `TERMINAL_ROLES` order: Background, Foreground, ANSI 0–15, Cursor, Cursor Text, Selection Background, Selection Foreground.
- The Ghostty and Kitty formats write terminal slots without remapping. JSON, Python, and CSS write them under slot keys such as `bright_black`.
- Locks pin terminal slots by index. A locked ANSI color never moves in the distinctness pass, and its bright variant follows it unless the bright variant is locked too.
- In the app, the Terminal driver disables the color count, shows fixed (disabled) slot labels on the swatches, and disables **Auto Roles**. A change into or out of the Terminal driver drops locks, because a terminal slot and a UI swatch at the same index are unrelated.
- Recipes, presets, the CLI, and `--palette` accept 22-color terminal palettes.
- The earlier finding that swatch cards squash at 8 or more colors was a screenshot timing artifact: the cards keep their 44 px height after the layout settles.
- Verification: `QT_QPA_PLATFORM=offscreen uv run pytest -q` passes (313 tests). Checked app screenshots in Light and Dark for an example photo.

### Decisions

- **D-044**: Terminal is a separate driver, not a mode of Slots. Terminal slots are fixed positions with a fixed count, and their rules (hue targets, legibility on the background) differ from the UI-role rules.
- **D-045**: The terminal cursor is the most salient cluster with chroma of at least `MIN_SLOT_CHROMA` (chroma × √share), and falls back to all clusters only when no cluster is vivid. Before this rule, large dull regions won on size, for example a grey deck over an orange moth.

### Changelog

- `src/imagethemeextractor/core/models.py` — `ExtractionDriver.TERMINAL`, `TERMINAL_SLOT_COUNT`, `ExtractionConfig.palette_size`.
- `src/imagethemeextractor/core/theme_roles.py` — `TERMINAL_ROLES`, `ANSI_NAMES`, `is_terminal_roles`, `expected_roles`.
- `src/imagethemeextractor/core/slot_extraction.py` — `locked=` for `extract_terminal_slots`, fixed slots in `_separate`, `TerminalSlots.slot_colors`, and the vivid cursor rule.
- `src/imagethemeextractor/core/ghostty.py` — `terminal_mapping_from_slots`. `ghostty_colors` uses terminal slots as they are.
- `src/imagethemeextractor/core/extractor.py`, `core/recipes.py`, `core/presets.py`, `cli.py` — Terminal dispatch and size-aware validation.
- `src/imagethemeextractor/ui/widgets/terminal_preview.py` — New painted terminal preview.
- `src/imagethemeextractor/ui/widgets/results_panel.py`, `ui/main_window.py` — Fixed slot labels, the Terminal driver button, and the preview stack.
- `tests/test_terminal_driver.py` — Core, exports, locks, cursor, recipe, preset, CLI, and window.
- `README.md`, `INTEGRATE.md` — Documented the Terminal driver and terminal palette keys.

## 2026-12-26.3 Clear the preview when extraction settings change

Author: claude-code/claude-opus-5-5
Areas: ui, tests, docs

### Summary

When a setting that Extract depends on changes, the Example Scene or Terminal Preview now shows "Settings changed. Click Extract to update the preview." until the next Extract. Before this change, the color count and the triangle changed nothing on screen, and a Bias change in Balance mode reassigned roles on colors extracted for the old bias.

### Outcomes

- The window records the inputs of each extraction: palette size, weights, seed, bias, driver, Exclude Background, and excluded colors. `MainWindow.preview_is_stale()` compares those inputs with the current settings. Changing a setting back restores the preview.
- The swatches stay visible, because they hold the locks for the next extraction. Modifiers and role swaps still update the preview immediately.
- Saved palettes from presets and recipes (no source image) are never stale.
- Fixed: a saved 22-color terminal palette opened from a preset or a recipe was given UI roles. Such palettes now keep their terminal slots.
- Verification: `QT_QPA_PLATFORM=offscreen uv run pytest -q` passes (321 tests).

### Decisions

- **D-046**: A stale preview is cleared, not dimmed. The swatches are kept. Clearing makes the stale state clear to see, and the swatches must stay because locks live on them.

### Changelog

- `src/imagethemeextractor/ui/main_window.py` — `_extraction_inputs`, `preview_is_stale`, `_on_extraction_input_changed`, and terminal roles for saved palettes.
- `src/imagethemeextractor/ui/widgets/example_scene.py`, `ui/widgets/terminal_preview.py` — `clear(message)`.
- `tests/test_stale_preview.py` — Each setting clears and restores the preview, modifiers and roles do not clear it, the Terminal Preview clears too, and saved palettes are never stale.
- `README.md` — Documented the stale preview.

## 2026-12-26.4 Add Neovim Colorscheme export format

Author: claude-code/claude-opus-5-5
Areas: core, cli, tests, docs

### Summary

Added a seventh export format, `Neovim Colorscheme` (`--format nvim`, or a `.lua` destination). The format writes a Lua colorscheme for `~/.config/nvim/colors/`. The scheme covers the editor UI, syntax, Tree-sitter, diagnostics, diffs, git signs, LSP references, and the built-in terminal colors.

### Outcomes

- `core/nvim.py` builds the scheme on the terminal mapping, so the scheme works with every driver. Terminal-driver palettes are used as they are.
- The output defines a named color table `c` and a `groups` table, so users can edit one color and change it everywhere.
- The default file name is a slug of the theme name (`moth-on-deck.lua`) that matches `vim.g.colors_name`, because `:colorscheme` looks the scheme up by file name.
- Loaded the exported schemes in headless Neovim 0.12 and checked `colors_name`, `background`, highlight values, and terminal colors. A test does this when `nvim` is installed. Checked rendered mock editor windows for the Terminal, Slots, and Balance drivers in Light and Dark.
- Verification: `QT_QPA_PLATFORM=offscreen uv run pytest -q` passes.

### Decisions

- **D-047**: Neovim syntax colors come from the ANSI colors of the terminal mapping, not from the UI roles. The terminal mapping already guarantees hue spread and 4.5:1 legibility, and the editor then matches the terminal theme from the same image. Editor surfaces are tints of the background, reduced until the foreground keeps 4.5:1.
- **D-048**: Comments are the foreground faded to 3:1 against the background, not ANSI 8. On light themes ANSI 8 is nearly as dark as the foreground, so it does not read as dim.

### Changelog

- `src/imagethemeextractor/core/nvim.py` — New Neovim palette, highlight groups, and Lua formatter.
- `src/imagethemeextractor/core/exporters.py`, `core/recipes.py`, `cli.py` — `ExportFormat.NVIM`, the `nvim` format key, `.lua` inference, and the slug file name.
- `tests/test_nvim.py` — Layout, group and color references, legibility across drivers and biases, verbatim terminal slots, naming, CLI inference, and loading in Neovim.
- `README.md`, `INTEGRATE.md` — Documented the Neovim format.

## 2026-12-27.0 Add Halloy Theme export format

Author: claude-code/claude-opus-5-5
Areas: core, cli, tests, docs

### Summary

Added an eighth export format, `Halloy Theme` (`--format halloy`, or a `.toml` destination). The format writes a TOML theme for the Halloy IRC client. The keys come from Halloy's custom theme guide (`docs/guides/custom-themes.md` in squidowl/halloy). The halloy.chat page returned 404, so the docs were read from the repository.

### Outcomes

- `core/halloy.py` builds on `nvim.nvim_palette`, so a Halloy theme matches the terminal and Neovim themes made from the same image, and the theme works with every driver.
- Every documented key in `[general]`, `[text]`, `[buffer]`, both button tables, and `[formatting]` is set, so no key falls back to transparent. Server messages set `default`, `fail`, and `warn`.
- The default file name is the hyphenated slug used for Neovim, because Halloy also selects themes by file name.
- Parsed the output with `tomllib` and checked it against the documented schema. Checked rendered mock chat windows for the Terminal, Slots, and Balance drivers in Light and Dark. Halloy has no headless mode, so the theme was not loaded in the app.
- Verification: `QT_QPA_PLATFORM=offscreen uv run pytest -q` passes.

### Decisions

- **D-049**: Halloy reuses the Neovim derived palette, not the UI roles. One derivation keeps the terminal, editor, and chat themes from an image consistent, and that derivation already guarantees 4.5:1 text on every surface.

### Changelog

- `src/imagethemeextractor/core/halloy.py` — New Halloy mapping and TOML formatter.
- `src/imagethemeextractor/core/exporters.py`, `core/recipes.py`, `cli.py` — `ExportFormat.HALLOY`, the `halloy` format key, `.toml` inference, and the slug file name.
- `tests/test_halloy.py` — Schema conformance, legibility across drivers and biases, naming, and CLI inference.
- `README.md`, `INTEGRATE.md` — Documented the Halloy format.
