"""R-channel difference metric and opt-in experimental classification."""
from io import BytesIO
from math import floor, ceil
from statistics import median
from PIL import Image
from .domain import Occupancy
from .detector import Decision

# Fixed diagnostic parameters; not calibrated occupancy thresholds.
PIXEL_DELTA = 15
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
    with Image.open(BytesIO(jpeg)) as im:
        size = im.size
        # Map corrected display coordinates back to sensor coordinates.
        red = im.convert("RGB").getchannel("R")
        if roi != FULL_ROI:
            left,top,right,bottom = parse_roi(roi)
            w,h = red.size
            red = red.crop((floor(w*(100-bottom)/100),floor(h*(100-right)/100),
                            ceil(w*(100-top)/100),ceil(h*(100-left)/100)))
        values = list(red.resize((160,120), Image.Resampling.BOX).get_flattened_data())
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

def classify_score(score, threshold):
    """The same occupancy rule is used for live ingestion and read-only previews."""
    if score is None:
        return Decision(Occupancy.UNKNOWN, "red_difference_unusable")
    if score <= threshold/2:
        return Decision(Occupancy.EMPTY, "red_difference_empty")
    if score < threshold:
        return Decision(Occupancy.UNKNOWN, "red_difference_ambiguous")
    return Decision(Occupancy.OCCUPIED, "red_difference_occupied")

def classify_difference(reference, current, previous, threshold, last_known, roi=FULL_ROI):
    base, cur = red_profile(reference,roi), red_profile(current,roi)
    decision = classify_score(difference_percent(base, cur),threshold)
    if decision.occupancy != Occupancy.OCCUPIED:
        return decision
    added = False
    if last_known == "OCCUPIED" and previous is not None:
        old = red_profile(previous,roi)
        if old is not None and old[0] == base[0]:
            a,b,c = base[1],cur[1],old[1]
            new = sum(abs(y-x)>=PIXEL_DELTA and abs(z-x)<PIXEL_DELTA for x,y,z in zip(a,b,c,strict=True))
            removed = sum(abs(z-x)>=PIXEL_DELTA and abs(y-x)<PIXEL_DELTA for x,y,z in zip(a,b,c,strict=True))
            added = 100*new/len(a)>=threshold and 100*removed/len(a)<=threshold/2
    return Decision(Occupancy.OCCUPIED, "red_difference_addition" if added else "red_difference_occupied", added)

def difference_image(reference,current,roi=FULL_ROI):
    base,cur=red_profile(reference,roi),red_profile(current,roi)
    if difference_percent(base,cur) is None:
        return None
    im=Image.new("RGB",(160,120))
    im.putdata([(250,85,65) if abs(a-b)>=PIXEL_DELTA else (b//2,)*3
                for a,b in zip(base[1],cur[1],strict=True)])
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
