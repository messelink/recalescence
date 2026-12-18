"""Image pipeline: photo -> 1200x1600 dithered, packed six-colour buffer.

Ported from the frame-renderer container with no logic change. Pure sync
functions (no Home Assistant imports); call them from an executor.
"""
import io

import numpy as np
from PIL import Image, ImageEnhance, ImageOps

try:  # HEIC support is optional
    import pillow_heif

    pillow_heif.register_heif_opener()
except ImportError:
    pass

WIDTH, HEIGHT = 1200, 1600

# See PLAN.md section 9 (vendor findings) and section 4 item 8 (palette).
# Palette order is the dither palette index; PANEL_CODES gives the panel colour
# code for the same index: white 1, black 0, red 3, yellow 2, blue 5, green 6.
PALETTE: list[tuple[int, int, int]] = [
    (255, 255, 255),  # white
    (0, 0, 0),        # black
    (160, 32, 32),    # red
    (240, 224, 80),   # yellow
    (80, 128, 184),   # blue
    (96, 128, 80),    # green
]
PANEL_CODES: list[int] = [1, 0, 3, 2, 5, 6]


def prepare(img: Image.Image) -> Image.Image:
    """EXIF-rotate, RGB, centre-crop to 3:4, resize, mild enhancement."""
    img = ImageOps.exif_transpose(img).convert("RGB")
    img = ImageOps.fit(img, (WIDTH, HEIGHT), Image.Resampling.LANCZOS, centering=(0.5, 0.5))
    img = ImageEnhance.Color(img).enhance(1.15)
    return ImageEnhance.Contrast(img).enhance(1.05)


def _palette_image() -> Image.Image:
    pal = Image.new("P", (1, 1))
    flat = [c for rgb in PALETTE for c in rgb]
    pal.putpalette(flat + [0] * (768 - len(flat)))
    return pal


def dither(img: Image.Image) -> np.ndarray:
    """Floyd-Steinberg to the six-colour palette; returns (H, W) palette indices."""
    q = img.quantize(palette=_palette_image(), dither=Image.Dither.FLOYDSTEINBERG)
    return np.asarray(q, dtype=np.uint8)


def pack(indices: np.ndarray) -> bytes:
    """Panel byte order for the GDEP133C02's two driver ICs.

    Two pixels per byte, left pixel in the high nibble, 600 bytes per row.
    The master IC drives the LEFT 600 px of every row and the slave IC the
    RIGHT 600 px (verified on the panel 2026-12-09; the vendor sample's
    "first/second 480,000 bytes" are per-IC buffers, not top/bottom halves).
    Output = master buffer (1600 rows x 300 bytes) followed by the slave
    buffer (1600 rows x 300 bytes), so the firmware can stream the first
    480,000 bytes to CS_M and the rest to CS_S without reordering.
    """
    codes = np.array(PANEL_CODES, dtype=np.uint8)[indices]
    rows = ((codes[:, 0::2] << 4) | codes[:, 1::2]).astype(np.uint8)  # (1600, 600)
    half = rows.shape[1] // 2
    return rows[:, :half].tobytes() + rows[:, half:].tobytes()


def preview_png(indices: np.ndarray) -> bytes:
    rgb = np.array(PALETTE, dtype=np.uint8)[indices]
    buf = io.BytesIO()
    Image.fromarray(rgb, "RGB").save(buf, "PNG")
    return buf.getvalue()


def render_image(img: Image.Image) -> tuple[bytes, bytes]:
    """Returns (packed bin, preview png) for an opened PIL image."""
    indices = dither(prepare(img))
    return pack(indices), preview_png(indices)


def render_bytes(data: bytes) -> tuple[bytes, bytes]:
    """Open encoded image bytes (as the container did) and render."""
    img = Image.open(io.BytesIO(data))
    img.load()
    return render_image(img)
