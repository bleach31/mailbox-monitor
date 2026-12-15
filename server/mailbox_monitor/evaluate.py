"""Offline, ordered labelled-frame evaluation. Emits aggregate counts only."""
import argparse
import csv
import json
from collections import Counter
from pathlib import Path
from .detector import load_detector
from .domain import Occupancy
from .imaging import validate_jpeg, MAX_BYTES

def evaluate(detector, directory, manifest):
    root=Path(directory).resolve()
    counts=Counter()
    previous=None
    last_sequence=None
    with Path(manifest).open(newline="",encoding="utf-8") as file:
        rows=csv.DictReader(file)
        if rows.fieldnames!=["sequence","image","occupancy","addition"]:
            raise ValueError("invalid manifest columns")
        for row in rows:
            if not row["sequence"]:
                raise ValueError("sequence required")
            if row["sequence"]!=last_sequence:
                previous=None
                last_sequence=row["sequence"]
            expected=Occupancy(row["occupancy"])
            if row["addition"] not in {"0","1"} or (row["addition"]=="1" and expected!=Occupancy.OCCUPIED):
                raise ValueError("invalid addition label")
            path=(root/row["image"]).resolve()
            if not path.is_relative_to(root):
                raise ValueError("image escapes dataset")
            with path.open("rb") as frame:
                jpeg=validate_jpeg(frame.read(MAX_BYTES+1))
            result=detector(jpeg,previous)
            counts["frames"]+=1
            counts[f"{expected.value}->{result.occupancy.value}"]+=1
            if result.occupancy==Occupancy.OCCUPIED:
                previous=jpeg
            elif result.occupancy==Occupancy.EMPTY:
                previous=None
            counts[f"addition_expected_{row['addition']}_predicted_{int(result.added)}"]+=1
    if not counts["frames"]:
        raise ValueError("empty dataset")
    return dict(sorted(counts.items()))

if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("calibration")
    parser.add_argument("dataset")
    parser.add_argument("manifest")
    args=parser.parse_args()
    print(json.dumps(evaluate(load_detector(args.calibration),args.dataset,args.manifest),indent=2))
