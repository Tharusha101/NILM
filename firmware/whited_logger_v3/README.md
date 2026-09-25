# WHITED v3 logger (ESP32-C3)

Your September logger with the **v3 model**: 32 current-only features and a
6-class forest. Classes: **Heater** (kettle, iron, toaster, water heater),
**HairDryer**, **LEDLight**, **Mixer**, **PowerSupply**, **VacuumCleaner**.

On WHITED, leave-one-appliance-model-out accuracy is **92.0%**. With the
score/margin gate, 79% of events get a label and 97.5% of those are right.
**Accuracy on your own sensor is not yet measured.** That is the point of this test.

Model and training: `kettle_validation_lab/whited_model_v3/`. The sketch's
`feature_v3.h` and `whited_model_v3.h` are generated there by `train.py`; do not
edit them by hand.

## Upload

PlatformIO, from this folder:

```sh
pio run --target upload
pio device monitor
```

Arduino IDE: open `WHITED_Logger_V3/WHITED_Logger_V3.ino` with all `.h` files
beside it. **esp32 by Espressif 2.0.17**, **ESP32C3 Dev Module**, 160 MHz,
4 MB flash, DIO, **USB CDC On Boot: Enabled**, default partition scheme.

Pins are unchanged: SCK 4, MISO 5, MOSI 6, CS 7, MCP3202 CH0.
Build: 398,000 flash bytes, 46,196 static RAM bytes.

## Boot check

Reset with every measured appliance OFF. You must see:

```
MODEL_SELF_TEST=PASS
```

The self-test runs six real WHITED waveforms through the on-board feature code
and model and requires **bit-identical** features to the PC. `FAIL` means the
C3 arithmetic differs from training: stop and report it. `# self_test_us=`
shows roughly how long feature extraction takes on the C3.

## Test procedure

1. Wait for the zero calibration, the CSV header and a few seconds of idle.
2. Switch **one** appliance ON from an idle baseline (nothing else on the CT).
   Wait at least 5 s, switch OFF, wait 5 s. Repeat 10 times per appliance.
3. Write down the real appliance and each switch time yourself.
4. Save the complete Serial Monitor output.

Each ON event prints:

```
# V3_FEATURES,event=3,status=0,onset=1531,pre_rms=0.01234,...,steady_rms_a=4.47,...
# WHITED_PREDICTION,event=3,label=Heater,candidate=Heater,score=0.98,margin=0.97,p_HairDryer=...,reason=accepted_experimental,...
```

`label=unknown` means the event was rejected; `reason` says why
(`low_score`, `background_load`, `invalid_features`, `unstable_steady_window`,
`invalid_measurement`, `off_event_not_trained`). Keep every event: missed,
unknown and wrong ones are the evidence. The kettle should come out as **Heater**.

Send back the log and your notes. The `V3_FEATURES` lines let us compare your
sensor's features with WHITED directly, and retrain on your own events later.

## Limits

- ON events only, from an idle baseline (pre-event current <= 0.1 A). OFF events
  and overlapping loads are not classified.
- Closed set: an appliance outside the six classes still gets one of the six
  labels if it scores high enough.
- Scores are forest vote fractions, not calibrated probabilities.
- The calibration constant (13.18 A/V) is unverified. Most features are ratios and
  are unaffected, but `steady_rms_a`, `steady_peak_a` and `h1_peak_a` are not.
