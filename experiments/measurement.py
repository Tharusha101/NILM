"""Host AC reference, independent of firmware Goertzel. Contiguous, aligned windows only."""
import argparse
import csv
import hashlib
import json
from pathlib import Path

import numpy as np
from scipy.optimize import minimize_scalar
from scipy.signal import resample_poly
from threadpoolctl import threadpool_limits


def _basis(t, hz):
    phase = 2*np.pi*hz*t[:, None]*np.arange(1, 14)
    return np.column_stack([np.ones(len(t)), np.cos(phase), np.sin(phase)])


def _phasors(t, x, hz):
    coef = np.linalg.lstsq(_basis(t, hz), x, rcond=None)[0]
    return (coef[1:14]-1j*coef[14:])/np.sqrt(2)


@threadpool_limits.wrap(limits=1)
def measure(t, current, voltage=None, *, fs=4000, clipped=False):
    """Seconds, calibrated A and V. Zero-mean AC convention. Last sample covers one interval."""
    t, i = np.asarray(t, float), np.asarray(current, float)
    v = None if voltage is None else np.asarray(voltage, float)
    if clipped or not np.isfinite(fs) or fs <= 2*52*13:
        raise ValueError("clipped or insufficient sampling bandwidth")
    if t.ndim != 1 or not .2*fs <= len(t) <= 2*fs:
        raise ValueError("use a 0.2 to 2 s window")
    for signal in (t, i, v):
        if signal is not None and (signal.shape != t.shape or not np.isfinite(signal).all()):
            raise ValueError("invalid readings or unsynchronized channels")
    if np.max(np.abs(np.diff(t)*fs-1)) > .01:
        raise ValueError("missing sample or timing error >1%")
    t = t-t[0]
    i = i-i.mean()
    if v is not None:
        v = v-v.mean()
    ref = v if v is not None else i
    # Search a bounded band around nominal 50 Hz. Fit DC and harmonics together
    # to avoid noninteger-window leakage biasing a lone fundamental projection.
    def residual(freq):
        design = _basis(t, freq)
        coef = np.linalg.lstsq(design, ref, rcond=None)[0]
        return np.mean((design @ coef - ref)**2)

    if np.max(np.abs(ref)) > 1e-10:
        coarse = np.arange(48, 52.01, .1)
        power = abs(np.exp(-2j*np.pi*coarse[:, None]*t) @ ref)
        f0 = coarse[power.argmax()]
        hz = float(minimize_scalar(residual, bounds=(f0-.2, f0+.2), method="bounded",
                                   options={"xatol": 1e-9}).x)
        if not 48 <= hz <= 52:
            raise ValueError("outside reference band")
    else:
        hz = None
    hi = _phasors(t, i, hz or 50.)
    rms = float(np.sqrt(np.mean(i*i)))
    result = dict(irms=rms, crest=float(np.max(abs(i))/rms) if rms else None, hz=hz,
                  harmonic_rms=abs(hi).tolist(), peak_a=float(np.max(abs(i))),
                  thd_2_13=float(np.linalg.norm(hi[1:])/abs(hi[0])) if abs(hi[0])>1e-10 else None)
    if v is not None:
        vrms = float(np.sqrt(np.mean(v*v)))
        p, s = float(np.mean(v*i)), vrms*rms
        hv = _phasors(t, v, hz or 50.)
        result.update(vrms=vrms, watts=p, va=s, pf=p/s if s else None,
                      q1_var=float((hv[0]*hi[0].conjugate()).imag) if hz else None,
                      wh=p*len(t)/fs/3600)
    return result


def tdha_window(path):
    """First 12 consecutive paired TDHA cycles >1 A. Trim both ends after resampling."""
    from ml.model_v4.sources import tdha

    block = []
    digest = hashlib.sha256()
    with path.open("rb") as source:
        def lines():
            for raw in source:
                digest.update(raw)
                yield raw.decode("utf-8", errors="replace")

        for idx, _, v, i in tdha.cycles(lines()):
            if block and (block[-1][0]+1) % 256 != idx:
                block.clear()
            if not np.isfinite(v).all() or not np.isfinite(i).all() or np.std(i) <= 1:
                block.clear()
                continue
            block.append((idx, v, i))
            if len(block) == 12:
                break
    if len(block) < 12:
        raise ValueError("no qualifying paired recording")
    v, i = (np.concatenate([r[j] for r in block]).astype(float) for j in [1, 2])
    out = {"source": path.name, "prefix_bytes_sha256": digest.hexdigest(),
           "first_cycle": block[0][0], "timing": "nominal, cycle counter checked, rails unverified"}
    for label, fs, x, y in [("native", 51200, i[1024:-1024], v[1024:-1024]),
                             ("downsampled", 4000, resample_poly(i, 5, 64)[80:-80],
                              resample_poly(v, 5, 64)[80:-80])]:
        out[label] = measure(np.arange(len(x))/fs, x, y, fs=fs)
    return out


def from_csv(path, fs):
    with path.open(newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    if not rows or any(r.get("clipped") != "0" for r in rows):
        raise ValueError("need explicit unclipped samples")
    keys = ["timestamp_s", "current_a"] + (["voltage_v"] if "voltage_v" in rows[0] else [])
    return measure(*[[float(r[k]) for r in rows] for k in keys], fs=fs)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path", type=Path)
    parser.add_argument("--tdha", action="store_true")
    parser.add_argument("--fs", type=float, default=4000)
    args = parser.parse_args()
    print(json.dumps(tdha_window(args.path) if args.tdha else from_csv(args.path, args.fs),
                     allow_nan=False, indent=2))
