# Model v4: features and model

Goal: fix what v3 training threw away, add matching open data, and produce one
feature table computed exactly as the ESP32-C3 monitor computes it.

## What changed from v3

| v3 limitation | v4 |
| --- | --- |
| Model features required a **0.25 A** step (small loads never labelled) | `feature_v4.h`: onset threshold **0.10 A** |
| Refused any event with **> 0.1 A** left before the switch (laptop charger always refused) | **0.25 A**, and training data now goes through background subtraction |
| Only 9 WHITED classes with >= 3 appliance models; 460 recordings | **All** 50 Hz WHITED classes; steps >= 0.06 A; standby load <= 0.5 A allowed |
| WHITED only | + **TDHA** (China, 220 V / 50 Hz, relay-switched) |
| Clean lab signals | Every snippet goes through the device path (ADC quantisation, background subtraction, feature code) in 3 variants: clean, background load running, +-10 % gain |

`feature_v4.h` has the same 32 features as v3; only the three gate constants differ
(see the diff in the header comments). It is meant to replace `feature_v3.h` in the
firmware together with the v4 model header.

## Data sources

| Dataset | Used | Why / limits |
| --- | --- | --- |
| **WHITED** (TU Munich; Germany/Austria/Indonesia, 44.1 kHz) | all 50 Hz recordings via the v3 cache | 60 Hz recordings excluded (feature code assumes 50 Hz) |
| **TDHA** — Zhang et al., *Sci. Data* 11 (2024); ScienceDB [10.57760/sciencedb.13172](https://doi.org/10.57760/sciencedb.13172) V2, **CC BY 4.0** | first 150 MB of each appliance-mode archive (~50-70 relay switch-ons each) | One physical unit per appliance type. Router (0.045 A) skipped: below the device's 0.15 A detection floor. `Aggregate.zip` (multi-load) and `Background.zip` not used yet |
| PLAID (US, 60 Hz) | not used | Already downloaded, but 60 Hz / 120 V; the feature code assumes 50 Hz |
| HIFDA (Spain, 100 kHz, Zenodo) | not used | Steady-state windows only; no switch-on events for the startup features |
| COOLL (France, 100 kHz) | not used | Requires a request form and emailed password (user action) |
| LILAC (TU Munich, 35 GiB) | not used | Industrial appliances; no direct download link |

TDHA scaling (from the paper, checked on the local kettle files: 229 V, 8.3 A for an
1800 W unit): voltage = raw / 12.90, current = raw x 28.47 / 2^15. TDHA's
"WaterHeater" archive is a resistive heater drawing 8.3 A (the paper's 1800 W kettle
class) and is labelled **Heater**.

Raw downloads are not kept. Each ON event is stored as a 4 kHz snippet laid out like
the device buffer (4800 samples, onset near 1520) in `snippets/` (gitignored, a few
tens of MB), so features can be recomputed without downloading again.

## Results (model v4: ExtraTrees, 96 trees, depth 12, min leaf 2)

Leave-one-appliance-group-out on WHITED + TDHA (3387 feature rows,
81 appliance groups, 9 classes). Group-balanced = every appliance
group weighted equally (TDHA gives far more rows per unit than WHITED).

| Metric | Pooled | Group-balanced |
| --- | ---: | ---: |
| Accuracy | 82.1% | **76.2%** |
| Gate 0.6/0.1: answered | 65.5% | 61.4% |
| Gate: accuracy of answers | 91.5% | **87.1%** |

Per variant (pooled): clean 82.7%, with a background load running
81.1%, +-10 % gain 82.4%.

| Class | Appliance groups | Recall | Precision |
| --- | ---: | ---: | ---: |
| Fan | 6 | 48% | 61% |
| HairDryer | 8 | 63% | 88% |
| Heater | 39 | 90% | 50% |
| IncandescentLamp | 5 | 99% | 90% |
| LEDLight | 7 | 46% | 94% |
| Microwave | 3 | 87% | 76% |
| Mixer | 4 | 96% | 81% |
| PowerTool | 5 | 60% | 86% |
| VacuumCleaner | 4 | 96% | 90% |

(Recall/precision group-balanced.)

**Unknown appliances** (classes with < 3 groups, never trained): 54% of rows
got a confident known label, but that is dominated by TDHA's humidifier (447 rows, all called LEDLight);
averaged per appliance type it is 18%. Humidifier, monitor and treadmill electronics look like
LED drivers, so **LEDLight in practice means "small switch-mode electronics"**.

Not directly comparable with v3's 92 % (6 classes, WHITED only, without the device path or
background variants). The comparison that matters is on the device.

Export: 96 trees, uint8 leaf probabilities (max score change vs float 0.0003, no
label changes); C++ vs Python on 5,787 vectors: identical; boot self-test (9 waveforms) passes on the PC.
Firmware with v4: 613 KB flash, 94 KB RAM.

Design decisions made during this run (all in the code):
- Snippets are cut on the C3 detector's rule (>= 0.15 A step), so multi-stage starts
  (TDHA hair dryer: 0.13 A electronics, then 1.6 A) align as on the device.
- TDHA steps starting from > 0.15 A are internal stages (heater cycling) and are dropped.
- TDHA microwave low-heat/defrost modes excluded: their switch-on is only the cavity fan/light.
- Classes need >= 3 appliance groups; screens (TV/monitor) never generalised and are unknown tests.
- Stability gate 0.3 -> 0.6 (0.3 rejected flat irons, projectors and burst-fired heaters).
- Sample weights make every appliance group count equally.

## Local data (2026-09-27): model `v4-10ac6b5f79bc`

`sources/local.py` adds the ESP32-C3's own raw event captures (`firmware/nilm_monitor/logs`),
labelled only from what the user reported switching (kettle, heater, toaster, two fans,
blender -> Mixer). Charger events, unidentified devices and late triggers are excluded.
Each local event is its own group, so these rows are evaluated leave-one-event-out.

| Appliance | Events | Top choice correct | Accepted and correct | Mean best score |
| --- | ---: | ---: | ---: | ---: |
| blender | 5 | 4 | 4 | 0.79 |
| fan | 6 | 6 | 5 | 0.81 |
| fan2 | 1 | 1 | 1 | 0.74 |
| heater | 5 | 5 | 5 | 0.99 |
| kettle | 7 | 7 | 6 | 0.92 |
| toaster | 2 | 2 | 2 | 0.73 |

26 local events: top choice correct 96%, accepted and correct 88%
(the previous v4 model accepted 14 of these 26 when they were recorded). Events of one
session resemble each other, so this is optimistic; the live retest on 2026-09-27 10:17
gave the blender Mixer 0.91-0.98 (4/4, one with a fan running) and the heater 1.00, while
a fan stayed below the gate (Fan 0.44).

**What to expect from an appliance the model has never seen.** The table above keeps the
other recordings of the same appliance in training. `evaluate_new_appliance.py` holds out
the whole appliance instead (`reports/new_appliance.json`):

| Appliance held out | Events | Top choice correct | Accepted and correct |
| --- | ---: | ---: | ---: |
| blender | 5 | 0 | 0 |
| fan | 6 | 6 | 4 |
| fan2 | 1 | 1 | 1 |
| heater | 5 | 5 | 5 |
| kettle | 7 | 6 | 5 (and 1 accepted as HairDryer) |
| toaster | 2 | 2 | 2 |
| **total** | **26** | **20 (77%)** | **17 (65%)** |

So 96% / 88% is for appliances you have recorded, 77% / 65% for new ones. The blender shows
why recording your own appliances matters: 0 of 5 without its own recordings, 4 of 5 with them.

Next retraining: `sources/local.py` already lists the five 10:17-10:21 retest events, which this
model has not seen. `MIN_STEP_A` (`extract_features.py`) and `STEP_A` (`sources/whited.py`) still
use 0.15 A, but the detector now triggers at 0.10 A, so public loads of 0.10-0.15 A are left out.

Public data only: accuracy 84.2%, group-balanced 77.3%
(before: 82.1% / 76.2%). Regression: WHITED TVs now get a confident label 39% of the time.

## Files

- `sources/whited.py` — WHITED snippets from `../whited_model_v3/cache`.
- `sources/local.py` - the board's own raw captures, labelled from the user's reports.
- `sources/tdha.py` — reads TDHA zips remotely (central directory + first N MB of the
  first data member, streamed), finds relay switch-ons, writes snippets.
- `feature_v4.h`, `native_extract.cpp` — device path on the PC: firmware
  `background.h` then `feature_v4.h`.
- `native.py` - finds a C++ compiler and builds the helpers (`CXX` overrides it).
- `evaluate_new_appliance.py` - accuracy on local appliances held out completely.
- `extract_features.py` — all snippets -> 3 variants -> `reports/features_v4.csv`
  (every row, including rejected ones and the reason).

## Reproduce

```powershell
cd kettle_validation_lab/model_v4
python sources/whited.py                                      # needs ../whited_model_v3/cache
..\.venv_compare\Scripts\python.exe sources/tdha.py fetch --mb 150
python sources/local.py         # the board's captures in firmware/nilm_monitor/logs
python extract_features.py
python train.py                # builds the C++ helpers itself (clang++ or g++)
python evaluate_new_appliance.py   # optional; needs only the tracked features_v4.csv
python verify.py        # copies feature_v4.h + model_v4.h into firmware/nilm_monitor
```
