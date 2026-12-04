import numpy as np
import pytest
from PIL import Image, ImageDraw

from imagethemeextractor.core.background import NoSubjectFound, detect_foreground
from imagethemeextractor.core.extractor import extract_palette, load_image_pixels
from imagethemeextractor.core.models import ExtractionConfig


def test_framed_subject_retains_interior_and_excludes_separate_label():
    image = Image.new("RGB", (180, 140), "gray")
    draw = ImageDraw.Draw(image)
    draw.rectangle((48, 16, 135, 120), fill="gold")
    draw.rectangle((55, 23, 128, 113), fill="navy")
    draw.rectangle((12, 65, 21, 76), fill="white")
    mask = detect_foreground(image)
    assert mask.size == image.size
    assert mask.getpixel((50, 60)) == mask.getpixel((85, 65)) == 255
    assert mask.getpixel((15, 69)) == mask.getpixel((145, 60)) == 0


def test_masked_sample_excludes_surroundings_before_resizing():
    image = Image.new("RGB", (801, 401), "lime")
    mask = Image.new("L", image.size)
    for x, color in [(380, "red"), (420, "blue")]:
        ImageDraw.Draw(image).line((x, 20, x, 380), fill=color)
        ImageDraw.Draw(mask).line((x, 20, x, 380), fill=255)
    pixels = load_image_pixels(image, max_dim=5, keep_mask=mask)
    expected = {(255, 0, 0), (0, 0, 255)}
    assert pixels.shape == (25, 3)
    assert set(map(tuple, np.unique(pixels, axis=0))) == expected
    palette = extract_palette(image, ExtractionConfig(num_colors=2), keep_mask=mask)
    assert set(palette.raw_colors) == expected


def test_transparent_subject_uses_oriented_coordinates():
    image = Image.new("RGBA", (10, 20), (255, 0, 0, 0))
    image.putpixel((2, 4), (0, 0, 255, 255))
    image.getexif()[274] = 6
    mask = detect_foreground(image)
    assert mask.size == (20, 10)
    assert mask.getbbox() == (15, 2, 16, 3)
    assert load_image_pixels(image, keep_mask=mask).tolist() == [[0, 0, 255]]


def test_empty_masks_and_uniform_photos():
    image = Image.new("RGB", (60, 80), "gray")
    with pytest.raises(NoSubjectFound):
        detect_foreground(image)
    with pytest.raises(ValueError, match="excludes every pixel"):
        load_image_pixels(image, keep_mask=Image.new("L", image.size))
