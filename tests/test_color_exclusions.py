"""Tests for perceptual color exclusions, mask composition, and CLI support."""

from __future__ import annotations

import json
import math
from pathlib import Path

import numpy as np
import pytest
from PIL import Image, ImageDraw

from imagethemeextractor import cli
from imagethemeextractor.core.color_exclusions import (
    build_color_exclusion_mask,
    combine_keep_masks,
)
from imagethemeextractor.core.extractor import extract_palette
from imagethemeextractor.core.models import (
    DEFAULT_EXCLUSION_THRESHOLD,
    ColorExclusion,
    ExtractionConfig,
)


def test_color_exclusion_model_validation() -> None:
    default_excl = ColorExclusion((12, 34, 56))
    assert default_excl.color == (12, 34, 56)
    assert default_excl.threshold == DEFAULT_EXCLUSION_THRESHOLD

    assert ColorExclusion((0, 0, 0), 0.0).threshold == 0.0
    assert ColorExclusion((255, 255, 255), 1.0).threshold == 1.0

    with pytest.raises(ValueError, match="Color channels"):
        ColorExclusion((-1, 0, 0))
    with pytest.raises(ValueError, match="Color channels"):
        ColorExclusion((0, 256, 0))
    with pytest.raises(ValueError, match="threshold"):
        ColorExclusion((0, 0, 0), -0.01)
    with pytest.raises(ValueError, match="threshold"):
        ColorExclusion((0, 0, 0), 1.01)
    with pytest.raises(ValueError, match="threshold"):
        ColorExclusion((0, 0, 0), math.nan)


def test_exact_match_threshold_zero() -> None:
    img = Image.new("RGB", (3, 1))
    img.putpixel((0, 0), (255, 0, 0))
    img.putpixel((1, 0), (254, 0, 0))
    img.putpixel((2, 0), (0, 0, 255))

    mask = build_color_exclusion_mask(img, [ColorExclusion((255, 0, 0), 0.0)])
    assert mask.mode == "L"
    assert mask.size == (3, 1)
    assert mask.getpixel((0, 0)) == 0
    assert mask.getpixel((1, 0)) == 255
    assert mask.getpixel((2, 0)) == 255


def test_threshold_controls_perceptual_spread() -> None:
    img = Image.new("RGB", (3, 1))
    target_blue = (30, 90, 220)
    close_blue = (45, 105, 235)
    contrasting_orange = (230, 120, 30)
    img.putpixel((0, 0), target_blue)
    img.putpixel((1, 0), close_blue)
    img.putpixel((2, 0), contrasting_orange)

    low_mask = build_color_exclusion_mask(img, [ColorExclusion(target_blue, 0.01)])
    assert low_mask.getpixel((0, 0)) == 0
    assert low_mask.getpixel((1, 0)) == 255
    assert low_mask.getpixel((2, 0)) == 255

    med_mask = build_color_exclusion_mask(img, [ColorExclusion(target_blue, 0.12)])
    assert med_mask.getpixel((0, 0)) == 0
    assert med_mask.getpixel((1, 0)) == 0
    assert med_mask.getpixel((2, 0)) == 255

    full_mask = build_color_exclusion_mask(img, [ColorExclusion(target_blue, 1.0)])
    assert full_mask.getbbox() is None


def test_multiple_exclusions_independent_thresholds_and_extract() -> None:
    img = Image.new("RGB", (120, 40), (220, 40, 40))
    draw = ImageDraw.Draw(img)
    draw.rectangle((40, 0, 79, 39), fill=(40, 180, 60))
    draw.rectangle((80, 0, 119, 39), fill=(35, 95, 220))

    exclusions = [
        ColorExclusion((220, 40, 40), 0.05),
        ColorExclusion((40, 180, 60), 0.08),
    ]
    mask = build_color_exclusion_mask(img, exclusions)
    arr = np.asarray(mask)
    assert np.all(arr[:, :80] == 0)
    assert np.all(arr[:, 80:] == 255)

    result = extract_palette(img, ExtractionConfig(num_colors=2), keep_mask=mask)
    assert (35, 95, 220) in result.raw_colors
    assert (220, 40, 40) not in result.raw_colors
    assert (40, 180, 60) not in result.raw_colors


def test_combine_keep_masks_and_exif_orientation() -> None:
    assert combine_keep_masks(None, None) is None

    m1 = Image.new("L", (10, 10), 0)
    m1.paste(255, (0, 0, 6, 10))
    assert combine_keep_masks(None, m1) is m1

    m2 = Image.new("L", (20, 20), 0)
    m2.paste(255, (8, 0, 20, 20))  # Corresponds to x >= 4 at size (10, 10)
    combined = combine_keep_masks(m1, m2)
    assert combined is not None
    assert combined.size == (10, 10)
    assert combined.getbbox() == (4, 0, 6, 10)

    # EXIF orientation 6 rotates 10x20 -> 20x10
    oriented_img = Image.new("RGB", (10, 20), (0, 0, 255))
    oriented_img.putpixel((2, 4), (255, 0, 0))
    oriented_img.getexif()[274] = 6
    mask = build_color_exclusion_mask(oriented_img, [ColorExclusion((255, 0, 0), 0.02)])
    assert mask.size == (20, 10)
    assert mask.getpixel((15, 2)) == 0
    assert mask.getpixel((0, 0)) == 255


def test_cli_exclude_color_single_multiple_and_errors(tmp_path: Path) -> None:
    src = tmp_path / "bands.png"
    img = Image.new("RGB", (120, 40), (220, 40, 40))
    draw = ImageDraw.Draw(img)
    draw.rectangle((40, 0, 79, 39), fill=(40, 180, 60))
    draw.rectangle((80, 0, 119, 39), fill=(35, 95, 220))
    img.save(src)

    single_dest = tmp_path / "single.json"
    cli.main([
        "--source", str(src),
        "--destination", str(single_dest),
        "--colors", "2",
        "--exclude-color", "dc2828",
    ])
    single_payload = json.loads(single_dest.read_text(encoding="utf-8"))
    single_colors = {tuple(rgb) for rgb in single_payload["bands"].values()}
    assert (220, 40, 40) not in single_colors
    assert (40, 180, 60) in single_colors
    assert (35, 95, 220) in single_colors

    multi_dest = tmp_path / "multi.json"
    cli.main([
        "--source", str(src),
        "--destination", str(multi_dest),
        "--colors", "2",
        "--exclude-color", "#dc2828:0.05",
        "--exclude-color", "28b43c:0.05",
    ])
    multi_payload = json.loads(multi_dest.read_text(encoding="utf-8"))
    multi_colors = {tuple(rgb) for rgb in multi_payload["bands"].values()}
    assert (220, 40, 40) not in multi_colors
    assert (40, 180, 60) not in multi_colors
    assert (35, 95, 220) in multi_colors

    with pytest.raises(SystemExit):
        cli.main([
            "--source", str(src),
            "--destination", str(tmp_path / "all_excluded.json"),
            "--exclude-color", "dc2828:1.0",
        ])

    with pytest.raises(SystemExit):
        cli.main([
            "--source", str(src),
            "--destination", str(tmp_path / "bad_thresh.json"),
            "--exclude-color", "dc2828:1.5",
        ])

    with pytest.raises(SystemExit):
        cli.main([
            "--palette", "dc2828", "28b43c",
            "--destination", str(tmp_path / "palette_conflict.json"),
            "--exclude-color", "dc2828:0.1",
        ])
