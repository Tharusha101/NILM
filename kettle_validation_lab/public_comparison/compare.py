"""Compare local kettle summaries with completed WHITED kettle recordings."""
import argparse
import csv
import hashlib
import importlib.metadata
import json
from pathlib import Path
import platform
import sys

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from features import FEATURES, extract

HERE = Path(__file__).resolve().parent
LAB = HERE.parent
sys.path.insert(0, str(LAB))
from lab.validation import validate

def stats(frame):
    return {key: dict(n=len(frame), median=float(frame[key].median()),
                      minimum=float(frame[key].min()), maximum=float(frame[key].max()),
                      p05=float(frame[key].quantile(.05)), p95=float(frame[key].quantile(.95)))
            for key in FEATURES}

def mdtable(frame):
    rows = ['| '+' | '.join(map(str, frame.columns))+' |',
            '| '+' | '.join(['---']*len(frame.columns))+' |']
    for record in frame.itertuples(index=False, name=None):
        rows.append('| '+' | '.join(f'{v:.5g}' if isinstance(v,float) else str(v) for v in record)+' |')
    return '\n'.join(rows)

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--whited', type=Path, default=LAB.parents[1]/'datasets/WHITED/mirror')
    args = parser.parse_args()
    source = LAB/'data/raw/nilm_kettle_100_events.csv'
    out = HERE/'reports'
    out.mkdir(exist_ok=True)
    validation = validate(source)
    if validation['errors']:
        raise ValueError('Local fixture validation failed; do not compare invalid records')
    flagged_ids = [r['global_event'] for r in validation['review_candidates']]
    local = pd.read_csv(source)
    local['loaded_rms_a'] = np.where(local['type']=='ON', local['after_rms'], local['before_rms'])
    local['steady_peak_a'] = local['steady_peak']
    local['h1_peak_a'] = local['h1']  # Candidate peak-amplitude interpretation, not firmware-confirmed.
    local['partial_thd'] = local['thd']
    local['review_flag'] = local['global_event'].isin(flagged_ids)
    local.to_csv(out/'local_features.csv', index=False)
    records, unavailable, failures = [], [], []
    pinned = json.loads((HERE/'source_manifest.json').read_text())
    for item in pinned['files']:
        path = args.whited/item['file']
        if not path.exists() or not path.with_name(path.name+'.download.json').exists():
            unavailable.append(path.name)
            continue
        try:
            record = extract(path)
            if record['sha256'] != item['sha256']:
                raise ValueError('Waveform differs from pinned comparison source')
            records.append(record)
        except Exception as e:
            failures.append(dict(file=path.name, error=str(e)))
    if unavailable or failures:
        raise ValueError(f'Pinned comparison requires all source files: missing={unavailable}, failures={failures}')
    if not records:
        raise ValueError('No completed, verified, readable kettle recordings found')
    public = pd.DataFrame(records)
    public.to_csv(out/'whited_features.csv', index=False)
    usable = public[public['quality_flags']=='']
    if usable.empty:
        raise ValueError('All public recordings need quality review')
    instances = usable.groupby('instance')[FEATURES].median()
    instances.insert(0, 'recordings', usable.groupby('instance').size())
    instances.to_csv(out/'whited_instance_medians.csv')
    clean = local[~local['review_flag']]
    samples = {
        'local_ON_all': local[local.type=='ON'],
        'local_OFF_all': local[local.type=='OFF'],
        'local_OFF_without_four_preexisting_flags': clean[clean.type=='OFF'],
        'local_all': local,
        'local_without_four_preexisting_flags': clean,
        'WHITED_all_usable_recordings': usable,
        'WHITED_equal_weight_instance_medians': instances,
    }
    summaries = {name: stats(frame) for name,frame in samples.items()}
    versions = {name: importlib.metadata.version(name) for name in
                ['numpy','scipy','pandas','matplotlib','soundfile']}
    manifest = dict(python=platform.python_version(), packages=versions,
        local_source_sha256=validation['sha256'], feature_spec='exploratory-whited-kettle-v1',
        mirror_revision='4dd655880a58f74443fb2ecb0e7b60fe3d54b882',
        sources=[dict(file=r['source_file'],sha256=r['sha256']) for r in records],
        unavailable_receipts=unavailable, extraction_failures=failures,
        source_mapping_status='inferred: channel 0 voltage, channel 1 current; contradicts mirror README',
        target_sample_rate_hz=4000, selected_window_s=[1,2], subwindow_samples=800,
        resampling='scipy resample_poly, Kaiser beta=5; 40/441 for 44.1 kHz input',
        public_quality_flags=public.loc[public.quality_flags!='',['source_file','quality_flags']].to_dict('records'),
        local_preexisting_review_ids=flagged_ids, summaries=summaries)
    (out/'comparison.json').write_text(json.dumps(manifest,indent=2,allow_nan=False),encoding='utf-8')

    # Standalone scientific figures, not reconstructed local waveforms.
    plt.rcParams.update({'font.size':10, 'axes.spines.top':False, 'axes.spines.right':False})
    fig, axes = plt.subplots(2,2,figsize=(13,9),layout='constrained')
    labels = ['Local ON\n50 events','Local OFF\n46 unflagged events','WHITED\ninstance medians']
    panels = [('loaded_rms_a','Loaded current RMS (A; provisional units/scaling)',1),
              ('crest_factor','Crest factor',1),('partial_thd','Partial THD: H3/H5/H7 (%)',100),
              ('h3_ratio','Third harmonic / fundamental (%)',100)]
    for ax,(key,title,scale) in zip(axes.flat,panels):
        data = [samples['local_ON_all'][key]*scale,
                samples['local_OFF_without_four_preexisting_flags'][key]*scale,instances[key]*scale]
        boxes = ax.boxplot(data,tick_labels=labels,patch_artist=True,showfliers=True)
        for box,color in zip(boxes['boxes'],['#93c5fd','#bfdbfe','#86efac']):
            box.set_facecolor(color)
        ax.scatter(np.full(len(instances),3),instances[key]*scale,color='#166534',s=22,zorder=3)
        ax.set_title(title,loc='left',fontweight='bold')
        ax.grid(axis='y',alpha=.2)
    fig.suptitle('Preliminary kettle feature comparison\nPublic steady windows vs local event summaries; firmware feature parity unverified',fontsize=16)
    fig.text(.5,-.025,'Four pre-existing local review events (6, 22, 26, 36) are retained in the report, but omitted from these OFF boxes.\nWHITED dots represent distinct filename groups; repeated recordings are not independent devices.',ha='center',fontsize=10)
    fig.savefig(out/'feature_comparison.png',dpi=160,bbox_inches='tight')
    fig.savefig(out/'feature_comparison.svg',bbox_inches='tight')
    svg = out/'feature_comparison.svg'
    svg.write_bytes(('\n'.join(line.rstrip() for line in svg.read_text(encoding='utf-8').splitlines())+'\n').encode('utf-8'))
    plt.close(fig)

    fig, axes = plt.subplots(1,2,figsize=(13,6),layout='constrained')
    group_names = list(instances.index)
    for ax,key,title in zip(axes,['loaded_rms_a','crest_factor'],['Loaded RMS (A; provisional)','Crest factor']):
        med = instances[key].to_numpy()
        low = usable.groupby('instance')[key].min().reindex(instances.index).to_numpy()
        high = usable.groupby('instance')[key].max().reindex(instances.index).to_numpy()
        yy = np.arange(len(instances))
        ax.errorbar(med,yy,xerr=[med-low,high-med],fmt='o',color='#15803d',capsize=3,label='Public median and full recording range')
        ax.axvspan(clean[key].quantile(.05),clean[key].quantile(.95),color='#3b82f6',alpha=.2,label='Local unflagged 5th–95th percentile')
        ax.axvline(clean[key].median(),color='#2563eb',linestyle='--',label='Local unflagged median')
        ax.set_yticks(yy,group_names if ax is axes[0] else [])
        ax.set_xlabel(title)
        ax.grid(axis='x',alpha=.2)
    axes[1].legend(loc='upper center',bbox_to_anchor=(.5,-.14),fontsize=9)
    fig.suptitle('Similar current does not necessarily mean matching waveform features',fontsize=15)
    fig.savefig(out/'by_kettle_instance.png',dpi=160,bbox_inches='tight')
    plt.close(fig)

    cols = ['loaded_rms_a','crest_factor','h3_ratio','h5_ratio','h7_ratio','partial_thd']
    table = pd.DataFrame({name:frame[cols].median() for name,frame in samples.items()
                         if name in ['local_ON_all','local_OFF_all','local_OFF_without_four_preexisting_flags','WHITED_equal_weight_instance_medians']}).T.reset_index(names='Group')
    closest = (instances.loaded_rms_a-clean.loaded_rms_a.median()).abs().idxmin()
    matched = instances.loc[closest]
    review = local[local.review_flag][['global_event','type','loaded_rms_a','crest_factor','partial_thd']]
    text = f'''# Preliminary kettle comparison

Compared **{len(local)} local event summaries** with **{len(public)} completed WHITED kettle recordings**
in **{len(instances)} filename-derived device/location/kit groups**. This is an exploratory comparison,
not a calibration pass/fail test or trained appliance classifier.

## Main findings

- Local unflagged loaded-current median: **{clean.loaded_rms_a.median():.3f} A** (units assumed from the project).
- The nearest public group by RMS alone is **{closest}**, with median **{matched.loaded_rms_a:.3f} A**.
  Its crest-factor median is **{matched.crest_factor:.4f}**, versus local **{clean.crest_factor.median():.4f}**.
  Being nearest in current does not establish a matching appliance or correct calibration.
- Local unflagged partial-THD median is **{100*clean.partial_thd.median():.3f}%**;
  the median of the public device-group medians is **{100*instances.partial_thd.median():.3f}%**.
- The four existing review events remain visible below. None was deleted from the local dataset.
- **A definitive match is not established.** Different kettles, sensors, waveform windows and
  peak/harmonic implementations can produce these differences. Local raw waveforms and firmware
  definitions are needed to separate hardware effects from appliance differences.

## Summary medians

Harmonic ratios and partial THD below are fractions, not percentages.
Public medians weight each device group equally. Local ON/OFF rows remain separate.

{mdtable(table)}

## Per-public-kettle medians

{mdtable(instances.reset_index()[['instance','recordings','loaded_rms_a','crest_factor','partial_thd']])}

## Existing local review events (all OFF)

{mdtable(review)}

These flags were established before inspecting the public dataset. The unflagged sensitivity
view contains {len(clean)} rows; all {len(local)} rows are retained in `local_features.csv` and all-row
summaries remain in `comparison.json`. No new measurement is automatically rejected because
it differs from WHITED. No statistical significance, accuracy or matching percentage is claimed.

## Channel-order discrepancy and calibration limits

The mirror README calls the left channel current and right channel voltage. The downloaded
kettle signals contradict that description: channel 0 is already present during the first
60 ms, while channel 1 rises with the appliance. Applying the retained kit factors to channel
0 as voltage gives {public.voltage_rms_v.min():.1f}–{public.voltage_rms_v.max():.1f} V RMS.
This report **infers channel 0 = voltage and channel 1 = current** and stores per-file baseline
ratios for inspection. This is not an independently confirmed correction to the original dataset.
Absolute ampere values therefore remain provisional. Scale-invariant ratios still depend on
having identified the current channel correctly and on sensor frequency response.

Factor provenance: the mirror's `_readme.txt` gives MK1 current factor 61.4835 and MK2 60.200
for normalized floating-point FLAC samples (with voltage factors 1033.64 and 861.15).
No local calibration coefficient was fitted to force the datasets to agree.
Filename region r9 is not explained in that legacy readme; country is not invented.

## Reproducible method

1. Validate the unchanged local fixture and retain its SHA-256: `{validation['sha256']}`.
2. Use only complete WHITED `.flac` files with download receipts; recheck SHA-256 before reading.
3. Read stereo float samples; use kit-specific scaling and the explicit channel interpretation above.
4. Apply SciPy polyphase anti-alias filtering and resample 44.1 kHz to 4 kHz (40/441).
5. Estimate mains frequency from the voltage waveform in recording seconds 1–2.
   Observed range: {public.mains_frequency_hz.min():.4f}–{public.mains_frequency_hz.max():.4f} Hz.
6. Divide current seconds 1–2 into five 200 ms windows. Fit DC plus sine/cosine terms at the
   measured fundamental and harmonics 3, 5 and 7. Remove fitted DC for RMS/absolute-peak features.
   Store the median of the five feature values as one row per recording; do not treat windows
   as independent examples. `h1_peak_a` uses peak-amplitude normalization.
7. Define partial THD as `sqrt(h3_ratio**2 + h5_ratio**2 + h7_ratio**2)` to correspond to the
   stored local formula; this is not full-spectrum THD.
8. Map local loaded RMS to `after_rms` for ON and `before_rms` for OFF. Local `h1` is shown as
   a candidate peak-amplitude equivalent only; its normalization is not confirmed.
9. Report all local rows, direction-specific rows, and the pre-existing review-flag sensitivity
   view. Show per-public-device results instead of treating repeated starts as independent units.

The 200 ms public analysis window is a declared exploratory choice, **not the unprovided ESP32
feature window**. The detector's 20 ms RMS window does not specify how the CSV's harmonics and
peaks were calculated. The fixed 1–2 s region is checked for load stability, but is not an
independent event label. Public ON-state steady signatures can be compared with local pre-OFF
steady summaries; that does not create public OFF transitions or validate OFF event detection.
Startup peak, startup duration, startup ratio and event delta matching are deliberately not
asserted without common onset/window definitions. No local waveform has been reconstructed.

## Coverage and exclusions

- Public extraction failures: {len(failures)}; public files with quality flags: {len(public)-len(usable)}.
- Files without completed receipts: {len(unavailable)}.
- PLAID/HIFDA/BLUED waveform archives were still partial when this analysis began and are not
  analyzed here. WHITED is a mirror whose inventory differs from the official v1.1 count.
- Exact paths, hashes, package versions, individual features, quality flags and summaries are
  saved alongside this report in CSV/JSON. Digital full-scale checks cannot rule out analog clipping.

## Figures

![Feature comparison](feature_comparison.png)

![Comparison by public kettle](by_kettle_instance.png)

## Sources

- [WHITED official source](https://www.cs.cit.tum.de/dis/resources/whited/).
- [Pinned mirror README](https://huggingface.co/datasets/maduschek/WHITED/blob/4dd655880a58f74443fb2ecb0e7b60fe3d54b882/README.md).
- [Pinned legacy scaling notes](https://huggingface.co/datasets/maduschek/WHITED/blob/4dd655880a58f74443fb2ecb0e7b60fe3d54b882/_readme.txt).
- [SciPy resample_poly](https://docs.scipy.org/doc/scipy/reference/generated/scipy.signal.resample_poly.html).

## Next inputs

Obtain the local kettle's rated wattage, raw calibrated current around ON/OFF events, the
firmware feature code and calibration metadata. Recalculate both datasets with one shared
extractor before deciding whether measured differences indicate a hardware problem.
'''
    (out/'REPORT.md').write_text(text,encoding='utf-8')
    from report_details import extend_report
    extend_report(out, local, public, args.whited)
    print(f'Compared {len(local)} local events and {len(public)} public recordings ({len(instances)} groups).')
    print(table.to_string(index=False))
    print('Report:', out/'REPORT.md')
    if failures:
        print('Extraction failures:', failures)

if __name__ == '__main__':
    main()
