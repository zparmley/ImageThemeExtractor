"""Headless PySide6 UI smoke tests using QT_QPA_PLATFORM=offscreen."""

import os
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import QApplication

from imagethemeextractor.core.exporters import ExportFormat, export_palette
from imagethemeextractor.core.models import DistributionWeights
from imagethemeextractor.core.theme_roles import assign_theme_roles
from imagethemeextractor.ui.main_window import MainWindow
from imagethemeextractor.ui.widgets.ternary_picker import (
    barycentric_to_xy,
    xy_to_barycentric_clamped,
)

MOCKUP_IMAGE = Path(__file__).resolve().parent.parent / "development_assets" / "VeryRoughMockup.png"


@pytest.fixture(scope="module")
def qapp() -> QApplication:
    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    return app


def test_ternary_barycentric_roundtrip_and_clamping() -> None:
    v_top = (100.0, 20.0)
    v_left = (20.0, 160.0)
    v_right = (180.0, 160.0)

    # Corners
    assert xy_to_barycentric_clamped(*v_top, v_top, v_left, v_right) == DistributionWeights(1.0, 0.0, 0.0)
    assert xy_to_barycentric_clamped(*v_left, v_top, v_left, v_right) == DistributionWeights(0.0, 0.0, 1.0)
    assert xy_to_barycentric_clamped(*v_right, v_top, v_left, v_right) == DistributionWeights(0.0, 1.0, 0.0)

    # Centroid
    cx, cy = barycentric_to_xy(1 / 3, 1 / 3, 1 / 3, v_top, v_left, v_right)
    centroid_w = xy_to_barycentric_clamped(cx, cy, v_top, v_left, v_right)
    assert abs(centroid_w.dominant - 1 / 3) < 1e-6
    assert abs(centroid_w.disparate - 1 / 3) < 1e-6
    assert abs(centroid_w.gradient - 1 / 3) < 1e-6

    # Outside point clamps cleanly to non-negative weights summing to 1.0
    clamped = xy_to_barycentric_clamped(100.0, -50.0, v_top, v_left, v_right)
    assert abs(clamped.dominant - 1.0) < 1e-6
    assert clamped.disparate >= 0.0 and clamped.gradient >= 0.0


def test_main_window_end_to_end_flow(qapp: QApplication) -> None:
    window = MainWindow()
    assert not window.extract_button.isEnabled()

    assert window.load_image(MOCKUP_IMAGE)
    assert window.image_view.has_image()
    assert window.extract_button.isEnabled()

    window.color_count_spin.setValue(4)
    window.extract_button.click()
    qapp.processEvents()

    assert len(window.results_panel.cards) == 4
    assert window.example_scene.active_color_count == 4
    initial_colors = window.results_panel.current_colors

    # Moving modifier sliders updates palette live
    window.modifier_sliders["warmth"].setValue(60)
    window.modifier_sliders["saturation"].setValue(30)
    window.modifier_sliders["lightness"].setValue(25)
    window.modifier_sliders["depth"].setValue(40)
    qapp.processEvents()

    modified_colors = window.results_panel.current_colors
    assert len(modified_colors) == 4
    assert modified_colors != initial_colors

    # Verify ExampleScene scales cleanly across 2..8 colors
    sample_8 = [
        (245, 246, 248),
        (22, 28, 36),
        (46, 108, 220),
        (232, 236, 242),
        (230, 120, 45),
        (102, 112, 128),
        (185, 194, 206),
        (250, 204, 21),
    ]
    for k in range(2, 9):
        sub = sample_8[:k]
        window.example_scene.set_palette(sub, assign_theme_roles(sub))
        assert window.example_scene.active_color_count == k

    # Restore extracted modified palette and verify all 4 export formats to clipboard
    window.extract_button.click()
    qapp.processEvents()
    current = window.results_panel.current_colors
    for idx in range(window.results_panel.export_combo.count()):
        window.results_panel.export_combo.setCurrentIndex(idx)
        window.results_panel.export_button.click()
        qapp.processEvents()
        fmt = window.results_panel.selected_format()
        assert isinstance(fmt, ExportFormat)
        assert QGuiApplication.clipboard().text() == export_palette(current, fmt)

    # Reset restores defaults and unmodified extracted palette
    window.reset_button.click()
    qapp.processEvents()
    assert window.color_count_spin.value() == 4
    assert all(slider.value() == 0 for slider in window.modifier_sliders.values())
    assert window.results_panel.current_colors == initial_colors
    window.close()
