<div align="center">

# NILM Monitor

**See which appliances are running from a single current sensor.**
An ESP32-C3 listens to the mains current, detects switch-on and switch-off events,
suggests appliance names on the board itself (TinyML), and estimates runtime and apparent energy.

![ESP32-C3](https://img.shields.io/badge/ESP32--C3-RISC--V-2a78d6)
![PlatformIO](https://img.shields.io/badge/build-PlatformIO-eb6834)
![On-device ML](https://img.shields.io/badge/ML-on--device%20tree%20model-1baf7a)
![Status](https://img.shields.io/badge/status-working%20prototype-eda100)

<img src="docs/images/viewer.png" alt="NILM Viewer showing a fan and a heater running, the current chart, the model's class scores and the event log" width="900">

<sub>The NILM Viewer replaying a real session from 27 Sep 2026: a blender switched on four times, then a fan, then a heater on top of the fan.</sub>

</div>

---

> **18 Dec 2026 research update** · [Evidence, experiments and engineering plan](docs/PROGRAMME.md) · [Frozen v4 baseline](docs/research/VERIFIED_BASELINE.md) · [Offline dashboard](dashboard/index.html). The detector can miss switches. Current-only estimates are VA and VAh. No installation, safety or billing approval. All electrical work requires qualified review.

## Why

Most energy monitors only show one number: total consumption. Getting a breakdown per appliance
usually means a smart plug on every device. **Non-intrusive load monitoring (NILM)** gets
that breakdown from one sensor by recognising each appliance from how its current looks
at the moment it switches on.

This project does that on a microcontroller that costs a few dollars. Recognition runs on the
board itself, with no cloud service.

## What it does

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/timeline_dark.png">
  <img src="docs/images/timeline_light.png" alt="Current over five minutes with each switch-on labelled by the on-device model: Blender 0.91, 0.98, 0.97, 0.98, Fan? 0.44, Heater 1.00, and an untrained waffle maker" width="100%">
</picture>

- **Detects** current changes with an adaptive threshold starting at 0.1 A. A fluctuating background or nearby switches can hide events.
- **Identifies** the appliance from the switch-on waveform with a model running on the ESP32-C3.
  When the model isn't confident it says so ("Fan? 0.44") instead of guessing.
- **Tracks** each running device: when it switched on and off, how long it ran and its estimated energy.
- **Streams** everything as JSON lines, and the NILM Viewer turns that into a live dashboard.

Every appliance has its own switch-on signature. These are real captures from the board:

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/waveforms_dark.png">
  <img src="docs/images/waveforms_light.png" alt="Switch-on current waveforms of a heater, blender, toaster, fan, small electronics and a waffle maker" width="100%">
</picture>

## How it works

<picture>
  <img src="docs/images/architecture.svg" alt="CT sensor to event detector, capture window, background removal, TinyML classifier, device tracker, then JSON lines to the NILM Viewer" width="100%">
</picture>

1. **Sample.** A CT clamp and an MCP3202 12-bit ADC read the current 4,000 times a second.
2. **Detect.** The RMS current of each mains cycle is compared against an adaptive threshold
   that ignores spikes and waits for loads that settle slowly, such as motors.
3. **Isolate.** The firmware keeps the 400 ms before the switch and the 800 ms after it.
   It then subtracts the load that was already running, leaving only the new appliance.
4. **Classify.** 32 current features go into a compact tree model. The PC and the board compile the
   same feature source. A boot self-test checks that 9 stored waveforms give bit-identical features
   on both. On 30 real events from the board, the PC reproduces all 32 logged features to the 6 digits
   the board prints ([`ml/model_v4/devparity.py`](ml/model_v4/devparity.py)).
5. **Track.** Each switch-off is matched to the device that switched on, which gives its run time and energy.

## Results on real hardware

| Appliance | Current | On-device result |
| --- | ---: | --- |
| Heater, kettle | 4.3 A, 6.2 A | **Heater**, score 0.97–1.00, also with other loads running |
| Blender | 1.1 A (6.9 A start) | **Mixer**, score 0.91–0.98 after training on 5 local recordings |
| Toaster, waffle maker | 2.7 A, 3.7 A | Detected and tracked through the full cycle; shown as "Heater?" until trained on local recordings |
| Fans | 0.14–0.18 A | Detected and tracked, also on top of a 4.5 A load; the label is often just below the confidence gate |
| ON/OFF matching | – | In the 27 Sep 2026 sessions, every switch-off closed the right device |

**Model v4** has 9 classes and is trained on public datasets (WHITED, TDHA) plus recordings from this board.
It scores 84% accuracy on public data (77% group-balanced) and gets the top choice right for 96% of local events.
The local figure is optimistic because events from one session look alike.
[Full model report →](ml/model_v4/README.md)

## Hardware

| Part | Notes |
| --- | --- |
| ESP32-C3 SuperMini | RISC-V, 160 MHz, USB serial |
| CT sensor, 30 A : 1 V | Clamps around the live wire; nothing is cut or rewired |
| MCP6002 + RC anti-alias filter | Signal conditioning |
| MCP3202 12-bit ADC | SPI: SCK 4, MISO 5, MOSI 6, CS 7; CH1 is free for a future voltage sensor |

The calibration is 13.18 A/V: a 1500 W kettle reads 6.1–6.2 A, which matches its rating.
The range is about 15 A RMS. More detail is in [`firmware/nilm_monitor/`](firmware/nilm_monitor/README.md) and [`hardware/`](hardware/README.md).

> ⚠️ This works next to mains wiring. Use a clip-on CT so no mains connection is needed, and keep
> the low-voltage electronics in an insulated enclosure.

## Quick start

```sh
# 1. Flash the monitor (PlatformIO)
cd firmware/nilm_monitor
pio run -t upload

# 2. Watch it live (Windows), from the repository root: double-click "Start NILM Viewer.bat"
#    or: tools/.venv_viewer/Scripts/python tools/nilm_viewer.py
```

**Teach it your own appliances:** keep *Save raw waveforms* ticked in the Viewer and switch an
appliance on and off 10–20 times. Then add those events to
[`data/local/labels.csv`](data/local/labels.csv) (and the log to `sessions.csv`, see [data/README.md](data/README.md))
and retrain ([steps](ml/model_v4/README.md#reproduce)).

## Repository

```
firmware/nilm_monitor/   ESP32-C3 firmware and its host tests
ml/
  model_v4/              current model: data sources, features, training, export
  whited_model_v3/       previous model + the WHITED feature cache v4 builds on
tools/                   NILM Viewer, serial recorder, log analysis
data/
  local/logs/            this board's own recordings (the local dataset)
  public/                WHITED, TDHA downloads (not in Git)
hardware/                hardware notes (schematic and calibration record to come)
docs/                    roadmap, capture interface, hardware handoff, audits
kettle_validation_lab/   historical: first kettle validation, public-data comparison, models v1-v2
archive/                 earlier firmware and experiments, kept for reference
```

Raw public datasets are not stored in Git. The scripts download or stream them and can rebuild
every derived snippet and feature.

## Roadmap

Collecting new data at home: [docs/experiments/COLLECTION_GUIDE.md](docs/experiments/COLLECTION_GUIDE.md). The research and product plan is in [docs/ROADMAP.md](docs/ROADMAP.md). Feature checklist:

- [x] Event detection, background subtraction and device tracking on the ESP32-C3
- [x] On-device classifier with a boot self-test, trained on public and local data
- [x] Live desktop viewer with session logging
- [ ] **Voltage sensing** on MCP3202 CH1: real power, power factor, and kettle vs toaster vs iron
- [ ] **Learn unknown appliances on the device**: "Unknown 3.7 A appliance, what is it?"
- [ ] WiFi + MQTT, with **Home Assistant** auto-discovery
- [ ] Over-the-air updates for firmware and model
- [ ] Trials in more homes, a custom PCB and an enclosure

## Known limitations

- Current only: power and energy are estimates at 230 V. Resistive heaters such as the kettle, toaster and iron share one class.
- A small load switched on during a large fluctuating one can be missed.
- Closed set of classes: an appliance the model has never seen can still get a confident wrong label.
- Two switches less than ~1.5 s apart are not separated.

## Data and credits

- **WHITED**, TU Munich: https://www.cs.cit.tum.de/dis/resources/whited/
- **TDHA**: Zhang et al., *Transient dataset of household appliances with intensive switching events*,
  Scientific Data 11 (2024), DOI [10.57760/sciencedb.13172](https://doi.org/10.57760/sciencedb.13172), CC BY 4.0.
