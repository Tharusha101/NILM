# Reproducible kettle comparison report

Results: [reports/REPORT.md](reports/REPORT.md).

This experiment compares the original 100 local kettle summaries with completed
WHITED kettle recordings available in the workspace. It creates tables and
figures, not a classifier or a calibration certificate. Raw datasets are read
only. PLAID and other incomplete archives are not read.

From `kettle_validation_lab` in Windows PowerShell:

```powershell
python -m venv .venv_compare
.\.venv_compare\Scripts\python.exe -m pip install -r public_comparison\requirements.txt
.\.venv_compare\Scripts\python.exe public_comparison\download_sources.py --destination ..\..\datasets\WHITED\mirror
.\.venv_compare\Scripts\python.exe public_comparison\verify.py
.\.venv_compare\Scripts\python.exe public_comparison\compare.py
```

The default public-data path is `../../datasets/WHITED/mirror`, relative to the
lab directory. To use another completed WHITED mirror location:

```powershell
.\.venv_compare\Scripts\python.exe public_comparison\compare.py --whited D:\datasets\WHITED\mirror
```

The supplied downloader obtains only the exact 89 pinned kettle files (about
21.4 MB). It verifies their source-manifest hashes and writes `.download.json`
receipts. The analysis requires all pinned sources and verifies their hashes
again before decoding. Existing completed files can be reused without download.

`features.py` implements an exploratory 4 kHz extractor with a declared 200 ms
analysis window. This window and peak-amplitude convention have not been
confirmed against the local firmware. The source README has an apparent channel
reversal: this analysis explicitly infers channel 0 as voltage and channel 1 as
current from the recorded baseline and switching behavior. Every recording is
checked against that interpretation and any quality flags are retained. Details
and limitations are in the report.

Outputs in `reports/` include:

- `REPORT.md`: findings, limitations, methods and source links.
- `local_features.csv`: all 100 local rows, with derived comparison columns and
  the four pre-existing review flags preserved.
- `whited_features.csv`: one row per verified public recording, including hashes,
  channel checks, measured frequency and quality flags.
- `whited_instance_medians.csv`: grouped summaries; repeated starts are not
  treated as independent appliances.
- `comparison.json`: provenance, package versions, all-row and sensitivity
  summaries, and any exclusions/failures.
- PNG figures and an SVG copy of the main feature comparison.
- `local_session_summary.csv` and `distribution_summary.csv`: direction/session
  medians and descriptive ranges, including all rows and the flag sensitivity view.
- `nearest_group_comparison.csv`: all eight comparison measures against one
  consistently chosen public reference group.
- `window_sensitivity.csv` and its summary: 20/200 ms windows in seconds 1–2/3–4,
  using the same recordings; these are not additional independent examples.
- `verification.json` and `test_results.txt`: actual verification results.

The focused tests cover known analytical harmonics, non-nominal frequency,
anti-alias filtering, invalid inputs, FLAC scaling, channel-order checks and
corrupt downloads, as well as invalid analysis windows and download path checks.
Synthetic fixtures test software math only. The existing
39 lab tests remain independently runnable without these new dependencies.
