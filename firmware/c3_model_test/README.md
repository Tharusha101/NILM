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
