"""Numerical diagnostics for the supplied sketch; not ESP32 timing measurements.

Uses the sketch's Goertzel recurrence in Python double precision on ideal
calibrated currents. Does not emulate float32, ADC, clipping or serial hardware.
"""
import hashlib
import json
import math
from pathlib import Path

HERE = Path(__file__).resolve().parent


def magnitude(values, frequency):
    coefficient = 2 * math.cos(2 * math.pi * frequency / 4000)
    q1 = q2 = 0.0
    for value in values:
        q0 = coefficient * q1 - q2 + value
        q2, q1 = q1, q0
    return math.sqrt(max(0, q1*q1 + q2*q2 - coefficient*q1*q2)) * 2 / len(values)


def features(values, fundamental=50):
    h = [magnitude(values, fundamental*n) for n in [1, 3, 5, 7]]
    return {'h1_peak_a': h[0], 'denominator_above_sketch_guard': h[0] > .001,
            'partial_thd': math.hypot(*h[1:])/h[0] if h[0] > .001 else 0.0}


def main():
    source = HERE.parents[1] / 'archive/currentespcode/code'
    records = []
    for count in [640, 1600]:
        for f0 in [50, 50.2665, 60]:
            signal = [math.sqrt(2)*4.5*math.sin(2*math.pi*f0*i/4000) for i in range(count)]
            records.append({'samples': count, 'true_frequency_hz': f0,
                            'true_partial_thd': 0,
                            'fixed_50_hz': features(signal),
                            'frequency_matched': features(signal, f0)})
    # Reproduce the scheduling policy after an illustrative 5 ms synchronous
    # pause. Ten-microsecond loop/conversion time is an assumption, not measured.
    scheduled = 0
    now = 5000
    times = []
    while now < 10000:
        if now-scheduled >= 250:
            scheduled += 250
            times.append(now)
        now += 10
    report = {
        'source_sha256': hashlib.sha256(source.read_bytes()).hexdigest(),
        'scope': 'Ideal-signal mathematical probes; not compiled firmware or hardware validation',
        'harmonic_cases': records,
        'catchup_example': {'assumed_pause_us': 5000, 'assumed_loop_us': 10,
                            'target_period_us': 250, 'first_sample_times_us': times[:25],
                            'observed_min_interval_us': min(b-a for a,b in zip(times,times[1:]))},
    }
    assert records[0]['fixed_50_hz']['partial_thd'] < 1e-8
    assert records[4]['fixed_50_hz']['partial_thd'] > .004
    assert not records[5]['fixed_50_hz']['denominator_above_sketch_guard']
    assert report['catchup_example']['observed_min_interval_us'] < 250
    (HERE/'probe_results.json').write_text(json.dumps(report, indent=2)+'\n', encoding='utf-8')
    print('Synthetic frequency and scheduler probes passed; output:', HERE/'probe_results.json')


if __name__ == '__main__':
    main()
