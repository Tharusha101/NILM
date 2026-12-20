"""Frozen TDHA detector audit. No training or fitting to the relay annotations."""
import csv
import hashlib
import json
import subprocess
import sys
from collections import Counter
from datetime import datetime
from pathlib import Path

import numpy as np

from experiments.protocol import Event, score
from ml.model_v4.sources.tdha import I_SCALE, N_CYC

DURATION = 600
DIR = Path(__file__).resolve().parents[1] / "data/public/Transient dataset/WaterHeater"


def read_cycles(path):
    digest = hashlib.sha256()
    stats, gaps = [], 0
    start = previous = None
    with path.open("rb") as f:
        for line in f:
            digest.update(line)
            row = line.split(b",", 7)
            if len(row) != 8 or row[5] != b"2":
                continue
            now = datetime.strptime(row[3].decode(), "%Y/%m/%d %H:%M:%S.%f")
            if start is None:
                start = now
            t = (now-start).total_seconds()
            if t >= DURATION:
                break
            idx = int(row[4])
            if t < 0 or (stats and t < stats[-1][0]):
                raise ValueError("non-monotonic receiver clock")
            gap = previous is not None and (idx - previous) % 256 != 1
            gaps += int(gap)
            previous = idx
            values = np.fromstring(row[7].strip(), dtype=float, sep="|")
            if len(values) != N_CYC or not np.isfinite(values).all():
                raise ValueError("bad TDHA cycle")
            stats.append((t, int(gap), np.std(values)*I_SCALE))
        else:
            raise ValueError("incomplete recording")
    return start, stats, gaps, digest.hexdigest()


def detect(executable, stats):
    rows = "".join(f"{gap} {amps:.9g}\n" for _, gap, amps in stats)
    stdout = subprocess.run([str(executable)], input=rows, text=True, capture_output=True,
                            check=True).stdout
    events, kinds = [], Counter()
    for line in stdout.splitlines():
        index, direction, kind = line.split()
        events.append(Event(stats[int(index)][0], direction))
        kinds[kind] += 1
    return events, kinds


def run(executable):
    stamp, stats, gaps, digest = read_cycles(DIR/"Water-heater_2.csv")
    events, kinds = detect(executable, stats)
    # Do not access the independent sign file until after prediction.
    truth, report = [], {}
    sign = DIR/"Water-heater_sign_2.csv"
    with sign.open(encoding="utf-8-sig", newline="") as f:
        for row in csv.DictReader(f):
            when = datetime.strptime(row["Time"], "%Y/%m/%d %H:%M:%S.%f")
            t = (when-stamp).total_seconds()
            if 0 <= t < DURATION:
                truth.append(Event(t, {"1-0":"OFF","1-1":"ON"}[row["event"]]))
    for tolerance in [.100, .500]:
        r = score(truth, events, DURATION, tolerance)
        offsets = [events[j].time-truth[i].time for i,j in r.pop("matches")]
        r["receiver_minus_relay_seconds_p05_p50_p95"] = (
            np.quantile(offsets,[.05,.5,.95]).tolist() if offsets else None)
        report[str(tolerance)] = r
    return dict(recording="Water-heater_2.csv", prefix_sha256=digest,
                labels_sha256=hashlib.sha256(sign.read_bytes()).hexdigest(),
                receiver_start=stamp.isoformat(), seconds=DURATION, cycles=len(stats),
                counter_breaks=gaps, max_receive_gap_s=float(np.max(np.diff([r[0] for r in stats]))),
                reference=Counter(e.direction for e in truth), detector=kinds, by_tolerance_s=report)


if __name__ == "__main__":
    print(json.dumps(run(Path(sys.argv[1]).resolve()),indent=2,allow_nan=False))
