# WHITED-only TinyML baseline

This experiment trains a **16-tree ExtraTrees classifier** for the ESP32-C3.
It is separate from the existing PLAID model and final implementation. Training
uses WHITED only. No original waveform, old model or original logger is modified.

## Result and limits

The grouped held-out test accuracy is **37/80 = 46.25%**, macro F1 **0.333**.
This is an experimental baseline, not reliable appliance identification yet.
With provisional score >=0.60 and margin >=0.10, **30/80 predictions are accepted**,
of which **28/30 are correct**; **50/80 are rejected**. The 93.3% accepted accuracy
must not be presented without the 37.5% coverage. Unknown-appliance rejection has
not been validated. Scores are not calibrated confidence.

Classes: **HairDryer, Iron, Kettle, LEDLight, Mixer, PowerSupply, Toaster,
VacuumCleaner, WaterHeater**. Held-out recall was zero for HairDryer, Iron,
LEDLight, VacuumCleaner and WaterHeater. Kettle recall was 9/9 but precision only
9/21, so the model also mislabels other appliances as kettles. See the complete
per-class metrics and confusion matrix in `reports/report.json`.

These results concern isolated 50 Hz **ON events**. They do not establish local
hardware accuracy, OFF-event classification, simultaneous-load disaggregation,
or the recognition of appliances outside the nine classes.

## Data and split

The local `datasets_pulic/WHITED/DATEN` main directory contains 1,339 original
FLAC files, 56 filename labels before merging Hairdryer into HairDryer. Nested
MIXED, notUsed and experiment folders are deliberately outside this experiment.
Every input file is hashed in `reports/source_manifest.json`. The malformed,
incomplete `__ApplianceInfos.json` is not treated as reliable metadata.

After initial signal/event screens, 781 recordings are usable. The training
experiment includes 419 recordings in nine classes that have at least three
usable appliance-model filename groups: **260 train, 79 validation, 80 test**.
All 1,339 rows, including excluded rows and their reasons, remain in
`reports/whited_features.csv`; `reports/training_features.csv` records the split.

Groups are class + appliance-model name, spanning regions/measurement kits when
names match. These are conservative filename proxies, not verified physical
device identities. One group per class is reserved for validation and one for
testing; all starts from a group stay together. The test contains nine appliance
model groups, not 80 independent appliances. Some class supports are very small
(LEDLight has four test recordings). Both group and waveform-hash overlap checks
pass. This is not a household-held-out evaluation.

Four configurations (16/32 trees, maximum depth 6/10, minimum leaf size 2) are
compared using validation macro F1. Seed is 20260917. Test data is not used for
model selection, normalization or training. The exported model is the evaluated
training-only model, without refitting on validation/test. The feature arithmetic
was corrected to match the reference logger's double RMS accumulation before
the final artifacts were generated; the initial exploratory report was replaced.

## Feature contract

Inputs, in this exact order:

```text
steady_rms_a,steady_peak_a,crest_factor,h1_peak_a,h3_ratio,h5_ratio,h7_ratio,thd_h3_h5_h7
```

No scaler is used. The model casts inputs to float32. H1 is peak amperes and
harmonic ratios/partial THD are fractions, not percentages. Startup features and
the 25-window trend are not inputs to this baseline. Do not substitute values
from the old least-squares feature table without re-extracting them.

The extractor resamples 44.1 kHz stereo signals to 4 kHz with an anti-alias
polyphase filter. Channel 0 voltage / channel 1 current follows the previous
waveform/baseline inference; the mirror's README describes the reverse order.
Local `_readme.txt` supplies the kit-specific scale factors. Source channels and
original files remain unchanged; these checks do not certify calibration.

The initial 60 ms supplies public-recording current DC/baseline. The first
20 ms block exceeding baseline by 0.25 A marks approximate onset; four consecutive
strong blocks are required here. Features use the 200 ms window starting 300 ms
after that onset. Voltage is used only for eligibility/channel checks, not model
features. Non-50 Hz, high background, low-current, unconfirmed or unstable cases
are explicitly excluded. The RMS stability screen is max-minus-min quarter RMS
<=30% of the mean. The logger does not yet implement all these offline screens.

`feature_core.h` implements the logger-style RMS/peak and float Goertzel features,
including the 49-51 Hz frequency search in 0.1 Hz steps. The logger's pre-event
200 ms midpoint differs from the public 60 ms baseline; detector alignment,
sampling jitter, analog filtering and ADC quantization also differ. This is
arithmetic alignment, **not end-to-end feature equivalence**. H3 may still differ.

## Deliverables

- `../../archive/outputs/whited_model_20260917/WHITED_Offline_Test.zip`: no-hardware
  replay of the existing 80-row holdout through the actual exported C++ header.
  Extract it and run `python replay.py`; Python's standard library and the
  included Windows executable are sufficient. Results include every rejected
  prediction. This reproduces the reported test rather than adding new evidence.

- `reports/whited_model.zip`: fitted Python estimator plus ordered feature list.
  Its pickle must only be loaded from a trusted source.
- `../../archive/firmware/whited_logger_test`: compiled live logger/model test based on
  the supplied new logger, with explicit MCP3202 SPI transactions.
- `../../archive/firmware/whited_tinyml`: standalone model-only boot demonstration.
  Its sketch does not acquire sensor data.
- `reports/predictions.csv`: every included row, split, ground truth, top class,
  score, margin and accepted/unknown label.
- `reports/report.json`, `reports/verification.json`: evaluation and C++ parity.
- `../../archive/outputs/whited_model_20260917/WHITED_Model_and_Kettle_Data.xlsx`: model
  results, feature tables, predictions and the earlier 89-kettle feature summary.
  This workbook contains features, not all 20 million raw kettle samples.

## Reproduce

From the repository root (Windows):

```powershell
# Existing comparison environment supplies soundfile, scipy and numpy.
.\kettle_validation_lab\.venv_compare\Scripts\python.exe kettle_validation_lab/whited_model/extract.py
# Training environment: numpy 2.4.6, scipy 1.17.1, scikit-learn 1.9.0.
python kettle_validation_lab/whited_model/train.py
python kettle_validation_lab/whited_model/verify.py
python kettle_validation_lab/whited_model/verify_logger_features.py
python archive/scripts/assemble_whited_logger.py
pio run -d archive/firmware/whited_logger_test
```

See the prior comparison requirements for the extraction environment. Native
tools use LLVM at `C:/Program Files/LLVM/bin/clang++.exe`. The local source root
is declared in `extract.py`. The raw input binary cache is ignored by Git.
C++ predictions match Python on 1,319 vectors (including split-boundary probes),
maximum probability error 2.23e-16; three boot golden vectors also pass on the
host. The actual supplied logger math and feature core also match exactly on
200 synthetic ADC waveforms (all eight features and frequency estimates).
Pure-sine and invalid-feature sanity checks pass. No physical board test
has been performed.

## Sources

WHITED authors and dataset: https://www.cs.cit.tum.de/en/dis/resources/whited/

Original paper: https://nilmworkshop.org/2016/proceedings/Poster_ID18.pdf

The local dataset version has more filename classes than the original paper's
release description. Counts here come from the actual local inventory.
