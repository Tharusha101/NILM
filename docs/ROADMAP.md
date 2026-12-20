# Roadmap: prototype -> research -> product

Written 2026-11-10. Status today: a working single-board prototype (ESP32-C3, current only),
model v4 trained on WHITED + TDHA + 26 local events, a desktop viewer, and one test location.

The order matters. Research results decide which product claims are honest, and the data
collected for research is the same data a product needs.

## Stage 1: foundations (make every number reproducible)

- [x] Repository split into `firmware/`, `ml/`, `tools/`, `data/`, `docs/` (2026-11-10)
- [x] One `requirements.txt`
- [x] `data/local/sessions.csv` and `data/local/labels.csv` (see `data/README.md`); remove labels from `local.py` (2026-11-10; blank fields still to fill)
- [ ] `experiments/`: one config file in, one result file out, fixed seeds
- [ ] CI: host tests (`firmware/nilm_monitor/tests`), feature parity PC vs firmware, a small training smoke test
  (2026-11-10: `.github/workflows/ci.yml` runs data checks, host tests and the firmware build; parity and smoke test still open)
- [ ] `hardware/`: schematic, bill of materials, pin table, calibration procedure with measured values
- [ ] Choose a licence for code and for the local dataset
- [ ] Record firmware version, model id and calibration in every log header

## Stage 2: research

**Working question.** Can a model trained mostly on public high-rate datasets, pushed through an
emulation of the device's own signal path, recognise appliances on a few-dollar current-only
microcontroller in homes it has never seen, and how much local data closes the remaining gap?

What exists already and is unusual: the same feature code on PC and device, bit-identical on the boot
self-test waveforms and equal to print precision on 30 logged events (`ml/model_v4/devparity.py`); training data passed through ADC quantisation, background subtraction and gain
variation; a confidence gate that abstains.

| # | Work | Why it is needed |
| --- | --- | --- |
| R1 | **Local dataset**: 10+ appliances, 30-50 switch-ons each, at least 5 days, with and without background loads, 2+ locations, ground truth independent of the model (smart plug or reference meter) | 26 events from two days cannot support a claim; sessions resemble each other |
| R2 | **Evaluation protocol**: leave-one-day-out and leave-one-location-out on local data; leave-one-appliance-out on public data (already done) | Removes the optimism already noted in the v4 report |
| R3 | **Detection metrics**: precision, recall and timing error of ON/OFF events against ground truth, by load size and background load | Only classification is measured today |
| R4 | **Energy accuracy**: per-appliance energy vs a reference meter over hours | The product claim is energy per appliance |
| R5 | **Unknown appliances**: measure and reduce confident wrong labels (v4: 54% of rows, 18% per appliance type); report open-set metrics | Largest known weakness, and a research topic in itself |
| R6 | **Baselines and ablations**: other classifiers on the same features; without background subtraction; without device-path variants; public-only vs public+local; number of local examples needed | Shows which part of the method earns its place |
| R7 | **Voltage channel** (MCP3202 CH1): real power, power factor, V-I features | Separates kettle / toaster / iron; removes the 230 V assumption |
| R8 | **On-device cost**: inference time, flash, RAM, power draw | Required for any embedded claim |
| R9 | **Related work and write-up** in `paper/` | Position against event-based NILM and TinyML NILM literature |

**Status 2026-12-20** (`experiments/study.py`, `experiments/device_cost.py`, draft in `paper/`):
R2 public unit-held-out folds done, local day/location folds need more data; R5 six rejection scores under
real-unknown and leave-one-class-out protocols, type-weighted (no robust gain over max-probability);
R6 augmentation, feature-family and few-shot ablations done (augmentation effect not resolvable with 26 events);
R8 latency from board logs (156 ms median per ON event), flash and RAM done, power draw open;
R9 5-page draft with 44 references. R1, R3 (in homes), R4 and R7 need hardware work.

Possible outputs: the local dataset as a citable release; a paper on device-path training and
PC/device parity; a second paper on on-device learning of unknown appliances.

## Stage 3: product

| # | Work | Notes |
| --- | --- | --- |
| P1 | WiFi + MQTT, Home Assistant auto-discovery | Removes the USB cable and the PC |
| P2 | Over-the-air update of firmware and model | Needed before anyone else installs it |
| P3 | Teach-your-appliance flow on the device or phone | Builds on R5 and R6 (how few examples are enough) |
| P4 | Custom PCB, enclosure, isolated supply | Electrical safety review before any unit leaves the lab |
| P5 | Field trial in 5-10 homes | Also extends R1 |
| P6 | Compliance for the target market (electrical safety, EMC, radio), CT accuracy class | Find the applicable standards early; they constrain P4 |
| P7 | 60 Hz / 120 V support | The feature code assumes 50 Hz |

## Next three steps

1. Session metadata and label files (Stage 1), then start recording to the R1 protocol.
2. Voltage channel on the bench (R7); it changes the features, so do it before collecting most of R1.
3. Evaluation scripts for R2-R4 in `experiments/`.
