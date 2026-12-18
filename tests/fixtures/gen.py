"""Deterministic synthetic fixtures (integer arithmetic only, no RNG)."""
import numpy as np
from PIL import Image


def gradient(w=1600, h=1200):
    y, x = np.mgrid[0:h, 0:w]
    a = np.stack([(x * 255 // (w - 1)), (y * 255 // (h - 1)), ((x + y) * 255 // (w + h - 2))], -1)
    return Image.fromarray(a.astype(np.uint8), "RGB")


def colour_bars(w=900, h=1300):
    cols = [(255, 255, 255), (240, 224, 80), (0, 200, 200), (30, 200, 30),
            (200, 30, 200), (220, 30, 30), (30, 30, 220), (0, 0, 0)]
    a = np.zeros((h, w, 3), np.uint8)
    for i, c in enumerate(cols):
        a[:, i * w // 8:(i + 1) * w // 8] = c
    a[h // 2:] = (a[h // 2:].astype(np.int32) * 3 // 4).astype(np.uint8)
    return Image.fromarray(a, "RGB")


def pattern(w=1000, h=1000):
    y, x = np.mgrid[0:h, 0:w]
    v = ((x * 7 + y * 13) ^ (x * y // 5)) & 255
    a = np.stack([v, (v * 3 + x) & 255, (255 - v + y) & 255], -1)
    return Image.fromarray(a.astype(np.uint8), "RGB")


def rgba_portrait(w=700, h=1000):
    g = np.asarray(gradient(w, h))
    alpha = ((np.mgrid[0:h, 0:w][1] * 255) // (w - 1)).astype(np.uint8)
    return Image.fromarray(np.dstack([g, alpha]), "RGBA")


FIXTURES = {"gradient": gradient, "bars": colour_bars, "pattern": pattern, "rgba": rgba_portrait}
