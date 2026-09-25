# WHITED v2 offline comparison candidate

Extract this package into a NEW folder and run `python replay.py`.
No ESP32 or Python ML dependencies are required for the included Windows runner.
Outputs appear in `results/predictions.csv` and `results/summary.json`.
Do not overwrite the v1 package: v2 has mixed results, not a clear deployment win.

## Changes

Compared nine configurations on three deterministic development-only grouped
holdouts. Development consists of the original training plus validation rows
(339 total). The 80 previously inspected test rows stay out of fitting and
selection. Each holdout keeps one appliance-model group per class together;
groups with only two development models rotate across rounds, so some validation
groups repeat. These are three group-holdout rounds, not disjoint K-fold folds.
Filename groups are proxies for appliance models, not verified device IDs.

All 419 original included recordings and nine labels are preserved. Startup peak,
startup ratio and 25 per-cycle RMS ratios were extracted from the same verified
waveforms using the original onset and midpoint convention. These 35-input
candidates did worse on grouped validation and were not selected. This does not
prove startup features never help; it is the outcome of this bounded experiment.

The chosen candidate is 64 ExtraTrees, depth 8, minimum leaf size 1, all features
available at each split. It retains the same eight inputs as v1, in the exact
order listed in model_info.json. The original baseline specification is evaluated
on the same development holdouts with the same seed for the CV comparison.

| Metric | Baseline specification | Selected candidate |
| --- | ---: | ---: |
| Mean grouped validation macro F1 | 0.5161 | 0.6168 |
| Mean grouped validation accuracy | 56.32% | 61.58% |
| Original 80-row replay top-choice accuracy | 37/80 (46.25%) | 38/80 (47.50%) |
| Accepted correct, fixed 0.60 score / 0.10 margin | 28 | 26 |
| Accepted wrong | 2 | 6 |
| Unknown | 50 | 48 |

CV values are model-selection scores, not unbiased final performance estimates.
The last four rows compare the deployed v1 model with v2 on the old replay set;
v2 also trains on more development rows than v1. The old test set has already been
inspected and motivated this work, so it is not a fresh independent test.
There are no newly reserved independent appliance groups in this experiment.

VacuumCleaner top-choice recall on that old replay improves from 0/10 to 10/10,
but Toaster falls from 10/10 to 1/10. HairDryer, Iron, LEDLight and WaterHeater
still have zero correct top-choice predictions. Retain v1 as the deployed baseline
until new independent/local recordings justify replacing it. Do not lower the
thresholds simply to reduce unknowns, or advertise v2 as a broadly accurate model.

## Results and verification

- `report.json`: per-class descriptive replay results and selected configuration.
- `selection.json`: every candidate and per-round validation score, persisted
  before evaluating the old replay set.
- `verification.json`: native C++ export parity and model-array size.
- `model.zip`: trusted-source-only Python fitted model and feature contract.
- `test_inputs.csv`: old holdout inputs; labels only score predictions.
- `whited_model.h`: the native model actually executed by the desktop replay.

This package is for offline comparison. The header is not a drop-in replacement
for the old sketch's boot golden-test interface. No revised sensor firmware is
published here and no hardware upload is needed. It remains isolated 50 Hz ON-event
classification, with uncalibrated scores and unvalidated unseen-class rejection.

## Reproduce from the repository root

```powershell
.\kettle_validation_lab\.venv_compare\Scripts\python.exe kettle_validation_lab/whited_model_v2/extract.py
python kettle_validation_lab/whited_model_v2/train.py
python kettle_validation_lab/whited_model_v2/export.py
```

Extraction uses the existing soundfile/scipy comparison environment; training
uses the earlier numpy/scikit-learn environment. Export uses the local LLVM C++
compiler. Raw data is not redistributed in this package. The baseline artifacts
and original logger remain unchanged.
