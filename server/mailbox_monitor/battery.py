"""Explicit calibrated voltage-to-percent curve; no invented percentage."""
from dataclasses import dataclass
import json

@dataclass(frozen=True)
class BatteryCurve:
    points: tuple
    def __post_init__(self):
        if len(self.points)<2 or self.points[0][1]!=0 or self.points[-1][1]!=100:
            raise ValueError("curve requires endpoints at 0 and 100 percent")
        if any(not 2500<=v<=4500 or not 0<=p<=100 for v,p in self.points):
            raise ValueError("invalid voltage/percentage")
        if any(a[0]>=b[0] or a[1]>=b[1] for a,b in zip(self.points,self.points[1:])):
            raise ValueError("curve must be strictly increasing")

    def estimate(self,mv):
        if mv is None or not 2500<=mv<=4500:
            return None
        if mv<=self.points[0][0]:
            return 0
        if mv>=self.points[-1][0]:
            return 100
        for (v0,p0),(v1,p1) in zip(self.points,self.points[1:]):
            if v0<=mv<=v1:
                return round(p0+(mv-v0)*(p1-p0)/(v1-v0))

def load_curve(raw):
    if not raw:
        return None
    points=json.loads(raw)
    if not isinstance(points,list) or any(not isinstance(p,list) or len(p)!=2 or any(type(x)!=int for x in p) for p in points):
        raise ValueError("invalid battery curve")
    return BatteryCurve(tuple(tuple(p) for p in points))

def low_battery_state(previous,percent):
    if percent is None:
        return previous,False
    if percent<=20:
        return "LOW",previous!="LOW"
    if percent>=30:
        return "NORMAL",False
    return previous,False
