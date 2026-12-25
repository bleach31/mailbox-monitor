"""R-channel spatial difference metric and opt-in experimental classification."""
from dataclasses import dataclass
from io import BytesIO
from math import floor, ceil
from statistics import median
from PIL import Image, ImageFilter
from .domain import Occupancy
from .detector import Decision

# Fixed diagnostic parameters; not calibrated occupancy thresholds.
PIXEL_DELTA = 15
PROFILE_SIZE = (160,120)
DEFAULT_COMPONENT_THRESHOLD = 4.0
FULL_ROI = (0,0,100,100)

def parse_roi(roi):
    if isinstance(roi,str):
        roi = tuple(int(x) for x in roi.split(','))
    if len(roi)!=4 or any(type(x) is not int for x in roi):
        raise ValueError('invalid ROI')
    left,top,right,bottom=roi
    if not (0<=left<right<=100 and 0<=top<bottom<=100 and right-left>=10 and bottom-top>=10):
        raise ValueError('ROI must be at least 10% wide and high')
    return tuple(roi)

def red_profile(jpeg, roi=FULL_ROI):
    with Image.open(BytesIO(jpeg), formats=["JPEG"]) as im:
        size = im.size
        # Map corrected display coordinates back to sensor coordinates.
        red = im.convert("RGB").getchannel("R")
        if roi != FULL_ROI:
            left,top,right,bottom = parse_roi(roi)
            w,h = red.size
            red = red.crop((floor(w*(100-bottom)/100),floor(h*(100-right)/100),
                            ceil(w*(100-top)/100),ceil(h*(100-left)/100)))
        values = list(red.resize(PROFILE_SIZE, Image.Resampling.BOX).get_flattened_data())
    ordered = sorted(values)
    middle = median(ordered)
    if middle < 5 or ordered[int(len(ordered)*.95)]-ordered[int(len(ordered)*.05)] < 5:
        return None
    scale = max(.5, min(2., 100/max(1,middle)))
    return size, [min(255, round(v*scale)) for v in values]

def difference_mask(reference, current):
    if reference is None or current is None or reference[0] != current[0]:
        return None
    a,b = reference[1],current[1]
    mask = Image.new("L", PROFILE_SIZE)
    mask.putdata([255 if abs(x-y)>=PIXEL_DELTA else 0 for x,y in zip(a,b,strict=True)])
    return mask

def percent(count):
    return round(100*count/(PROFILE_SIZE[0]*PROFILE_SIZE[1]),2)

def difference_percent(reference, current):
    """Legacy raw changed-pixel ratio, diagnostic only."""
    mask = difference_mask(reference,current)
    return None if mask is None else percent(mask.histogram()[255])

def clean_mask(mask):
    # Opening removes isolated pixels and narrow noise while retaining coherent
    # changes. Work at the fixed profile resolution, not the UI's display size.
    return mask.filter(ImageFilter.MinFilter(3)).filter(ImageFilter.MaxFilter(3))

def largest_component(mask):
    """Return the pixel indices of the largest 8-connected foreground region."""
    w,h = mask.size
    remaining = bytearray(mask.tobytes())
    largest = []
    for start in range(len(remaining)):
        if not remaining[start]:
            continue
        region = [start]
        remaining[start] = 0
        for i in region:
            y,x = divmod(i,w)
            for ny in range(max(0,y-1),min(h,y+2)):
                for nx in range(max(0,x-1),min(w,x+2)):
                    j = ny*w+nx
                    if remaining[j]:
                        remaining[j] = 0
                        region.append(j)
        if len(region)>len(largest):
            largest = region
    return largest

@dataclass(frozen=True)
class DifferenceMetrics:
    raw: float
    cleaned: float
    largest: float

def difference_metrics(reference, current):
    mask = difference_mask(reference,current)
    if mask is None:
        return None
    cleaned = clean_mask(mask)
    return DifferenceMetrics(percent(mask.histogram()[255]),
                             percent(cleaned.histogram()[255]),
                             percent(len(largest_component(cleaned))))

def classify_score(score, threshold):
    """Classify the largest cleaned component's area as percent of the ROI."""
    if score is None:
        return Decision(Occupancy.UNKNOWN, "red_difference_unusable")
    if score < threshold:
        return Decision(Occupancy.EMPTY, "component_difference_empty")
    return Decision(Occupancy.OCCUPIED, "component_difference_occupied")

def classify_difference(reference, current, previous, threshold, last_known, roi=FULL_ROI):
    base, cur = red_profile(reference,roi), red_profile(current,roi)
    mask = difference_mask(base,cur)
    if mask is None:
        return classify_score(None,threshold)
    cleaned = clean_mask(mask)
    decision = classify_score(percent(len(largest_component(cleaned))),threshold)
    if decision.occupancy != Occupancy.OCCUPIED:
        return decision
    added = False
    if last_known == "OCCUPIED" and previous is not None:
        old = difference_mask(base,red_profile(previous,roi))
        if old is not None:
            # Compare cleaned foreground and require a coherent new region,
            # not a sum of scattered pixels. Do not treat pure removal as addition.
            before = clean_mask(old)
            new = Image.new("L",PROFILE_SIZE)
            removed = Image.new("L",PROFILE_SIZE)
            pairs = list(zip(cleaned.tobytes(),before.tobytes(),strict=True))
            new.putdata([255 if a and not b else 0 for a,b in pairs])
            removed.putdata([255 if b and not a else 0 for a,b in pairs])
            added = (percent(len(largest_component(clean_mask(new))))>=threshold
                     and percent(removed.histogram()[255])<threshold)
    return Decision(Occupancy.OCCUPIED, "component_difference_addition" if added else decision.reason, added)

def difference_image(reference,current,roi=FULL_ROI):
    base,cur=red_profile(reference,roi),red_profile(current,roi)
    mask = difference_mask(base,cur)
    if mask is None:
        return None
    largest = set(largest_component(clean_mask(mask)))
    im=Image.new("RGB",PROFILE_SIZE)
    im.putdata([(250,85,65) if i in largest else (170,125,65) if changed else (b//2,)*3
                for i,(changed,b) in enumerate(zip(mask.tobytes(),cur[1],strict=True))])
    im=im.transpose(Image.Transpose.TRANSVERSE)
    w,h=base[0]
    left,top,right,bottom=parse_roi(roi)
    display_w=h*(right-left)/100
    display_h=w*(bottom-top)/100
    scale=320/max(display_w,display_h)
    im=im.resize((max(1,round(display_w*scale)),max(1,round(display_h*scale))),Image.Resampling.NEAREST)
    buf=BytesIO()
    im.save(buf,"PNG")
    return buf.getvalue()
