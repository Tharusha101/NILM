# Hardware/software capture interface, draft v1

This document describes the input the existing lab can read. It does not
prescribe ADC wiring or accept unverified calibration. The two students should
version any change to units, timing or RMS calculation before collecting data.

## Preferred input: calibrated signed-current samples

File: `current_samples.csv`. Exactly these two headers, in this order:

```csv
timestamp_s,current_a
0.000000,0.0012
0.000250,-0.0021
```

The values above are format examples, not a usable capture or calibration.

- `timestamp_s`: seconds on a monotonic session-relative acquisition clock.
  Preserve actual timing information; repeated starts require separate files.
- `current_a`: calibrated signed instantaneous current in amperes, after DC-bias
  removal. Preserve negative half-cycles; do not send absolute values or RMS.
- Default sample rate: 4,000 samples/s (250 microseconds between samples).
  Report and configure the actual rate; this default is not a verified fact.
- No extra columns, blank records, debug messages or repeated headers.
- Keep untouched source captures, including ADC codes when available. If the
  capture uses a different format, prepare a separate derived CSV and document
  the transformation. The lab performs no ADC-code or voltage conversion.

From `kettle_validation_lab/`:

```sh
python run_lab.py detect path/to/current_samples.csv --input-format samples --sample-rate-hz 4000 --window-samples 80 --output reports/capture_events.json
```

The lab groups nonoverlapping blocks and computes
`rms_a = sqrt(mean(current_a**2))`. Its output-window timestamp is the last
sample's timestamp in that block. Default blocks contain 80 samples (20 ms at
4 kHz). Confirm mains frequency and choose/document appropriate windowing;
do not silently assume the actual supply is 50 Hz.

## Alternative input: precomputed RMS windows

File: `rms_windows.csv`. Exactly these headers:

```csv
timestamp_s,rms_a
0.019750,0.020
0.039750,0.021
```

The example uses the last sample's timestamp for blocks whose first sample
starts at time zero. Use nonnegative amperes with the same calibration and RMS
definition as above. At the defaults, consecutive window timestamps differ by
0.020 s. Supply the actual window size and sample rate to the CLI:

```sh
python run_lab.py detect path/to/rms_windows.csv --input-format rms --sample-rate-hz 4000 --window-samples 80 --output reports/capture_events.json
```

RMS-only data can support event timing experiments, but cannot establish waveform
clipping, transient peaks or harmonic-feature parity. Prefer raw calibrated
samples for the first shared experiment.

## Recording integrity

The current reader rejects nonfinite data, non-increasing timestamps and timing
deviations above 10% of the configured interval. This is a parser guard, not a
hardware jitter acceptance target. It also rejects empty/short captures and a
partial last sample block. Preserve the source; explicitly prepare a trimmed
derived copy if needed. Split at gaps, reboots and acquisition restarts.

Do not fabricate uniform timestamps to conceal missed samples. Record sample
counts and overruns. If the acquisition format has sample indices plus timing
metadata rather than per-sample timestamps, agree and document a conversion
before using it with this lab.

## Required session metadata

Keep a sidecar JSON or Markdown file next to each capture, containing:

| Field | Content |
| --- | --- |
| `interface_version`, `capture_id`, `session_id` | `draft-v1` and unique recording/session identifiers |
| `recorded_at` | Date/time with timezone |
| `appliance`, `appliance_instance`, `test_condition` | Kettle identification and what happened |
| `background_load` | Other active appliances, or explicitly unknown |
| `board_module`, `adc_part`, `adc_channel`, `adc_reference_v` | Confirmed hardware details |
| `sample_rate_hz`, `window_samples` | Configured/measured rate; block size if RMS supplied |
| `mains_frequency_hz`, `nominal_voltage_v` | Confirmed supply values |
| `firmware_commit`, `calibration_version`, `feature_version` | Versions used during acquisition/preparation |
| `current_conversion`, `bias_removal` | Equation, units, coefficients and processing method or linked calibration document |
| `expected_sample_count`, `received_sample_count`, `dropped_samples` | Integrity counters, with how drops were determined |
| `timestamp_definition`, `label_clock_alignment`, `label_uncertainty_ms` | Time source, independent-label clock alignment and uncertainty |
| `reference_meter`, `reference_readings`, `notes` | Calibration evidence and unusual behavior |
| `source_sha256`, `prepared_sha256` | File hashes and transformation provenance where a derived CSV is used |

Mark unresolved fields explicitly; never fill them with assumed measurements.
The current CLI reads the signal CSV only. Metadata review and ground-truth
matching are the next software milestone; no metadata/label parser exists yet.

## Independent event labels

Suggested `labels.csv` format:

```csv
timestamp_s,event_type,appliance,appliance_instance,label_source,notes
```

One row per independently observed transition, with `ON` or `OFF`, aligned to
the acquisition clock. Record the observation method and uncertainty in the
metadata. Switch-operation time and electrical transition time can differ;
declare which is labeled. Choose a matching tolerance that respects that
uncertainty before evaluation. Predictions are not ground truth.

## Software response

The detector produces candidate direction, first qualifying window-end time,
confirmation time, before/after RMS and delta RMS in JSON. It also reports any
unconfirmed trailing candidate. It does not label the appliance, evaluate
accuracy, estimate energy or identify missing events without external labels.
