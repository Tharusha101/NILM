# ESP32 NILM project

We are building a system that measures aggregate current, detects ON/OFF
changes, and eventually identifies appliances locally on an ESP32.

**Current milestone: validate kettle measurements and collect a continuous
signal that can be used to evaluate event detection.** The software prototype
has passed its tests; detection on actual hardware has not yet been measured.

## Start here

- **Test appliance identification on the C3:** use [the model-test package](NILM_C3_Model_Test_v0_1.zip) and [upload instructions](firmware/c3_model_test/README.md). The existing 16-class model runs locally; external kettle accuracy was 0/89, so this is an experiment.

- **Comparison reviewer:** read the [complete kettle comparison report](kettle_validation_lab/public_comparison/reports/REPORT.md)
  for the 100 local events versus 89 public kettle recordings, figures, limitations,
  flagged-event investigation and reproduction instructions.
- **Hardware teammate:** read [the hardware handoff](docs/HARDWARE_HANDOFF.md),
  then [the capture interface](docs/CAPTURE_INTERFACE.md).
- **Software teammate:** run [the isolated kettle lab](kettle_validation_lab/README.md)
  and inspect [its results](kettle_validation_lab/reports/RESULTS.md).
- **Both:** use [the collaboration workflow](docs/COLLABORATION.md).
- The original long-term specification is preserved in
  [the starter brief](NILM_ESP32_Codex_Starter/README_CODEX.md).

## Hardware testing workflow

1. Download and extract [the C3 model-test ZIP](NILM_C3_Model_Test_v0_1.zip).
   Follow its README to upload to the **ESP32-C3 SuperMini**, keeping all model
   headers beside the sketch and selecting the **Huge APP 3MB** partition.
2. Start saving the complete Serial Monitor output at **115200**. Reset with
   all measured appliances OFF. Wait for `MODEL_SELF_TEST=PASS`, successful zero
   calibration, the CSV header and several seconds of idle baseline.
3. Start with the kettle alone. Note the real switch time, switch ON, allow a
   steady run, then switch OFF and wait for the event and prediction output.
   Leave at least five seconds between manual transitions.
4. Record the actual appliance and ON/OFF direction independently of the model.
   Keep missed events, duplicate events, wrong labels and `unknown` results.
   Repeat ten normal operating cycles as an initial check, then test another
   available appliance separately. This small check does not establish accuracy.
5. Check measurement flags first, then compare `label` with the real appliance.
   Save the full log and switch-time notes for software review. Capture raw data
   separately if H3 or timing still looks suspicious.

The [detailed testing workflow](firmware/c3_model_test/README.md#testing-workflow)
includes a results template, diagnostic steps and instructions for measuring
missed events, rejected predictions and classification results separately.

## Work completed

- Preserved the supplied 100-event kettle CSV and an identical lab copy.
- Validated schema, event direction, identifiers, counts and derived features.
- Flagged events **6, 22, 26 and 36** for review, without removing measurements.
- Built an offline RMS-change detector and readers for recorded current/RMS.
- Passed **39 tests** and a synthetic one-ON/one-OFF demonstration.
- Added a reproducible public-kettle comparison with source hashes, per-session
  results and analysis-window sensitivity. Similar current magnitude does not
  establish matching waveform features or validate hardware calibration.

The CSV contains event summaries, not a continuous recording. It cannot measure
missed events, duplicate detections, false alarms or real hardware latency.
The original local data contains only kettle labels. A separate PLAID-trained
classifier and ESP32-C3 model-test firmware are now included.

## Repository layout

```text
NILM_ESP32_Codex_Starter/   Original specification and original dataset
kettle_validation_lab/    Independent validation and detector experiment
docs/                     Hardware/software interface and team handoff
hardware/                 Hardware documentation entry point
firmware/                 Separate C3 acquisition and model-test experiments
```

The lab stays separate from final firmware and software. It has no integration
hooks into production code. Its dependency-free Python tests use `unittest`;
the full starter specification's future repository structure is not implemented
yet. Firmware experiments are isolated under `firmware/c3_validated` and
`firmware/c3_model_test`.

## Run the current software

Python 3.11 or newer, from the repository root:

```sh
cd kettle_validation_lab
python run_lab.py validate
python run_lab.py demo
python -m unittest discover -s tests -v
```

The lab README also documents a fresh virtual environment and recorded-signal
commands. Generated reports are intentionally included so the teammate can
review the current findings before running Python.

## Parallel work

| Owner | Current responsibility | Deliverable for the other student |
| --- | --- | --- |
| Hardware teammate | Confirm board/schematic, calibrate acquisition, record current and independent switching labels | Firmware source, wiring/calibration documentation, continuous capture and metadata |
| Software teammate | Maintain validation, ingest captures, investigate events and evaluate detection | Reproducible checks, event reports and documented detector settings |
| Both | Agree units, timing, metadata and acceptance criteria | One versioned capture interface and a reviewed first real-data result |

Corrected board: **ESP32-C3 SuperMini** (user correction, 2026-09-08). ADC wiring,
calibration and mains frequency still need confirmation. The earlier WROOM-32
identification and GPIO6/7 flash-conflict warning do not apply to this board.
See the [third-harmonic investigation](docs/THIRD_HARMONIC_REVIEW.md) and
[recording-code review](docs/FIRMWARE_RECORDING_REVIEW.md).
Additional public recordings are available as described in
[download status](docs/PUBLIC_DATA_DOWNLOADS.md).
