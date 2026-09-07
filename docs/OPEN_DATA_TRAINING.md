# Public-data training feasibility

This is the initial feasibility snapshot, written before public data was
downloaded. The later [kettle comparison report](../kettle_validation_lab/public_comparison/reports/REPORT.md)
documents the available WHITED subset, implemented exploratory extractor,
measured comparisons and remaining limitations. Download/access statements below
describe that earlier assessment, not the current workspace status.

Assessed 2026-09-07. Yes: public current-waveform datasets can support a first
offline appliance classifier for this project. They do not establish accuracy
on the ESP32 or replace local multi-appliance and mixed-load evaluation.

## Current project

The checkout contains a Python RMS-change detector, validation tools, and 100
kettle-only event summaries. There is no trained classifier, waveform feature
extractor, training pipeline, or inference firmware yet. All 39 existing tests
passed during this assessment. The proposed acquisition rate is 4 kHz; actual
hardware timing, calibration and feature definitions still need confirmation.

## Dataset selection

| Dataset | Fit for this project | Access and limitations |
| --- | --- | --- |
| [PLAID 2018, version 2](https://figshare.com/articles/dataset/10084619) | Recommended first offline experiment: labeled 30 kHz current/voltage recordings, with separate submetered and aggregate archives. | This specific release is CC BY 4.0. US recordings require checks for mains-frequency, voltage and device differences from the target environment. |
| [COOLL](https://coolldataset.github.io/) | Controlled switching waveforms: 42 appliances, 12 types, 100 kHz, collected in France. Useful complementary source for event features. | CC BY-NC 4.0. The official site requires a download form to receive a password. Check class coverage before selecting it. |
| [WHITED](https://www.cs.cit.tum.de/dis/resources/whited/) | Candidate for additional appliance/transient diversity. | Official v1.1 page lists 1,259 measurements and a password-protected download with a published password. Confirm archive licensing, signal scaling and available transition coverage before using it; the landing page does not establish reuse terms. |
| [UK-DALE](https://arxiv.org/abs/1404.0284) | Later household aggregate evaluation: 16 kHz whole-house waveforms, with appliance readings approximately every six seconds. | Appliance labels are too coarse to assume exact millisecond switching ground truth. Low-rate appliance readings cannot reconstruct the harmonic/transient features. |

These are suitability judgments based on the project's input requirements, not
measured classifier comparisons. Public availability and an open reuse license
are separate checks; retain the terms and attribution for each selected release.

## PLAID metadata checked directly

Inspected the [official article API](https://api.figshare.com/v2/articles/10084619)
and [submetered metadata](https://ndownloader.figshare.com/files/19812581).
The metadata contains 1,876 records across 16 class names. Counts below are
recordings, not distinct appliances or independent sessions.

| Label | Records | Label | Records |
| --- | ---: | --- | ---: |
| Compact Fluorescent Lamp | 230 | Fridge | 108 |
| Hairdryer | 246 | Air Conditioner | 204 |
| Laptop | 216 | Microwave | 200 |
| Vacuum | 83 | Incandescent Light Bulb | 157 |
| Fan | 220 | Washing Machine | 75 |
| Heater | 85 | Coffee maker | 10 |
| Water kettle | 10 | Hair Iron | 10 |
| Soldering Iron | 20 | Blender | 2 |

Kettle coverage is small; recording count alone does not establish generalization
to unseen kettles. The inspected first record explicitly notes incomplete metadata
and some calibration problems, so a per-record quality audit is necessary.

The API lists `submetered.zip` at 708,127,302 bytes (about 708 MB),
`aggregated.zip` at 1,859,771,721 bytes (about 1.86 GB), and an alternative
`plaid_hdf5.zip` at about 3.01 GB. Start with submetered data and its metadata;
there is no need to download all representations. Only metadata was fetched
for this assessment; waveform archives have not been downloaded or tested.

## Proposed first experiment

1. Select target labels from available classes, audit independent device/session
   coverage, and reserve other appliance classes for unknown-rejection testing.
   Store source version, license, checksums and original metadata with immutable
   raw files outside Git history.
2. Build a reader that verifies channel order, current units, scaling, sampling
   rate, finite values, clipping and transition coverage. Never fabricate OFF
   events, pre-event baselines, or missing startup measurements from short clips.
3. Apply anti-alias filtering and resample current to the confirmed device rate
   (provisionally 4 kHz). Resampling does not convert 60 Hz appliances to 50 Hz
   behavior. Use mains-aware harmonic windows; the existing 80-sample window at
   4 kHz is one 50 Hz cycle, not one 60 Hz cycle.
4. Define and implement one versioned current-only feature extractor: RMS,
   peaks, crest factor, fundamental and third/fifth/seventh harmonic ratios.
   Specify windows, amplitude normalization, onset/settling rules and the
   existing partial-THD formula. Include startup/delta features only when the
   recording actually supports their calculation. Do not use voltage-derived
   power or V-I trajectories as inputs to current-only inference.
5. Train a small decision tree, with a random forest as an offline reference.
   Split by physical appliance or house/session, keeping every window from a
   recording together. Audit identifiers before claiming an instance-held-out
   result. Fit scaling and rejection thresholds only on training/validation data.
6. Report macro F1, balanced accuracy, per-class recall, confusion matrix,
   ON/OFF coverage and unknown rejection on untouched groups. Report isolated
   appliance classification separately from aggregate event detection.
7. Evaluate a separate aggregate recording set and then independent local
   ESP32 captures. Aggregate RMS changes are not generally equal to an
   individual appliance's RMS because current waveforms add before RMS is
   calculated. Isolated-load features may therefore change under background load.
8. Export the selected compact model only after feature parity is checked;
   verify C/C++ predictions with golden vectors and measure device RAM, flash
   and inference latency.

Keep the existing kettle CSV separate until its firmware feature definitions
and calibration are known. Matching column names do not make measurements
compatible. It can support a later local kettle check, but it cannot supply
local multiclass accuracy or detector recall without independent ground truth.

The next implementation deliverable is a PLAID importer, tested feature
extractor, grouped baseline training command and reproducible report. No model
has been trained and no public-to-local accuracy claim is supported yet.
