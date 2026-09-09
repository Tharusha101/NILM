# ESP32-C3 appliance identification test v0.1

Upload this experiment to the **ESP32-C3 SuperMini with MCP3202 CH0**.
It combines corrected v2 acquisition with your existing 300-tree, 16-class
PLAID model. Inference runs on the board without a computer or network connection.
Serial Monitor displays the results. No retraining or class substitutions were made.

**Experimental accuracy:** the Python model scored 90.6% on its recording-level
PLAID split but identified **0 of 89 external WHITED kettles** correctly.
Local appliance accuracy is unknown. Export parity is not evidence of accuracy.
This remains separate from the final implementation and acquisition-only sketch.

## Upload using Arduino IDE

1. Extract `NILM_C3_Model_Test_v0_1.zip`. Open
   `NILM_C3_Model_Test/NILM_C3_Model_Test.ino`. Keep all three `.h` files alongside it.
2. Install **esp32 by Espressif Systems 2.0.17** and select **ESP32C3 Dev Module**.
3. Select **160 MHz**, **4 MB flash**, **DIO**, **USB CDC On Boot: Enabled**,
   and **Huge APP (3MB No OTA/1MB SPIFFS)** partition scheme. The default app
   partition is too small for this model.
4. Select the board's port and Upload. Open Serial Monitor at **115200**.
5. Reset with all measured appliances OFF. Wait for `MODEL_SELF_TEST=PASS`,
   zero calibration, the CSV header and several seconds of idle baseline.
6. Test **one appliance at a time**. Switch it ON, let it run steadily, then
   switch it OFF. Save the full serial log and record the actual appliance name.

The boot self-test checks three known feature vectors; it does not test the ADC
or establish appliance accuracy. If upload cannot connect, hold BOOT while
pressing/releasing RESET, release BOOT, select the new port and retry.

## Upload the prebuilt binary

`NILM_C3_Model_Test_merged.bin` includes bootloader, partition table and firmware.
It is for a **4 MB ESP32-C3** and is flashed at **0x0**. Upload replaces the
existing firmware and partition table. With esptool 4.11 installed, replace COM5
with your board's port:

```sh
python -m esptool --chip esp32c3 --port COM5 --baud 460800 write_flash 0x0 NILM_C3_Model_Test_merged.bin
```

Alternatively, from this directory with PlatformIO installed:

```sh
pio run --target upload
pio device monitor
```

## Wiring and calibration

MCP3202: **SCK GPIO4, DOUT/MISO GPIO5, DIN/MOSI GPIO6, CS GPIO7, current CH0**.
Configured ADC reference is 3.3 V, current gain 13.18 A/V, nominal mains 50 Hz.
Verify these against the existing low-voltage front end and a reference meter.
Do not change gain to force a harmonic ratio to match a public dataset.
The package includes `ACQUISITION_NOTES.md` with timing, calibration, raw capture
commands and the quality-flag definitions.

## Read the prediction

After an event CSV row, the firmware prints a line like this illustrative example:

```text
# PREDICTION,event=1,label=Water kettle,candidate=Water kettle,score=0.8200,margin=0.7100,reason=accepted_experimental,inference_us=...,model=plaid-et-dc259e9b0c00
```

`candidate` is the model's top class; `label` becomes `unknown` for invalid
measurement/features, background current above 0.10 A, score below 0.60 or a
top-two score margin below 0.10. These are provisional test thresholds, not a
validated unknown-appliance detector. Scores are not calibrated confidence.
ON events use the loaded after-window; OFF events use the loaded before-window.
Other simultaneous loads can invalidate single-appliance interpretation.

If the measurement is invalid, inspect CSV quality flags before interpreting a
prediction. Repeated timing/loss flags require investigation, not relaxed limits.
Use `r` for a fresh raw capture or `d` for the last capture while idle; raw export
explicitly pauses acquisition. Save new logs separately from the old 100 events.

## Testing workflow

### 1. Prepare a session

Assign a session name such as `2026-09-09_kettle_01`. Record the firmware/model
version, appliance make/model and rated power, configured gain/reference, wiring
and any available reference-meter reading. Save the **complete serial log** to
`2026-09-09_kettle_01_serial.txt`, including boot messages and CSV headers.
Use a terminal with logging or copy the complete Arduino Serial Monitor output
before closing it. Keep these new files separate from the original 100-event CSV.

Open the monitor at 115200 and reset with all measured appliances OFF. Require
`MODEL_SELF_TEST=PASS` and successful zero calibration, then wait for the CSV
header and at least five seconds of idle baseline. A self-test failure or a
calibration stop must be resolved before continuing. Observe about 30 seconds
with no deliberate switching and record any unexpected detections.

### 2. Run a single-appliance check

Start with the kettle. Operate it normally with water and respect its normal
cooldown/refill requirements. Other measured appliances must remain OFF.

1. Record the real ON time independently of the firmware, using a stopwatch or
   timestamped observation log. Switch the appliance ON.
2. Allow steady operation for at least five seconds when normal operation permits.
   Wait for an event CSV row and its `# PREDICTION` line; they are not instantaneous.
3. Record the real OFF time, including automatic shutoff, and wait at least five
   seconds after it for the OFF event and output before another manual transition.
4. Record **every physical transition**, even if no row appears. Also record
   unexpected rows or multiple rows for one switch. Do not invent an event ID
   for a missed event.
5. Repeat ten normal operating cycles as an initial troubleshooting sample.
   Then repeat with another available appliance, alone, in a separate session.

Match the prediction's `event` to its CSV event number within the same boot
session. A reset restarts event numbering. Record operating modes and natural
cycling rather than assuming every appliance has just one ON and one OFF edge.
Keep independent observation timestamps and their offset to device uptime so
missed/duplicate detections can be reviewed. The device's candidate timestamp is
the end of a detection window, not the exact physical switching time.

### 3. Keep a results sheet

Use one row for each observed transition and extra rows for unmatched detections.
This is a manual test-notes schema, not an input to the old CSV validator:

```text
session,trial,actual_appliance,actual_direction,observed_switch_time,event_id,label,candidate,score,margin,reason,quality_flags,feature_flags,inference_us,notes
```

Use `missed` in notes and leave device fields empty when there is no event.
Mark duplicate/unmatched detections explicitly. Copy values exactly, including
`unknown`, blank invalid numbers and wrong predictions. Preserve the full serial
log as the original evidence. `inference_us` measures model computation only;
it is not end-to-end detection latency. Harmonic ratios are fractions, so
`h3_ratio=0.022` means **2.2%**.

### 4. Diagnose results in order

| Observation | Next action |
| --- | --- |
| No boot output | Check the selected port, USB CDC setting and reset; confirm the upload settings above. |
| Boot self-test fails or zero calibration stops | Save the boot log. Check the correct package and no-load acquisition/bias before testing labels. |
| Physical switch produces no event | Record it as missed. Check observed current change and baseline; a missing event is a detector/acquisition issue to investigate. |
| `invalid_measurement` | Inspect both CSV flag fields and the acquisition notes. Investigate timing, lost samples, clipping or unstable windows before judging the classifier. |
| `background_load` | Check that other measured loads are OFF; the provisional background limit is 0.10 A. |
| `invalid_features` | Preserve the CSV and raw capture to investigate missing/nonfinite features. |
| `low_score` | Record the rejected prediction and its candidate; do not count the candidate as an accepted correct label. |
| Valid measurement but wrong accepted label | Keep it as a model error. Check calibration and feature consistency, then assess local training data needs. |

If H3 remains suspicious, run a **separate diagnostic capture** while the
appliance is steady: send `r`, save everything from `# BEGIN_RAW` through
`# END_RAW`, and retain the boot configuration. Or send `d` while idle to dump
the last capture. Raw export pauses acquisition; exclude that announced pause
from detector evaluation and wait for baseline to recover before further tests.
Do not loosen quality thresholds or alter gain to force a correct kettle label.

### 5. Review and hand off

Share the serial logs, independent switching notes, results sheet and raw
diagnostic captures with the software teammate. Report counts separately:

- **Detection:** observed transitions, matched detections, missed transitions,
  duplicate detections and unmatched detections, plus idle observation duration.
- **Measurement quality:** detected events with both flag fields zero versus
  flagged events, with reasons for failure.
- **Classification:** correct accepted labels, wrong accepted labels and
  `unknown` results among matched, measurement-valid events. Report accepted
  accuracy as correct / all accepted labels and coverage as accepted /
  measurement-valid matched events, always with the underlying counts.

Mark a ratio unavailable if its denominator is zero. Review ON and OFF results
separately; they share an operating cycle and are not independent appliance
examples. Ten cycles are an initial check, not a validated accuracy estimate.
If these captures are later used for retraining, reserve new sessions/devices
for evaluation instead of testing on the training captures.

## What was verified

- Final firmware compiled with PlatformIO espressif32 6.13.0 / Arduino 2.0.17:
  1,517,906 program bytes, 185,348 static RAM bytes, 3 MB app partition.
- Actual exported C++ matched Python on all 3,265 vectors with zero probability
  difference on the host, including inputs near tree thresholds.
- Six quality/input checks and three boot golden vectors passed on the host.
- Shared v2 acquisition measurement code previously passed 13 native tests.

No board has been flashed or physically tested by this delivery. Actual inference
latency, queue capacity under load, ADC timing and calibration need the board test.
Training uses medians across multiple windows and voltage-derived frequency;
firmware uses one steady 200 ms window and current-derived frequency. End-to-end
waveform feature parity has not been established. Public-data domain differences
remain even when the exported model arithmetic matches exactly.

## Reproduce the model export

From the repository root, with the model's Python dependencies installed:

```sh
python -m pip install -r kettle_validation_lab/public_model/requirements.txt
python kettle_validation_lab/public_model/export_esp32.py
python scripts/assemble_model_sketch.py
python kettle_validation_lab/public_model/verify_esp32_export.py
```

The exporter reads the original local pickle or its lossless tracked ZIP.
The verifier currently expects LLVM at `C:/Program Files/LLVM/bin/clang++.exe`.
See `export_manifest.json`, `MODEL_PARITY.json` and `BUILD_VERIFICATION.json`.
