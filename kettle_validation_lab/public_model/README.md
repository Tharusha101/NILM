# Public-data appliance baseline

## Preserved model and ESP32 export

The exact fitted model is tracked losslessly as `reports/public_model.zip`
(single member `public_model.pkl`); extract it into `reports` for Python use.
Only load trusted pickle files. The loose pickle is ignored to avoid duplicating
the 58 MB artifact. `export_esp32.py` also reads the ZIP directly when needed.

See [the C3 model-test firmware](../../archive/firmware/c3_model_test/README.md) for
upload instructions, exact-export parity and the external accuracy limitation.
The model was exported with scikit-learn 1.9.0; no retraining was performed.

This experiment trains a first current-only appliance classifier from the
downloaded PLAID v2 submetered archive and evaluates its features on the
downloaded WHITED kettle recordings.

The raw archives remain outside Git under `../datasets`. The experiment reads
PLAID CSV files directly from the ZIP archive and writes only derived reports.
It is exploratory: PLAID metadata notes calibration problems, the datasets
use different acquisition systems, and WHITED is an external kettle check,
not a local ESP32 test set.

## Run

From `kettle_validation_lab`:

```powershell
python public_model\train_public_model.py
```

The command extracts as many complete non-overlapping 200 ms windows as are
available after an approximately 200 ms transient margin, estimates the mains
frequency from PLAID's voltage channel, computes current-only features, trains
a scaled ExtraTrees baseline, and writes:

- `reports/public_model_report.json`
- `reports/public_model_features.csv`
- `reports/public_model_predictions.csv`
- `reports/public_model.pkl`

The model split is stratified by appliance label with one row per recording.
This avoids treating windows from one recording as independent examples, but
it is not yet an appliance-instance-held-out evaluation because PLAID instance
identifiers are incomplete.
