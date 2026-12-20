# Paper draft

**Event-Based Appliance Recognition on a Current-Only ESP32-C3: Bit-Exact Deployment and What Actually Transfers**

`main.tex` (IEEE conference format, 5 pages) · `main.pdf` · `references.bib` (43 entries from
`docs/research/REFERENCES.bib` plus WHITED) · `figures/` (generated, do not edit).

Status 2026-12-20: complete draft of the analysis possible **with the data that exists today**.
Author names, affiliation and repository URL are red `[...]` placeholders.

## Rebuild

```powershell
python -m experiments.study experiments/runs/study-002     # E1-E4, ~5 min, fixed seeds
python -m experiments.device_cost experiments/runs/device_cost.json
python -m experiments.figures experiments/runs/study-002
cd paper; latexmk -pdf main.tex
```

Inputs: the tracked feature table `ml/model_v4/reports/features_v4.csv` (its SHA-256 is in the run
record) and the board logs in `data/local/logs/`. No public waveform cache or board needed.

## Where each number comes from

| Paper | Source |
| --- | --- |
| Abstract, Tables III-V, Figs 1-3 | `docs/experiments/results/study-v1.json` (copy of `experiments/runs/study-001`) |
| Table III (on-device cost) | `docs/experiments/results/device-cost.json`; RAM/flash from `pio run` in `docs/PROGRAMME.md` |
| Parity (9/9 bit-identical, 960/960, 5,866 vectors) | `docs/research/VERIFIED_BASELINE.md` |
| Detector 60/60 relay commands | `docs/experiments/results/relay-600s.json` |

## Main findings (honest summary)

1. Device-path augmentation: board accuracy 0.69 -> 0.75, unit-level 95% CIs overlap (~0.45-1.0). **No claim.**
2. Unknown rejection: distance looks better per event (AUROC 0.90 vs 0.73) only because of
   humidifier (149 of 315 unknown events). Type-weighted AUROC 0.814 vs 0.813; under
   leave-one-class-out no score beats max-probability. **Methodological finding.**
3. Few-shot: one labelled event per appliance raises board accuracy 0.77 -> 0.91 (largest effect),
   but query and support come from the same house and mostly the same session.
4. Start-up transient features matter most; feature families that help on public data are not the
   ones that help on the board.

## What is still needed before submission

These need the hardware and you; no software change can replace them.

| # | Work | Why reviewers will ask |
| --- | --- | --- |
| 1 | **More board data** (roadmap R1): 10+ appliances, 30+ switch-ons each, 5+ days, 2+ homes, ground truth from a smart plug (not the model, not memory) | 26 events / 6 appliances / 1 house is the main weakness; E1 and E3 CIs are too wide |
| 2 | Record few-shot support and query on **different days** | E3 is currently an upper bound |
| 3 | Rerun `experiments.study` after adding labels to `data/local/labels.csv` and re-extracting features (`ml/model_v4/README.md#reproduce`) | All tables regenerate from one command |
| 4 | Optional: voltage channel on MCP3202 CH1 (R7) | Real power and V-I features; a second paper |
| 5 | Fill author names, affiliation, repository URL; choose a licence; make the repo public | Reproducibility statement |
| 6 | Pick a venue | Fits a NILM / BuildSys / e-Energy workshop or a measurement conference as is; a journal (e.g. *Sensors*) after item 1 |
