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

# White LED display: fixed gentle gamma lift, identical for R/G/B.
# No per-frame gain, white-balance guess, or highlight clipping.
WHITE_LED_GAMMA = 0.75
WHITE_LED_LUT = [round(255 * (v / 255) ** WHITE_LED_GAMMA) for v in range(256)]

def brighten_jpeg(data):
    """Display only: RGB tone mapping and installed camera orientation.

    TRANSVERSE is counterclockwise 90 degrees then horizontal mirroring.
    Stored JPEGs and the detector's coordinates remain unchanged.
    """
    with Image.open(BytesIO(data), formats=["JPEG"]) as im:
        corrected = im.convert("RGB").point(WHITE_LED_LUT * 3)
        oriented = corrected.transpose(Image.Transpose.TRANSVERSE)
        out = BytesIO()
        oriented.save(out, format="JPEG", quality=90, subsampling=0)
        return out.getvalue()

def detect(_jpeg):
    # No calibration images yet; never turn unvalidated pixels into EMPTY.
    return Occupancy.UNKNOWN, "detector_not_calibrated"
