# ESP32 NILM project

We are building a system that measures aggregate current, detects ON/OFF
changes, and eventually identifies appliances locally on an ESP32.

**Current milestone: validate kettle measurements and collect a continuous
signal that can be used to evaluate event detection.** The software prototype
has passed its tests; detection on actual hardware has not yet been measured.

## Start here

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
The data contains only kettle labels, so no appliance classifier is trained.

## Repository layout

```text
NILM_ESP32_Codex_Starter/   Original specification and original dataset
kettle_validation_lab/    Independent validation and detector experiment
docs/                     Hardware/software interface and team handoff
hardware/                 Hardware documentation entry point
firmware/                 Future ESP32 acquisition code entry point
```

The lab stays separate from final firmware and software. It has no integration
hooks into production code. Its dependency-free Python tests use `unittest`;
the full starter specification's future repository structure is not implemented
yet. The new hardware and firmware folders contain documentation only.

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

Reported board: a normal ESP32 development board. Exact module, ADC wiring,
calibration and mains frequency still need confirmation. Previously listed
ESP32-C3 pin numbers are not an approved pinout for this board.
