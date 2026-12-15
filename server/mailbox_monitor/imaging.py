"""Bounded image validation and conservative detector adapter."""
from io import BytesIO
from math import log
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

def brighten_jpeg(data):
    """Display-only shadow lift of stored JPEG; never detector input.
    Use a bounded gamma curve, preserve zero and avoid altering normal images.
    """
    with Image.open(BytesIO(data)) as im:
        rgb = im.convert("RGB")
        hist = rgb.convert("L").histogram()
        target = rgb.width * rgb.height * .95
        cumulative = 0
        for p95, count in enumerate(hist):
            cumulative += count
            if cumulative >= target:
                break
        if p95 >= 96 or not any(hist[1:]):
            return data
        gamma = max(.30, log(150/255) / log(max(1,p95)/255))
        lut = [round(255 * (i/255)**gamma) for i in range(256)]
        out = BytesIO()
        rgb.point(lut*3).save(out, format="JPEG", quality=90)
        return out.getvalue()

def detect(_jpeg):
    # No calibration images yet; never turn unvalidated pixels into EMPTY.
    return Occupancy.UNKNOWN, "detector_not_calibrated"
