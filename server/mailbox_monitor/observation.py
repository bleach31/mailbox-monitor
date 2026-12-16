"""R-channel difference metric and opt-in experimental classification."""
from io import BytesIO
from statistics import median
from PIL import Image
from .domain import Occupancy
from .detector import Decision

# Fixed diagnostic parameters; not calibrated occupancy thresholds.
PIXEL_DELTA = 15

def red_profile(jpeg):
    with Image.open(BytesIO(jpeg)) as im:
        size = im.size
        values = list(im.convert("RGB").getchannel("R").resize((160,120), Image.Resampling.BOX).get_flattened_data())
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

def classify_difference(reference, current, previous, threshold, last_known):
    base, cur = red_profile(reference), red_profile(current)
    score = difference_percent(base, cur)
    if score is None:
        return Decision(Occupancy.UNKNOWN, "red_difference_unusable")
    # Hysteresis: return to EMPTY below half the entry threshold.
    if score <= threshold/2:
        return Decision(Occupancy.EMPTY, "red_difference_empty")
    if score < threshold:
        return Decision(Occupancy.UNKNOWN, "red_difference_ambiguous")
    added = False
    if last_known == "OCCUPIED" and previous is not None:
        old = red_profile(previous)
        if old is not None and old[0] == base[0]:
            a,b,c = base[1],cur[1],old[1]
            new = sum(abs(y-x)>=PIXEL_DELTA and abs(z-x)<PIXEL_DELTA for x,y,z in zip(a,b,c,strict=True))
            removed = sum(abs(z-x)>=PIXEL_DELTA and abs(y-x)<PIXEL_DELTA for x,y,z in zip(a,b,c,strict=True))
            added = 100*new/len(a)>=threshold and 100*removed/len(a)<=threshold/2
    return Decision(Occupancy.OCCUPIED, "red_difference_addition" if added else "red_difference_occupied", added)
