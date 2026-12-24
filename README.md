# ESP32-C3 NILM: appliance monitoring from one current sensor

An ESP32-C3 measures the total current of a socket or circuit with one CT sensor,
detects every appliance switching on and off, identifies the appliance with a small
on-board model (TinyML), and keeps track of what is running, for how long and roughly
how much energy it uses. Results are printed as JSON lines, ready for a future dashboard.

**Status (2026-09-27): working prototype, tested live on the hardware.**

| | Result on the device |
| --- | --- |
| Heater (4.3 A), kettle (6.2 A) | Detected and labelled **Heater** (0.97–1.00), also with other loads running |
| Blender (1.1 A running, 6.9 A start) | **Mixer** 0.91–0.98 after training on 5 local recordings (was "PowerTool?" 0.36–0.42) |
| Toaster (2.7 A), waffle maker (3.7 A) | Detected and tracked through their full cycle; label "Heater?" until trained on local recordings |
| Fans (0.14–0.18 A) | Detected and tracked, also on top of a 4.5 A load; label still often just under the confidence gate |
| ON/OFF matching, durations, energy | Every OFF closed the right device in the 2026-09-27 sessions |

Models are trained on public datasets (WHITED, TDHA) plus the user's own recordings from
the device. Current only (no voltage sensor yet), so power and energy are estimates.

## Hardware

ESP32-C3 SuperMini, CT sensor (30 A : 1 V) with MCP6002 conditioning and an anti-alias
filter, MCP3202 12-bit ADC (SPI: SCK 4, MISO 5, MOSI 6, CS 7), 4 kHz sampling, 50 Hz mains.
Calibration 13.18 A/V (a 1500 W kettle reads 6.1–6.2 A, consistent with its rating).
Measuring range about ±21.7 A peak (about 15 A RMS). See `firmware/nilm_monitor/README.md`
for measurement notes and suggested improvements (voltage sensing on MCP3202 CH1).

## Use it

1. **Flash** the monitor (PlatformIO): `cd firmware/nilm_monitor && pio run -t upload`
2. **Watch it live:** double-click **`firmware/nilm_monitor/Start NILM Viewer.bat`**. The window
   shows total current, a 5-minute chart, what is running now (with the model's best guess),
   the model's class scores for the last switch-on, finished devices and the event log.
   Every session is saved to `firmware/nilm_monitor/logs/viewer_*.log`.
3. **Improve the labels for your own appliances:** keep "Save raw waveforms" ticked, switch
   an appliance on and off 10–20 times, then add the events to
   `kettle_validation_lab/model_v4/sources/local.py` and retrain (see the model README).

Only one program can use the serial port: close other serial monitors before the viewer.

## Test it

`python firmware/nilm_monitor/tests/run_tests.py` checks the detector, the tracker and the model on
the PC, and replays events the board recorded. It needs Python and clang++ or g++, no board.
GitHub runs it, and a firmware build, on every pull request.

## How it works

```
CT -> MCP3202 @ 4 kHz (hardware timer task)
  -> cycle-RMS event detector   (detector.h: adaptive threshold >= 0.10 A, spike/settling handling)
  -> 400 ms before / 800 ms after capture
  -> background subtraction      (background.h: removes loads already running)
  -> 32 current-only features + tree model  (feature_v4.h, model_v4.h, behind nilm_model.h)
  -> device tracker              (tracker.h: running devices, OFF matching, durations, energy)
  -> JSON lines on USB serial    (boot / event / device_off / status / raw)
```

The feature code is shared bit-for-bit between PC training and the board; a boot
self-test checks this on every start. Detector, tracker and background subtraction are
plain C++ with host tests built from the real recordings.

## Repository layout

| Path | What it is |
| --- | --- |
| `firmware/nilm_monitor/` | **Current firmware**, NILM Viewer, recorder/analysis tools, host tests, session logs |
| `kettle_validation_lab/model_v4/` | **Current model**: WHITED + TDHA + local recordings, features, training, export, results |
| `kettle_validation_lab/whited_model_v3/` | Previous model (WHITED only, 6 classes) and its feature cache |
| `kettle_validation_lab/whited_model`, `whited_model_v2` | Earlier WHITED experiments |
| `firmware/whited_logger_v3/` | v3 logger used for the first hardware test (kettle 8/8) |
| `firmware/c3_model_test`, `c3_validated`, `whited_logger_test`, `whited_tinyml` | Earlier firmware experiments |
| `kettle_validation_lab/` (lab, public_comparison, reports) | Original 100-event kettle validation and public-data comparison |
| `docs/` | Hardware handoff, capture interface, audits, public data notes |
| `NILM_ESP32_Codex_Starter/` | Original project brief and the first kettle dataset |

Raw public datasets are kept outside Git (`datasets_pulic/`, and TDHA is read remotely);
only derived snippets and features are reproducible from the scripts.

## Known limitations

- Current only: no real power or power factor; kettle, iron, toaster and waffle maker all
  look alike and share the Heater class. A voltage sensor would fix both.
- A small load switched on while a larger fluctuating one runs (fan on top of a laptop
  charger) barely changes the RMS current and can be missed.
- New appliances are recognised less well than ones you have recorded: with the whole appliance
  held out of training, 17 of 26 local events were labelled correctly (0 of 5 for the blender). See
  `kettle_validation_lab/model_v4/README.md`.
- Closed set of classes: an appliance the model has not seen can get a confident wrong label.
- Switches less than ~1.5 s apart are not separated.

## Data sources and credits

- WHITED (TU Munich): https://www.cs.cit.tum.de/dis/resources/whited/
- TDHA: Zhang et al., "Transient dataset of household appliances with Intensive switching
  events", Scientific Data 11 (2024), ScienceDB DOI 10.57760/sciencedb.13172, CC BY 4.0.
