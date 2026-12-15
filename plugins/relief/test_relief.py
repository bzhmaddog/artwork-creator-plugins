"""Tests of the Relief effect (relief.py). Run with the other tests: make test-python,
from the repository's root. Skipped when numpy, its dependency, isn't installed (see
tests/plugin_testing.py)."""

import unittest
from pathlib import Path

from tests.plugin_testing import Image, gradient, load_plugin

relief = load_plugin(Path(__file__).with_name("relief.py"))

VALUES = {
    "source": "edges",
    "style": "raised",
    "depth": 50,
    "size": 6.0,
    "softness": 30,
    "angle": 135.0,
    "height": 35.0,
    "highlight": "#ffffffbf",
    "shadow": "#000000bf",
}

GRAY = 128


def apply(img, scale=1.0, **values):
    relief.Relief().apply(img, VALUES | values, scale)
    return img


def square(size=48, margin=8, level=GRAY):
    """An opaque gray square, `margin` pixels of transparency around it."""
    px = bytearray()
    for y in range(size):
        for x in range(size):
            inside = margin <= x < size - margin and margin <= y < size - margin
            px += bytes((level, level, level, 255)) if inside else bytes((0, 0, 0, 0))
    return Image(size, size, px)


def stripe(width=48, height=16, dark=40, bright=220, x0=20, x1=28):
    """An opaque dark image with a bright vertical stripe from x0 to x1."""
    px = bytearray()
    for _ in range(height):
        for x in range(width):
            v = bright if x0 <= x < x1 else dark
            px += bytes((v, v, v, 255))
    return Image(width, height, px)


def red(img, x, y):
    return img.pixel(x, y)[0]


class DeclaredTest(unittest.TestCase):
    def test_names(self):
        self.assertEqual([e.name for e in relief.plugin.effects], ["Relief"])
        self.assertEqual(relief.Relief.id, "relief.relief")

    def test_roles_and_groups(self):
        params = {p["id"]: p for p in relief.Relief.params}
        self.assertEqual(
            list(params),
            ["source", "style", "depth", "size", "softness", "angle", "height", "highlight", "shadow"],
        )
        self.assertEqual(params["size"].get("role"), "size")
        self.assertEqual(params["angle"].get("role"), "angle")
        self.assertEqual({p["group"] for p in params.values()}, {"Shape", "Light"})
        self.assertEqual(params["angle"]["group"], "Light")
        defaults = {k: p["default"] for k, p in params.items()}
        self.assertEqual(defaults["angle"], 135)
        self.assertEqual(defaults["highlight"], "#ffffffbf")

    def test_not_fill_only(self):
        # A shape's stroke and a text's outline get relief too.
        self.assertFalse(getattr(relief.Relief, "fill_only", False))


class ReliefTest(unittest.TestCase):
    def test_depth_zero_changes_nothing(self):
        img = gradient()
        before = bytes(img.pixels)
        self.assertEqual(bytes(apply(img, depth=0).pixels), before)

    def test_flat_interior_keeps_its_color(self):
        img = apply(square(64))
        self.assertEqual(img.pixel(32, 32), (GRAY, GRAY, GRAY, 255))

    def test_raised_lights_the_edge_facing_the_light(self):
        img = apply(square())
        # Light from the top left: the left and top edges lit, the right and bottom ones
        # in shadow.
        self.assertGreater(red(img, 9, 24), GRAY)
        self.assertGreater(red(img, 24, 9), GRAY)
        self.assertLess(red(img, 38, 24), GRAY)
        self.assertLess(red(img, 24, 38), GRAY)

    def test_sunken_is_the_opposite(self):
        img = apply(square(), style="sunken")
        self.assertLess(red(img, 9, 24), GRAY)
        self.assertGreater(red(img, 38, 24), GRAY)

    def test_angle_moves_the_highlight(self):
        img = apply(square(), angle=315.0)
        self.assertLess(red(img, 9, 24), GRAY)
        self.assertGreater(red(img, 38, 24), GRAY)

    def test_more_depth_more_contrast(self):
        low = red(apply(square(), depth=20), 9, 24)
        high = red(apply(square(), depth=100), 9, 24)
        self.assertGreater(high, low)

    def test_alpha_and_transparent_pixels_kept(self):
        before = square()
        img = apply(square(), depth=100)
        self.assertEqual(img.pixels[3::4], before.pixels[3::4])
        self.assertEqual(img.pixel(2, 2), (0, 0, 0, 0))
        self.assertEqual(img.pixel(45, 45), (0, 0, 0, 0))

    def test_brightness_source_lifts_a_bright_stripe(self):
        # Light from the left: the stripe's left side lit, its right side in shadow.
        img = apply(stripe(), source="brightness", angle=180.0, depth=100, size=8.0)
        self.assertGreater(red(img, 20, 8), 220)
        self.assertLess(red(img, 27, 8), 220)

    def test_size_scales_with_the_image(self):
        a = apply(square(), size=8.0)
        b = apply(square(), size=4.0, scale=2.0)
        self.assertEqual(a.pixels, b.pixels)

    def test_colors_tint_the_light(self):
        img = apply(square(), highlight="#ff0000ff")
        r, g, b, _ = img.pixel(9, 24)
        self.assertGreater(r, GRAY)
        self.assertLess(g, GRAY)
        self.assertEqual(g, b)

    def test_tiny_and_empty_images(self):
        for w, h in ((1, 1), (1, 10), (10, 1)):
            img = apply(Image(w, h, bytes((GRAY, GRAY, GRAY, 255)) * (w * h)))
            self.assertEqual(len(img.pixels), w * h * 4)
        self.assertEqual(apply(Image(0, 0)).pixels, bytearray())

    def test_a_size_larger_than_the_layer_is_still_a_dome(self):
        img = apply(square(), size=100.0, depth=100)
        self.assertGreater(red(img, 9, 24), red(img, 38, 24))


if __name__ == "__main__":
    unittest.main()
