# Public datasets available locally — 2026-09-07

Downloaded and integrity-checked **2,590,483,881 bytes** (about 2.59 GB), excluding
small provenance receipts. Data lives at `C:/Users/User/datasets`, outside the
Git checkout. Raw waveform archives have not been added to Git history.

| Dataset | Location relative to repository root | Available contents | Integrity check |
| --- | --- | --- | --- |
| WHITED pinned kettle subset | `../datasets/WHITED/mirror/` | 89 FLAC recordings, 9 filename-derived groups; 21,404,692 bytes | All sizes and SHA-256 values match the existing source manifest |
| PLAID 2018 v2 submetered | `../datasets/PLAID/v2/submetered.zip` | 1,876 CSV recordings; 708,127,302 bytes | Publisher MD5, local SHA-256 and all ZIP member CRCs checked |
| PLAID 2018 v2 aggregated | `../datasets/PLAID/v2/aggregated.zip` | 576 CSV recordings; 1,859,771,721 bytes | Publisher MD5, local SHA-256 and all ZIP member CRCs checked |
| PLAID metadata | `../datasets/PLAID/v2/metadata_*.json` | Individual and aggregate metadata; 1,180,166 bytes combined | Publisher MD5, SHA-256 and JSON parsing checked |

The submetered metadata lists 16 appliance types, including ten `Water kettle`
recordings. Counts refer to recordings, not distinct appliances or independent
sessions. Archives are verified and retained compressed; their CSVs can be read
directly from the ZIP or extracted into a separate derived workspace later.

## Purpose and limits

- WHITED supports reproduction of the existing kettle comparison. All eight
  primary feature values were recomputed for all 89 files, agreeing with the
  saved table to a maximum absolute difference of `4.62e-14`.
- PLAID submetered provides additional labeled appliances and kettle recordings
  for reader/feature development. Aggregated recordings support later mixed-load
  work after metadata and event-label timing are audited.
- PLAID integrity checking is complete; its signal calibration, channel order,
  units and features have not yet been validated by this project. Keep US supply
  conditions and 30 kHz sampling separate from the sketch's hard-coded 50 Hz and
  4 kHz assumptions. Do not feed public waveforms directly to that sketch.
- Public recordings do not replace raw samples from the local ESP32 when
  diagnosing ADC timing, calibration or analog distortion.

## Reproduce downloads

From the repository root, using Python 3.11+:

```powershell
python kettle_validation_lab\public_comparison\download_sources.py --destination ..\datasets\WHITED\mirror
python scripts\download_plaid.py
```

The PLAID script uses the version-2 article API, checks pinned publisher MD5/size,
retains interrupted `.part` files for resuming, checks every ZIP member's CRC,
and writes a `.download.json` receipt per completed file. Existing complete
files are verified instead of downloaded again. The raw article metadata and
combined receipts are stored next to the files.

Portable inventory: [public_data_download_manifest.json](public_data_download_manifest.json).
WHITED per-file provenance is in
[source_manifest.json](../kettle_validation_lab/public_comparison/source_manifest.json).
Downloading does not regenerate or alter the original local kettle CSV.

## Sources and further datasets

- PLAID's [version-2 article metadata](https://api.figshare.com/v2/articles/10084619/versions/2)
  identifies the downloaded files and CC BY 4.0 license. Preserve attribution
  when using the dataset. The alternative 3 GB HDF5 representation was omitted
  because the CSV archives already provide the selected data.
- WHITED uses the exact mirror revision pinned in the existing project. Its
  inferred channel mapping and licensing/calibration limits remain documented
  in the comparison report; downloading does not resolve them.
- [COOLL](https://coolldataset.github.io/) is a useful future controlled-switching
  source, but its official page requires a form and an emailed access password.
  No form was submitted, and its waveform data was not downloaded.
- UK-DALE is deferred to a later household-level study. Its coarse appliance
  readings do not resolve the present event-feature mismatch. No duplicate or
  unrelated large archives are required for the current comparison.
