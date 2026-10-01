# WHITED v3: 6-class current-only model for the ESP32-C3

Supersedes the v1/v2 experiments (left unchanged in their folders). Firmware:
`../../archive/firmware/whited_logger_v3`.

## What changed from v1

| | v1 | v3 |
| --- | --- | --- |
| Evaluation | 1 held-out appliance model per class (80 rows) | Every appliance model held out once (460 rows, 48 models) |
| Onset | First block over threshold must be followed by 4 strong blocks | Per-sample onset confirmed by 4 blocks; tolerates switch-bounce spikes |
| Features | 8 steady-state | 32: + H2–H13, harmonic phase, DC/shape, startup transient |
| Classes | 9 | 6: Kettle, Iron, Toaster, WaterHeater merged into **Heater** |
| Feature code | Python for training, separate C++ on the board | One header (`feature_v3.h`) for both |

Kettle, iron, toaster and water heater are all resistive heating elements. From
current alone they look almost the same. With 9 classes and the new features
the ceiling was about 63–66%. Separating them needs a voltage measurement or
training on the actual household appliances.

## Results (leave-one-appliance-model-out, WHITED only)

| Metric | Value |
| --- | ---: |
| Accuracy | **92.0%** (423/460) |
| Balanced accuracy | 89.6% |
| Macro F1 | 0.883 |
| Gate score >= 0.6, margin >= 0.1 | 79.1% coverage, **97.5%** accepted accuracy |

Recall: Heater 97.8%, Mixer 100%, VacuumCleaner 100%, PowerSupply 89.3%,
HairDryer 85.5%, LEDLight 64.8%. For reference, v1's 8 features score about 71%
on the same 6 classes and 48–51% on the original 9.

The model settings (64 trees, depth 10) were picked while exploring these same
recordings, so the estimate is slightly optimistic. No untouched WHITED test set
remains. **This is WHITED-to-WHITED; the local CT/MCP3202 sensor chain is untested.**
Full per-class, per-group and confusion results: `reports/report.json`,
out-of-fold predictions: `reports/oof_predictions.csv`.

## Verification

- C++ forest vs scikit-learn: 2,260 vectors (all training rows and threshold probes),
  max score difference 0, no label mismatches (`reports/verification.json`).
- Boot self-test (`v3_self_test.h`): six real WHITED waveforms (one per class) must give
  bit-identical features and the expected class. Passes on the PC; run it on the C3 by
  flashing the logger.
- Firmware compiles for the C3 without warnings: 398 KB flash, 46 KB RAM, model ~35 KB.

## Files

- `cache.py`: decodes the 1,339 main WHITED FLACs to 4 kHz current (`cache/`, gitignored).
  Voltage is used only for the 50 Hz eligibility check, never as a feature.
- `features.py`, `evaluate.py`: Python exploration used to choose features and classes.
- `feature_v3.h`: the feature definition (desktop and C3).
- `native_extract.cpp`: runs `feature_v3.h` over the cache for training.
- `train.py`: extraction, leave-one-model-out evaluation, final fit, header export,
  self-test data. Copies `feature_v3.h` and writes `whited_model_v3.h` into the firmware.
- `parity.cpp`: host self-test and forest parity check.

## Reproduce

```powershell
cd kettle_validation_lab/whited_model_v3
..\.venv_compare\Scripts\python.exe cache.py      # soundfile + scipy
python train.py                                   # numpy 2.4.6, scikit-learn 1.9.0, LLVM clang++
& "C:/Program Files/LLVM/bin/clang++.exe" -std=c++17 -O2 -ffp-contract=off -D_CRT_SECURE_NO_WARNINGS parity.cpp -o parity.exe
.\parity.exe cache\parity_inputs.bin > cache\parity_actual.csv
cd ../../archive/firmware/whited_logger_v3; pio run
```
