"""Golden tests: hashes come from the original frame-renderer render.py
(renderer image, Pillow 11.1.0) run on the same fixtures."""
import hashlib
import io

import pytest
from PIL import Image

from custom_components.recalescence import render

from .fixtures.gen import FIXTURES

GOLDEN = {
    "gradient": ("f871b7608340f0d4799425949c8b44dbf0b5f846b9dac3094f23f055ac7a25eb",
                 "54f0d117983d5fcad137c250b3d554f4da25fb3d3a2bc6d6f99525f01cf70249"),
    "bars": ("ca328ecf62e63305e850f9c60ee597a7fe10edae67273141484a816d70bdb17e",
             "491f14f3973b132ef722ed0a289ebaf9457c6dc8672760ba118b4668429a1fa2"),
    "pattern": ("c2522b21eb056f3074f7d25b693ad56e0132ee0a395f75aefcfea5a62dfd7387",
                "8e93c2cc5f5d98c6a9a5f25f7c5c13db6543f244389221ed0526dddbf88588ce"),
    "rgba": ("9604d48eac7335095e82401f541b1ff71e75b6a0e5f879b464bee94f361e0e4d",
             "be0aec0d68f003d3c42897a4e13be796d9692ab66cb60f25bb433e76dac2484e"),
}


@pytest.mark.parametrize("name", sorted(GOLDEN))
def test_golden(name):
    buf = io.BytesIO()
    FIXTURES[name]().save(buf, "PNG")
    data, png = render.render_bytes(buf.getvalue())
    assert len(data) == 960000
    nibbles = {b >> 4 for b in data} | {b & 15 for b in data}
    assert nibbles <= {0, 1, 2, 3, 5, 6}
    assert hashlib.sha256(data).hexdigest() == GOLDEN[name][0]
    assert Image.open(io.BytesIO(png)).size == (1200, 1600)
    # preview PNG hash is informational-grade but pinned too
    assert hashlib.sha256(png).hexdigest() == GOLDEN[name][1]
