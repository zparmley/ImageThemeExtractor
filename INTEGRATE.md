# Integrating ImageThemeExtractor Themes

This guide is a self-contained specification for consuming color themes exported by **ImageThemeExtractor** in another project. An exported theme is a single named object mapping semantic UI role keys (such as `background`, `text`, `accent`) to 8-bit sRGB colors. Every valid theme contains between 2 and 16 roles—always the first *N* roles of a fixed 16-role list—so `background` and `text` are always present. Exported colors are final (all perceptual adjustments are applied before export).

**Minimum consumer summary:**

1. Parse the exported file or clipboard text: JSON (`json-rgb` or `json-hex`), a Python dict literal (`ast.literal_eval`), or CSS custom properties (`--color-*`).
2. Extract the theme name and the inner role-to-color map, normalizing every color to an 8-bit RGB triple `(r, g, b)` with integers `0..255`.
3. Validate that `background` and `text` are present and that every known role has a valid RGB value; ignore unknown keys.
4. Always look up colors by semantic role key—never by position, key order, or color count.
5. Fill any roles missing from smaller exports (counts 2–15) using the OKLCH fallback rules in [Section 3](#3-role-fallbacks).
6. Derive interaction states (`hover`, `pressed`, `disabled`, tints, shades) and on-color text in OKLCH using [Section 4](#4-deriving-extra-shades).
7. Pair `_light` and `_dark` variants (or classify unsuffixed themes by Background lightness) using [Section 5](#5-light-and-dark-variants).

## Contents

- [1. Output formats](#1-output-formats)
- [2. Theme components at each size](#2-theme-components-at-each-size)
- [3. Role fallbacks](#3-role-fallbacks)
- [4. Deriving extra shades](#4-deriving-extra-shades)
- [5. Light and dark variants](#5-light-and-dark-variants)
- [6. Validation checklist](#6-validation-checklist)
- [7. Known limitations](#7-known-limitations)
- [8. Copy-paste prompt](#8-copy-paste-prompt)
- [9. Appendix: how the examples were made](#9-appendix-how-the-examples-were-made)

---

## 1. Output formats

ImageThemeExtractor exports themes in eight formats. Four of them carry the semantic roles directly. `Ghostty Theme` and `Kitty Theme` map them onto a terminal theme. `Neovim Colorscheme` and `Halloy Theme` build an editor theme and a chat-client theme on that terminal theme (see 1.9, 1.10, 1.12, and 1.13). The examples below are real, unmodified 6-color exports (`--colors 6 --bias dark --theme-name alpine_dark`) of the same palette.

| Format (GUI label) | CLI `--format` | File extension | Value representation |
| --- | --- | --- | --- |
| `JSON (RGB)` | `json-rgb` | `.json` | 3-element integer array `[r, g, b]` (`0..255`) |
| `JSON (Hex)` | `json-hex` | `.json` | Uppercase 6-digit hex string `"#RRGGBB"` |
| `Python (RGB)` | `python` | `.py` | 3-element integer tuple `(r, g, b)` (`0..255`) |
| `CSS Variables` | `css` | `.css` | Uppercase 6-digit hex `#RRGGBB` in `:root` |
| `Ghostty Theme` | `ghostty` | none | Lowercase 6-digit hex `#rrggbb` in Ghostty `key = value` lines |
| `Kitty Theme` | `kitty` | `.conf` | Lowercase 6-digit hex `#rrggbb` in Kitty `key value` lines |
| `Neovim Colorscheme` | `nvim` | `.lua` | Lowercase 6-digit hex `"#rrggbb"` strings in a Lua table |
| `Halloy Theme` | `halloy` | `.toml` | Lowercase 6-digit hex `"#rrggbb"` strings in TOML tables |

### 1.1 JSON (RGB)

A JSON object with one top-level key (the theme name) whose value is an object mapping role keys to `[r, g, b]` arrays. Formatted with 2-space indentation (`json.dumps(..., indent=2)`), so array elements appear on separate lines.

```json
{
  "alpine_dark": {
    "background": [
      35,
      39,
      44
    ],
    "text": [
      213,
      220,
      230
    ],
    "accent": [
      74,
      111,
      55
    ],
    "surface": [
      39,
      68,
      39
    ],
    "accent_2": [
      96,
      119,
      130
    ],
    "muted": [
      65,
      89,
      98
    ]
  }
}
```

### 1.2 JSON (Hex)

Same wrapper structure as JSON (RGB), with uppercase `#RRGGBB` string values. Consumers should accept both uppercase and lowercase hex digits (`^#[0-9A-Fa-f]{6}$`).

```json
{
  "alpine_dark": {
    "background": "#23272C",
    "text": "#D5DCE6",
    "accent": "#4A6F37",
    "surface": "#274427",
    "accent_2": "#607782",
    "muted": "#415962"
  }
}
```

### 1.3 Python (RGB)

A bare Python dictionary literal expression (no variable assignment), 4-space indented, with JSON-quoted string keys, `(r, g, b)` tuples, and trailing commas. An empty palette produces `{"<name>": {}}`.

```python
{
    "alpine_dark": {
        "background": (35, 39, 44),
        "text": (213, 220, 230),
        "accent": (74, 111, 55),
        "surface": (39, 68, 39),
        "accent_2": (96, 119, 130),
        "muted": (65, 89, 98),
    },
}
```

**Safe loading:** Parse Python exports with `ast.literal_eval()`. Never execute them with `exec()`, `eval()`, or `import`.

### 1.4 CSS Variables

A leading comment holding the theme name, followed by a `:root` block with `--color-<slug>: #RRGGBB;` declarations indented by 2 spaces. If the theme name contains `*/`, the exporter rewrites it to `* /` so it cannot terminate the comment early.

```css
/* alpine_dark */
:root {
  --color-background: #23272C;
  --color-text: #D5DCE6;
  --color-accent: #4A6F37;
  --color-surface: #274427;
  --color-accent-2: #607782;
  --color-muted: #415962;
}
```

**Safe loading:** Match declarations line-by-line with the multiline regular expression:

```regex
^\s*(--color-[a-z0-9-]+)\s*:\s*(#[0-9A-Fa-f]{6})\s*;
```

Convert a CSS variable name to the canonical dict key by stripping the `--color-` prefix and replacing `-` with `_` (for example, `--color-accent-2` → `accent_2`).

### 1.5 Theme-name wrapper and defaults

- For JSON and Python, the outer object always has **exactly one key**: the theme name.
- If the theme name is empty or whitespace-only, the exporter uses `"theme"`.
- In CSS exports, the theme name exists only inside the leading `/* <name> */` comment. If a consumer parses CSS without a comment, default the name to `"theme"`.
- Entries are emitted in canonical role order (Section 2), with ties broken by original swatch index. Consumers should still ignore key order when loading.

### 1.6 Key naming and CSS variable naming

Semantic role display names are converted to keys and CSS variables as follows:

- **Dictionary key:** strip whitespace, lowercase, replace any run of characters outside `[a-z0-9]` with `_`, then strip leading/trailing `_` (for example, `Accent 2` → `accent_2`).
- **CSS variable:** same normalization using `-` instead of `_`, prefixed with `--color-` (for example, `Accent 2` → `--color-accent-2`).

| # | Role name | Dict key | CSS variable |
| --- | --- | --- | --- |
| 1 | Background | `background` | `--color-background` |
| 2 | Text | `text` | `--color-text` |
| 3 | Accent | `accent` | `--color-accent` |
| 4 | Surface | `surface` | `--color-surface` |
| 5 | Accent 2 | `accent_2` | `--color-accent-2` |
| 6 | Muted | `muted` | `--color-muted` |
| 7 | Border | `border` | `--color-border` |
| 8 | Highlight | `highlight` | `--color-highlight` |
| 9 | Accent 3 | `accent_3` | `--color-accent-3` |
| 10 | Surface 2 | `surface_2` | `--color-surface-2` |
| 11 | Divider | `divider` | `--color-divider` |
| 12 | Shadow | `shadow` | `--color-shadow` |
| 13 | Accent 4 | `accent_4` | `--color-accent-4` |
| 14 | Surface 3 | `surface_3` | `--color-surface-3` |
| 15 | Muted 2 | `muted_2` | `--color-muted-2` |
| 16 | Border 2 | `border_2` | `--color-border-2` |

### 1.7 Duplicate names and positional fallback keys

The exporter includes two defensive naming rules:

- **Duplicate keys:** If two roles normalize to the same key, a numeric suffix starting at `2` is appended using `_` for dict keys (`accent_2`, `accent_3`, …) and `-` for CSS variables (`--color-accent-2`, `--color-accent-3`, …) until unique.
- **No roles provided:** If the exporter is called programmatically without semantic roles, it emits positional keys `color_1`, `color_2`, … (and `--color-1`, `--color-2`, … in CSS).

Neither case occurs in standard GUI or CLI exports, which always assign a 1-to-1 permutation of active roles. Consumers should still tolerate them defensively by ignoring unknown keys.

### 1.8 File extensions, default filenames, and clipboard payload

- **Extensions:** `.json` for both JSON formats, `.py` for Python (RGB), `.css` for CSS Variables, no extension for Ghostty Theme (Ghostty looks themes up by bare file name), `.conf` for Kitty Theme, `.lua` for Neovim Colorscheme, and `.toml` for Halloy Theme. The Neovim and Halloy default file name is the theme name in lowercase, with runs of other characters replaced by `-` (for example `moth-on-deck.lua`), because both apps look the theme up by file name.
- **CLI format inference:** When `--format` is omitted on the CLI, `.css` selects CSS Variables, `.py` selects Python (RGB), `.conf` selects Kitty Theme, `.lua` selects Neovim Colorscheme, `.toml` selects Halloy Theme, and any other extension (including `.json`) defaults to JSON (RGB). Ghostty Theme is never inferred; pass `--format ghostty`.
- **Default save filename (GUI):** Takes the theme name (or `"theme"` if blank), replaces runs of `<>:"/\|?*` and ASCII control characters (`0x00`–`0x1F`) with `_`, strips leading/trailing spaces and dots, falls back to `"theme"` if empty, and appends the extension unless the name already ends with it (case-insensitive).
- **File vs. clipboard:** Saved files (GUI **Export** and CLI) end with a trailing newline (`\n`). The GUI **Copy** button places the exact same formatted text on the clipboard **without** a trailing newline. (Clicking an individual swatch card copies only its `#RRGGBB` hex code, not a theme.)

### 1.9 Ghostty Theme

A [Ghostty](https://ghostty.org) theme file: an optional `# <theme name>` comment, then `palette = N=#rrggbb` for ANSI colors 0–15, then `background`, `foreground`, `cursor-color`, `cursor-text`, `selection-background`, and `selection-foreground`. It does not contain role names. The colors are chosen as follows (`core/ghostty.py`):

- `background` and `foreground` are the Background and Text roles.
- ANSI 0/8 (black) and 7/15 (white) blend the darker and lighter of those two toward each other in OKLab, so they keep the theme's tint. On a dark background ANSI 8 is lifted further until it reaches 3:1, because shells use it for comments and autosuggestions.
- ANSI 1–6 (red, green, yellow, blue, magenta, cyan) reuse a palette color whose OKLCH hue is within 30° of the slot's hue (25°, 145°, 95°, 260°, 330°, 200°), ignoring Background, Text, and near-greys. Otherwise the color is made at the slot's hue with the palette's median chroma. Each is then darkened or lightened until it reaches 4.5:1 contrast with the background. Bright variants (9–14) move 0.08 OKLCH lightness further from the background, with 10% more chroma.
- `cursor-color` is the Accent role adjusted to at least 3:1 against the background (Text if there is no Accent). `cursor-text` is whichever of background and foreground contrasts more with it.
- `selection-background` is the Surface role when it reaches 1.25:1 against the background and Text keeps 4.5:1 on it, otherwise a 22% blend from background toward foreground. `selection-foreground` is the foreground.

These rules apply to palettes with UI roles. A palette from the Terminal driver already holds the 22 terminal slots (see 1.11) and is written as it is.

### 1.10 Kitty Theme

A [Kitty](https://sw.kovidgoyal.net/kitty/) theme file in the format `kitten themes` reads: `# vim:ft=kitty`, an optional `## name: <theme name>` line, `## blurb: Generated by ImageThemeExtractor` (the blurb is always the last metadata line), a blank line, the UI colors, a blank line, then `color0`–`color15`. Each setting is `key #rrggbb`, padded to align. It does not contain role names. Without a theme name, Kitty names the theme from the file name.

The 16 ANSI colors, `foreground`, `background`, `cursor`, `cursor_text_color`, and the selection colors are the same as the Ghostty mapping (1.9). Kitty's other colors are derived from them (`core/kitty.py`):

- `url_color` is ANSI blue (`color4`).
- `active_border_color` and `active_tab_background` are the cursor color; `active_tab_foreground` is `cursor_text_color`. `inactive_border_color` is `color8`; `bell_border_color` is `color3`.
- `tab_bar_background` is the background 0.04 OKLCH lightness darker, or, when that is not visibly different (below 1.08:1), blended toward the foreground instead.
- `inactive_tab_background` is the tab bar blended toward the foreground until 1.2:1 against it. `inactive_tab_foreground` is the foreground blended 30% toward the background, backed off until it keeps 4.5:1 on the inactive tab.

### 1.11 Terminal palettes

The Terminal driver (`--driver terminal`) always produces 22 colors, one per terminal slot, in this order: `background`, `foreground`, `black`, `red`, `green`, `yellow`, `blue`, `magenta`, `cyan`, `white`, `bright_black` … `bright_white`, `cursor`, `cursor_text`, `selection_background`, `selection_foreground`. The JSON, Python, and CSS formats use these keys in place of role keys, with the usual naming rules (1.6), for example `--color-bright-black`. The Ghostty and Kitty formats use the slots directly. A palette has terminal slots when its keys are exactly these 22.


### 1.12 Neovim Colorscheme

A Lua colorscheme for `~/.config/nvim/colors/<name>.lua`. `<name>` is the theme name in lowercase with hyphens (`imagetheme` if empty). The file runs `highlight clear`, sets `vim.o.background` (`light` when the background is lighter than the foreground) and `vim.g.colors_name`, defines a table `c` of named colors, sets each highlight group from a `groups` table with `nvim_set_hl`, and sets `terminal_color_0`–`terminal_color_15`. Edit the `c` table to adjust a color everywhere it is used.

The colors come from the terminal mapping (1.9, or the slots themselves for a Terminal-driver palette, 1.11). Derived colors are in `core/nvim.py`:

- Syntax uses the ANSI colors, which are 4.5:1 on the background. Keywords and statements are magenta, functions blue, strings green, types yellow, constants and numbers cyan, preprocessor and includes bright magenta, and special characters bright cyan. Operators and delimiters are the foreground 25% toward the background, if that keeps 4.5:1.
- `comment` is the background blended toward the foreground until 3:1 (italic). Line numbers stop at 2.2:1, borders at 1.6:1, and whitespace markers at 1.45:1.
- Floats, menus, the status line, the cursor line, search, matching brackets, and diff lines use the background tinted toward the foreground or an ANSI color. The tint is reduced until the foreground keeps 4.5:1 on it. Diagnostic virtual text uses its own color on a 10% tint of that color.
- Diagnostics: error red, warning yellow, info blue, hint cyan, ok green. Git signs and the `Added`/`Changed`/`Removed` groups use green, blue, and red.
- The cursor, the current line number, the selected tab, and `IncSearch` use the cursor color.
- Tree-sitter groups link to these groups through Neovim's defaults. The scheme also sets the groups that Neovim colors itself, such as `@variable`.


### 1.13 Halloy Theme

A theme for the [Halloy](https://halloy.chat) IRC client: three `#` comment lines (the theme name, a generator line, and install instructions), then the TOML tables `[general]`, `[text]`, `[buffer]`, `[buffer.server_messages]`, `[buttons.primary]`, `[buttons.secondary]`, and `[formatting]`. Every value is a `"#rrggbb"` string, except `buffer.action`, which is `{ color = "#rrggbb", font_style = "italic" }`. Halloy loads `themes/<name>.toml` from its config folder when `config.toml` sets `theme = "<name>"` as a root key, before any section.

The colors come from the same derived palette as the Neovim scheme (1.12, `core/halloy.py`):

- The sidebar (`general.background`, primary buttons, the title bar, and the input) is the surface tint. The chat buffer is the background. Selected items use the selection color. The focus border and the unread indicator use the cursor color.
- `text.primary` is the foreground. `text.secondary` and `buffer.topic` are the background blended toward the foreground until 4.6:1. Success, error, warning, info, debug, and tertiary are green, red, yellow, cyan, blue, and magenta.
- Nicknames are cyan, URLs blue, actions green italic, and code bright cyan. Timestamps, offline nicknames, rule text, and server messages use the 3:1 comment color, except failures (red) and warnings (yellow).
- Mentions (`buffer.highlight`) use the yellow-tinted search background.
- The 16 IRC formatting colors map onto the ANSI colors. Orange and brown blend red toward yellow, and fall back to yellow or red if the blend drops below 4.5:1.

---

## 2. Theme components at each size

### 2.1 The 16 semantic roles

Roles are ordered from most essential (`Background`, `Text`) to fine-grained hierarchy (`Muted 2`, `Border 2`). A palette of *N* colors (`2 ≤ N ≤ 16`) always uses the first *N* roles in this list.

| # | Role | Dict key | CSS variable | How the extractor picks it | Intended UI use |
| --- | --- | --- | --- | --- | --- |
| 1 | Background | `background` | `--color-background` | High max contrast against other swatches, low chroma; Light/Dark bias steers it light or dark | Page / app canvas |
| 2 | Text | `text` | `--color-text` | Highest WCAG contrast against Background | Headlines and body copy |
| 3 | Accent | `accent` | `--color-accent` | High chroma plus readable contrast against Background | Primary button fill (use on-color text for label) |
| 4 | Surface | `surface` | `--color-surface` | Lightness closest to Background, low chroma | Elevated card / panel fill (falls back to Background below 4 colors) |
| 5 | Accent 2 | `accent_2` | `--color-accent-2` | Furthest perceptually from Accent in OKLab, plus chroma bonus | Secondary badge or pill |
| 6 | Muted | `muted` | `--color-muted` | WCAG contrast vs. Background closest to 3.5:1 | Secondary metadata and timestamps |
| 7 | Border | `border` | `--color-border` | Lightness closest to the midpoint of Surface and Text | Card border; also acts as divider for 7–10 colors |
| 8 | Highlight | `highlight` | `--color-highlight` | High chroma and luminous | Highlight chip or callout tag |
| 9 | Accent 3 | `accent_3` | `--color-accent-3` | High chroma, perceptually distant from Accent and Accent 2 | Tertiary accent chip / tag |
| 10 | Surface 2 | `surface_2` | `--color-surface-2` | Lightness close to Background, low chroma | Nested inner panel inside a Surface card |
| 11 | Divider | `divider` | `--color-divider` | WCAG contrast vs. Surface near 1.5:1, low chroma | Subtle 1 px horizontal rules |
| 12 | Shadow | `shadow` | `--color-shadow` | Dark on light backgrounds; **light (glow) on dark backgrounds**, low chroma | Card drop shadow / edge glow |
| 13 | Accent 4 | `accent_4` | `--color-accent-4` | High chroma, perceptually distant from Accent and Accent 2 | Quaternary accent chip / tag |
| 14 | Surface 3 | `surface_3` | `--color-surface-3` | Lightness close to Background, low chroma (similar to Surface 2) | Small nested tile inside an inner panel (use on-color text for label) |
| 15 | Muted 2 | `muted_2` | `--color-muted-2` | Contrast vs. Background near `clamp(0.75 × contrast(Muted, Background), 1.3, 2.4)`, not exceeding Muted | Subtle caption inside nested panels |
| 16 | Border 2 | `border_2` | `--color-border-2` | Lightness near Surface/Text midpoint, low chroma | Border on nested panels and inner tiles |

**Dark vs. light background:** The extractor treats a theme as having a dark background when Dark bias is active, or when Bias is Off and Background OKLCH lightness `L < 0.5`. On dark backgrounds, `shadow` prefers high lightness (a soft glow rather than a dark drop shadow).

### 2.2 Roles present at each count (2–16)

A theme with *N* colors contains exactly the first *N* roles:

| Count | Role added | Role keys present |
| --- | --- | --- |
| 2 | Background, Text | `background`, `text` |
| 3 | Accent | `background`, `text`, `accent` |
| 4 | Surface | `background`, `text`, `accent`, `surface` |
| 5 | Accent 2 | `background`, `text`, `accent`, `surface`, `accent_2` |
| 6 | Muted | `background`, `text`, `accent`, `surface`, `accent_2`, `muted` |
| 7 | Border | `background`, `text`, `accent`, `surface`, `accent_2`, `muted`, `border` |
| 8 | Highlight | `background`, `text`, `accent`, `surface`, `accent_2`, `muted`, `border`, `highlight` |
| 9 | Accent 3 | `background`, `text`, `accent`, `surface`, `accent_2`, `muted`, `border`, `highlight`, `accent_3` |
| 10 | Surface 2 | `background`, `text`, `accent`, `surface`, `accent_2`, `muted`, `border`, `highlight`, `accent_3`, `surface_2` |
| 11 | Divider | `background`, `text`, `accent`, `surface`, `accent_2`, `muted`, `border`, `highlight`, `accent_3`, `surface_2`, `divider` |
| 12 | Shadow | `background`, `text`, `accent`, `surface`, `accent_2`, `muted`, `border`, `highlight`, `accent_3`, `surface_2`, `divider`, `shadow` |
| 13 | Accent 4 | `background`, `text`, `accent`, `surface`, `accent_2`, `muted`, `border`, `highlight`, `accent_3`, `surface_2`, `divider`, `shadow`, `accent_4` |
| 14 | Surface 3 | `background`, `text`, `accent`, `surface`, `accent_2`, `muted`, `border`, `highlight`, `accent_3`, `surface_2`, `divider`, `shadow`, `accent_4`, `surface_3` |
| 15 | Muted 2 | `background`, `text`, `accent`, `surface`, `accent_2`, `muted`, `border`, `highlight`, `accent_3`, `surface_2`, `divider`, `shadow`, `accent_4`, `surface_3`, `muted_2` |
| 16 | Border 2 | `background`, `text`, `accent`, `surface`, `accent_2`, `muted`, `border`, `highlight`, `accent_3`, `surface_2`, `divider`, `shadow`, `accent_4`, `surface_3`, `muted_2`, `border_2` |

#### Minimum (2-color) and maximum (16-color) examples

Real JSON (Hex) exports from the same image (`--bias dark --theme-name alpine_dark`):

```json
{
  "alpine_dark": {
    "background": "#435A65",
    "text": "#D6DEE7"
  }
}
```

```json
{
  "alpine_dark": {
    "background": "#16192C",
    "text": "#DBEC34",
    "accent": "#D5DFE5",
    "surface": "#24282C",
    "accent_2": "#143115",
    "muted": "#59727A",
    "border": "#647E85",
    "highlight": "#4C7338",
    "accent_3": "#3E6131",
    "surface_2": "#203C21",
    "divider": "#3F5561",
    "shadow": "#B7C3C7",
    "accent_4": "#4F6771",
    "surface_3": "#2F4E2A",
    "muted_2": "#465D69",
    "border_2": "#96A5A2"
  }
}
```

Notice `shadow` (`#B7C3C7`) in the 16-color dark export: because the background is dark, the extractor chose a light glow color.

### 2.3 Always go by key, never by position

Roles are a semantic assignment, not an ordered palette list. Users can swap any two roles manually in the GUI or override them via CLI `--roles`. Therefore:

- Look up colors by key (`roles["accent"]`), never by array index or key order.
- Do not assume an exported role strictly satisfies the automatic picker's contrast or lightness targets; if your UI requires WCAG contrast for `text` or `muted`, check and repair it ([Section 4.3](#43-contrast-repair-wcag-21)).

---

## 3. Role fallbacks

A consumer built for up to 16 roles will routinely receive smaller themes (for example, 2, 4, or 6 colors). To complete any partial theme into a full 16-role palette, resolve missing roles in canonical order (`background` → `border_2`) so later roles can derive from earlier resolved roles.

The numeric constants below (`0.04` lightness steps, `t = 0.3` borders, `+120°` hue shift, etc.) are **recommended defaults** that produce harmonious results across light and dark themes; consumers may tune them for their design system.

### Notation

- **OKLCH `(L, C, H)`:** lightness `L ∈ [0, 1]`, chroma `C ≥ 0`, hue `H ∈ [0°, 360°)`. *(Note: ImageThemeExtractor uses radians internally; this guide uses degrees for readability.)*
- **`mix(a, b, t)`:** linear interpolation in **OKLab** from color `a` (`t = 0`) to color `b` (`t = 1`).
- **`is_dark`:** `L(background) < 0.5`.
- **`dir`:** `+1` if `is_dark`, else `-1` (moves lightness away from Background, toward Text).
- **Gamut mapping:** every derived OKLCH/OKLab color is mapped into sRGB by bisecting chroma `C` down at fixed `L` and `H` until all linear RGB channels are within `[0, 1]`, then rounded to 8-bit sRGB `[0..255]`.

### Fallback chain per role

1. **`background`, `text`** — Required. Do not fabricate fallbacks; reject the theme if either is missing.
2. **`accent`** — Take whichever of `background` or `text` has higher chroma `C`.
   - If `C ≥ 0.04`: start with `OKLCH(L = 0.72 if is_dark else 0.62, C = max(C, 0.12), H)`.
   - Otherwise (grayscale theme): start with `text`.
   - Run contrast repair ([Section 4.3](#43-contrast-repair-wcag-21)) against `background` to reach at least **3:1**.
3. **`surface`** — `background` with `L + dir × 0.04`, `C × 0.8`, same `H`.
4. **`accent_2`** — Take `accent` in OKLCH `(L, C, H)`.
   - If `C ≥ 0.04`: `OKLCH(L, C, (H + 120°) mod 360°)`.
   - Otherwise (gray accent): `mix(accent, background, 0.35)`.
5. **`muted`** — `mix(text, background, t)` where `t` is the largest value in `[0, 0.6]` that keeps WCAG contrast against `background` `≥ 4.5:1` (found by bisection). *(The extractor targets ~3.5:1 when choosing from extracted swatches, but a synthesized fallback used for secondary text should meet WCAG AA.)*
6. **`border`** — `mix(surface, text, 0.3)`.
7. **`highlight`** — Take `accent` in OKLCH `(L, C, H)`: `OKLCH(L + (0.85 − L) × 0.5, C × 1.1, H)`.
8. **`accent_3`** — "Next accent" rule over `[accent, accent_2]`: collect the hues of all chromatic accents (`C ≥ 0.04`), find the largest angular gap on the 360° hue circle, and pick its midpoint with `L` and `C` equal to the mean of the present accents. If all accents are gray, use `mix(accent, background, 0.5)`.
9. **`surface_2`** — `surface` with `L + dir × 0.04`, same `C` and `H`.
10. **`divider`** — `mix(surface, text, t)` with `t ∈ [0, 1]` chosen by bisection so WCAG contrast against `surface` is `≈ 1.5:1`. *(Reusing `border` is acceptable in simple UIs, but bisecting matches the extractor's subtle rule behavior.)*
11. **`shadow`** — On a light background: `OKLCH(0.25, min(C_bg, 0.03), H_bg)`. On a dark background: `OKLCH(0.90, min(C_bg, 0.03), H_bg)` (matching the extractor's light glow preference). Consumers typically apply `shadow` at low opacity (`0.2`–`0.35`); using a dark shadow on dark themes instead is a valid UI design choice, not a format violation.
12. **`accent_4`** — Same "next accent" rule over `[accent, accent_2, accent_3]`. If all accents are gray, use `mix(accent, background, 0.65)`.
13. **`surface_3`** — `surface_2` with `L + dir × 0.04`, same `C` and `H`.
14. **`muted_2`** — `mix(muted, background, t)` with `t ∈ [0, 1]` chosen by bisection so WCAG contrast against `background` is `≈ clamp(0.75 × contrast(muted, background), 1.3, 2.4)`. *Note: `muted_2` is intended for subtle decorative captions and does **not** meet WCAG AA for body text.*
15. **`border_2`** — `mix(surface_2, text, 0.3)`.

### Reference implementation (Python, standard library only)

Takes a dict of normalized `(r, g, b)` integer tuples and returns all 16 roles. Uses Björn Ottosson's OKLab matrices matching ImageThemeExtractor.

```python
import math

RGB = tuple[int, int, int]
ROLE_KEYS = (
    "background", "text", "accent", "surface", "accent_2", "muted", "border", "highlight",
    "accent_3", "surface_2", "divider", "shadow", "accent_4", "surface_3", "muted_2", "border_2",
)

def _srgb_to_lin(u: float) -> float:
    return u / 12.92 if u <= 0.04045 else ((u + 0.055) / 1.055) ** 2.4
def _lin_to_srgb(c: float) -> float:
    c = max(0.0, min(1.0, c))
    return 12.92 * c if c <= 0.0031308 else 1.055 * (c ** (1.0 / 2.4)) - 0.055
def srgb_to_oklab(rgb: RGB) -> tuple[float, float, float]:
    r, g, b = (_srgb_to_lin(v / 255.0) for v in rgb)
    l = math.cbrt(max(0.0, 0.4122214708 * r + 0.5363325363 * g + 0.0514459929 * b))
    m = math.cbrt(max(0.0, 0.2119034982 * r + 0.6806995451 * g + 0.1073969566 * b))
    s = math.cbrt(max(0.0, 0.0883024619 * r + 0.2817188376 * g + 0.6299787005 * b))
    return (0.2104542553 * l + 0.7936177850 * m - 0.0040720468 * s,
            1.9779984951 * l - 2.4285922050 * m + 0.4505937099 * s,
            0.0259040371 * l + 0.7827717662 * m - 0.8086757660 * s)
def _oklab_to_lin(L: float, a: float, b: float) -> tuple[float, float, float]:
    l = (L + 0.3963377774 * a + 0.2158037573 * b) ** 3
    m = (L - 0.1055613458 * a - 0.0638541728 * b) ** 3
    s = (L - 0.0894841775 * a - 1.2914855480 * b) ** 3
    return (4.0767416621 * l - 3.3077115913 * m + 0.2309699292 * s,
            -1.2684380046 * l + 2.6097574011 * m - 0.3413193965 * s,
            -0.0041960863 * l - 0.7034186147 * m + 1.7076147010 * s)
def srgb_to_oklch(rgb: RGB) -> tuple[float, float, float]:
    L, a, b = srgb_to_oklab(rgb)
    return (L, math.hypot(a, b), math.degrees(math.atan2(b, a)) % 360.0)
def oklch_to_srgb(L: float, C: float, H_deg: float) -> RGB:
    L, C = max(0.0, min(1.0, L)), max(0.0, C)
    if L <= 1e-5: return (0, 0, 0)
    if L >= 1.0 - 1e-5: return (255, 255, 255)
    cos_h, sin_h = math.cos(math.radians(H_deg)), math.sin(math.radians(H_deg))
    lin = _oklab_to_lin(L, C * cos_h, C * sin_h)
    if not all(-1e-6 <= c <= 1.0 + 1e-6 for c in lin):
        lo, hi = 0.0, C
        for _ in range(14):
            mid = 0.5 * (lo + hi)
            if all(-1e-6 <= c <= 1.0 + 1e-6 for c in _oklab_to_lin(L, mid * cos_h, mid * sin_h)): lo = mid
            else: hi = mid
        lin = _oklab_to_lin(L, lo * cos_h, lo * sin_h)
    return tuple(max(0, min(255, round(_lin_to_srgb(c) * 255.0))) for c in lin)
def mix_oklab(c1: RGB, c2: RGB, t: float) -> RGB:
    L1, a1, b1 = srgb_to_oklab(c1)
    L2, a2, b2 = srgb_to_oklab(c2)
    L, a, b = L1 + (L2 - L1) * t, a1 + (a2 - a1) * t, b1 + (b2 - b1) * t
    return oklch_to_srgb(L, math.hypot(a, b), math.degrees(math.atan2(b, a)) % 360.0)
def contrast_ratio(c1: RGB, c2: RGB) -> float:
    lum = lambda c: 0.2126 * _srgb_to_lin(c[0] / 255) + 0.7152 * _srgb_to_lin(c[1] / 255) + 0.0722 * _srgb_to_lin(c[2] / 255)
    l1, l2 = lum(c1), lum(c2)
    return (max(l1, l2) + 0.05) / (min(l1, l2) + 0.05)
def on_color_text(bg: RGB) -> RGB:
    return (250, 250, 250) if contrast_ratio(bg, (250, 250, 250)) >= contrast_ratio(bg, (18, 18, 18)) else (18, 18, 18)
def ensure_contrast(fg: RGB, bg: RGB, target: float) -> RGB:
    if contrast_ratio(fg, bg) >= target: return fg
    L, C, H = srgb_to_oklch(fg)
    step = 0.02 if srgb_to_oklch(bg)[0] < 0.5 else -0.02
    while 0.0 < L < 1.0:
        L = max(0.0, min(1.0, L + step))
        cand = oklch_to_srgb(L, C, H)
        if contrast_ratio(cand, bg) >= target: return cand
    return on_color_text(bg)

def _next_accent(accents: list[RGB], bg: RGB, gray_t: float) -> RGB:
    lchs = [srgb_to_oklch(c) for c in accents]
    hues = sorted(H for _, C, H in lchs if C >= 0.04)
    if not hues: return mix_oklab(accents[0], bg, gray_t)
    gaps = [(hues[i + 1] - hues[i], hues[i]) for i in range(len(hues) - 1)] + [(hues[0] + 360.0 - hues[-1], hues[-1])]
    width, start = max(gaps, key=lambda g: g[0])
    return oklch_to_srgb(sum(x[0] for x in lchs) / len(lchs), sum(x[1] for x in lchs) / len(lchs), (start + width * 0.5) % 360.0)

def _bisect_mix(a: RGB, b: RGB, ref: RGB, target: float, hi: float, want_ge: bool) -> RGB:
    lo = 0.0
    for _ in range(16):
        mid = 0.5 * (lo + hi)
        cr = contrast_ratio(mix_oklab(a, b, mid), ref)
        if (cr >= target) if want_ge else (cr < target): lo = mid
        else: hi = mid
    return mix_oklab(a, b, lo if want_ge else 0.5 * (lo + hi))

def resolve_theme(raw: dict[str, RGB]) -> dict[str, RGB]:
    if "background" not in raw or "text" not in raw:
        raise ValueError("Theme must include 'background' and 'text'")
    r = {k: raw[k] for k in ROLE_KEYS if k in raw}
    bg, text = r["background"], r["text"]
    bg_L, bg_C, bg_H = srgb_to_oklch(bg)
    _, txt_C, txt_H = srgb_to_oklch(text)
    is_dark, d = bg_L < 0.5, (1.0 if bg_L < 0.5 else -1.0)
    if "accent" not in r:
        best_C, best_H = (bg_C, bg_H) if bg_C >= txt_C else (txt_C, txt_H)
        cand = oklch_to_srgb(0.72 if is_dark else 0.62, max(best_C, 0.12), best_H) if best_C >= 0.04 else text
        r["accent"] = ensure_contrast(cand, bg, 3.0)
    if "surface" not in r: r["surface"] = oklch_to_srgb(bg_L + d * 0.04, bg_C * 0.8, bg_H)
    if "accent_2" not in r:
        aL, aC, aH = srgb_to_oklch(r["accent"])
        r["accent_2"] = oklch_to_srgb(aL, aC, (aH + 120.0) % 360.0) if aC >= 0.04 else mix_oklab(r["accent"], bg, 0.35)
    if "muted" not in r: r["muted"] = _bisect_mix(text, bg, bg, 4.5, 0.6, want_ge=True)
    if "border" not in r: r["border"] = mix_oklab(r["surface"], text, 0.3)
    if "highlight" not in r:
        aL, aC, aH = srgb_to_oklch(r["accent"])
        r["highlight"] = oklch_to_srgb(aL + (0.85 - aL) * 0.5, aC * 1.1, aH)
    if "accent_3" not in r: r["accent_3"] = _next_accent([r["accent"], r["accent_2"]], bg, 0.5)
    if "surface_2" not in r:
        sL, sC, sH = srgb_to_oklch(r["surface"])
        r["surface_2"] = oklch_to_srgb(sL + d * 0.04, sC, sH)
    if "divider" not in r: r["divider"] = _bisect_mix(r["surface"], text, r["surface"], 1.5, 1.0, want_ge=False)
    if "shadow" not in r: r["shadow"] = oklch_to_srgb(0.90 if is_dark else 0.25, min(bg_C, 0.03), bg_H)
    if "accent_4" not in r: r["accent_4"] = _next_accent([r["accent"], r["accent_2"], r["accent_3"]], bg, 0.65)
    if "surface_3" not in r:
        s2L, s2C, s2H = srgb_to_oklch(r["surface_2"])
        r["surface_3"] = oklch_to_srgb(s2L + d * 0.04, s2C, s2H)
    if "muted_2" not in r:
        r["muted_2"] = _bisect_mix(r["muted"], bg, bg, min(2.4, max(1.3, 0.75 * contrast_ratio(r["muted"], bg))), 1.0, want_ge=True)
    if "border_2" not in r: r["border_2"] = mix_oklab(r["surface_2"], text, 0.3)
    return r
```

### Reference implementation (TypeScript, no dependencies)

Uses the shared color-space and WCAG helpers defined in [Section 4.4](#44-reference-oklab--oklch-and-wcag-helpers-typescript).

```ts
export const ROLE_KEYS = [
  "background", "text", "accent", "surface",
  "accent_2", "muted", "border", "highlight",
  "accent_3", "surface_2", "divider", "shadow",
  "accent_4", "surface_3", "muted_2", "border_2",
] as const;

export type RoleKey = (typeof ROLE_KEYS)[number];

function nextAccent(accents: RGB[], bg: RGB, grayT: number): RGB {
  const lchs = accents.map((c) => oklabToOklch(srgbToOklab(c)));
  const hues = lchs.filter(([, C]) => C >= 0.04).map(([, , H]) => H).sort((a, b) => a - b);
  if (hues.length === 0) return mixOklab(accents[0], bg, grayT);
  let bestW = hues[0] + 360 - hues[hues.length - 1], bestStart = hues[hues.length - 1];
  for (let i = 0; i < hues.length - 1; i++) {
    const w = hues[i + 1] - hues[i];
    if (w > bestW) { bestW = w; bestStart = hues[i]; }
  }
  const meanL = lchs.reduce((s, [L]) => s + L, 0) / lchs.length;
  const meanC = lchs.reduce((s, [, C]) => s + C, 0) / lchs.length;
  return oklchToSrgb([meanL, meanC, (bestStart + bestW * 0.5) % 360]);
}

function bisectMix(a: RGB, b: RGB, ref: RGB, target: number, hi0: number, wantGe: boolean): RGB {
  let lo = 0, hi = hi0;
  for (let i = 0; i < 16; i++) {
    const mid = 0.5 * (lo + hi);
    const cr = contrastRatio(mixOklab(a, b, mid), ref);
    if (wantGe ? cr >= target : cr < target) lo = mid;
    else hi = mid;
  }
  return mixOklab(a, b, wantGe ? lo : 0.5 * (lo + hi));
}

export function resolveTheme(raw: Partial<Record<RoleKey, RGB>>): Record<RoleKey, RGB> {
  if (!raw.background || !raw.text) {
    throw new Error("Theme must include 'background' and 'text'");
  }
  const r: Partial<Record<RoleKey, RGB>> = {};
  for (const k of ROLE_KEYS) if (raw[k]) r[k] = raw[k];
  const bg = r.background!, text = r.text!;
  const [bgL, bgC, bgH] = oklabToOklch(srgbToOklab(bg));
  const [, txtC, txtH] = oklabToOklch(srgbToOklab(text));
  const isDark = bgL < 0.5, d = isDark ? 1 : -1;

  if (!r.accent) {
    const [bestC, bestH] = bgC >= txtC ? [bgC, bgH] : [txtC, txtH];
    const cand = bestC >= 0.04 ? oklchToSrgb([isDark ? 0.72 : 0.62, Math.max(bestC, 0.12), bestH]) : text;
    r.accent = ensureContrast(cand, bg, 3.0);
  }
  if (!r.surface) r.surface = oklchToSrgb([bgL + d * 0.04, bgC * 0.8, bgH]);
  if (!r.accent_2) {
    const [aL, aC, aH] = oklabToOklch(srgbToOklab(r.accent));
    r.accent_2 = aC >= 0.04 ? oklchToSrgb([aL, aC, (aH + 120) % 360]) : mixOklab(r.accent, bg, 0.35);
  }
  if (!r.muted) r.muted = bisectMix(text, bg, bg, 4.5, 0.6, true);
  if (!r.border) r.border = mixOklab(r.surface, text, 0.3);
  if (!r.highlight) {
    const [aL, aC, aH] = oklabToOklch(srgbToOklab(r.accent));
    r.highlight = oklchToSrgb([aL + (0.85 - aL) * 0.5, aC * 1.1, aH]);
  }
  if (!r.accent_3) r.accent_3 = nextAccent([r.accent, r.accent_2], bg, 0.5);
  if (!r.surface_2) {
    const [sL, sC, sH] = oklabToOklch(srgbToOklab(r.surface));
    r.surface_2 = oklchToSrgb([sL + d * 0.04, sC, sH]);
  }
  if (!r.divider) r.divider = bisectMix(r.surface, text, r.surface, 1.5, 1.0, false);
  if (!r.shadow) r.shadow = oklchToSrgb([isDark ? 0.90 : 0.25, Math.min(bgC, 0.03), bgH]);
  if (!r.accent_4) r.accent_4 = nextAccent([r.accent, r.accent_2, r.accent_3], bg, 0.65);
  if (!r.surface_3) {
    const [s2L, s2C, s2H] = oklabToOklch(srgbToOklab(r.surface_2));
    r.surface_3 = oklchToSrgb([s2L + d * 0.04, s2C, s2H]);
  }
  if (!r.muted_2) {
    const target = Math.min(2.4, Math.max(1.3, 0.75 * contrastRatio(r.muted, bg)));
    r.muted_2 = bisectMix(r.muted, bg, bg, target, 1.0, true);
  }
  if (!r.border_2) r.border_2 = mixOklab(r.surface_2, text, 0.3);
  return r as Record<RoleKey, RGB>;
}
```

---

## 4. Deriving extra shades

Once you have a role color, derive UI states and tonal ramps in **OKLCH** so perceived lightness changes stay uniform across hues. Always gamut-map derived OKLCH colors back to sRGB by reducing chroma at fixed `L` and `H`.

### 4.1 Interaction states and tonal ramps

Let `dir = +1` on dark themes (`L(background) < 0.5`) and `dir = -1` on light themes (moving away from Background). All deltas below are recommended defaults:

| State / Variant | OKLCH / OKLab recipe | Notes |
| --- | --- | --- |
| **Hover** | `L' = L + dir × 0.06`, keep `C, H` | Darker on light themes (`-0.06`), lighter on dark themes (`+0.06`) |
| **Pressed / Active** | `L' = L + dir × 0.12`, keep `C, H` | Stronger step in the same direction as Hover |
| **Selected / Subtle fill** | `mix(color, background, 0.85)` | Soft tinted container fill behind selected rows or chips |
| **Disabled** | `C' = C × 0.3`, then `mix(desaturated, background, 0.5)` | Disabled UI controls and text are exempt from WCAG contrast rules |
| **Tint (`k ∈ (0, 1]`)** | `L' = L + (1 − L) × k`, keep `H` | Moves toward white; taper `C` near extremes or rely on gamut mapping |
| **Shade (`k ∈ (0, 1]`)** | `L' = L × (1 − k)`, keep `H` | Moves toward black; taper `C` near extremes or rely on gamut mapping |

For a **9-step tonal scale**, evaluate Tint or Shade at `k = 0.1, 0.2, …, 0.9`. To avoid muddy or over-clamped pastels near `k → 0` or `k → 1`, taper chroma with a smooth factor such as `C × (0.35 + 0.65 × (1 − |2k − 1|))` (or let chroma-bisection gamut mapping handle it).

### 4.2 On-color text

For labels placed directly on filled surfaces (primary buttons using `accent`, pills using `accent_2`/`highlight`, or `surface_3` tiles), pick whichever of near-white `#FAFAFA` `(250, 250, 250)` or near-black `#121212` `(18, 18, 18)` achieves the higher WCAG 2.1 contrast ratio against the fill color.

### 4.3 Contrast repair (WCAG 2.1)

WCAG 2.1 contrast ratio is `(L_bright + 0.05) / (L_dark + 0.05)` using relative luminance `L = 0.2126 R_lin + 0.7152 G_lin + 0.0722 B_lin`:

- **4.5:1** minimum for normal body text (WCAG 1.4.3).
- **3.0:1** minimum for large text (`≥ 18 pt` or `≥ 14 pt` bold) and UI component boundaries / focus rings (WCAG 1.4.11).

**Repair loop:** If `contrastRatio(fg, bg) < target`, convert `fg` to OKLCH `(L, C, H)` and step `L` away from `bg` by `±0.02` per iteration (gamut-mapping to sRGB at each step) until `contrastRatio >= target` or `L` reaches `0` or `1`. If the target is still not reached, fall back to `onColorText(bg)`.

### 4.4 Reference OKLab / OKLCH and WCAG helpers (TypeScript)

This dependency-free module provides the primitives used by `resolveTheme` (Section 3) and the shade recipes above, using the same Björn Ottosson OKLab matrices as ImageThemeExtractor:

```ts
export type RGB = [number, number, number];

const srgbToLin = (u: number): number =>
  u <= 0.04045 ? u / 12.92 : ((u + 0.055) / 1.055) ** 2.4;

const linToSrgb = (c: number): number => {
  const x = Math.max(0, Math.min(1, c));
  return x <= 0.0031308 ? 12.92 * x : 1.055 * x ** (1 / 2.4) - 0.055;
};

export function srgbToOklab([r8, g8, b8]: RGB): [number, number, number] {
  const r = srgbToLin(r8 / 255), g = srgbToLin(g8 / 255), b = srgbToLin(b8 / 255);
  const l = Math.cbrt(Math.max(0, 0.4122214708 * r + 0.5363325363 * g + 0.0514459929 * b));
  const m = Math.cbrt(Math.max(0, 0.2119034982 * r + 0.6806995451 * g + 0.1073969566 * b));
  const s = Math.cbrt(Math.max(0, 0.0883024619 * r + 0.2817188376 * g + 0.6299787005 * b));
  return [
    0.2104542553 * l + 0.7936177850 * m - 0.0040720468 * s,
    1.9779984951 * l - 2.4285922050 * m + 0.4505937099 * s,
    0.0259040371 * l + 0.7827717662 * m - 0.8086757660 * s,
  ];
}

function oklabToLin(L: number, a: number, b: number): [number, number, number] {
  const l = (L + 0.3963377774 * a + 0.2158037573 * b) ** 3;
  const m = (L - 0.1055613458 * a - 0.0638541728 * b) ** 3;
  const s = (L - 0.0894841775 * a - 1.2914855480 * b) ** 3;
  return [
    4.0767416621 * l - 3.3077115913 * m + 0.2309699292 * s,
    -1.2684380046 * l + 2.6097574011 * m - 0.3413193965 * s,
    -0.0041960863 * l - 0.7034186147 * m + 1.7076147010 * s,
  ];
}

export function oklabToOklch([L, a, b]: [number, number, number]): [number, number, number] {
  return [L, Math.hypot(a, b), ((Math.atan2(b, a) * 180) / Math.PI + 360) % 360];
}

export function oklchToOklab([L, C, H]: [number, number, number]): [number, number, number] {
  const rad = (H * Math.PI) / 180;
  return [L, C * Math.cos(rad), C * Math.sin(rad)];
}

export function oklchToSrgb([L0, C0, H]: [number, number, number]): RGB {
  const L = Math.max(0, Math.min(1, L0)), C = Math.max(0, C0);
  if (L <= 1e-5) return [0, 0, 0];
  if (L >= 1 - 1e-5) return [255, 255, 255];
  const rad = (H * Math.PI) / 180;
  const cosH = Math.cos(rad), sinH = Math.sin(rad);
  const inGamut = (lin: [number, number, number]) => lin.every((c) => c >= -1e-6 && c <= 1 + 1e-6);
  let lin = oklabToLin(L, C * cosH, C * sinH);
  if (!inGamut(lin)) {
    let lo = 0, hi = C;
    for (let i = 0; i < 14; i++) {
      const mid = 0.5 * (lo + hi);
      if (inGamut(oklabToLin(L, mid * cosH, mid * sinH))) lo = mid;
      else hi = mid;
    }
    lin = oklabToLin(L, lo * cosH, lo * sinH);
  }
  return lin.map((c) => Math.max(0, Math.min(255, Math.round(linToSrgb(c) * 255)))) as RGB;
}

export function oklabToSrgb(lab: [number, number, number]): RGB {
  return oklchToSrgb(oklabToOklch(lab));
}

export function mixOklab(c1: RGB, c2: RGB, t: number): RGB {
  const [L1, a1, b1] = srgbToOklab(c1);
  const [L2, a2, b2] = srgbToOklab(c2);
  return oklabToSrgb([L1 + (L2 - L1) * t, a1 + (a2 - a1) * t, b1 + (b2 - b1) * t]);
}

export function relativeLuminance([r, g, b]: RGB): number {
  return 0.2126 * srgbToLin(r / 255) + 0.7152 * srgbToLin(g / 255) + 0.0722 * srgbToLin(b / 255);
}

export function contrastRatio(c1: RGB, c2: RGB): number {
  const l1 = relativeLuminance(c1), l2 = relativeLuminance(c2);
  return (Math.max(l1, l2) + 0.05) / (Math.min(l1, l2) + 0.05);
}

export function onColorText(bg: RGB): RGB {
  const light: RGB = [250, 250, 250], dark: RGB = [18, 18, 18];
  return contrastRatio(bg, light) >= contrastRatio(bg, dark) ? light : dark;
}

export function ensureContrast(fg: RGB, bg: RGB, target: number): RGB {
  if (contrastRatio(fg, bg) >= target) return fg;
  let [L, C, H] = oklabToOklch(srgbToOklab(fg));
  const step = oklabToOklch(srgbToOklab(bg))[0] < 0.5 ? 0.02 : -0.02;
  while (L > 0 && L < 1) {
    L = Math.max(0, Math.min(1, L + step));
    const cand = oklchToSrgb([L, C, H]);
    if (contrastRatio(cand, bg) >= target) return cand;
  }
  return onColorText(bg);
}
```

#### Shade helpers (TypeScript)

```ts
export function deriveHover(color: RGB, bg: RGB): RGB {
  const [L, C, H] = oklabToOklch(srgbToOklab(color));
  const dir = oklabToOklch(srgbToOklab(bg))[0] < 0.5 ? 1 : -1;
  return oklchToSrgb([L + dir * 0.06, C, H]);
}

export function derivePressed(color: RGB, bg: RGB): RGB {
  const [L, C, H] = oklabToOklch(srgbToOklab(color));
  const dir = oklabToOklch(srgbToOklab(bg))[0] < 0.5 ? 1 : -1;
  return oklchToSrgb([L + dir * 0.12, C, H]);
}

export function deriveSubtleFill(color: RGB, bg: RGB): RGB {
  return mixOklab(color, bg, 0.85);
}

export function deriveDisabled(color: RGB, bg: RGB): RGB {
  const [L, C, H] = oklabToOklch(srgbToOklab(color));
  return mixOklab(oklchToSrgb([L, C * 0.3, H]), bg, 0.5);
}

export function deriveTint(color: RGB, k: number): RGB {
  const [L, C, H] = oklabToOklch(srgbToOklab(color));
  const taper = 1 - Math.abs(2 * k - 1);
  return oklchToSrgb([L + (1 - L) * k, C * (0.35 + 0.65 * taper), H]);
}

export function deriveShade(color: RGB, k: number): RGB {
  const [L, C, H] = oklabToOklch(srgbToOklab(color));
  const taper = 1 - Math.abs(2 * k - 1);
  return oklchToSrgb([L * (1 - k), C * (0.35 + 0.65 * taper), H]);
}
```

### 4.5 Library pointers

If you prefer not to embed conversion code:

- **CSS:** native `oklch()` and `color-mix(in oklab, ...)` expressions (for example, `color-mix(in oklab, var(--color-surface) 70%, var(--color-text))`).
- **JavaScript / TypeScript:** `culori` or `colorjs.io`.
- **Python:** `coloraide`.

---

## 5. Light and dark variants

> **Note:** Automatic `_light` / `_dark` theme-name suffixes are **new** (added in December 2026). Older exports, themes exported with Bias set to `Off`, and themes given an explicit name may not carry a suffix.

### Naming convention

The theme name follows the **Bias** setting. ImageThemeExtractor removes every trailing `_light` / `_dark` group from the name (case-insensitive, at the end only; `darkroom` and `sunset-dark` are left alone), then appends `_light` for Bias `Light`, `_dark` for Bias `Dark`, and nothing for `Off`. The rule is idempotent, so a generated name never ends in two suffixes. In the GUI it applies when Bias changes, when a photo or preset seeds the name, and on Reset. A name typed by hand keeps everything except its trailing suffix. In the CLI it applies only to the default name (source file stem, or `theme`); a name passed with `--theme-name` is used exactly as given, so it may lack a suffix or carry one that does not match the bias.

### Pairing light and dark themes

Given a collection of loaded themes:

1. Check whether `name` ends with `_light` or `_dark` (case-insensitive, matching `_(light|dark)$` at the end of the string only).
2. If it matches, strip the trailing suffix to obtain `base` and record the variant (`light` or `dark`). Names produced by ImageThemeExtractor never end in two suffixes. For hand-written names such as `x_light_dark`, the last suffix decides the variant. Themes sharing the same `base` (for example, `alpine_light` and `alpine_dark`) form a light/dark pair.
3. If `name` has no suffix, its polarity is unspecified: classify it by Background OKLCH lightness—`L(background) < 0.5` is **dark**, otherwise **light** (the same threshold used by ImageThemeExtractor).

A light/dark pair consists of two independent themes; switching appearance modes swaps one theme for the other rather than blending colors between them.

---

## 6. Validation checklist

When loading an ImageThemeExtractor theme, check all of the following:

- [ ] **Top-level wrapper (JSON / Python):** The root value is an object/dict with **exactly one** key; that key is a non-empty string (the theme name), and its value is an object/dict. *(For CSS, read the leading `/* ... */` comment if present, else default to `"theme"`.)*
- [ ] **Required roles:** Both `background` and `text` (`--color-background` and `--color-text` in CSS) are present. Reject themes missing either.
- [ ] **Value format and ranges:**
  - JSON (RGB) / Python (RGB): 3-element array/tuple of integers in `0..255` (reject floats, booleans, strings, out-of-range values, or wrong lengths).
  - JSON (Hex) / CSS: string matching `^#[0-9A-Fa-f]{6}$` (exports are uppercase; accept both uppercase and lowercase).
- [ ] **Ignore unknown keys:** Do not fail on unrecognized role keys (such as future roles, positional `color_N` keys, or deduplicated `_2` keys).
- [ ] **Ignore key order and count:** Do not assume keys appear in canonical order or match a fixed count. Recompute active count from the known keys present if needed.

### Reference parser and validator (Python)

```python
import ast
import json
import re

RGB = tuple[int, int, int]
KNOWN_KEYS = {
    "background", "text", "accent", "surface", "accent_2", "muted", "border", "highlight",
    "accent_3", "surface_2", "divider", "shadow", "accent_4", "surface_3", "muted_2", "border_2",
}
_HEX_RE = re.compile(r"^#([0-9A-Fa-f]{6})$")
_CSS_VAR_RE = re.compile(r"^\s*--color-([a-z0-9-]+)\s*:\s*(#[0-9A-Fa-f]{6})\s*;", re.MULTILINE)
_CSS_COMMENT_RE = re.compile(r"^\s*/\*\s*(.*?)\s*\*/")

def _parse_rgb_seq(value: object, key: str) -> RGB:
    if not isinstance(value, (list, tuple)) or len(value) != 3:
        raise ValueError(f"{key}: expected 3-element RGB sequence")
    if any(isinstance(c, bool) or not isinstance(c, int) or not (0 <= c <= 255) for c in value):
        raise ValueError(f"{key}: RGB channels must be integers in 0..255")
    return (value[0], value[1], value[2])

def _parse_hex(value: object, key: str) -> RGB:
    if not isinstance(value, str) or not (m := _HEX_RE.match(value)):
        raise ValueError(f"{key}: expected #RRGGBB hex string")
    h = m.group(1)
    return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16))

def parse_theme(text: str, fmt: str) -> dict[str, object]:
    """Parse 'json-rgb', 'json-hex', 'python', or 'css' into {'name': str, 'roles': dict}."""
    if fmt == "css":
        comment = _CSS_COMMENT_RE.search(text)
        name = comment.group(1).strip() if comment and comment.group(1).strip() else "theme"
        roles: dict[str, RGB] = {}
        for slug, hex_val in _CSS_VAR_RE.findall(text):
            key = slug.replace("-", "_")
            if key in KNOWN_KEYS:
                roles[key] = _parse_hex(hex_val, f"--color-{slug}")
    else:
        if fmt in ("json-rgb", "json-hex"):
            outer = json.loads(text)
        elif fmt == "python":
            outer = ast.literal_eval(text)
        else:
            raise ValueError(f"Unsupported format: {fmt}")
        if not isinstance(outer, dict) or len(outer) != 1:
            raise ValueError("Theme must be a single-key object mapping theme name to roles")
        (name, inner), = outer.items()
        if not isinstance(name, str) or not name.strip():
            raise ValueError("Theme name must be a non-empty string")
        if not isinstance(inner, dict):
            raise ValueError("Theme value must be an object mapping role keys to colors")
        parse_val = _parse_hex if fmt == "json-hex" else _parse_rgb_seq
        roles = {k: parse_val(v, k) for k, v in inner.items() if k in KNOWN_KEYS}
    for req in ("background", "text"):
        if req not in roles:
            raise ValueError(f"Missing required role: {req}")
    return {"name": name, "roles": roles}
```

### Reference parser and validator (TypeScript)

Supports `json-rgb`, `json-hex`, and `css` (parse `python` exports in Python using `ast.literal_eval`):

```ts
const KNOWN_KEYS: ReadonlySet<string> = new Set(ROLE_KEYS);
const HEX_RE = /^#([0-9A-Fa-f]{6})$/;
const CSS_VAR_RE = /^\s*--color-([a-z0-9-]+)\s*:\s*(#[0-9A-Fa-f]{6})\s*;/gm;
const CSS_COMMENT_RE = /^\s*\/\*\s*(.*?)\s*\*\//;

function parseRgbArray(value: unknown, key: string): RGB {
  if (
    !Array.isArray(value) || value.length !== 3 ||
    value.some((c) => typeof c !== "number" || !Number.isInteger(c) || c < 0 || c > 255)
  ) {
    throw new Error(`${key}: expected 3 integers in 0..255`);
  }
  return [value[0], value[1], value[2]];
}

function parseHex(value: unknown, key: string): RGB {
  if (typeof value !== "string") throw new Error(`${key}: expected #RRGGBB string`);
  const m = HEX_RE.exec(value);
  if (!m) throw new Error(`${key}: expected #RRGGBB string`);
  const h = m[1];
  return [parseInt(h.slice(0, 2), 16), parseInt(h.slice(2, 4), 16), parseInt(h.slice(4, 6), 16)];
}

export function parseTheme(
  text: string,
  format: "json-rgb" | "json-hex" | "css",
): { name: string; roles: Partial<Record<RoleKey, RGB>> } {
  let name: string;
  const roles: Partial<Record<RoleKey, RGB>> = {};
  if (format === "css") {
    const m = CSS_COMMENT_RE.exec(text);
    name = m && m[1].trim() ? m[1].trim() : "theme";
    for (const match of text.matchAll(CSS_VAR_RE)) {
      const key = match[1].replaceAll("-", "_");
      if (KNOWN_KEYS.has(key)) roles[key as RoleKey] = parseHex(match[2], `--color-${match[1]}`);
    }
  } else {
    const outer: unknown = JSON.parse(text);
    if (!outer || typeof outer !== "object" || Array.isArray(outer)) {
      throw new Error("Theme must be a JSON object");
    }
    const entries = Object.entries(outer as Record<string, unknown>);
    if (entries.length !== 1) throw new Error("Theme must have exactly one top-level key");
    const [rawName, inner] = entries[0];
    if (!rawName.trim()) throw new Error("Theme name must be non-empty");
    if (!inner || typeof inner !== "object" || Array.isArray(inner)) {
      throw new Error("Theme value must be an object mapping role keys to colors");
    }
    name = rawName;
    const parseVal = format === "json-hex" ? parseHex : parseRgbArray;
    for (const [k, v] of Object.entries(inner as Record<string, unknown>)) {
      if (KNOWN_KEYS.has(k)) roles[k as RoleKey] = parseVal(v, k);
    }
  }
  if (!roles.background || !roles.text) {
    throw new Error("Theme must include 'background' and 'text'");
  }
  return { name, roles };
}
```

---

## 7. Known limitations

- **No format version field:** Exported files carry no schema version key.
- **No metadata fields:** Exports omit color count, bias setting, extraction parameters, and source image info. Light/dark bias is conveyed only via the `_light` / `_dark` theme-name suffix (new and absent from older exports or Bias Off).
- **CSS theme name is comment-only:** In CSS exports, the theme name appears only in the leading `/* ... */` comment (with `*/` rewritten to `* /`), and custom properties are always scoped to `:root`.
- **Python export is not an importable module:** It is a bare dictionary literal expression with no variable assignment.
- **No alpha channel:** All exported colors are opaque 8-bit sRGB.
- **No contrast guarantee after manual edits:** Because users can swap role assignments by hand, exported colors are not guaranteed to satisfy contrast ratios (for example, `text` vs. `background` can be under 4.5:1).
- **App presets are separate:** ImageThemeExtractor's saved preset JSON files are an internal application format and are not covered by this guide.

---

## 8. Copy-paste prompt

Paste this block into another project's coding agent alongside `INTEGRATE.md`:

```text
Accept color themes exported by ImageThemeExtractor. Follow INTEGRATE.md:
- Support JSON (RGB) and JSON (Hex) exports (plus CSS Variables / Python RGB if appropriate for this project).
- Parse and validate themes per Section 6: require a single theme-name wrapper (or CSS comment), require `background` and `text`, validate RGB integer ranges or 6-digit hex strings, and ignore unknown keys and key ordering.
- Look up colors strictly by semantic role key (Section 2), never by position.
- Fill any missing roles up to the roles this UI needs using the OKLCH fallback chains in Section 3.
- Derive hover, pressed, disabled, subtle fill, tint/shade, and on-color text states in OKLCH per Section 4, repairing text/UI contrast to WCAG AA where needed.
- Pair `<base>_light` and `<base>_dark` themes per Section 5, falling back to Background OKLCH lightness (`L < 0.5` = dark) when no suffix is present.
```

---

## 9. Appendix: how the examples were made

All example outputs in Sections 1 and 2 were generated on commit `1f41718` with the following commands:

```bash
# 1. Create a deterministic synthetic landscape image
uv run python -c "import sys; sys.path.insert(0, 'tests'); from synthetic_data import make_synthetic_landscape; make_synthetic_landscape().save('/tmp/alpine.png')"

# 2. Export 6-color alpine_dark in all four formats
uv run imagethemeextractor.cli --source /tmp/alpine.png --colors 6 --bias dark --theme-name alpine_dark --format json-rgb --destination /tmp/alpine_dark_rgb.json
uv run imagethemeextractor.cli --source /tmp/alpine.png --colors 6 --bias dark --theme-name alpine_dark --format json-hex --destination /tmp/alpine_dark_hex.json
uv run imagethemeextractor.cli --source /tmp/alpine.png --colors 6 --bias dark --theme-name alpine_dark --format python --destination /tmp/alpine_dark.py
uv run imagethemeextractor.cli --source /tmp/alpine.png --colors 6 --bias dark --theme-name alpine_dark --format css --destination /tmp/alpine_dark.css

# 3. Export 2-color and 16-color JSON (Hex) examples
uv run imagethemeextractor.cli --source /tmp/alpine.png --colors 2 --bias dark --theme-name alpine_dark --format json-hex --destination /tmp/alpine_dark_2.json
uv run imagethemeextractor.cli --source /tmp/alpine.png --colors 16 --bias dark --theme-name alpine_dark --format json-hex --destination /tmp/alpine_dark_16.json
```
