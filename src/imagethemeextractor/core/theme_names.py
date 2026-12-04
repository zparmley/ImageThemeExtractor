"""Theme-name helpers that do not depend on Qt."""

from __future__ import annotations

import re

from imagethemeextractor.core.models import ThemeBias

BIAS_SUFFIXES: dict[ThemeBias, str] = {
    ThemeBias.OFF: "",
    ThemeBias.LIGHT: "_light",
    ThemeBias.DARK: "_dark",
}
_TRAILING_BIAS_SUFFIXES = re.compile(r"(?:_(?:light|dark))+$", re.IGNORECASE)


def apply_bias_suffix(name: str, bias: ThemeBias) -> str:
    """Replace any trailing `_light`/`_dark` on `name` with the suffix for `bias`.

    Off removes the suffix. Names with nothing left after stripping (empty, blank,
    or only a suffix such as `_dark`) are returned unchanged.
    """
    stripped = name.strip()
    base = _TRAILING_BIAS_SUFFIXES.sub("", stripped)
    if not base:
        return name
    return base + BIAS_SUFFIXES[ThemeBias(bias)]
