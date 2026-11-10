# NILM Monitor: project guide for Claude Code

Non-intrusive load monitoring on an ESP32-C3: one CT current sensor, on-device event
detection and appliance classification (tree model), JSON lines over USB serial, desktop viewer.
Goal: take the working prototype to research quality, then to a product. Plan: `docs/ROADMAP.md`.

## Layout

| Path | Content |
| --- | --- |
| `firmware/nilm_monitor/` | PlatformIO project. `NILM_Monitor/` sketch + headers, `tests/` host tests (C++ and `mix_test.py`) |
| `ml/model_v4/` | Current model: `sources/` (whited, tdha, local), `extract_features.py`, `train.py`, `verify.py` |
| `ml/whited_model_v3/` | Previous model; its `cache/` feeds `model_v4/sources/whited.py` |
| `tools/` | `nilm_viewer.py` (tkinter), `record.py`, `analyze.py`, `watch.py`; own venv `tools/.venv_viewer` |
| `data/local/logs/` | The board's recordings (JSON lines). Local training/test data. Tracked |
| `data/public/` | WHITED, TDHA downloads. Gitignored, multi-GB |
| `docs/` | `README.md` is the index; `ROADMAP.md` is the plan |
| `kettle_validation_lab/` | Historical (kettle lab, public comparison, models v1-v2). Do not move or refactor |
| `archive/` | Old firmware and experiments. Read-only reference |

## Rules

- **Never edit recordings** in `data/local/logs/` or raw public data. Corrections go into label/metadata files.
- **Feature code must stay bit-identical between PC and firmware.** `feature_v4.h` and `background.h`
  are shared; after any change run the parity program and the boot self-test data must still match.
  `ml/model_v4/devparity.py` checks the board's logged events (needs `native_extract.exe`).
- **Generated headers are not edited by hand**: `model_v4.h` (from `ml/model_v4/train.py`) and `feature_v4.h`
  in the firmware are copied there by `ml/model_v4/verify.py`. `v4_self_test.h` and `nilm_model.h` are hand-written.
- Line endings: `core.autocrlf=true` checks `ml/**` out as CRLF, but the firmware `feature_v4.h` is committed LF and
  `model_v4.h` CRLF (`-text`). `verify.py` writes them so they stay byte-identical; check `git diff` after a regenerate.
- `ml/model_v4` and `ml/whited_model_v3` must stay two levels below the repo root (relative includes and `parents[1]` paths).
- `.gitattributes` marks `*.csv`, firmware `*.ino` and `*.h` as `-text` (checksums are audited). Do not change line endings.
- Report results honestly: say what was run and on what data; separate public-data, local and on-device numbers;
  never present synthetic or same-session results as field performance.
- Mains safety: never suggest wiring that touches mains conductors; clip-on CT only.
- Small, focused commits on a branch; no force-push; ask before pushing.

## Environment (Windows, PowerShell)

```powershell
python -m venv .venv; .\.venv\Scripts\python -m pip install -r requirements.txt   # Python 3.11+
```

## Checks

```powershell
# historical lab (stdlib only), 39 tests
cd kettle_validation_lab; python -m unittest discover -s tests; cd ..
# firmware host tests
cd firmware\nilm_monitor\tests
clang++ -std=c++17 -O2 detector_test.cpp -o detector_test.exe; .\detector_test.exe
clang++ -std=c++17 -O2 tracker_test.cpp  -o tracker_test.exe;  .\tracker_test.exe
cd ..; pio run            # firmware build
# model pipeline: steps in ml/model_v4/README.md#reproduce (clang++ with -ffp-contract=off)
```

Hardware: ESP32-C3 SuperMini, CT 30 A:1 V, MCP6002 + RC filter, MCP3202 (SCK 4, MISO 5, MOSI 6, CS 7; CH1 free
for voltage), 4 kHz sampling, calibration 13.18 A/V, 50 Hz / 230 V assumed. Serial port is usually COM12.

## State on 2026-11-10

- Branch `restructure`: repo reorganised into the layout above, verified on Windows (root `.venv`, Python 3.11):
  39 lab tests, detector/tracker host tests, `pio run`, viewer start + log path, and the `ml/model_v4` pipeline
  reproduces model `v4-10ac6b5f79bc` exactly (same features CSV, same pickle) when run with the 26 labels it was trained on.
- Known issues: `data/local/labels.csv` holds 5 labels added 2026-09-27 (4 blender retests, waffle maker -> Heater) that the
  current model was **not** trained on; a plain rerun of the pipeline produces a new model.
  `tests/mix_test.py` still assumes the 6-class v3 model and fails with v4.
  `hardware/` has no schematic; no LICENSE; CI (`.github/workflows/ci.yml`) has data checks, host tests and the
  firmware build only, and has not run on GitHub yet;
  `data/local/sessions.csv` has blank location/house/firmware fields to fill.
- Model v4: 9 classes, 84% accuracy on public data (77% group-balanced), 26 local events. Weakest point:
  unknown appliances often get a confident wrong label.

## Next work (details in docs/ROADMAP.md)

1. Finish Stage 1: session metadata + label files under `data/local/`, `experiments/` runner, CI, licence.
2. Voltage channel on MCP3202 CH1 (changes features; do before large data collection).
3. Evaluation: leave-one-day-out, event detection precision/recall, energy vs reference meter, open-set metrics.
