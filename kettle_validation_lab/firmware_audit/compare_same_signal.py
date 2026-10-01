"""Compare fixed-frequency Goertzel with public fitting on identical WHITED samples.

No ADC/timing emulator. Both algorithms use the same DC-adjusted 200 ms windows.
This isolates harmonic estimation; it does not replay the full event sketch.
"""
import csv
import hashlib
import json
from pathlib import Path
import statistics
import sys

import numpy as np
import soundfile as sf

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent/'public_comparison'))
from features import FACTORS, FEATURES, NAME, extract, resample_stereo, window_features
from probe import features as fixed_features


def main():
    root = HERE.parents[1]
    public = HERE.parent/'public_comparison'
    sources = root.parent/'datasets/WHITED/mirror'
    manifest = json.loads((public/'source_manifest.json').read_text())
    with (public/'reports/whited_features.csv').open(newline='') as stream:
        saved = {r['source_file']: r for r in csv.DictReader(stream)}
    rows, max_error = [], 0.0
    for item in manifest['files']:
        path = sources/item['file']
        actual = extract(path)
        assert actual['sha256'] == item['sha256']
        max_error = max(max_error, *(abs(actual[f]-float(saved[path.name][f])) for f in FEATURES))
        data, rate = sf.read(path, dtype='float64', always_2d=True)
        kit = NAME.fullmatch(path.stem).group(3)
        current = resample_stereo(data, rate)[:, 1]*FACTORS[kit][1]
        fixed, fitted = [], []
        for start in range(4000, 8000, 800):
            values = current[start:start+800]
            t = np.arange(len(values))/4000
            f0 = actual['mains_frequency_hz']
            design = np.column_stack([np.ones(len(t))]+[
                trig(2*np.pi*f0*h*t) for h in [1,3,5,7] for trig in [np.sin,np.cos]])
            dc = np.linalg.lstsq(design, values, rcond=None)[0][0]
            fixed.append(fixed_features((values-dc).tolist())['partial_thd'])
            fitted.append(window_features(values, 4000, f0)['partial_thd'])
        rows.append({'source_file': path.name, 'instance': actual['instance'],
                     'frequency_hz': f0, 'fixed_50_partial_thd': statistics.median(fixed),
                     'fitted_partial_thd': statistics.median(fitted)})
    assert max_error < 1e-6, max_error
    groups = sorted({r['instance'] for r in rows})
    group_rows = [{'instance': g, **{key: statistics.median(r[key] for r in rows if r['instance']==g)
                                   for key in ['fixed_50_partial_thd','fitted_partial_thd']}}
                  for g in groups]
    result = {'recordings_verified_and_reproduced': len(rows),
              'maximum_absolute_feature_difference_from_committed_table': max_error,
              'source_sha256': hashlib.sha256((root/'archive/currentespcode/code').read_bytes()).hexdigest(),
              'scope': 'Same DC-adjusted 200 ms WHITED samples; Python double precision; no ADC or timing emulation',
              'group_medians': group_rows, 'records': rows}
    (HERE/'same_signal_results.json').write_text(json.dumps(result, indent=2)+'\n', encoding='utf-8')
    print(json.dumps({k:v for k,v in result.items() if k!='records'}, indent=2))


if __name__ == '__main__':
    main()
