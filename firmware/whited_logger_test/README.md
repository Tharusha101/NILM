# WHITED model + new ESP32-C3 logger

Use **WHITED_Logger_Model/WHITED_Logger_Model.ino** to test the new WHITED model
with the MCP3202 sensor. Keep `whited_model.h` and `MCP3202.h` beside the sketch.
This is a separate derivative of the supplied September logger; the reference
source is preserved at `kettle_validation_lab/whited_model/reference_logger.txt`.

The model supports HairDryer, Iron, Kettle, LEDLight, Mixer, PowerSupply, Toaster,
VacuumCleaner and WaterHeater. **Grouped held-out accuracy: 46.25% (37/80).**
Local sensor accuracy is unknown. This is an experimental test, not a validated
NILM implementation. It classifies isolated 50 Hz ON events only.

## Upload

1. Extract `WHITED_TinyML_Test.zip`. Open the `.ino` inside `WHITED_Logger_Model`.
2. Arduino IDE: **esp32 by Espressif Systems 2.0.17**, **ESP32C3 Dev Module**,
   **160 MHz**, **4 MB flash**, **DIO**, **USB CDC On Boot enabled**. Use the
   default 4 MB partition layout; this smaller model fits the normal app slot.
3. Set `APPLIANCE_LABEL` and `MODE_LABEL` for your actual test appliance if you
   want labelled collection data. These ground-truth labels do not drive model
   predictions. Select the port and upload.
4. Open Serial Monitor at **115200** and reset with all measured appliances OFF.
   Wait for `MODEL_SELF_TEST=PASS`, zero calibration and several seconds of idle.
5. Test one appliance at a time. Start with a normally operated water-filled
   kettle. Leave at least five seconds between manual transitions. Save the full
   serial output and independently record the actual appliance and switching times.
6. Look for **`# WHITED_PREDICTION`** after event rows. Keep wrong labels, missed
   detections and unknown results when evaluating the test.

PlatformIO alternative, from this directory:

```sh
pio run --target upload
pio device monitor
```

Pins: SCK4, MISO5, MOSI6, CS7; MCP3202 CH0. Configured reference 3.3 V and
gain 13.18 A/V must match your actual calibration. The included MCP3202 adapter
uses explicit 500 kHz mode-0 transactions and requires no external ADC library.

## Output and rejection

The output contains `event`, `label`, `candidate`, `score`, `margin`, `reason`,
`inference_us` and `model`. The label is unknown for OFF events, flagged/invalid
captures, observed ADC rails, background RMS above 0.1 A, invalid features,
score below 0.60 or margin below 0.10. A candidate is a model guess, not accepted
ground truth. These thresholds are heuristic, not calibrated confidence.

On held-out data, the score/margin gate accepted 30/80 events and got 28/30 right;
50 were unknown. Do not report 93.3% as overall accuracy. This is a closed set of
nine classes; an unseen appliance can still receive a confidently wrong label.

The CSV field formerly named `whited_compatible` is named `on_event`: ON status
does not prove feature compatibility. The original logger's sample-rate fallback
remains in its CSV arithmetic, but classification additionally checks the actual
measured rate before accepting a prediction. ADC-rail checks are also added for
classification. Neither check detects every analog or timing problem.

The supplied logger's acquisition/detector behavior is otherwise retained,
including pre-buffer timing limitations and fixed capture windows. Offline
training applies additional frequency and stability screens that this logger
does not fully enforce. A boot self-test checks model arithmetic, not sensor
accuracy. This sketch has no raw-dump command; retain raw captures using the
separate validated acquisition experiment when investigating waveforms.

## Validation

Compiled for C3 using PlatformIO espressif32 6.13.0 / Arduino 2.0.17:
**341,806 program bytes, 26,996 static RAM bytes**. Model arrays are approximately
52,872 bytes. Native C++ matches Python predictions on 1,319 vectors. No physical
upload or timing/calibration test has been performed. See the packaged report,
verification record and build checksums.
