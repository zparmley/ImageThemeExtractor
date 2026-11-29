"""Synthetic reference benchmark and extraction quality threshold tests."""

import numpy as np
from synthetic_data import (
    make_synthetic_landscape,
    make_synthetic_reference_palettes,
    make_synthetic_sunset,
)

from imagethemeextractor.core.color_space import oklab_distance, srgb_to_oklab
from imagethemeextractor.core.extractor import extract_palette
from imagethemeextractor.core.models import MAX_COLORS, DistributionWeights, ExtractionConfig


def _palette_metrics(colors: list[tuple[int, int, int]]) -> tuple[float, float]:
    lab = srgb_to_oklab(colors)
    min_de = float("inf")
    for i in range(len(lab)):
        for j in range(i + 1, len(lab)):
            min_de = min(min_de, oklab_distance(lab[i], lab[j]))
    l_span = float(np.max(lab[:, 0]) - np.min(lab[:, 0]))
    return min_de, l_span


def test_synthetic_reference_palettes_integrity_and_metrics() -> None:
    for k in range(2, 9):
        palettes = make_synthetic_reference_palettes(k)
        assert len(palettes) > 0

        min_des = []
        l_spans = []
        for palette in palettes:
            assert len(palette) == k
            min_de, l_span = _palette_metrics(palette)
            min_des.append(min_de)
            l_spans.append(l_span)

        assert float(np.median(min_des)) > 0.035
        assert float(np.median(l_spans)) > 0.15


def test_extraction_quality_against_perceptual_thresholds() -> None:
    scenes = [make_synthetic_landscape(), make_synthetic_sunset()]
    modes = [
        DistributionWeights.BALANCED,
        DistributionWeights(0.0, 1.0, 0.0),
    ]
    for scene in scenes:
        for weights in modes:
            for k in range(2, 9):
                res = extract_palette(scene, ExtractionConfig(num_colors=k, weights=weights))
                assert len(set(res.raw_colors)) == k
                min_de, l_span = _palette_metrics(res.raw_colors)
                assert min_de >= 0.05, f"Collapsed swatches for k={k}, weights={weights}: min_de={min_de}"
                assert l_span >= 0.20, f"Low lightness span for k={k}, weights={weights}: l_span={l_span}"


def test_synthetic_reference_palettes_extended_9_to_16() -> None:
    for k in range(9, MAX_COLORS + 1):
        palettes = make_synthetic_reference_palettes(k)
        assert len(palettes) > 0

        min_des = []
        l_spans = []
        for palette in palettes:
            assert len(palette) == k
            min_de, l_span = _palette_metrics(palette)
            min_des.append(min_de)
            l_spans.append(l_span)

        assert float(np.median(min_des)) > 0.02
        assert float(np.median(l_spans)) > 0.15


def test_extraction_quality_extended_9_to_16() -> None:
    scenes = [make_synthetic_landscape(), make_synthetic_sunset()]
    modes = [
        DistributionWeights.BALANCED,
        DistributionWeights(0.0, 1.0, 0.0),
    ]
    for scene in scenes:
        for weights in modes:
            for k in range(9, MAX_COLORS + 1):
                res = extract_palette(scene, ExtractionConfig(num_colors=k, weights=weights))
                assert len(set(res.raw_colors)) == k
                min_de, l_span = _palette_metrics(res.raw_colors)
                assert min_de >= 0.015, f"Collapsed swatches for k={k}, weights={weights}: min_de={min_de}"
                assert l_span >= 0.20, f"Low lightness span for k={k}, weights={weights}: l_span={l_span}"
