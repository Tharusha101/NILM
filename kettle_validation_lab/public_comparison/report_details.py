"""Generate reviewer-facing tables and evidence from the comparison data."""
from pathlib import Path
import json

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from features import FEATURES, extract

def table(frame):
    def value(v):
        return f'{v:.6g}' if isinstance(v,(float,np.floating)) else str(v)
    return '\n'.join(['| '+' | '.join(frame.columns)+' |',
        '| '+' | '.join(['---']*len(frame.columns))+' |']+
        ['| '+' | '.join(map(value,row))+' |' for row in frame.itertuples(index=False,name=None)])

def extend_report(out, local, public, whited):
    clean = local[~local.review_flag]
    groups = public[public.quality_flags==''].groupby('instance')[FEATURES].median()
    nearest = (groups.loaded_rms_a-clean.loaded_rms_a.median()).abs().idxmin()
    reference = public[(public.instance==nearest)&(public.quality_flags=='')]
    comparison = []
    for name in FEATURES:
        a,b = clean[name].median(), reference[name].median()
        comparison.append({'Feature':name,'Local median (96)':a,'Nearest RMS group median (10)':b,
                           'Local minus reference':a-b,'Difference / reference (%)':100*(a-b)/b})
    comparison = pd.DataFrame(comparison)
    comparison.to_csv(out/'nearest_group_comparison.csv',index=False)
    summary_rows=[]
    for label,frame in [('Local all 100',local),('Local unflagged 96',clean),
                        ('WHITED all 89',public[public.quality_flags=='']),('WHITED 9 group medians',groups)]:
        for feature in FEATURES:
            v=frame[feature]
            summary_rows.append({'Group':label,'Feature':feature,'N':len(v),'Median':v.median(),
                                 'P05':v.quantile(.05),'P95':v.quantile(.95),'Min':v.min(),'Max':v.max()})
    summaries=pd.DataFrame(summary_rows)
    summaries.to_csv(out/'distribution_summary.csv',index=False)
    session_rows=[]
    for (session,direction),frame in local.groupby(['session','type'],sort=True):
        normal=frame[~frame.review_flag]
        session_rows.append({'Session':int(session),'Direction':direction,'N':len(frame),
            'Flagged':int(frame.review_flag.sum()),'All RMS median (A)':frame.loaded_rms_a.median(),
            'Unflagged RMS median (A)':normal.loaded_rms_a.median(),
            'Unflagged CF median':normal.crest_factor.median(),
            'Unflagged partial THD (%)':100*normal.partial_thd.median()})
    sessions=pd.DataFrame(session_rows)
    sessions.to_csv(out/'local_session_summary.csv',index=False)
    # Deliberate sensitivity analyses of the same recordings, never extra training samples.
    configs=[('1-2s / 20ms',1,2,80),('3-4s / 200ms',3,4,800),('3-4s / 20ms',3,4,80)]
    sensitivity=public.copy()
    sensitivity['configuration']='1-2s / 200ms (primary)'
    all_records=sensitivity.to_dict('records')
    for label,start,stop,window in configs:
        print('Window sensitivity:',label,flush=True)
        for filename in public.source_file:
            row=extract(whited/filename,start,stop,window)
            row['configuration']=label
            all_records.append(row)
    sensitivity=pd.DataFrame(all_records)
    sensitivity.to_csv(out/'window_sensitivity.csv',index=False)
    sensitivity_rows=[]
    for label,frame in sensitivity.groupby('configuration',sort=False):
        eligible=frame[frame.quality_flags=='']
        by_instance=eligible.groupby('instance')[FEATURES].median()
        near=eligible[eligible.instance==nearest]
        sensitivity_rows.append({'Configuration':label,'Recordings':len(frame),'Quality flagged':int((frame.quality_flags!='').sum()),
            'Group median crest factor':by_instance.crest_factor.median(),
            'Group median partial THD (%)':100*by_instance.partial_thd.median(),
            'Nearest group RMS (A)':near.loaded_rms_a.median(),
            'Nearest group crest factor':near.crest_factor.median()})
    sensitivity_table=pd.DataFrame(sensitivity_rows)
    sensitivity_table.to_csv(out/'window_sensitivity_summary.csv',index=False)
    assert np.isfinite(sensitivity_table.select_dtypes('number').to_numpy()).all()
    fig,axes=plt.subplots(1,2,figsize=(12,4),layout='constrained')
    for direction,color in [('ON','#2563eb'),('OFF','#16a34a')]:
        frame=sessions[sessions.Direction==direction]
        axes[0].plot(frame.Session,frame['Unflagged RMS median (A)'],'o-',color=color,label=direction)
        axes[1].plot(frame.Session,frame['Unflagged partial THD (%)'],'o-',color=color,label=direction)
    for ax,ylabel in zip(axes,['Loaded RMS (A; provisional)','Partial THD (%)']):
        ax.set(xlabel='Local collection session',ylabel=ylabel,xticks=range(1,6));ax.grid(alpha=.2);ax.legend()
    fig.suptitle('Local session variation — four pre-existing review events omitted from medians')
    fig.savefig(out/'local_sessions.png',dpi=160,bbox_inches='tight');plt.close(fig)
    flag=local[local.review_flag]
    fig,axes=plt.subplots(1,3,figsize=(13,4),layout='constrained')
    for ax,key,title,scale in zip(axes,['loaded_rms_a','crest_factor','partial_thd'],['Loaded RMS (A)','Crest factor','Partial THD (%)'],[1,1,100]):
        ax.scatter(local.global_event,local[key]*scale,s=15,color='#64748b',label='All local events')
        ax.scatter(flag.global_event,flag[key]*scale,s=50,color='#dc2626',label='Pre-existing review flag')
        for row in flag.itertuples():ax.annotate(str(row.global_event),(row.global_event,getattr(row,key)*scale),xytext=(3,5),textcoords='offset points',fontsize=8)
        ax.set(xlabel='Global event ID',ylabel=title);ax.grid(alpha=.2)
    axes[0].legend(fontsize=8);fig.suptitle('All 100 local events retained; review IDs are labelled')
    fig.savefig(out/'flagged_events.png',dpi=160,bbox_inches='tight');plt.close(fig)

    coverage='''| Local field | Meaning / comparison | Status |
| --- | --- | --- |
| before_rms | Pre-event RMS; used as loaded RMS for local OFF | Steady-load comparison only; no paired public OFF baseline |
| after_rms | Post-event RMS; used as loaded RMS for local ON | Provisional comparison with public seconds 1–2 |
| delta_rms | after_rms minus before_rms | Not matched: equivalent event windows/labels unavailable |
| startup_peak | Peak during startup | Not matched: local peak convention and startup window unknown |
| startup_ratio | Startup peak / relevant RMS | Not matched: depends on the missing startup definition |
| startup_duration_ms | Duration assigned to startup | Not matched: local values are 0 or 20 ms; resolution semantics unknown |
| steady_peak | Steady-state peak | Provisional: public absolute peak after fitted DC removal |
| crest_factor | Steady peak / steady RMS | Provisional shape comparison; sign/DC/window conventions may differ |
| h1 | Fundamental magnitude | Tentative peak-amplitude interpretation; normalization not confirmed |
| h3_ratio | Third harmonic / fundamental | Provisional comparison at measured public mains frequency |
| h5_ratio | Fifth harmonic / fundamental | Same limitation |
| h7_ratio | Seventh harmonic / fundamental | Same limitation |
| thd | Square root of sum of three stored harmonic-ratio squares | Partial THD only, not full-spectrum THD |'''
    confidence='''| Question | Answer supported by this report | What it does not establish |
| --- | --- | --- |
| Are the files internally consistent? | Local validator passes; 89 public files pass SHA-256 and exploratory input checks | Sensor accuracy or true label correctness |
| Does current magnitude resemble a public kettle? | Yes, the WKF-818B group is nearest by median loaded RMS | Same kettle, same wattage, or calibrated agreement |
| Do all waveform features agree? | No: the displayed crest-factor and harmonic summaries differ | Which sensor, extraction rule or appliance caused the difference |
| Are there problematic local records? | Four pre-existing OFF review flags remain clear in the tables and plots | Their cause; no source waveform exists to diagnose it |
| Can this identify appliances? | This is a descriptive kettle-only comparison | Multiclass accuracy, identification of unknown appliances or an identification model |
| Does this validate ON/OFF detection? | No public event timing metric is calculated | Missed events, false alarms, duplicate detections or latency |
| Can it be deployed on the ESP32? | No deployed classifier was produced | Firmware parity, inference timing or memory usage |'''
    audit=pd.DataFrame([{'Check':key,'Minimum':public[key].min(),'Median':public[key].median(),'Maximum':public[key].max()}
        for key in ['channel0_pre_to_steady_rms','channel1_pre_to_steady_rms','voltage_rms_v','mains_frequency_hz','steady_rms_cv']])
    extra=f'''
## Reviewer guide: evidence and decisions

Assessment snapshot: 2026-09-07. The report is complete for the **available WHITED kettle
subset**, not a comparison of every requested public dataset. Its result remains preliminary
because measurement equivalence is unresolved. Read the main findings, the decision table,
the same-reference feature table and the flagged-event plot before deciding what to collect next.

{confidence}

## Coverage of all 13 local electrical fields

The CSV contains 19 columns: 13 electrical fields, an ON/OFF direction, and five metadata/label
columns. Metadata identifies sessions and records; it is not evidence of an electrical match.
Eight derived comparison measures are reported; loaded RMS conditionally maps two source fields.
Fields marked "not matched" have not been silently filled with zero or fabricated values.

{coverage}

## Same-reference comparison across all reported features

The reference here is always **{nearest}** ({len(reference)} recordings), chosen solely for
its nearest RMS median. Selection was made after viewing the data, so it is an exploratory
example and not an independently selected validation device. Local values summarize the
96 unflagged events (50 ON and 46 OFF); the all-100 view remains available below.

The signed percentage difference is `100 * (local median - reference median) / reference median`.
It is a difference between descriptive medians, **not a matching percentage, error against a
calibrated standard, accuracy, tolerance test, or probability**. Ratios/THD in this table are fractions.

{table(comparison)}

## Distribution ranges and flag sensitivity

P05/P95 are empirical percentiles, not confidence intervals or acceptance limits. Repeated
starts within a filename group are correlated, and local records come from only five sessions.
No inferential significance test or independent-device generalization claim is made.

{table(summaries)}

The four review IDs were identified before the public comparison, so the 96-row view is a
declared sensitivity analysis rather than a selection made to improve public agreement.

## Local results by session and event direction

Session meanings: 1 normal switching; 2 pre-switched-on connection and switch-off;
3 plug/unplug; 4 kettle-switch operation; 5 automatic trip after boiling. These are
collection conditions, not five independent kettles. No serial number/physical instance
identifier was supplied for the local kettle.

{table(sessions)}

![Local session summaries](local_sessions.png)

## What another reviewer should investigate in each flagged event

| Event | Observation | Plausible explanations, not diagnoses | Evidence needed |
| --- | --- | --- | --- |
| 6 | Loaded RMS 0.97007 A; crest 5.81970; partial THD 25.803% | Window includes only part of a switch-off; transient/noise dominates; inconsistent peak and RMS windows | Signed pre/post waveform and firmware window indices |
| 22 | Loaded RMS 3.52184 A; crest 1.71394; smaller current than normal full-load events | Partial transition, window placement, or operating/measurement change | Independent switching log, reference current and waveform |
| 26 | Loaded RMS 0.08288 A; partial THD 43.963% | Near-zero fundamental makes ratios noise-sensitive; delayed or repeated OFF record | Noise-floor capture, fundamental denominator and independent event label |
| 36 | Loaded RMS 0.03533 A; partial THD 42.766% | Same near-zero/denominator concern; event sequencing needs review | Same checks plus preceding event history |

Do not delete these rows or declare them bad sensors based on this table. THD is fractional
in the CSV: 0.43963 is 43.963%, not 0.43963%.

![Every local record, including the four flags](flagged_events.png)

## Analysis-window sensitivity

The same 89 public recordings were reprocessed with 20 ms and 200 ms feature windows, in
seconds 1–2 and 3–4. These are four views of the same recordings, not 356 independent
measurements. All use the same 4 kHz resampling, channel inference and kit factors. Frequency
is estimated separately for the selected one-second region. Reported public summary statistics
exclude rows flagged by the same exploratory signal checks; counts are shown explicitly.

{table(sensitivity_table)}

Across these configurations, the public group-median crest factor remains
{sensitivity_table['Group median crest factor'].min():.4f}–{sensitivity_table['Group median crest factor'].max():.4f}
and partial THD remains {sensitivity_table['Group median partial THD (%)'].min():.3f}%–{sensitivity_table['Group median partial THD (%)'].max():.3f}%.
These tested window changes do not close the median gaps relative to local unflagged
crest factor {clean.crest_factor.median():.4f} and partial THD {100*clean.partial_thd.median():.3f}%.

This tests sensitivity to two plausible window lengths and two steady-state positions. It
does not discover the actual firmware algorithm, test every windowing convention, establish
an ON/OFF detector, or reproduce a local waveform. `window_sensitivity.csv` preserves all
per-record/per-configuration features and any flags for audit.

## Channel and signal audit evidence

The pre-event audit interval is the first 60 ms; the main steady interval is seconds 1–2.
RMS ratios below are unscaled channel values, so the scale factors do not cause the contrast.

{table(audit)}

Guards: channel 0 pre/steady RMS between 0.8 and 1.2; channel 1 pre/steady RMS below 0.2;
scaled voltage 180–270 V; no source sample at digital full scale; steady-window RMS coefficient
of variation at most 5%. These are declared screening choices, not independently certified
calibration tolerances. No main-analysis recording failed them. They support the stated channel
inference but cannot prove it against original acquisition wiring. The source card contradicts
the inference; that conflict must stay visible when presenting the report to others.

## Measurement-equivalence checklist for the hardware teammate

| Required information | Current status | Why it changes the conclusion |
| --- | --- | --- |
| Kettle make/model, rated voltage and wattage | Not supplied | Different resistances and ratings explain RMS differences |
| Exact ESP32 module and ADC/conditioning schematic | Not confirmed in repository | Establishes actual acquisition path |
| Calibration equation, DC-bias procedure and trusted-meter comparison | Not supplied | Needed to judge ampere agreement |
| Actual sample rate and missed-sample/jitter logs | 4 kHz is planned, not measured here | Timing errors affect harmonic extraction |
| Firmware feature source and exact pre/post/startup/steady windows | Not supplied | Needed for peak, RMS and startup equivalence |
| FFT/DFT normalization, harmonic indexing and mains-frequency tracking | Not supplied | Needed for h1 and ratio equivalence |
| Signed raw current and independent ON/OFF timestamps | Not supplied | Needed to diagnose flags and evaluate event detection |
| Local noise floor, clipping checks and sensor frequency response | Not supplied | Needed to interpret small harmonics and near-zero events |

Recommended sequence: confirm the acquisition metadata; capture signed current with an
independent switching log; compute the local CSV fields again from those waveforms; apply the
same extractor to both sources; predeclare tolerances from reference-meter/sensor uncertainty;
then assess agreement on recordings not used to select thresholds. Keep a separate local test
set for any later classifier. No tolerance is invented from whichever dataset looks closest.

## Reproduction from a fresh checkout

All figures and numerical tables are in this repository; no download is needed to review them.
To reproduce the waveform analysis, download only the exact 89 kettle files (21,404,692 bytes,
about 21.4 MB), not the full WHITED mirror. The immutable mirror revision, source URLs, sizes
and SHA-256 values are in [source_manifest.json](../source_manifest.json).

From the repository root in PowerShell (Python 3.13 was used):

```powershell
cd kettle_validation_lab
python -m venv .venv_compare
.\\.venv_compare\\Scripts\\python.exe -m pip install -r public_comparison\\requirements.txt
.\\.venv_compare\\Scripts\\python.exe public_comparison\\download_sources.py --destination ..\\..\\datasets\\WHITED\\mirror
.\\.venv_compare\\Scripts\\python.exe public_comparison\\verify.py
.\\.venv_compare\\Scripts\\python.exe public_comparison\\compare.py
```

For macOS/Linux use `python3` for environment creation and `.venv_compare/bin/python` for
subsequent commands, with forward slashes. The downloader verifies the pinned hashes before
writing completion receipts, and the extractor verifies them again. Partial or corrupt files
are not used. Public waveform archives are not committed to GitHub.

The synthetic tests verify mathematical/reader behavior, not hardware accuracy. Test results
are recorded in [verification.json](verification.json) and the accompanying test log. Individual
feature rows are in [local_features.csv](local_features.csv) and [whited_features.csv](whited_features.csv).
The machine-readable provenance is in [comparison.json](comparison.json); session, range,
nearest-reference and window-sensitivity tables are also saved as CSV files beside this report.
'''
    report=out/'REPORT.md'
    original=report.read_text(encoding='utf-8').replace('# Preliminary kettle comparison','# Kettle comparison report: local event data versus WHITED',1)
    report.write_text(original+extra,encoding='utf-8')
