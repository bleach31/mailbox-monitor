"""Experimental R-channel difference metric, never a classification or alert."""
from io import BytesIO
from statistics import median
from PIL import Image

# Fixed diagnostic parameters; not calibrated occupancy thresholds.
PIXEL_DELTA = 15

def red_profile(jpeg):
    with Image.open(BytesIO(jpeg)) as im:
        size = im.size
        values = list(im.convert("RGB").getchannel("R").resize((160,120), Image.Resampling.BOX).getdata())
    ordered = sorted(values)
    middle = median(ordered)
    if middle < 5 or ordered[int(len(ordered)*.95)]-ordered[int(len(ordered)*.05)] < 5:
        return None
    scale = max(.5, min(2., 100/max(1,middle)))
    return size, [min(255, round(v*scale)) for v in values]

def difference_percent(reference, current):
    if reference is None or current is None or reference[0] != current[0]:
        return None
    a,b = reference[1],current[1]
    return round(100*sum(abs(x-y)>=PIXEL_DELTA for x,y in zip(a,b,strict=True))/len(a), 2)
