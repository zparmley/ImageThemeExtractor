"""Reference dataset integrity and extraction quality benchmark tests."""

import json
from pathlib import Path

import numpy as np

from imagethemeextractor.core.color_space import oklab_distance, srgb_to_oklab
from imagethemeextractor.core.extractor import extract_palette
from imagethemeextractor.core.models import DistributionWeights, ExtractionConfig

ROOT = Path(__file__).resolve().parent.parent
EXAMPLES_DIR = ROOT / "development_examples"
MOCKUP_IMAGE = ROOT / "development_assets" / "VeryRoughMockup.png"


def _palette_metrics(colors: list[tuple[int, int, int]]) -> tuple[float, float]:
    lab = srgb_to_oklab(colors)
    min_de = float("inf")
    for i in range(len(lab)):
        for j in range(i + 1, len(lab)):
            min_de = min(min_de, oklab_distance(lab[i], lab[j]))
    l_span = float(np.max(lab[:, 0]) - np.min(lab[:, 0]))
    return min_de, l_span


def test_reference_examples_integrity_and_metrics() -> None:
    for k in range(2, 9):
        path = EXAMPLES_DIR / f"{k}_colors_final.json"
        assert path.exists(), f"Missing reference dataset: {path}"
        data = json.loads(path.read_text(encoding="utf-8"))
        assert len(data) > 0

        min_des = []
        l_spans = []
        for palette in data.values():
            assert len(palette) == k
            rgb_list = [(int(c[0]), int(c[1]), int(c[2])) for c in palette]
            min_de, l_span = _palette_metrics(rgb_list)
            min_des.append(min_de)
            l_spans.append(l_span)

        assert float(np.median(min_des)) > 0.035
        assert float(np.median(l_spans)) > 0.15


def test_extraction_quality_against_perceptual_thresholds() -> None:
    modes = [
        DistributionWeights.BALANCED,
        DistributionWeights(0.0, 1.0, 0.0),
    ]
    for weights in modes:
        for k in range(2, 9):
            res = extract_palette(MOCKUP_IMAGE, ExtractionConfig(num_colors=k, weights=weights))
            assert len(set(res.raw_colors)) == k
            min_de, l_span = _palette_metrics(res.raw_colors)
            assert min_de >= 0.05, f"Collapsed swatches for k={k}, weights={weights}: min_de={min_de}"
            assert l_span >= 0.20, f"Low lightness span for k={k}, weights={weights}: l_span={l_span}"
