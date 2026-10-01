"""Isolate H3 estimator, quantization, window and timing effects.

Host numerical experiments, not compiled MCU tests. Float32 operations follow
the sketch's recurrence; platform cosf/rounding may differ. Raw ESP32 timing,
noise, offset drift and analog transfer response remain unmeasured.
"""
import csv
import hashlib
import json
import math
from pathlib import Path
import statistics
import sys

import numpy as np
import soundfile as sf

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE.parent/'public_comparison'))
from features import FACTORS, NAME, resample_stereo, verified_source, window_features

SOURCE_SHA = 'dc924328e477e20ec930fff15e5cfd00dd037e7103909fedad0c6c123352633c'


def goertzel32(values, frequency):
    f = np.float32
    omega = f(2 * math.pi * frequency / 4000)
    coefficient = f(f(2) * f(np.cos(omega)))
    q1 = q2 = f(0)
    for value in values:
        q0 = f(f(f(coefficient*q1)-q2)+f(value))
        q2, q1 = q1, q0
    square = f(f(f(q1*q1)+f(q2*q2))-f(f(coefficient*q1)*q2))
    return float(f(f(np.sqrt(max(f(0), square)))*f(f(2)/f(len(values)))))


def result(values):
    h1, h3 = (goertzel32(values, frequency) for frequency in [50, 150])
    return {'h1_peak_a': h1, 'h3_peak_a': h3,
            'h3_ratio': h3/h1 if h1 > .001 else None}


def quantize(values):
    # Input is an ideal calibrated current; this is an assumed ADC encoding.
    f = np.float32
    step = float(f(f(3.3)/f(4095))*f(13.18))
    codes = np.rint(np.asarray(values)/step+2062)
    if np.any((codes < 0) | (codes > 4095)):
        raise ValueError('Synthetic input exceeds assumed ADC range')
    centered = codes.astype(np.float32)-f(2062)
    return ((centered*f(f(3.3)/f(4095)))*f(13.18)).astype(np.float32)


def catchup_times(count, pause_us):
    # Illustrative 10 us read/loop cost and pause after every 80 reads. The
    # sketch's actual finishCycle/Serial cost is NOT known or assumed equal.
    times = []
    deadline = now = 250
    for index in range(count):
        times.append(now/1e6)
        deadline += 250
        now = max(deadline, now+10+(pause_us if (index+1)%80 == 0 else 0))
    return np.asarray(times)


def main():
    assert hashlib.sha256((ROOT/'archive/currentespcode/code').read_bytes()).hexdigest() == SOURCE_SHA
    synthetic = []
    for count in [640, 1600]:
        t = np.arange(count)/4000
        for f0, true_h3 in [(50, 0), (50, .02), (50.2665, 0)]:
            x = math.sqrt(2)*4.5*(np.sin(2*np.pi*f0*t)+true_h3*np.sin(6*np.pi*f0*t))
            direct = result(x)
            quantized = result(quantize(x))
            if f0 == 50:
                assert abs(direct['h3_ratio']-true_h3) < .0001
                assert abs(quantized['h3_ratio']-true_h3) < .0003
            synthetic.append({'count': count, 'frequency_hz': f0, 'true_h3_ratio': true_h3,
                              'float32': direct, 'float32_and_adc_quantization': quantized})
    timing = []
    for pause in [0, 100, 250, 500, 1000, 2000, 5000]:
        t = catchup_times(1600, pause)
        x = math.sqrt(2)*4.5*np.sin(2*np.pi*50*t)
        timing.append({'assumed_pause_every_80_reads_us': pause,
                       'minimum_interval_us': float(np.diff(t).min()*1e6),
                       'maximum_interval_us': float(np.diff(t).max()*1e6),
                       'pure_sine_result': result(x)})
    public_dir = HERE.parent/'public_comparison'
    with (public_dir/'reports/whited_features.csv').open(newline='') as stream:
        rows = list(csv.DictReader(stream))
    public_results = []
    for index, row in enumerate(rows):
        path = ROOT.parent/'datasets/WHITED/mirror'/row['source_file']
        assert verified_source(path) == row['sha256']
        data, fs = sf.read(path, dtype='float64', always_2d=True)
        kit = NAME.fullmatch(path.stem).group(3)
        current = resample_stereo(data, fs)[:, 1]*FACTORS[kit][1]
        # The same arbitrary 1 s start for both methods: not estimated trigger
        # timing. Real firmware ON/OFF windows are not reconstructible here.
        for count in [640, 1600]:
            x = current[4000:4000+count]
            fitted = window_features(x, 4000, float(row['mains_frequency_hz']))
            adc = result(quantize(x))
            public_results.append({'source_file': row['source_file'], 'instance': row['instance'],
                                   'count': count, 'fitted_h3_ratio': fitted['h3_ratio'],
                                   'fixed_float32_adc_h3_ratio': adc['h3_ratio']})
        if (index+1)%20 == 0:
            print(f'{index+1}/{len(rows)} public recordings checked', flush=True)
    summaries = []
    for count in [640, 1600]:
        for group in sorted({r['instance'] for r in public_results}):
            subset = [r for r in public_results if r['count']==count and r['instance']==group]
            summaries.append({'instance': group, 'count': count,
                              **{f: statistics.median(r[f] for r in subset)
                                 for f in ['fitted_h3_ratio','fixed_float32_adc_h3_ratio']}})
    report = {'source_sha256': SOURCE_SHA, 'board_corrected_by_user': 'ESP32-C3 SuperMini',
              'scope': __doc__, 'synthetic': synthetic, 'illustrative_timing': timing,
              'public_same_window_group_medians': summaries, 'public_recordings': public_results}
    (HERE/'h3_results.json').write_text(json.dumps(report, indent=2, allow_nan=False)+'\n', encoding='utf-8')
    print(json.dumps({'synthetic': synthetic, 'timing': timing,
                      'nearest_group': [r for r in summaries if r['instance']=='WKF-818B_r9_MK2']}, indent=2))


if __name__ == '__main__':
    main()
