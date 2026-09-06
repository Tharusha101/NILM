# ESP32 NILM Project — Codex Brief and Execution Plan

## Codex kickoff instruction

Read this entire file before changing anything. Treat it as the project specification.

Start with **Phase 1 only**: inspect the supplied CSV, create the proposed repository structure, add a reproducible Python environment, and implement non-mutating dataset validation. Do not train an appliance classifier yet because the supplied dataset contains only one appliance class (`kettle`). Preserve the supplied CSV byte-for-byte in `data/raw/`. Explain assumptions, run tests, and report what is complete and what information is still required before proceeding.

## 1. Project objective

Build an event-based non-intrusive load monitoring (NILM) system that:

1. Samples aggregate current with an ESP32 system.
2. Detects electrical ON and OFF events.
3. Extracts compact transient and steady-state features.
4. Identifies which known appliance caused an event.
5. Tracks appliance state over time.
6. Runs inference locally on the ESP32.
7. Logs events for later evaluation and, eventually, energy-use insights.

Model training and evaluation will run on a computer. The final inference implementation must fit the ESP32's flash, RAM, latency, and reliability constraints.

The supplied data is the first controlled kettle dataset. It is useful for validating the data pipeline and characterizing kettle events, but it is **not sufficient for a multiclass appliance classifier**.

## 2. Current hardware and acquisition assumptions

The currently reported setup is:

| Component | Current information |
|---|---|
| Controller | ESP32 / ESP32-C3 |
| Current sensor | CT rated 30 A to 1 V |
| Analog conditioning | MCP6002 op-amp, signal centered around 1.65 V |
| ADC | MCP3202, 12-bit SPI ADC |
| Sampling rate | 4,000 samples/second |
| Previously reported SPI pins | SCK 4, MISO 5, MOSI 6, CS 7 |
| Current features | RMS changes, peaks, crest factor, fundamental, harmonic ratios, THD |

These values must be confirmed against the actual schematic, firmware, board variant, ADC reference voltage, CT datasheet, conditioning gain, and mains frequency before calibration is accepted.

At 4 kHz, the waveform contains enough samples for the present low-order harmonic features, but FFT windows must contain an integer number of mains cycles where practical. The implementation must support the actual local mains frequency (50 or 60 Hz) rather than assuming one silently.

## 3. Electrical safety constraints

This project involves measurements near mains-powered equipment. Safety takes priority over data collection.

- Use an isolated, correctly rated current transformer and enclosure.
- Follow the CT manufacturer's instructions, including burden and open-circuit requirements.
- Do not expose mains conductors, modify mains wiring, or work on energized equipment unless qualified and authorized.
- Maintain suitable creepage, clearance, fusing, insulation, strain relief, and enclosure practices.
- Keep USB-connected development equipment isolated from hazardous voltages.
- Stop work if the exact CT type, isolation rating, or analog front-end wiring is uncertain.

Codex must not invent hazardous wiring instructions. Firmware and low-voltage signal-chain work should reference an approved schematic.

## 4. Supplied dataset

File: `data/nilm_kettle_100_events.csv`

The file contains 100 event records and 19 columns:

- 5 sessions
- 20 events per session
- 50 ON events
- 50 OFF events
- 1 appliance label: `kettle`
- Global event identifiers 1 through 100

### Session mapping

| Session | `test_condition` | Meaning | Events |
|---:|---|---|---:|
| 1 | `normal_switch_on_off` | Normal switching sequence | 20 |
| 2 | `pre_switched_on_before_connection_then_switch_off` | Kettle switch already ON before connection; switched OFF using the kettle switch | 20 |
| 3 | `direct_plug_in_unplug` | Energized/de-energized by plugging in and unplugging directly | 20 |
| 4 | `kettle_switch_on_off` | Turned ON and OFF using the kettle switch | 20 |
| 5 | `automatic_trip_after_boiling` | Includes automatic trip after boiling | 20 |

All five sessions are kettle data. Session and test condition are metadata, not appliance labels.

### Column dictionary

| Column | Role | Expected meaning |
|---|---|---|
| `global_event` | Metadata | Unique event number across the combined file |
| `session` | Grouping metadata | Acquisition session number |
| `event` | Metadata | Event number within a session |
| `appliance` | Target | Appliance class; currently always `kettle` |
| `test_condition` | Grouping metadata | How the kettle was connected or switched |
| `type` | Feature/stratification | `ON` or `OFF` event direction |
| `before_rms` | Numeric feature | RMS current immediately before the event |
| `after_rms` | Numeric feature | RMS current immediately after the event |
| `delta_rms` | Numeric feature | `after_rms - before_rms` |
| `startup_peak` | Numeric feature | Maximum startup/transient current; zero for current OFF records |
| `startup_ratio` | Numeric feature | Startup peak divided by the relevant RMS level; zero for current OFF records |
| `startup_duration_ms` | Numeric feature | Detected startup duration in milliseconds |
| `steady_peak` | Numeric feature | Peak current in the steady-state analysis window |
| `crest_factor` | Numeric feature | Peak divided by RMS in the relevant steady-state window |
| `h1` | Numeric feature | Fundamental component magnitude from the current waveform |
| `h3_ratio` | Numeric feature | Third-harmonic magnitude relative to the fundamental |
| `h5_ratio` | Numeric feature | Fifth-harmonic magnitude relative to the fundamental |
| `h7_ratio` | Numeric feature | Seventh-harmonic magnitude relative to the fundamental |
| `thd` | Numeric feature | THD ratio calculated from the stored harmonic ratios |

Current and harmonic magnitude units appear to be amperes and ratios respectively, but the firmware and calibration must confirm this. `thd` is stored as a fraction: for example, `0.028` means approximately 2.8%.

### Verification already performed

The supplied file passed these structural checks:

- 100 data rows and 19 headers
- Five sessions with 20 rows each
- 50 ON and 50 OFF rows
- `delta_rms = after_rms - before_rms` for all records as stored
- ON `startup_ratio` is consistent with `startup_peak / after_rms` within rounding tolerance
- `thd` is consistent with `sqrt(h3_ratio^2 + h5_ratio^2 + h7_ratio^2)` within rounding tolerance
- Crest factor is consistent with the relevant peak/RMS values within the expected window/rounding variation

This verifies internal consistency; it does not prove sensor calibration, correct event labeling, or real-world generalization.

### Readings requiring review

Do not delete or overwrite these rows. Mark them with quality flags in a derived dataset after checking the original capture and experiment notes.

| Global event | Session/event | Observation |
|---:|---|---|
| 6 | 1/6 | OFF event has `before_rms = 0.97007`, high crest factor `5.81970`, and unusually high harmonic ratios compared with the other full-load kettle events |
| 22 | 2/2 | OFF event has `before_rms = 3.52184`, below the typical approximately 4.4–4.6 A kettle level |
| 26 | 2/6 | Near-zero OFF event (`before_rms = 0.08288`) with very high THD ratio `0.439630` |
| 36 | 2/16 | Near-zero OFF event (`before_rms = 0.03533`) with very high THD ratio `0.427657` |

Possible explanations include event sequencing, a partial or delayed transition, automatic thermostat behavior, an incorrect capture window, residual noise, or an unintended event. Only original waveform and test notes can determine which explanation is correct.

The `startup_duration_ms` field currently takes only 0 or 20 ms. Verify whether that is a deliberate one-cycle resolution or a detector limitation.

## 5. Required system architecture

The intended runtime flow is:

1. MCP3202 sampling at a stable rate.
2. ADC-code conversion, DC-bias removal, and current calibration.
3. Short-window RMS calculation and baseline tracking.
4. Event trigger with hysteresis, persistence, debounce, and lockout.
5. Pre-event and post-event waveform capture from a ring buffer.
6. Feature extraction using the same definitions used during training.
7. Appliance classification plus unknown-event rejection.
8. Appliance state tracking using ON/OFF direction and temporal rules.
9. Serial/local/network logging with timestamp, prediction, confidence, and features.

Training and firmware must share a single versioned feature specification. A feature with the same name but a different window, FFT normalization, calibration, or rounding rule is a different feature and can invalidate the deployed model.

## 6. Proposed repository structure

Codex should create this structure during Phase 1 and adapt it only when there is a clear reason:

```text
nilm-esp32/
├── README.md
├── requirements.txt
├── pyproject.toml                 # optional if used consistently
├── .gitignore
├── data/
│   ├── raw/
│   │   └── nilm_kettle_100_events.csv
│   ├── processed/
│   └── metadata/
├── docs/
│   ├── hardware.md
│   ├── data_dictionary.md
│   ├── feature_specification.md
│   ├── experiment_protocol.md
│   └── deployment.md
├── scripts/
│   ├── validate_dataset.py
│   ├── prepare_dataset.py
│   ├── analyze_features.py
│   ├── train_baselines.py
│   ├── evaluate_model.py
│   └── export_model.py
├── src/
│   └── nilm/
│       ├── data.py
│       ├── validation.py
│       ├── features.py
│       ├── modeling.py
│       └── evaluation.py
├── tests/
│   ├── test_validation.py
│   ├── test_features.py
│   └── test_export_equivalence.py
├── models/
│   ├── candidates/
│   └── deployed/
├── reports/
│   ├── figures/
│   └── metrics/
└── firmware/
    ├── platformio.ini
    ├── include/
    ├── src/
    └── test/
```

Raw data is immutable. Cleaning, flags, derived features, and train/test assignments belong in `data/processed/`.

## 7. Project phases and exit gates

### Phase 0 — Confirm scope and success criteria

Tasks:

- Confirm the exact ESP32 board.
- Confirm local mains frequency and nominal voltage.
- Confirm the appliance list and whether multiple units of the same appliance type are available.
- Confirm whether the goal is event identification only, state tracking, power estimation, or all three.
- Set preliminary flash, RAM, and inference-latency budgets.
- Decide whether timestamps and raw waveform windows can be stored during development.

Exit gate:

- A written requirements page with hardware, appliance classes, outputs, constraints, and measurable acceptance targets.

### Phase 1 — Repository and data-foundation setup

Tasks:

- Create the repository structure above.
- Copy this CSV unchanged into `data/raw/`.
- Record its SHA-256 checksum.
- Create a reproducible Python environment.
- Add a command-line dataset validator.
- Add tests for headers, types, nulls, unique identifiers, session counts, ON/OFF semantics, and derived-column consistency.
- Generate a machine-readable validation report without editing raw data.

Suggested computer-side packages:

- Python 3.11 or newer
- `numpy`
- `pandas`
- `scikit-learn`
- `matplotlib`
- `seaborn`
- `joblib`
- `pytest`

Exit gate:

- A clean setup from a fresh virtual environment.
- Validation and tests pass on the supplied CSV.
- Review candidates are reported, not silently removed.

### Phase 2 — Hardware and calibration validation

Tasks:

- Document the schematic and exact component values.
- Confirm MCP3202 reference voltage and ADC input limits.
- Measure the analog bias, noise floor, clipping margin, and sample timing.
- Confirm the CT transfer ratio through the complete analog front end.
- Calibrate with at least one trusted reference meter across several current levels.
- Test zero-current offset and temperature/drift behavior.
- Verify that peak kettle current cannot clip the ADC or op-amp.

The calibration should explicitly define:

```text
ADC code -> ADC voltage -> centered AC voltage -> calibrated current
```

Do not assume that the sensor's nominal 30 A:1 V ratio alone describes the entire circuit if the op-amp stage applies gain or attenuation.

Exit gate:

- Current RMS agrees with the trusted reference within a declared tolerance over the intended range.
- No clipping or unsafe operating condition is observed.
- Calibration coefficients and procedure are versioned.

### Phase 3 — Acquisition and event-detection firmware

Tasks:

- Make 4 kHz sampling deterministic and measure timing jitter.
- Use a ring buffer long enough for pre-event and post-event samples.
- Remove the measured DC bias before RMS/FFT calculations.
- Implement configurable short and baseline RMS windows.
- Trigger on a persistent change, not a single noisy sample.
- Add separate trigger/release thresholds, debounce, and event lockout.
- Log missed, duplicated, and rejected events during bench tests.
- Save raw event windows during development whenever storage/bandwidth permits.

Suggested provisional event-detector evaluation:

- Event recall at least 95% on a manually labeled bench sequence.
- Duplicate detections below 1%.
- Stable-load false positives below one per hour.

These are initial engineering targets and may be revised based on application needs.

Exit gate:

- Repeated scripted switching sequences produce one correctly directed record per real event with acceptable timing and false-positive rates.

### Phase 4 — Controlled multi-appliance data collection

The current kettle-only file cannot train a multiclass classifier. Collect every target appliance under the same feature and calibration definitions.

For each appliance:

- Capture both ON and OFF events where applicable.
- Use at least five independent sessions across different times or days.
- Target at least 100 ON and 100 OFF events for an initial model; 500 or more total events per appliance is preferable when practical.
- Include natural operating modes, warm/cold starts, thermostat trips, speed or power settings, and connection methods that occur in real use.
- Include background load, no-event noise, and simultaneous or closely spaced events.
- If possible, collect more than one physical unit of common appliance classes.
- Record raw waveform windows as well as extracted features.

Required metadata should include:

- `capture_id`
- `timestamp`
- `session_id`
- `appliance`
- `appliance_instance`
- `event_type`
- `test_condition`
- `background_load`
- `mains_voltage` when available
- firmware version
- feature-specification version
- calibration version
- sampling rate
- label source or operator
- free-text notes

Exit gate:

- Every target class has sufficient, balanced, independently grouped data.
- An explicit unknown/background evaluation set exists.
- Labels and capture provenance are auditable.

### Phase 5 — Data quality and preprocessing

Tasks:

- Preserve raw captures and raw CSV files unchanged.
- Add quality columns in processed data, such as `quality_status`, `quality_reason`, and `reviewed_by`.
- Detect missing values, duplicates, impossible signs, clipped waveforms, inconsistent sample rates, and feature-definition drift.
- Recompute features from raw waveforms and compare them with ESP32-produced values.
- Decide review outcomes for unusual records; never decide solely because a point is statistically rare.
- Version the processed dataset and store the transform configuration.

Exit gate:

- Every excluded record has a documented reason.
- Computer and ESP32 feature calculations match within declared numeric tolerances.
- No raw file has been edited.

### Phase 6 — Exploratory analysis and feature validation

Tasks:

- Plot distributions by appliance, event direction, session, and condition.
- Check feature correlations and redundant fields.
- Inspect class overlap and the effect of mains/current drift.
- Compare feature stability across sessions and physical appliance instances.
- Evaluate whether ON and OFF events should use one model or separate models.
- Confirm that startup-only fields are handled intentionally for OFF events.
- Test whether low-order harmonics remain reliable with the chosen window and mains-frequency tracking.

Exit gate:

- A short report identifies useful, unstable, redundant, and leakage-prone features.
- The final embedded feature list and exact calculation definitions are frozen for the first model iteration.

### Phase 7 — Baseline modeling and honest evaluation

Start with small, explainable models:

1. Rule/nearest-centroid baseline.
2. Decision tree.
3. Random forest or Extra Trees for a computer-side performance reference.
4. Compact gradient boosting only if it can be exported reliably.
5. A small neural network only if tree models are inadequate and deployment cost is justified.

Candidate feature inputs:

- `type` encoded categorically, or separate ON/OFF models
- `before_rms`
- `after_rms`
- `delta_rms`
- `startup_peak`
- `startup_ratio`
- `startup_duration_ms`
- `steady_peak`
- `crest_factor`
- `h1`
- `h3_ratio`
- `h5_ratio`
- `h7_ratio`
- `thd`

Never use these as predictive features:

- `global_event`
- `session`
- `event`
- `appliance`
- `test_condition`
- timestamps, filenames, or other identifiers that reveal the collection sequence

`test_condition`, session, and appliance instance must be used for grouping and analysis, not as shortcuts to the label.

Evaluation rules:

- Split by session or capture group, not by random individual rows.
- Prefer leave-one-session-out or grouped cross-validation.
- When multiple appliance instances exist, include leave-one-instance-out evaluation.
- Keep a final untouched test set.
- Report macro F1, balanced accuracy, per-class precision/recall/F1, confusion matrix, event-direction results, and model size.
- Evaluate confidence calibration and an `unknown` rejection threshold.
- Compare performance before and after questionable-row review.

A reasonable initial target is macro F1 of at least 0.90 on a genuinely held-out grouped test set, but the final threshold must be set from product needs and class difficulty. Do not claim success from training accuracy or a random row split.

Exit gate:

- The selected model beats simple baselines on grouped held-out data.
- Error patterns and unknown-event behavior are documented.
- The model fits the provisional embedded budget.

### Phase 8 — Embedded model export

Tasks:

- Freeze feature order, units, scaling, and missing-value behavior.
- Export the selected compact model to deterministic C/C++ or an appropriate embedded runtime.
- Generate a versioned header/model artifact.
- Add a golden-vector test set containing input features and expected predictions.
- Compare computer and ESP32 outputs on every golden vector.
- Measure flash, RAM, stack, and worst-case inference time.

For tree models, direct generated C/C++ is often simpler than a neural runtime. For a neural model, use an ESP32-compatible quantized runtime only after measuring its full cost.

Exit gate:

- ESP32 predictions match the reference implementation exactly or within an explicitly allowed probability tolerance.
- Resource use is measured and accepted.

### Phase 9 — Real-time integration and state tracking

Tasks:

- Integrate sampling, detection, features, inference, and logging without disturbing sample timing.
- Attach model version and feature-specification version to every prediction.
- Track appliance state using ON/OFF direction and valid state transitions.
- Reject impossible transitions such as repeated OFF for an appliance already considered OFF, unless the event is marked uncertain.
- Handle close events, overlapping appliances, reboot recovery, and unknown classifications.
- Record timestamp, features, predicted class, confidence, decision threshold, state change, and processing latency.

Exit gate:

- Long-duration bench runs remain stable with no buffer overruns.
- State tracking agrees with a manually recorded event log.

### Phase 10 — Mixed-load and real-world validation

Tasks:

- Test one appliance at a time with realistic background loads.
- Test multiple appliances already active when a new event occurs.
- Test similar-power appliances and switching supplies.
- Test voltage variation, time-of-day variation, and electrical noise.
- Include unseen appliances and non-appliance disturbances.
- Review false positives, missed events, class confusion, and state drift.
- Feed newly labeled failures into a versioned next dataset; do not leak the final test set into model selection.

Exit gate:

- The system meets declared event detection, classification, unknown rejection, and stability targets in realistic sequences.

### Phase 11 — Energy and user insights

A current-only sensor can support current signatures and approximate apparent-power trends. It cannot provide accurate real power, power factor, or energy for arbitrary loads without voltage information.

For defensible watt and watt-hour estimates, add synchronized voltage measurement or a separately validated method. If fixed nominal voltage is assumed, label the output as an estimate and document the limitations.

Tasks after measurement validity is established:

- Integrate power over time per tracked appliance state.
- Detect unusually long operation and repeated cycling.
- Produce daily/weekly summaries with confidence and data-coverage indicators.
- Avoid prescriptive savings claims unless uncertainty is shown.

Exit gate:

- Energy estimates have been compared with a trusted plug-level reference across representative resistive and non-resistive loads.

### Phase 12 — Release, reproducibility, and maintenance

Tasks:

- Document setup, calibration, collection, training, export, flashing, and validation.
- Pin software dependencies.
- Version datasets, feature specifications, models, firmware, and calibration together.
- Add automated tests for dataset validation, feature parity, model export, and golden vectors.
- Produce a model card describing classes, data, metrics, failure modes, unknown behavior, and intended use.
- Define a safe rollback procedure for firmware/model updates.

Exit gate:

- A new developer can reproduce the training result and flash a matching model from the documented repository.

## 8. Data and model design decisions

### Recommended first classification design

Use event detection as a separate firmware component. Once an event is captured, classify the appliance using engineered features. Either:

- train one model with event direction as an input, or
- train separate ON and OFF models if analysis shows materially different feature behavior.

Compare both using identical grouped splits. Choose the smaller design when performance is effectively equal.

### Unknown events

A deployed NILM system will see appliances absent from training. It must not force every event into a known class.

At minimum:

- reserve unseen-appliance data for testing;
- set a confidence or distance threshold using validation data;
- return `unknown` below the threshold;
- log unknown events for later labeling;
- report known-class accuracy separately from unknown rejection performance.

### Leakage prevention

Rows from the same session are highly related. Random row splitting can place nearly identical events in both train and test sets and exaggerate accuracy. All preprocessing that learns from data, including scaling, feature selection, and thresholds, must be fitted only within the training fold.

### Reproducibility

Every training run should save:

- dataset checksum and version;
- selected rows and group split;
- feature list and order;
- preprocessing parameters;
- random seed;
- package versions;
- model hyperparameters;
- validation and test metrics;
- exported model checksum.

## 9. Minimum validation rules for the current CSV

The Phase 1 validator should fail clearly when any of these conditions occurs:

- Headers are missing, duplicated, or reordered unexpectedly.
- A required numeric field is not numeric or is non-finite.
- `global_event` is duplicated.
- `(session, event)` is duplicated.
- `type` is not `ON` or `OFF`.
- `delta_rms` differs materially from `after_rms - before_rms`.
- An ON event has a negative current change or an OFF event has a positive current change.
- Session/test-condition mapping changes unexpectedly.
- Harmonic ratios or THD are negative.
- An expected raw file checksum changes.

Warnings, rather than automatic deletion, should cover:

- current magnitude far from the session distribution;
- high crest factor or THD;
- near-zero OFF events;
- startup duration outside its normal discrete values;
- a feature vector outside the calibrated sensor range.

## 10. Commands the completed repository should support

Codex may adjust exact arguments, but the workflow should remain simple and documented.

macOS/Linux:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python scripts/validate_dataset.py data/raw/nilm_kettle_100_events.csv
pytest
```

Windows PowerShell:

```powershell
py -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python scripts/validate_dataset.py data/raw/nilm_kettle_100_events.csv
pytest
```

Later training should use an explicit configuration and output directory, for example:

```bash
python scripts/train_baselines.py --config configs/baseline.yaml
python scripts/evaluate_model.py --run models/candidates/<run-id>
python scripts/export_model.py --run models/candidates/<run-id> --target esp32
```

Firmware should use PlatformIO commands when PlatformIO is selected:

```bash
pio test
pio run
pio run --target upload
pio device monitor
```

## 11. Rules for Codex while implementing

1. Work one phase at a time and respect each exit gate.
2. Preserve raw data byte-for-byte; never clean in place.
3. Do not train a multiclass model from a one-class kettle dataset.
4. Do not use session, event IDs, or collection condition as model features.
5. Use grouped evaluation and document leakage controls.
6. Keep computer and firmware feature definitions synchronized and tested.
7. Prefer small, explainable models until a more complex model proves necessary.
8. Measure embedded resource use; do not estimate it from model file size alone.
9. Add tests with every parser, feature calculation, and model export.
10. Provide complete file changes and commands, with no hidden manual steps.
11. State assumptions and stop for clarification when a choice changes safety, labels, or measurement validity.
12. Never delete suspicious measurements solely because they reduce accuracy.

## 12. First Codex task

Perform only the following initial work:

1. Create the repository structure from Section 6.
2. Place the supplied CSV unchanged at `data/raw/nilm_kettle_100_events.csv`.
3. Calculate and document its SHA-256 checksum.
4. Create `requirements.txt`, `.gitignore`, and a concise repository `README.md`.
5. Implement `scripts/validate_dataset.py` and reusable validation code under `src/nilm/`.
6. Add `pytest` tests for all minimum validation rules that can be evaluated from this file.
7. Generate a validation report listing the four review candidates without modifying the data.
8. Run validation and tests.
9. Report the exact results and the inputs still needed for Phases 0 and 2.
10. Stop before EDA-driven feature selection or model training.

## 13. Definition of project completion

The overall project is complete only when:

- Hardware and calibration are documented and independently checked.
- Event detection meets measured recall and false-positive targets.
- The dataset contains all intended appliance classes, realistic variation, and unknown examples.
- Data processing is reproducible and raw data remains immutable.
- Model evaluation uses grouped, held-out data and reports per-class results.
- Unknown events can be rejected.
- ESP32 and computer feature/prediction results pass golden-vector equivalence tests.
- Flash, RAM, latency, and long-run stability are measured and accepted.
- Mixed-load field tests meet the declared targets.
- Any energy estimates have documented voltage/power-factor limitations or are validated with synchronized voltage measurement.
- A new developer can reproduce, deploy, and verify the released system using the documentation.

## 14. Known current-file checksum

The supplied `data/nilm_kettle_100_events.csv` file in this package has SHA-256:

```text
6af2b857b1ed763a018a52bd51be68c9656c4207a295f630874e00792bf60cee
```

Recalculate this value after extraction. A different checksum means the starting dataset has changed and should be investigated before continuing.
