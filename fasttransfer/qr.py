"""QR code rendering for the connection link."""

from __future__ import annotations

import qrcode
from PIL import Image


def make_qr_image(text: str, size: int = 248) -> Image.Image:
    """Return a crisp RGB QR image of roughly *size* pixels."""
    code = qrcode.QRCode(
        version=None,
        error_correction=qrcode.constants.ERROR_CORRECT_M,
        box_size=10,
        border=2,
    )
    code.add_data(text)
    code.make(fit=True)
    image = code.make_image(fill_color="#0b0f17", back_color="#ffffff").convert("RGB")
    return image.resize((size, size), Image.NEAREST)
