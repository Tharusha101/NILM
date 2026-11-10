# ML pipeline

| Folder | Status | What it is |
| --- | --- | --- |
| [`model_v4/`](model_v4/README.md) | **current** | Data sources (WHITED, TDHA, local), device-path feature extraction, training, export to the firmware |
| [`whited_model_v3/`](whited_model_v3/README.md) | dependency | Previous model. Its `cache/` (WHITED resampled to 4 kHz) is the input of `model_v4/sources/whited.py` |

Earlier models (v1, v2, the PLAID test) are in `../kettle_validation_lab/` and `../archive/`.

Inputs: `../data/public/` (public datasets) and `../data/local/logs/` (the board's recordings).
Outputs: `model_v4/reports/` and the generated headers in `../firmware/nilm_monitor/NILM_Monitor/`.

Both folders must stay two levels below the repository root: scripts and the C++ parity
programs find the firmware headers by relative path.

Environment: `pip install -r ../requirements.txt`. Steps: [model_v4/README.md](model_v4/README.md#reproduce).

Planned next (see [`../docs/ROADMAP.md`](../docs/ROADMAP.md)): an `experiments/` folder with one
config and one result file per run, so that every number in a report can be regenerated.
