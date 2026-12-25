"""Conservative reference-image detector. No network or private data export.

Calibration is operator-approved; numeric defaults are not production thresholds.
Image geometry is preserved; exposure normalization uses a robust luminance scale.
"""
from dataclasses import dataclass
from io import BytesIO
from pathlib import Path
from statistics import median
import json
import hashlib
from dataclasses import asdict
from PIL import Image, ImageOps
from .domain import Occupancy
from .imaging import validate_jpeg, MAX_BYTES

@dataclass(frozen=True)
class Decision:
    occupancy: Occupancy
    reason: str
    added: bool = False

@dataclass(frozen=True)
class Calibration:
    # Fractions in [0,1], except luminance/contrast in [0,255].
    empty_max: float
    occupied_min: float
    addition_min: float
    min_luminance: float
    min_contrast: float
    pixel_delta: int

    def __post_init__(self):
        if not (0 <= self.empty_max < self.occupied_min <= 1 and
                0 < self.addition_min <= 1 and
                0 < self.min_luminance <= 255 and 0 < self.min_contrast <= 255 and
                isinstance(self.pixel_delta,int) and 1 <= self.pixel_delta <= 255):
            raise ValueError("invalid calibration thresholds")

def profile(jpeg, config):
    with Image.open(BytesIO(jpeg), formats=["JPEG"]) as image:
        size = image.size
        gray = ImageOps.grayscale(image).resize((160,120),Image.Resampling.BOX)
        values = list(gray.get_flattened_data())
    ordered = sorted(values)
    middle = median(ordered)
    contrast = ordered[int(len(ordered)*.95)] - ordered[int(len(ordered)*.05)]
    if middle < config.min_luminance:
        return None, size, "too_dark"
    if contrast < config.min_contrast:
        return None, size, "low_contrast"
    # Limit correction to prevent very dark frames being amplified into false evidence.
    scale = max(.5,min(2.,100/max(1,middle)))
    return [min(255,round(v*scale)) for v in values], size, None

def difference(a,b,delta):
    return sum(abs(x-y)>=delta for x,y in zip(a,b,strict=True))/len(a)

class UncalibratedDetector:
    revision = "uncalibrated-v1"
    def __call__(self,jpeg,previous=None):
        return Decision(Occupancy.UNKNOWN,"detector_not_calibrated")

class ReferenceDetector:
    def __init__(self, reference, config):
        self.config=config
        self.revision = "reference-v1:" + hashlib.sha256(
            json.dumps(asdict(config),sort_keys=True,separators=(",",":")).encode() + b"\0" + reference
        ).hexdigest()
        self.reference,self.size,error=profile(reference,config)
        if error:
            raise ValueError("unusable empty reference: "+error)

    def __call__(self,jpeg,previous=None):
        current,size,error=profile(jpeg,self.config)
        if error or size!=self.size:
            return Decision(Occupancy.UNKNOWN,error or "geometry_changed")
        score=difference(current,self.reference,self.config.pixel_delta)
        if score<=self.config.empty_max:
            return Decision(Occupancy.EMPTY,"matches_empty_reference")
        if score<self.config.occupied_min:
            return Decision(Occupancy.UNKNOWN,"ambiguous_difference")
        if previous is None:
            return Decision(Occupancy.OCCUPIED,"differs_from_empty_reference")
        old,oldsize,err=profile(previous,self.config)
        if err or oldsize!=size:
            return Decision(Occupancy.OCCUPIED,"prior_image_unusable")
        # Additional mail is only inferred from newly changed area outside the
        # prior changed mask. A pure removal/reposition is not proven addition.
        # Reposition remains an inherent ambiguity, requiring real-scene validation.
        new_area=sum(abs(x-r)>=self.config.pixel_delta and
                     abs(y-r)<self.config.pixel_delta
                     for x,y,r in zip(current,old,self.reference,strict=True))/len(current)
        removed_area=sum(abs(y-r)>=self.config.pixel_delta and
                         abs(x-r)<self.config.pixel_delta
                         for x,y,r in zip(current,old,self.reference,strict=True))/len(current)
        added=new_area>=self.config.addition_min and removed_area<=self.config.empty_max
        return Decision(Occupancy.OCCUPIED,"possible_addition" if added else "differs_from_empty_reference",added)

def load_detector(directory):
    if not directory:
        return UncalibratedDetector()
    root=Path(directory)
    with (root/"calibration.json").open("r",encoding="utf-8") as file:
        config=Calibration(**json.load(file))
    with (root/"empty.jpg").open("rb") as file:
        reference=validate_jpeg(file.read(MAX_BYTES+1))
    return ReferenceDetector(reference,config)
