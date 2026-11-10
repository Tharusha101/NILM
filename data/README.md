# Data

| Folder | In Git | What it is |
| --- | --- | --- |
| `local/logs/` | yes | Recordings from this project's ESP32-C3 (NILM Viewer and `tools/record.py` output, JSON lines). Events with raw waveforms are the local training and test data |
| `public/` | no | Downloaded public datasets (`WHITED/`, `Transient dataset/` = TDHA). See `../docs/PUBLIC_DATA_DOWNLOADS.md` |

## Rules for local recordings

- Never edit a recording. Corrections go into labels, not into the log.
- One file per session; the file name carries the date and time.
- Labels currently live in `../ml/model_v4/sources/local.py` (file name + event number -> appliance).

## What each new session should record (not yet in place)

A `local/sessions.csv` with one row per log file: date, location/house, firmware version, model id,
calibration (A/V), appliances used (make, model, rated power), how ground truth was obtained
(written list, smart plug, reference meter), and notes. Labels should move from `local.py`
into `local/labels.csv` so the dataset can be published on its own.
