"""Score a bounded single-session trial against an independent event stream."""
import csv
import hashlib
import json
import math
import sys
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

import numpy as np
from scipy.optimize import linear_sum_assignment


@dataclass(frozen=True)
class Event:
    time: float
    direction: str
    delivered: float | None = None


def verify(folder, meta):
    for key in ("session", "house", "device", "firmware", "calibration", "reference_meter",
                "recorded_at", "appliances", "sha256"):
        if not meta.get(key):
            raise ValueError("missing " + key)
    if meta.get("version") != "nilm-trial-1" or datetime.fromisoformat(meta["recorded_at"]).tzinfo is None:
        raise ValueError("need version and timezone")
    if not 0 <= meta["uncertainty_s"] <= meta["tolerance_s"] or not 0 < meta["fs_hz"] < math.inf:
        raise ValueError("invalid alignment or sampling")
    for name in ("truth.csv", "capture.csv"):
        with (folder/name).open("rb") as f:
            if hashlib.file_digest(f, "sha256").hexdigest() != meta["sha256"].get(name):
                raise ValueError(name + " digest mismatch")
    truth = []
    with (folder/"truth.csv").open(newline="", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        fields = {"timestamp_s", "event_type", "appliance", "appliance_instance", "label_source", "reference_w"}
        if not fields.issubset(reader.fieldnames or []):
            raise ValueError("invalid truth columns")
        for row in reader:
            if row["label_source"] not in {"reference_meter", "smart_plug", "video", "relay_logger"}:
                raise ValueError("independent reference required")
            if not (row["appliance"] and meta["appliances"].get(row["appliance_instance"])
                    and math.isfinite(float(row["reference_w"]))):
                raise ValueError("missing appliance or reference")
            truth.append(Event(float(row["timestamp_s"]), row["event_type"]))
    return truth


def energy_error(reference, estimates):
    ref, pred = np.asarray(reference, float), np.asarray(estimates, float)
    if not (ref.ndim == 1 and ref.size and ref.shape == pred.shape
            and np.isfinite(ref).all() and np.isfinite(pred).all() and (ref >= 0).all()):
        raise ValueError("expected aligned import energy bins")
    return dict(mae_wh=float(np.mean(abs(ref-pred))),
                sae=float(abs(pred.sum()-ref.sum())/ref.sum()) if ref.sum() else None)


def score(truth, guesses, duration, tolerance):
    if not 0 < duration < math.inf or not 0 < tolerance < math.inf:
        raise ValueError("invalid observation window")
    for e in [*truth, *guesses]:
        if not 0 <= e.time < duration or e.direction not in ("ON", "OFF"):
            raise ValueError("invalid timestamp or direction")
        if e.delivered is not None and not e.time <= e.delivered < math.inf:
            raise ValueError("invalid delivery timestamp")
    pairs = []
    for direction in ("ON", "OFF"):
        a, b = ([i for i,e in enumerate(stream) if e.direction == direction] for stream in (truth, guesses))
        if not a or not b:
            continue
        if len(a)*len(b) > 4_000_000:
            raise ValueError("split at quiet intervals before matching a long recording")
        ta = np.array([truth[i].time for i in a], dtype=float)[:, None]
        tb = np.array([guesses[i].time for i in b], dtype=float)
        d = abs(ta-tb)
        # Include an exact decimal boundary despite rounding of the two timestamps.
        admissible = d <= tolerance + np.spacing(np.maximum(ta,tb))
        # One forbidden pair must cost more than all permitted time errors combined.
        costs = np.where(admissible, d, (min(d.shape)+1)*(tolerance+math.ulp(duration)))
        ii, jj = linear_sum_assignment(costs)
        pairs.extend((a[i], b[j]) for i,j in zip(ii, jj) if admissible[i,j])
    tp, fp, fn = len(pairs), len(guesses)-len(pairs), len(truth)-len(pairs)
    delays = [guesses[j].delivered-truth[i].time for i,j in pairs if guesses[j].delivered is not None]
    return dict(tp=tp, fp=fp, fn=fn, false_per_hour=fp*3600/duration,
                precision=tp/len(guesses) if guesses else None, recall=tp/len(truth) if truth else None,
                f1=2*tp/(2*tp+fp+fn) if truth or guesses else None,
                p95_delivery_s=float(np.quantile(delays,.95)) if delays else None, delivered_n=len(delays),
                matches=pairs, missed=sorted(set(range(len(truth)))-{i for i,_ in pairs}),
                spurious=sorted(set(range(len(guesses)))-{j for _,j in pairs}))


def evaluate(folder):
    meta = json.loads((folder/"manifest.json").read_text(encoding="utf-8"))
    truth = verify(folder, meta)
    with (folder/"predictions.csv").open(newline="", encoding="utf-8-sig") as f:
        rows = csv.DictReader(f)
        if not {"timestamp_s", "event_type"}.issubset(rows.fieldnames or []):
            raise ValueError("invalid prediction columns")
        predicted = [Event(float(r["timestamp_s"]), r["event_type"],
                           float(r["delivered_s"]) if r.get("delivered_s") else None) for r in rows]
    return score(truth, predicted, meta["duration_s"], meta["tolerance_s"])


if __name__ == "__main__":
    print(json.dumps(evaluate(Path(sys.argv[1])), indent=2, allow_nan=False))
