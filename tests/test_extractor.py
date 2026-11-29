"""Unit tests for tri-axis palette extraction."""

import numpy as np
from PIL import Image
from synthetic_data import make_synthetic_landscape, make_synthetic_sunset

from imagethemeextractor.core.color_space import oklab_distance, oklab_to_oklch, relative_luminance, srgb_to_oklab
from imagethemeextractor.core.extractor import extract_palette
from imagethemeextractor.core.models import MAX_COLORS, MIN_COLORS, DistributionWeights, ExtractionConfig, ThemeBias
from imagethemeextractor.core.theme_roles import assign_theme_roles


def _min_pairwise_oklab_dist(colors: list[tuple[int, int, int]]) -> float:
    lab = srgb_to_oklab(colors)
    best = float("inf")
    for i in range(len(lab)):
        for j in range(i + 1, len(lab)):
            best = min(best, oklab_distance(lab[i], lab[j]))
    return best


def _circular_hue_dispersion(colors: list[tuple[int, int, int]]) -> float:
    lch = oklab_to_oklch(srgb_to_oklab(colors))
    C = lch[:, 1]
    H = lch[:, 2]
    # Weight by chroma so neutrals don't introduce noisy hue angles
    weights = np.maximum(C, 1e-4)
    mean_cos = float(np.sum(weights * np.cos(H)) / np.sum(weights))
    mean_sin = float(np.sum(weights * np.sin(H)) / np.sum(weights))
    R = np.hypot(mean_cos, mean_sin)
    return 1.0 - R  # 0 = identical hues, 1 = maximally spread hues


def _make_4_region_image() -> Image.Image:
    # 100x100 image: 70% forest green, 20% slate gray, 7% sky blue, 3% bright neon yellow
    arr = np.zeros((100, 100, 3), dtype=np.uint8)
    arr[:70, :, :] = [34, 92, 46]        # 70% forest green
    arr[70:90, :, :] = [110, 120, 130]   # 20% slate gray
    arr[90:97, :, :] = [180, 215, 240]   # 7% light sky
    arr[97:, :, :] = [245, 240, 20]      # 3% bright neon yellow
    return Image.fromarray(arr, mode="RGB")


def _make_multihue_gradient_image() -> Image.Image:
    # 120x120 image with dark/mid/light/pale emerald greens (65%) + bright red/blue accents (35%)
    arr = np.zeros((120, 120, 3), dtype=np.uint8)
    arr[0:30, :, :] = [12, 55, 32]       # dark green
    arr[30:55, :, :] = [30, 110, 62]     # mid-dark green
    arr[55:70, :, :] = [65, 170, 98]     # mid-light green
    arr[70:80, :, :] = [155, 230, 175]   # pale green
    arr[80:100, :, :] = [220, 40, 55]    # vivid red
    arr[100:120, :, :] = [35, 95, 225]   # vivid blue
    return Image.fromarray(arr, mode="RGB")


def test_exact_color_counts_and_determinism() -> None:
    img = make_synthetic_landscape()
    for k in range(MIN_COLORS, MAX_COLORS + 1):
        res1 = extract_palette(img, ExtractionConfig(num_colors=k, seed=42))
        res2 = extract_palette(img, ExtractionConfig(num_colors=k, seed=42))
        assert len(res1.raw_colors) == k
        assert len(res1.prominences) == k
        assert res1.raw_colors == res2.raw_colors


def test_degenerate_solid_and_two_color_images() -> None:
    solid = Image.new("RGB", (64, 64), (70, 130, 180))
    for k in (5, MAX_COLORS):
        res_solid = extract_palette(solid, ExtractionConfig(num_colors=k))
        assert len(res_solid.raw_colors) == k
        assert len(set(res_solid.raw_colors)) == k

    arr = np.zeros((64, 64, 3), dtype=np.uint8)
    arr[:32, :] = [20, 40, 80]
    arr[32:, :] = [220, 200, 160]
    two_col = Image.fromarray(arr, mode="RGB")
    for k in (6, MAX_COLORS):
        res_two = extract_palette(two_col, ExtractionConfig(num_colors=k))
        assert len(res_two.raw_colors) == k
        assert len(set(res_two.raw_colors)) == k


def test_dominant_vs_disparate_on_synthetic_regions() -> None:
    img = _make_4_region_image()

    dom_res = extract_palette(
        img,
        ExtractionConfig(num_colors=2, weights=DistributionWeights(1.0, 0.0, 0.0)),
    )
    # Most dominant colors should be near forest green and slate gray
    dom_lab = srgb_to_oklab(dom_res.raw_colors)
    assert oklab_distance(dom_lab[0], srgb_to_oklab((34, 92, 46))) < 0.05
    assert oklab_distance(dom_lab[1], srgb_to_oklab((110, 120, 130))) < 0.05

    disp_res = extract_palette(
        img,
        ExtractionConfig(num_colors=3, weights=DistributionWeights(0.0, 1.0, 0.0)),
    )
    dom3_res = extract_palette(
        img,
        ExtractionConfig(num_colors=3, weights=DistributionWeights(1.0, 0.0, 0.0)),
    )
    assert _min_pairwise_oklab_dist(disp_res.raw_colors) >= _min_pairwise_oklab_dist(dom3_res.raw_colors)
    # Bright neon yellow accent should be surfaced by Disparate mode
    yellow_lab = srgb_to_oklab((245, 240, 20))
    assert min(oklab_distance(srgb_to_oklab(c), yellow_lab) for c in disp_res.raw_colors) < 0.08


def test_gradient_mode_produces_tighter_hue_cohesion_than_disparate() -> None:
    img = _make_multihue_gradient_image()
    grad_res = extract_palette(
        img,
        ExtractionConfig(num_colors=4, weights=DistributionWeights(0.0, 0.0, 1.0)),
    )
    disp_res = extract_palette(
        img,
        ExtractionConfig(num_colors=4, weights=DistributionWeights(0.0, 1.0, 0.0)),
    )
    assert _circular_hue_dispersion(grad_res.raw_colors) < _circular_hue_dispersion(disp_res.raw_colors)


def test_synthetic_landscape_across_corners_and_center() -> None:
    img = make_synthetic_landscape()
    modes = [
        DistributionWeights(1.0, 0.0, 0.0),
        DistributionWeights(0.0, 1.0, 0.0),
        DistributionWeights(0.0, 0.0, 1.0),
        DistributionWeights.BALANCED,
    ]
    for weights in modes:
        res = extract_palette(img, ExtractionConfig(num_colors=4, weights=weights))
        assert len(res.raw_colors) == 4
        assert _min_pairwise_oklab_dist(res.raw_colors) > 0.04


def test_locked_colors_stay_pinned_across_reextraction() -> None:
    img = _make_4_region_image()
    pinned = {0: (12, 34, 56), 2: (240, 180, 20)}
    for weights in (
        DistributionWeights(1.0, 0.0, 0.0),
        DistributionWeights(0.0, 1.0, 0.0),
        DistributionWeights(0.0, 0.0, 1.0),
    ):
        res = extract_palette(
            img,
            ExtractionConfig(num_colors=4, weights=weights),
            locked_colors=pinned,
        )
        assert len(res.raw_colors) == 4
        assert res.raw_colors[0] == (12, 34, 56)
        assert res.raw_colors[2] == (240, 180, 20)
        assert len(set(res.raw_colors)) == 4


def test_all_locked_and_out_of_range_locks() -> None:
    img = _make_4_region_image()
    all_locked = {0: (10, 20, 30), 1: (40, 50, 60), 2: (70, 80, 90)}
    res_all = extract_palette(img, ExtractionConfig(num_colors=3), locked_colors=all_locked)
    assert res_all.raw_colors == [(10, 20, 30), (40, 50, 60), (70, 80, 90)]

    # Out-of-range lock index 7 is ignored cleanly for num_colors=4
    res_oof = extract_palette(
        img,
        ExtractionConfig(num_colors=4),
        locked_colors={1: (255, 0, 128), 7: (1, 2, 3)},
    )
    assert len(res_oof.raw_colors) == 4
    assert res_oof.raw_colors[1] == (255, 0, 128)


def test_theme_bias_shifts_extraction_and_background_lightness() -> None:
    for scene in (make_synthetic_landscape(), make_synthetic_sunset()):
        off_res = extract_palette(scene, ExtractionConfig(num_colors=4))
        off_explicit = extract_palette(scene, ExtractionConfig(num_colors=4, theme_bias=ThemeBias.OFF))
        assert off_explicit.raw_colors == off_res.raw_colors

        light_res = extract_palette(scene, ExtractionConfig(num_colors=4, theme_bias=ThemeBias.LIGHT))
        dark_res = extract_palette(scene, ExtractionConfig(num_colors=4, theme_bias=ThemeBias.DARK))

        light_mean_l = float(np.mean(srgb_to_oklab(light_res.raw_colors)[:, 0]))
        dark_mean_l = float(np.mean(srgb_to_oklab(dark_res.raw_colors)[:, 0]))
        assert light_mean_l > dark_mean_l

        light_bg = assign_theme_roles(light_res.raw_colors, theme_bias=ThemeBias.LIGHT).background
        dark_bg = assign_theme_roles(dark_res.raw_colors, theme_bias=ThemeBias.DARK).background
        assert relative_luminance(light_bg) > relative_luminance(dark_bg)


def test_extract_16_colors_modes_bias_and_locks() -> None:
    img = make_synthetic_landscape()
    modes = [
        DistributionWeights(1.0, 0.0, 0.0),
        DistributionWeights(0.0, 1.0, 0.0),
        DistributionWeights(0.0, 0.0, 1.0),
        DistributionWeights.BALANCED,
    ]
    for weights in modes:
        res = extract_palette(img, ExtractionConfig(num_colors=MAX_COLORS, weights=weights))
        assert len(res.raw_colors) == MAX_COLORS
        assert len(set(res.raw_colors)) == MAX_COLORS

    light_16 = extract_palette(img, ExtractionConfig(num_colors=MAX_COLORS, theme_bias=ThemeBias.LIGHT))
    dark_16 = extract_palette(img, ExtractionConfig(num_colors=MAX_COLORS, theme_bias=ThemeBias.DARK))
    assert relative_luminance(
        assign_theme_roles(light_16.raw_colors, theme_bias=ThemeBias.LIGHT).background
    ) > relative_luminance(
        assign_theme_roles(dark_16.raw_colors, theme_bias=ThemeBias.DARK).background
    )

    pinned = {0: (12, 34, 56), 15: (240, 180, 20)}
    locked_res = extract_palette(img, ExtractionConfig(num_colors=MAX_COLORS), locked_colors=pinned)
    assert len(locked_res.raw_colors) == MAX_COLORS
    assert locked_res.raw_colors[0] == (12, 34, 56)
    assert locked_res.raw_colors[15] == (240, 180, 20)
    assert len(set(locked_res.raw_colors)) == MAX_COLORS
