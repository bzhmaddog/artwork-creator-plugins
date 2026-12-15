# /// script
# requires-python = ">=3.11"
# dependencies = [
#   "numpy>=1.26",
# ]
# ///
"""Artwork Creator plugin in Python: Relief, which lights a layer as raised (embossed) or
sunken (engraved) from one direction. The relief comes from the layer's edges or from
its brightness; the layer keeps its shape and transparency.

How: a height map in 0..1, its slopes as surface normals, each lit against the light
(Lambert) and compared with what a flat surface gets: brighter blends toward the
highlight color, darker toward the shadow color.
"""

import math

import numpy as np
from artwork_plugin_sdk import Effect, Plugin, choice_param, color, color_param, float_param, int_param

# Box blur passes: three come close to a Gaussian.
BLUR_PASSES = 3
# How steep a full slope is at 100 % depth: the height map's gradient times the slope's
# width times this.
STEEPNESS = 2.0
# The brightness source's height map is blurred by this fraction of the size, so that
# fine detail keeps its shape instead of melting into its neighbors.
BRIGHTNESS_BLUR = 0.25


def box_blur(a, radius, edge):
    """`a` (2D float) blurred by BLUR_PASSES box blurs, about `radius` pixels wide in
    all. Outside the image counts as 0 when not `edge`, else as the nearest pixel. Along
    each axis, at most a quarter of the image: wider, every pixel would average the whole
    image, leaving no slope at all."""
    if radius < 0.5:
        return a
    for _ in range(BLUR_PASSES):
        for axis in (0, 1):
            n = a.shape[axis]
            r = min(max(1, round(radius / BLUR_PASSES * 1.5)), max(1, n // 4))
            pad = [(0, 0), (0, 0)]
            pad[axis] = (r + 1, r)
            c = np.cumsum(np.pad(a, pad, mode="edge" if edge else "constant"), axis=axis)
            hi = np.take(c, np.arange(2 * r + 1, 2 * r + 1 + n), axis=axis)
            lo = np.take(c, np.arange(0, n), axis=axis)
            a = (hi - lo) / (2 * r + 1)
    return a


def slopes(h):
    """The height map's gradient (dy, dx), 0 along an axis one pixel long."""
    dy = np.gradient(h, axis=0) if h.shape[0] > 1 else np.zeros_like(h)
    dx = np.gradient(h, axis=1) if h.shape[1] > 1 else np.zeros_like(h)
    return dy, dx


class Relief(Effect):
    id = "relief.relief"
    name = "Relief"
    description = "Lights a layer as raised or sunken, from its edges or its brightness"
    params = [
        choice_param("source", "Source", [("edges", "Edges"), ("brightness", "Brightness")], "edges", group="Shape"),
        choice_param("style", "Style", [("raised", "Raised"), ("sunken", "Sunken")], "raised", group="Shape"),
        int_param("depth", "Depth", 0, 100, 50, unit=" %", group="Shape"),
        float_param("size", "Size", 0.5, 100, 8, unit=" px", decimals=1, role="size", group="Shape"),
        int_param("softness", "Softness", 0, 100, 30, unit=" %", group="Shape"),
        # Counterclockwise from the right, as the app's dials: 135 is the top left.
        float_param("angle", "Angle", 0, 360, 135, unit="°", decimals=0, role="angle", group="Light"),
        # How high the light is above the surface: low, long contrast; high, faint. An int,
        # so that it gets a slider, not an angle's dial.
        int_param("height", "Height", 5, 85, 35, unit="°", group="Light"),
        color_param("highlight", "Highlight", "#ffffffbf", group="Light"),
        color_param("shadow", "Shadow", "#000000bf", group="Light"),
    ]

    def apply(self, image, values, scale):
        h, w = image.height, image.width
        depth = values["depth"] / 100
        if not h or not w or not depth:
            return
        px = np.frombuffer(bytes(image.pixels), dtype=np.uint8).reshape(h, w, 4)
        alpha = px[..., 3].astype(np.float32) / 255
        rgb = px[..., :3].astype(np.float32)
        size = values["size"] * scale

        if values["source"] == "brightness":
            luma = (rgb @ np.array([0.299, 0.587, 0.114], dtype=np.float32)) / 255
            height = box_blur(luma, size * BRIGHTNESS_BLUR, edge=True)
        else:
            # The alpha blurred is 0.5 on the edge: from there it ramps up to 1 inside,
            # over about `size`. Taken to its peak first: on a layer narrower than the
            # slope, it never gets to 1, and would ramp to nothing.
            blurred = box_blur(alpha, size, edge=False)
            peak = float(blurred.max())
            height = np.clip(2 * blurred / peak - 1, 0, 1) if peak > 0 else blurred
        if values["style"] == "sunken":
            height = 1 - height
        height = box_blur(height, size * values["softness"] / 100, edge=True)

        # Surface normals, steeper with the depth; the same for every size, the slope's
        # width making up for its gentler gradient.
        dy, dx = slopes(height)
        k = depth * STEEPNESS * max(size, 1)
        nx, ny = -dx * k, -dy * k
        norm = np.sqrt(nx * nx + ny * ny + 1)

        # Toward the light, with y down on the image.
        a, e = math.radians(values["angle"]), math.radians(values["height"])
        lx, ly, lz = math.cos(e) * math.cos(a), -math.cos(e) * math.sin(a), math.sin(e)
        lit = (nx * lx + ny * ly + lz) / norm - lz

        visible = (alpha > 0).astype(np.float32)
        hi, lo = color(values["highlight"]), color(values["shadow"])
        to_hi = np.clip(lit / (1 - lz), 0, 1) * (hi[3] / 255) * visible
        to_lo = np.clip(-lit / lz, 0, 1) * (lo[3] / 255) * visible
        rgb += (np.array(hi[:3], dtype=np.float32) - rgb) * to_hi[..., None]
        rgb += (np.array(lo[:3], dtype=np.float32) - rgb) * to_lo[..., None]

        out = px.copy()
        out[..., :3] = np.clip(np.rint(rgb), 0, 255).astype(np.uint8)
        image.pixels[:] = out.tobytes()


# The texts of the code in each language of the app.
TRANSLATIONS = {
    "en-US": {
        "Relief": "Relief",
        "Raised or sunken relief, lit from one direction": "Raised or sunken relief, lit from one direction",
        "Lights a layer as raised or sunken, from its edges or its brightness": (
            "Lights a layer as raised or sunken, from its edges or its brightness"
        ),
        "Shape": "Shape",
        "Light": "Light",
        "Source": "Source",
        "Edges": "Edges",
        "Brightness": "Brightness",
        "Style": "Style",
        "Raised": "Raised",
        "Sunken": "Sunken",
        "Depth": "Depth",
        "Size": "Size",
        "Softness": "Softness",
        "Angle": "Angle",
        "Height": "Height",
        "Highlight": "Highlight",
        "Shadow": "Shadow",
    },
    "en-GB": {
        "Relief": "Relief",
        "Raised or sunken relief, lit from one direction": "Raised or sunken relief, lit from one direction",
        "Lights a layer as raised or sunken, from its edges or its brightness": (
            "Lights a layer as raised or sunken, from its edges or its brightness"
        ),
        "Shape": "Shape",
        "Light": "Light",
        "Source": "Source",
        "Edges": "Edges",
        "Brightness": "Brightness",
        "Style": "Style",
        "Raised": "Raised",
        "Sunken": "Sunken",
        "Depth": "Depth",
        "Size": "Size",
        "Softness": "Softness",
        "Angle": "Angle",
        "Height": "Height",
        "Highlight": "Highlight",
        "Shadow": "Shadow",
    },
    "fr-FR": {
        "Relief": "Relief",
        "Raised or sunken relief, lit from one direction": "Relief en saillie ou en creux, éclairé d'un côté",
        "Lights a layer as raised or sunken, from its edges or its brightness": (
            "Éclaire un calque en saillie ou en creux, d'après ses contours ou sa luminosité"
        ),
        "Shape": "Forme",
        "Light": "Éclairage",
        "Source": "Source",
        "Edges": "Contours",
        "Brightness": "Luminosité",
        "Style": "Style",
        "Raised": "En saillie",
        "Sunken": "En creux",
        "Depth": "Profondeur",
        "Size": "Taille",
        "Softness": "Douceur",
        "Angle": "Angle",
        "Height": "Hauteur",
        "Highlight": "Lumière",
        "Shadow": "Ombre",
    },
}

plugin = Plugin("Relief", "1.0.0", effects=[Relief()], translations=TRANSLATIONS)
