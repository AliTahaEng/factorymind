"""
Image generation helpers for FactoryMind tests.

All functions return raw PNG bytes suitable for multipart/form-data uploads.
Requires Pillow (PIL).
"""
import io

from PIL import Image


def create_black_png(width: int = 224, height: int = 224) -> bytes:
    """Return bytes of a solid-black PNG of the given dimensions."""
    img = Image.new("RGB", (width, height), color=(0, 0, 0))
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()

