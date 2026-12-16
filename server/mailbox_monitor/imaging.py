"""Bounded image validation and conservative detector adapter."""
from io import BytesIO
from PIL import Image, UnidentifiedImageError
from .domain import Occupancy

MAX_BYTES = 512 * 1024
MAX_PIXELS = 2048 * 1536

def validate_jpeg(data):
    if not 0 < len(data) <= MAX_BYTES:
        raise ValueError("invalid image length")
    try:
        with Image.open(BytesIO(data), formats=["JPEG"]) as im:
            if im.format != "JPEG" or not 0 < im.width * im.height <= MAX_PIXELS:
                raise ValueError("invalid image dimensions or format")
            im.verify()
        with Image.open(BytesIO(data), formats=["JPEG"]) as im:
            rgb = im.convert("RGB")
            out = BytesIO()
            rgb.save(out, format="JPEG", quality=85)
            if out.tell() > MAX_BYTES:
                raise ValueError("normalized image too large")
            return out.getvalue()
    except (OSError, UnidentifiedImageError, Image.DecompressionBombError) as exc:
        raise ValueError("invalid JPEG") from exc

# Method 4: fixed red-channel tone curve fitted to the approved phone-like
# comparison (2026-12-16). No per-frame stretching or highlight clipping.
# Preserve black and extend monotonically to full scale for brighter scenes.
RED_TONE_POINTS = (
    (0, 0), (5, 28), (10, 31), (15, 36), (25, 45), (35, 56),
    (50, 75), (75, 110), (100, 150), (120, 180),
    (160, 216), (200, 237), (255, 255),
)

def _red_tone_lut():
    lut = [0] * 256
    for (x0, y0), (x1, y1) in zip(RED_TONE_POINTS, RED_TONE_POINTS[1:]):
        for x in range(x0, x1 + 1):
            lut[x] = round(y0 + (y1-y0)*(x-x0)/(x1-x0))
    # Do not round any non-saturated input up to pure white.
    return [min(254, y) for y in lut[:-1]] + [255]

RED_TONE_LUT = _red_tone_lut()

def brighten_jpeg(data):
    """Display only: red-channel tone mapping and installed camera orientation.

    TRANSVERSE is counterclockwise 90 degrees then horizontal mirroring.
    Stored JPEGs and the detector's coordinates remain unchanged.
    """
    with Image.open(BytesIO(data)) as im:
        corrected = im.convert("RGB").getchannel("R").point(RED_TONE_LUT)
        oriented = corrected.transpose(Image.Transpose.TRANSVERSE)
        out = BytesIO()
        oriented.save(out, format="JPEG", quality=90)
        return out.getvalue()


def detect(_jpeg):
    # No calibration images yet; never turn unvalidated pixels into EMPTY.
    return Occupancy.UNKNOWN, "detector_not_calibrated"
