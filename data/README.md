# Data

| Folder / file | In Git | What it is |
| --- | --- | --- |
| `local/logs/` | yes | Recordings from this project's ESP32-C3 (NILM Viewer and `tools/record.py` output, JSON lines). Events with raw waveforms are the local training and test data |
| `local/sessions.csv` | yes | One row per log file: when, which device/firmware/model/calibration, what was switched, how ground truth was obtained |
| `local/labels.csv` | yes | One row per labelled ON event. Read by `ml/model_v4/sources/local.py` |
| `local/appliances.csv` | yes | One row per physical appliance: make, model, rated power |
| `public/` | no | Downloaded public datasets (`WHITED/`, `Transient dataset/` = TDHA). See `../docs/PUBLIC_DATA_DOWNLOADS.md` |

## Rules for local recordings

- Never edit a recording. Corrections go into the CSV files, not into the log.
- One file per session; the file name carries the date and time.
- Every new log gets a row in `sessions.csv`; every event you can identify gets a row in `labels.csv`.
- A blank cell means "not known". Never fill one with a guess; write the doubt in `notes`.
- The CSVs are UTF-8, comma-separated, LF line endings (`*.csv` is `-text` in `.gitattributes`).
- `python tools/check_data.py` checks them against the logs (CI runs it on every push).

## `local/sessions.csv`

| Column | Meaning |
| --- | --- |
| `log_file` | File name in `local/logs/` (key) |
| `date`, `start`, `end` | Local time of the recording: `start` from the `# recording started` line, `end` = last timestamped line |
| `device` | `dev` field of the records (board id) |
| `firmware` | `fw` from the boot line. Blank when the log has no boot line. Note: `nilm-monitor-0.1` was not bumped on firmware changes; the `# --- firmware updated` comments in `notes` say what changed |
| `model_ids` | Model ids seen in boot or event records, in order of appearance, `;`-separated |
| `boots` | Number of boot lines in the file (event numbers restart at each boot) |
| `amps_per_volt` | Calibration: from the boot line, else from raw records (`amps_per_count * 4095 / 3.3`) |
| `mains_v_nominal`, `sample_rate_hz` | From the boot line (`sample_rate_hz` also from raw records) |
| `port` | Serial port named in the header |
| `on_events`, `raw_events`, `labelled_events` | Counts in the file / in `labels.csv` |
| `appliances` | Appliance ids from `labels.csv` (`;`-separated). Add appliances that were used but not labelled |
| `ground_truth` | How labels were obtained: `user_report` (what the person switched, written down afterwards), `smart_plug`, `reference_meter`, `video` |
| `location` | Socket / circuit / CT position. Change it whenever the CT moves |
| `house` | Building id (needed for leave-one-location-out) |
| `notes` | Free text, including firmware-update comments copied from the log |

## `local/labels.csv`

| Column | Meaning |
| --- | --- |
| `log_file` | File in `local/logs/` |
| `boot` | Which boot inside the file: number of boot lines before the event (0 = log started without a boot line) |
| `event` | `event` number of the ON event in that boot |
| `appliance` | Appliance id, a row of `appliances.csv` (e.g. `fan`, `fan2` for a second fan) |
| `label` | Class name as reported (`Kettle`, `Blender`, ...). `ml/model_v4/train.py` maps it to a model class (`CLASS_MAP`) |
| `label_source` | `user_report`, `smart_plug`, `reference_meter`, `video`. `model` is never used for training |
| `other_loads_on` | Appliance ids already running at the switch-on (`;`-separated), blank = none known |
| `notes` | Free text |

`(log_file, boot, event)` is unique. Only ON events are labelled today.

Limitation: these labels hang off the device's own event numbers, so they cannot describe a
switch-on the device **missed**. Detection precision/recall (roadmap R3) needs ground truth with
its own timestamps (smart plug or reference meter), stored per session, e.g.
`local/ground_truth/<log name>.csv` with `timestamp,appliance,direction,source`
(close to the format suggested in `../docs/CAPTURE_INTERFACE.md`).

## `local/appliances.csv`

`appliance` (id), `label` (usual class name), `make`, `model`, `rated_power_w`, `notes`.
