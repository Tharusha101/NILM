# Isolated kettle validation lab

> **Historical.** This folder holds the first kettle validation, the public-data comparison and
> models v1-v2. The current pipeline is in [`../ml/`](../ml/README.md). It stays at this path because
> its scripts and audit records refer to it.

An additional offline experiment compares the local summaries with downloaded
WHITED kettle waveforms: [public comparison](public_comparison/README.md) and
[preliminary results](public_comparison/reports/REPORT.md). It has its own
optional dependencies and does not change this lab's detector or validation.

This folder is a disposable, standalone Python prototype. It has no imports,
configuration hooks or dependencies on the final NILM implementation. The
original `../archive/NILM_ESP32_Codex_Starter/` package is untouched. Nothing is flashed
to the ESP32, and no appliance classifier is trained.

The user corrected the board identification to ESP32-C3 SuperMini on 2026-09-08.
The recording source is now available at `../archive/currentespcode/code`; the schematic,
actual wiring and acquisition library version remain unverified. The Python lab
does not configure hardware pins. See `../docs/THIRD_HARMONIC_REVIEW.md`.

## Run on Windows PowerShell

From this directory, using Python 3.11 or newer:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe run_lab.py validate
.\.venv\Scripts\python.exe run_lab.py demo
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

No third-party packages are required. `unittest` provides the isolated prototype's
tests instead of adding the starter brief's proposed training/pytest dependencies.
The checked environment version is recorded in `data/metadata/provenance.json`.
The final implementation may choose its own environment and testing tools.

## Files and outputs

- `data/raw/nilm_kettle_100_events.csv`: byte-for-byte copy of the original.
- `data/metadata/provenance.json`: source, SHA-256 and environment details.
- `lab/validation.py`: reusable read-only checks for this specific 100-row fixture.
- `lab/detection.py`: streaming RMS change detector and time-series readers.
- `run_lab.py`: validation, synthetic demo and captured-signal commands.
- `tests/`: corruption checks, detector behavior and sample-to-event tests.
- `reports/dataset_validation.json`: errors, review flags and magnitude screening.
- `reports/synthetic_detection.json`: explicitly synthetic demonstration results.
- `reports/test_results.txt`: recorded test run.
- `reports/RESULTS.md`: findings and the next real-data experiment.

Reports are derived outputs; the tools never clean raw data in place. Output
paths inside this lab's raw directory or equal to the input file are rejected.

## Dataset validation scope

Checks cover the exact header order, row width, nulls, finite numeric values,
positive integer IDs, duplicates, full ID coverage, five sessions of 20 records,
ten ON/ten OFF per session, kettle labels, session/condition mapping, direction,
nonnegative magnitudes and ratios, derived formulas and the original checksum:

```text
6af2b857b1ed763a018a52bd51be68c9656c4207a295f630874e00792bf60cee
```

Absolute tolerances reflect stored decimal precision: delta and startup ratio
`2e-5`, THD `3e-6`, crest factor `5e-4` (including rounding propagation at low RMS).
These checks establish internal consistency, not sensor accuracy. THD here
means the square root of the sum of the three stored harmonic-ratio squares;
it is not an independent check of full-spectrum distortion.

Provisional review rules: change magnitude below 80% of the session median,
OFF before-RMS below 0.1 A, crest factor above 3, THD fraction above 0.1, or
startup duration outside 0/20 ms. These rules flag investigation candidates;
they are not calibrated acceptance criteria or automatic exclusion rules.
ADC clipping, calibrated range and true event labels cannot be verified from
these summaries. Current units are provisionally treated as amperes.

Exit codes: `0` completed without validation errors (review flags may remain),
`1` validation/demo check failed, `2` invalid input/configuration or I/O failure.

## Detector design and limits

The detector consumes chronological RMS windows, estimates an initial baseline
from five windows, and triggers after three consecutive changes of at least
0.5 A in the same direction. It freezes the baseline above a 0.15 A release
threshold, tracks small baseline changes with alpha 0.05, and suppresses triggers
for two windows after confirmation. The new baseline is the mean of the three
confirmation windows. All values are provisional engineering choices.

At the default 80 samples/window and 4,000 samples/s, windows span 20 ms;
confirmation occurs 40 ms after the end of the first qualifying window. This
is not measured physical event latency. The default 20 ms window suits a
50 Hz cycle, but actual mains frequency and sample timing must be confirmed.
The sampling rate and window size are configurable and must describe the input.

Limitations: initial baseline must be stable; gradual ramps, startup transients,
changing loads and events during lockout may be missed or split. There is no
waveform ring buffer, feature extraction, appliance identification, unknown
rejection, state tracker or embedded timing guarantee. An ON/OFF output means
a current change, not proof that the kettle caused it.

## Test future recordings

The supplied event-summary CSV cannot be fed into this detector. It has neither
a continuous baseline nor timestamps, and replaying its before/after values
would fabricate a waveform and hide missed events.

For a continuous calibrated, bias-corrected signed-current capture:

```csv
timestamp_s,current_a
0.000000,0.0012
0.000250,-0.0021
```

```powershell
.\.venv\Scripts\python.exe run_lab.py detect path\to\capture.csv --input-format samples --sample-rate-hz 4000 --window-samples 80 --output reports\capture_events.json
```

RMS is calculated as `sqrt(mean(current_a**2))` over nonoverlapping windows.
Raw ADC codes/voltages are not accepted as calibrated current. The tool does
not invent conversion coefficients or remove residual bias automatically.

For existing uniformly spaced RMS windows, timestamp each window's end:

```csv
timestamp_s,rms_a
0.020,0.020
0.040,0.021
```

```powershell
.\.venv\Scripts\python.exe run_lab.py detect path\to\rms_capture.csv --input-format rms --output reports\capture_events.json
```

The two-row examples illustrate the format only; real captures must include
at least the five-window warmup plus the relevant transitions. Readers reject
nonfinite values, backwards/duplicate timestamps, timing deviations above 10%
of the configured interval, and incomplete final sample windows. This 10% is
an input-integrity guard, not an accepted hardware jitter specification. Split
captures at gaps and preserve original logs. A trailing unconfirmed candidate
is reported by `pending_candidate_windows`.

Before hardware evaluation, supply the existing acquisition firmware, board
module marking, approved schematic, actual ADC/sample rate/mains frequency,
current calibration and a continuous recording with an independently labeled
switching timeline. Measure misses, duplicates, false alarms and latency against
that timeline. Summary-CSV magnitude screening is not detector recall.
