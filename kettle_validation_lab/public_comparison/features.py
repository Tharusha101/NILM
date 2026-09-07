"""Exploratory WHITED kettle features; not the unprovided ESP32 extractor."""
import hashlib
import json
import math
from pathlib import Path
import re

import numpy as np
from scipy.optimize import minimize_scalar
from scipy.signal import resample_poly
import soundfile as sf

FACTORS = {'MK1': (1033.64, 61.4835), 'MK2': (861.15, 60.2), 'MK3': (988.926, 60.9562)}
NAME = re.compile(r'^Kettle_(.+)_(r\d+)_(MK[123])_(\d{14})$')
FS = 4000
FEATURES = ['loaded_rms_a', 'steady_peak_a', 'crest_factor', 'h1_peak_a',
            'h3_ratio', 'h5_ratio', 'h7_ratio', 'partial_thd']

def verified_source(path):
    path = Path(path)
    receipt = json.loads(path.with_name(path.name + '.download.json').read_text(encoding='utf-8'))
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    if receipt.get('status') != 'complete' or receipt.get('actual_size') != path.stat().st_size:
        raise ValueError('Missing completed download or mismatched size')
    if receipt.get('sha256') != digest:
        raise ValueError('Downloaded waveform SHA-256 does not match receipt')
    return digest

def frequency(signal, fs):
    signal = np.asarray(signal, dtype=float)
    if signal.ndim != 1 or len(signal) < fs // 2 or not np.isfinite(signal).all():
        raise ValueError('Frequency estimation requires a finite half-second signal')
    if np.std(signal) < 1e-8:
        raise ValueError('No AC signal for frequency estimation')
    t = np.arange(len(signal)) / fs
    bins = np.fft.rfftfreq(len(signal), 1 / fs)
    amplitude = abs(np.fft.rfft(signal - signal.mean()))
    use = (bins >= 45) & (bins <= 65)
    initial = bins[use][np.argmax(amplitude[use])]
    def loss(f):
        design = np.column_stack([np.ones(len(t)), np.sin(2*np.pi*f*t), np.cos(2*np.pi*f*t)])
        fit = design @ np.linalg.lstsq(design, signal, rcond=None)[0]
        return np.mean((signal-fit)**2)
    result = minimize_scalar(loss, bounds=(initial-.8, initial+.8), method='bounded',
                             options={'xatol': 1e-8})
    if not result.success:
        raise ValueError('Frequency fit failed')
    return float(result.x)

def window_features(current, fs, f0):
    current = np.asarray(current, dtype=float)
    if current.ndim != 1 or len(current) < 32 or not np.isfinite(current).all():
        raise ValueError('Invalid feature window')
    if not (0 < f0 < fs/14):
        raise ValueError('Seventh harmonic must be below Nyquist')
    t = np.arange(len(current)) / fs
    harmonics = [1, 3, 5, 7]
    design = np.column_stack([np.ones(len(t))] +
        [trig(2*np.pi*f0*h*t) for h in harmonics for trig in (np.sin, np.cos)])
    coeff = np.linalg.lstsq(design, current, rcond=None)[0]
    # Remove fitted DC, not the baseline RMS; preserve physical load amplitude.
    ac = current - coeff[0]
    rms = float(np.sqrt(np.mean(ac**2)))
    amps = np.hypot(coeff[1::2], coeff[2::2])
    if rms <= 1e-8 or amps[0] <= 1e-8:
        raise ValueError('Near-zero window cannot support ratios')
    peak = float(np.max(np.abs(ac)))
    ratios = amps[1:] / amps[0]
    return dict(loaded_rms_a=rms, steady_peak_a=peak, crest_factor=peak/rms,
                h1_peak_a=float(amps[0]), h3_ratio=float(ratios[0]),
                h5_ratio=float(ratios[1]), h7_ratio=float(ratios[2]),
                partial_thd=float(np.linalg.norm(ratios)))

def resample_stereo(data, fs):
    data = np.asarray(data, dtype=float)
    if data.ndim != 2 or data.shape[1] != 2 or not np.isfinite(data).all():
        raise ValueError('Expected finite stereo waveform')
    if fs < FS:
        raise ValueError('Refuse to invent 4 kHz detail by upsampling')
    factor = math.gcd(fs, FS)
    return resample_poly(data, FS//factor, fs//factor, axis=0, window=('kaiser', 5.0))

def extract(path, start_s=1, stop_s=2, window_samples=800):
    if not (0 <= start_s < stop_s) or not isinstance(window_samples, int) or window_samples < 32:
        raise ValueError('Invalid comparison window configuration')
    start_sample, stop_sample = round(start_s*FS), round(stop_s*FS)
    if (stop_sample-start_sample) < window_samples:
        raise ValueError('Analysis interval shorter than one feature window')
    path = Path(path)
    match = NAME.fullmatch(path.stem)
    if not match:
        raise ValueError('Unrecognized kettle filename / measurement kit')
    model, region, kit, timestamp = match.groups()
    digest = verified_source(path)
    data, source_fs = sf.read(path, dtype='float64', always_2d=True)
    if len(data)/source_fs < stop_s+.1:
        raise ValueError('Recording lacks the selected steady window and end margin')
    resampled = resample_stereo(data, source_fs)
    # Explicit, audited interpretation: channel 0=voltage; channel 1=current.
    # The mirror README reverses these. Record-level guards check our inference.
    vfactor, ifactor = FACTORS[kit]
    v, i = resampled[:, 0]*vfactor, resampled[:, 1]*ifactor
    pre = resampled[:int(.06*FS)]
    steady = resampled[start_sample:stop_sample]
    ratios = np.sqrt(np.mean(pre**2, axis=0)) / np.sqrt(np.mean(steady**2, axis=0))
    voltage_rms = float(np.sqrt(np.mean(v[start_sample:stop_sample]**2)))
    f0 = frequency(v[start_sample:stop_sample], FS)
    # Non-overlapping complete windows, summarized to one row per recording.
    windows = [window_features(i[start:start+window_samples], FS, f0)
               for start in range(start_sample, stop_sample-window_samples+1, window_samples)]
    values = {name: float(np.median([w[name] for w in windows])) for name in FEATURES}
    variation = float(np.std([w['loaded_rms_a'] for w in windows]) /
                      np.mean([w['loaded_rms_a'] for w in windows]))
    flags = []
    if not (.8 <= ratios[0] <= 1.2 and ratios[1] < .2):
        flags.append('channel_order_or_pre_event_baseline_needs_review')
    if not (180 <= voltage_rms <= 270):
        flags.append('scaled_voltage_outside_exploratory_180_270V_guard')
    if np.any(np.abs(data) >= 1-1/32768):
        flags.append('digital_full_scale_reached')
    if variation > .05:
        flags.append('steady_window_rms_variation_above_5_percent')
    return dict(source_file=path.name, sha256=digest, instance=f'{model}_{region}_{kit}',
                model=model, region=region, kit=kit, recorded_timestamp=timestamp,
                source_sample_rate_hz=source_fs, duration_s=len(data)/source_fs,
                analysis_start_s=start_s, analysis_stop_s=stop_s,
                window_samples=window_samples, analysis_windows=len(windows),
                mains_frequency_hz=f0, voltage_rms_v=voltage_rms,
                channel0_pre_to_steady_rms=float(ratios[0]),
                channel1_pre_to_steady_rms=float(ratios[1]),
                steady_rms_cv=variation, quality_flags=';'.join(flags), **values)
