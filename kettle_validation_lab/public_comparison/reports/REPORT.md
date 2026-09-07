# Kettle comparison report: local event data versus WHITED

Compared **100 local event summaries** with **89 completed WHITED kettle recordings**
in **9 filename-derived device/location/kit groups**. This is an exploratory comparison,
not a calibration pass/fail test or trained appliance classifier.

## Main findings

- Local unflagged loaded-current median: **4.467 A** (units assumed from the project).
- The nearest public group by RMS alone is **WKF-818B_r9_MK2**, with median **4.539 A**.
  Its crest-factor median is **1.4148**, versus local **1.3638**.
  Being nearest in current does not establish a matching appliance or correct calibration.
- Local unflagged partial-THD median is **2.942%**;
  the median of the public device-group medians is **1.375%**.
- The four existing review events remain visible below. None was deleted from the local dataset.
- **A definitive match is not established.** Different kettles, sensors, waveform windows and
  peak/harmonic implementations can produce these differences. Local raw waveforms and firmware
  definitions are needed to separate hardware effects from appliance differences.

## Summary medians

Harmonic ratios and partial THD below are fractions, not percentages.
Public medians weight each device group equally. Local ON/OFF rows remain separate.

| Group | loaded_rms_a | crest_factor | h3_ratio | h5_ratio | h7_ratio | partial_thd |
| --- | --- | --- | --- | --- | --- | --- |
| local_ON_all | 4.4838 | 1.3644 | 0.021485 | 0.017244 | 0.008006 | 0.028483 |
| local_OFF_all | 4.4377 | 1.3632 | 0.023345 | 0.018025 | 0.0086905 | 0.03079 |
| local_OFF_without_four_preexisting_flags | 4.4404 | 1.3626 | 0.023029 | 0.017949 | 0.00862 | 0.030646 |
| WHITED_equal_weight_instance_medians | 8.4371 | 1.392 | 0.0055596 | 0.0068305 | 0.0085252 | 0.013751 |

## Per-public-kettle medians

| instance | recordings | loaded_rms_a | crest_factor | partial_thd |
| --- | --- | --- | --- | --- |
| 1800W_r1_MK2 | 10 | 7.4468 | 1.3973 | 0.010039 |
| 2000W_r2_MK2 | 10 | 8.2393 | 1.3878 | 0.013339 |
| AlaskaWK2209N_r3_MK2 | 10 | 9.0311 | 1.3772 | 0.015849 |
| ClatronicWK3462_r7_MK1 | 10 | 3.6231 | 1.4042 | 0.031756 |
| Clatronic_r3_MK2 | 9 | 9.4081 | 1.3768 | 0.028357 |
| IdeenWelt_r1_MK2 | 10 | 8.4371 | 1.3862 | 0.015102 |
| TCM_r6_MK1 | 10 | 11.914 | 1.392 | 0.013751 |
| WIK9501_r9_MK2 | 10 | 8.5255 | 1.4233 | 0.010086 |
| WKF-818B_r9_MK2 | 10 | 4.5389 | 1.4148 | 0.0093437 |

## Existing local review events (all OFF)

| global_event | type | loaded_rms_a | crest_factor | partial_thd |
| --- | --- | --- | --- | --- |
| 6 | OFF | 0.97007 | 5.8197 | 0.25803 |
| 22 | OFF | 3.5218 | 1.7139 | 0.033504 |
| 26 | OFF | 0.08288 | 2.3603 | 0.43963 |
| 36 | OFF | 0.03533 | 2.3218 | 0.42766 |

These flags were established before inspecting the public dataset. The unflagged sensitivity
view contains 96 rows; all 100 rows are retained in `local_features.csv` and all-row
summaries remain in `comparison.json`. No new measurement is automatically rejected because
it differs from WHITED. No statistical significance, accuracy or matching percentage is claimed.

## Channel-order discrepancy and calibration limits

The mirror README calls the left channel current and right channel voltage. The downloaded
kettle signals contradict that description: channel 0 is already present during the first
60 ms, while channel 1 rises with the appliance. Applying the retained kit factors to channel
0 as voltage gives 220.3–229.4 V RMS.
This report **infers channel 0 = voltage and channel 1 = current** and stores per-file baseline
ratios for inspection. This is not an independently confirmed correction to the original dataset.
Absolute ampere values therefore remain provisional. Scale-invariant ratios still depend on
having identified the current channel correctly and on sensor frequency response.

Factor provenance: the mirror's `_readme.txt` gives MK1 current factor 61.4835 and MK2 60.200
for normalized floating-point FLAC samples (with voltage factors 1033.64 and 861.15).
No local calibration coefficient was fitted to force the datasets to agree.
Filename region r9 is not explained in that legacy readme; country is not invented.

## Reproducible method

1. Validate the unchanged local fixture and retain its SHA-256: `6af2b857b1ed763a018a52bd51be68c9656c4207a295f630874e00792bf60cee`.
2. Use only complete WHITED `.flac` files with download receipts; recheck SHA-256 before reading.
3. Read stereo float samples; use kit-specific scaling and the explicit channel interpretation above.
4. Apply SciPy polyphase anti-alias filtering and resample 44.1 kHz to 4 kHz (40/441).
5. Estimate mains frequency from the voltage waveform in recording seconds 1–2.
   Observed range: 49.9497–50.2665 Hz.
6. Divide current seconds 1–2 into five 200 ms windows. Fit DC plus sine/cosine terms at the
   measured fundamental and harmonics 3, 5 and 7. Remove fitted DC for RMS/absolute-peak features.
   Store the median of the five feature values as one row per recording; do not treat windows
   as independent examples. `h1_peak_a` uses peak-amplitude normalization.
7. Define partial THD as `sqrt(h3_ratio**2 + h5_ratio**2 + h7_ratio**2)` to correspond to the
   stored local formula; this is not full-spectrum THD.
8. Map local loaded RMS to `after_rms` for ON and `before_rms` for OFF. Local `h1` is shown as
   a candidate peak-amplitude equivalent only; its normalization is not confirmed.
9. Report all local rows, direction-specific rows, and the pre-existing review-flag sensitivity
   view. Show per-public-device results instead of treating repeated starts as independent units.

The 200 ms public analysis window is a declared exploratory choice, **not the unprovided ESP32
feature window**. The detector's 20 ms RMS window does not specify how the CSV's harmonics and
peaks were calculated. The fixed 1–2 s region is checked for load stability, but is not an
independent event label. Public ON-state steady signatures can be compared with local pre-OFF
steady summaries; that does not create public OFF transitions or validate OFF event detection.
Startup peak, startup duration, startup ratio and event delta matching are deliberately not
asserted without common onset/window definitions. No local waveform has been reconstructed.

## Coverage and exclusions

- Public extraction failures: 0; public files with quality flags: 0.
- Files without completed receipts: 0.
- PLAID/HIFDA/BLUED waveform archives were still partial when this analysis began and are not
  analyzed here. WHITED is a mirror whose inventory differs from the official v1.1 count.
- Exact paths, hashes, package versions, individual features, quality flags and summaries are
  saved alongside this report in CSV/JSON. Digital full-scale checks cannot rule out analog clipping.

## Figures

![Feature comparison](feature_comparison.png)

![Comparison by public kettle](by_kettle_instance.png)

## Sources

- [WHITED official source](https://www.cs.cit.tum.de/dis/resources/whited/).
- [Pinned mirror README](https://huggingface.co/datasets/maduschek/WHITED/blob/4dd655880a58f74443fb2ecb0e7b60fe3d54b882/README.md).
- [Pinned legacy scaling notes](https://huggingface.co/datasets/maduschek/WHITED/blob/4dd655880a58f74443fb2ecb0e7b60fe3d54b882/_readme.txt).
- [SciPy resample_poly](https://docs.scipy.org/doc/scipy/reference/generated/scipy.signal.resample_poly.html).

## Next inputs

Obtain the local kettle's rated wattage, raw calibrated current around ON/OFF events, the
firmware feature code and calibration metadata. Recalculate both datasets with one shared
extractor before deciding whether measured differences indicate a hardware problem.

## Reviewer guide: evidence and decisions

Assessment snapshot: 2026-09-07. The report is complete for the **available WHITED kettle
subset**, not a comparison of every requested public dataset. Its result remains preliminary
because measurement equivalence is unresolved. Read the main findings, the decision table,
the same-reference feature table and the flagged-event plot before deciding what to collect next.

| Question | Answer supported by this report | What it does not establish |
| --- | --- | --- |
| Are the files internally consistent? | Local validator passes; 89 public files pass SHA-256 and exploratory input checks | Sensor accuracy or true label correctness |
| Does current magnitude resemble a public kettle? | Yes, the WKF-818B group is nearest by median loaded RMS | Same kettle, same wattage, or calibrated agreement |
| Do all waveform features agree? | No: the displayed crest-factor and harmonic summaries differ | Which sensor, extraction rule or appliance caused the difference |
| Are there problematic local records? | Four pre-existing OFF review flags remain clear in the tables and plots | Their cause; no source waveform exists to diagnose it |
| Can this identify appliances? | This is a descriptive kettle-only comparison | Multiclass accuracy, identification of unknown appliances or an identification model |
| Does this validate ON/OFF detection? | No public event timing metric is calculated | Missed events, false alarms, duplicate detections or latency |
| Can it be deployed on the ESP32? | No deployed classifier was produced | Firmware parity, inference timing or memory usage |

## Coverage of all 13 local electrical fields

The CSV contains 19 columns: 13 electrical fields, an ON/OFF direction, and five metadata/label
columns. Metadata identifies sessions and records; it is not evidence of an electrical match.
Eight derived comparison measures are reported; loaded RMS conditionally maps two source fields.
Fields marked "not matched" have not been silently filled with zero or fabricated values.

| Local field | Meaning / comparison | Status |
| --- | --- | --- |
| before_rms | Pre-event RMS; used as loaded RMS for local OFF | Steady-load comparison only; no paired public OFF baseline |
| after_rms | Post-event RMS; used as loaded RMS for local ON | Provisional comparison with public seconds 1–2 |
| delta_rms | after_rms minus before_rms | Not matched: equivalent event windows/labels unavailable |
| startup_peak | Peak during startup | Not matched: local peak convention and startup window unknown |
| startup_ratio | Startup peak / relevant RMS | Not matched: depends on the missing startup definition |
| startup_duration_ms | Duration assigned to startup | Not matched: local values are 0 or 20 ms; resolution semantics unknown |
| steady_peak | Steady-state peak | Provisional: public absolute peak after fitted DC removal |
| crest_factor | Steady peak / steady RMS | Provisional shape comparison; sign/DC/window conventions may differ |
| h1 | Fundamental magnitude | Tentative peak-amplitude interpretation; normalization not confirmed |
| h3_ratio | Third harmonic / fundamental | Provisional comparison at measured public mains frequency |
| h5_ratio | Fifth harmonic / fundamental | Same limitation |
| h7_ratio | Seventh harmonic / fundamental | Same limitation |
| thd | Square root of sum of three stored harmonic-ratio squares | Partial THD only, not full-spectrum THD |

## Same-reference comparison across all reported features

The reference here is always **WKF-818B_r9_MK2** (10 recordings), chosen solely for
its nearest RMS median. Selection was made after viewing the data, so it is an exploratory
example and not an independently selected validation device. Local values summarize the
96 unflagged events (50 ON and 46 OFF); the all-100 view remains available below.

The signed percentage difference is `100 * (local median - reference median) / reference median`.
It is a difference between descriptive medians, **not a matching percentage, error against a
calibrated standard, accuracy, tolerance test, or probability**. Ratios/THD in this table are fractions.

| Feature | Local median (96) | Nearest RMS group median (10) | Local minus reference | Difference / reference (%) |
| --- | --- | --- | --- | --- |
| loaded_rms_a | 4.46714 | 4.53888 | -0.0717376 | -1.58052 |
| steady_peak_a | 6.09249 | 6.42586 | -0.333368 | -5.1879 |
| crest_factor | 1.36378 | 1.41479 | -0.0510129 | -3.60568 |
| h1_peak_a | 6.29048 | 6.41862 | -0.128148 | -1.99651 |
| h3_ratio | 0.0224135 | 0.00742504 | 0.0149885 | 201.864 |
| h5_ratio | 0.0175605 | 0.00373319 | 0.0138273 | 370.388 |
| h7_ratio | 0.008222 | 0.00406535 | 0.00415665 | 102.246 |
| partial_thd | 0.029422 | 0.00934373 | 0.0200783 | 214.885 |

## Distribution ranges and flag sensitivity

P05/P95 are empirical percentiles, not confidence intervals or acceptance limits. Repeated
starts within a filename group are correlated, and local records come from only five sessions.
No inferential significance test or independent-device generalization claim is made.

| Group | Feature | N | Median | P05 | P95 | Min | Max |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Local all 100 | loaded_rms_a | 100 | 4.46645 | 4.39548 | 4.55419 | 0.03533 | 4.60488 |
| Local all 100 | steady_peak_a | 100 | 6.08893 | 5.99651 | 6.19102 | 0.08202 | 6.28304 |
| Local all 100 | crest_factor | 100 | 1.36394 | 1.35772 | 1.37526 | 1.35439 | 5.8197 |
| Local all 100 | h1_peak_a | 100 | 6.289 | 6.18846 | 6.41871 | 0.003085 | 6.50763 |
| Local all 100 | h3_ratio | 100 | 0.0225705 | 0.0178987 | 0.030331 | 0.016038 | 0.364789 |
| Local all 100 | h5_ratio | 100 | 0.0176165 | 0.0148782 | 0.02066 | 0.011486 | 0.225957 |
| Local all 100 | h7_ratio | 100 | 0.0083165 | 0.0056713 | 0.0118332 | 0.003026 | 0.129764 |
| Local all 100 | partial_thd | 100 | 0.029764 | 0.0262159 | 0.0360612 | 0.019957 | 0.43963 |
| Local unflagged 96 | loaded_rms_a | 96 | 4.46714 | 4.41745 | 4.55566 | 4.36949 | 4.60488 |
| Local unflagged 96 | steady_peak_a | 96 | 6.09249 | 6.02198 | 6.19524 | 5.99639 | 6.28304 |
| Local unflagged 96 | crest_factor | 96 | 1.36378 | 1.35769 | 1.37182 | 1.35439 | 1.37742 |
| Local unflagged 96 | h1_peak_a | 96 | 6.29048 | 6.21009 | 6.4209 | 6.17171 | 6.50763 |
| Local unflagged 96 | h3_ratio | 96 | 0.0224135 | 0.0178172 | 0.0286448 | 0.016038 | 0.030738 |
| Local unflagged 96 | h5_ratio | 96 | 0.0175605 | 0.014655 | 0.0200535 | 0.011486 | 0.022078 |
| Local unflagged 96 | h7_ratio | 96 | 0.008222 | 0.0056285 | 0.0113863 | 0.003026 | 0.012691 |
| Local unflagged 96 | partial_thd | 96 | 0.029422 | 0.0261795 | 0.034344 | 0.019957 | 0.036503 |
| WHITED all 89 | loaded_rms_a | 89 | 8.43533 | 3.62294 | 11.9152 | 3.61968 | 12.0736 |
| WHITED all 89 | steady_peak_a | 89 | 11.6904 | 5.08826 | 16.5914 | 5.08322 | 16.8158 |
| WHITED all 89 | crest_factor | 89 | 1.39208 | 1.37666 | 1.42335 | 1.37513 | 1.42726 |
| WHITED all 89 | h1_peak_a | 89 | 11.9251 | 5.12002 | 16.8477 | 5.11538 | 17.0758 |
| WHITED all 89 | h3_ratio | 89 | 0.0055656 | 0.00352022 | 0.00870122 | 0.00325314 | 0.00890435 |
| WHITED all 89 | h5_ratio | 89 | 0.00676363 | 0.00126765 | 0.0270338 | 0.00120258 | 0.02777 |
| WHITED all 89 | h7_ratio | 89 | 0.00850553 | 0.00406047 | 0.0161538 | 0.00364676 | 0.0171772 |
| WHITED all 89 | partial_thd | 89 | 0.0137102 | 0.0092301 | 0.0317771 | 0.0086785 | 0.0327639 |
| WHITED 9 group medians | loaded_rms_a | 9 | 8.43711 | 3.98944 | 10.9119 | 3.62314 | 11.9144 |
| WHITED 9 group medians | steady_peak_a | 9 | 11.6916 | 5.6234 | 15.137 | 5.08843 | 16.5896 |
| WHITED 9 group medians | crest_factor | 9 | 1.39201 | 1.37693 | 1.4199 | 1.37677 | 1.4233 |
| WHITED 9 group medians | h1_peak_a | 9 | 11.9294 | 5.6397 | 15.4286 | 5.12041 | 16.8466 |
| WHITED 9 group medians | h3_ratio | 9 | 0.00555962 | 0.00382919 | 0.00843838 | 0.00376779 | 0.00868793 |
| WHITED 9 group medians | h5_ratio | 9 | 0.0068305 | 0.00180568 | 0.0263078 | 0.00128726 | 0.0270297 |
| WHITED 9 group medians | h7_ratio | 9 | 0.00852516 | 0.00457128 | 0.0144651 | 0.00406535 | 0.0161306 |
| WHITED 9 group medians | partial_thd | 9 | 0.0137513 | 0.00962185 | 0.0303963 | 0.00934373 | 0.0317556 |

The four review IDs were identified before the public comparison, so the 96-row view is a
declared sensitivity analysis rather than a selection made to improve public agreement.

## Local results by session and event direction

Session meanings: 1 normal switching; 2 pre-switched-on connection and switch-off;
3 plug/unplug; 4 kettle-switch operation; 5 automatic trip after boiling. These are
collection conditions, not five independent kettles. No serial number/physical instance
identifier was supplied for the local kettle.

| Session | Direction | N | Flagged | All RMS median (A) | Unflagged RMS median (A) | Unflagged CF median | Unflagged partial THD (%) |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | OFF | 10 | 1 | 4.49516 | 4.49807 | 1.36412 | 2.78 |
| 1 | ON | 10 | 0 | 4.54747 | 4.54747 | 1.36415 | 2.7311 |
| 2 | OFF | 10 | 3 | 4.44828 | 4.44959 | 1.35901 | 2.982 |
| 2 | ON | 10 | 0 | 4.47964 | 4.47964 | 1.3621 | 2.8117 |
| 3 | OFF | 10 | 0 | 4.4342 | 4.4342 | 1.36318 | 3.0561 |
| 3 | ON | 10 | 0 | 4.47441 | 4.47441 | 1.36281 | 3.00905 |
| 4 | OFF | 10 | 0 | 4.4287 | 4.4287 | 1.36197 | 3.0728 |
| 4 | ON | 10 | 0 | 4.47258 | 4.47258 | 1.36495 | 2.80965 |
| 5 | OFF | 10 | 0 | 4.42943 | 4.42943 | 1.36483 | 3.22345 |
| 5 | ON | 10 | 0 | 4.4991 | 4.4991 | 1.36582 | 3.2544 |

![Local session summaries](local_sessions.png)

## What another reviewer should investigate in each flagged event

| Event | Observation | Plausible explanations, not diagnoses | Evidence needed |
| --- | --- | --- | --- |
| 6 | Loaded RMS 0.97007 A; crest 5.81970; partial THD 25.803% | Window includes only part of a switch-off; transient/noise dominates; inconsistent peak and RMS windows | Signed pre/post waveform and firmware window indices |
| 22 | Loaded RMS 3.52184 A; crest 1.71394; smaller current than normal full-load events | Partial transition, window placement, or operating/measurement change | Independent switching log, reference current and waveform |
| 26 | Loaded RMS 0.08288 A; partial THD 43.963% | Near-zero fundamental makes ratios noise-sensitive; delayed or repeated OFF record | Noise-floor capture, fundamental denominator and independent event label |
| 36 | Loaded RMS 0.03533 A; partial THD 42.766% | Same near-zero/denominator concern; event sequencing needs review | Same checks plus preceding event history |

Do not delete these rows or declare them bad sensors based on this table. THD is fractional
in the CSV: 0.43963 is 43.963%, not 0.43963%.

![Every local record, including the four flags](flagged_events.png)

## Analysis-window sensitivity

The same 89 public recordings were reprocessed with 20 ms and 200 ms feature windows, in
seconds 1–2 and 3–4. These are four views of the same recordings, not 356 independent
measurements. All use the same 4 kHz resampling, channel inference and kit factors. Frequency
is estimated separately for the selected one-second region. Reported public summary statistics
exclude rows flagged by the same exploratory signal checks; counts are shown explicitly.

| Configuration | Recordings | Quality flagged | Group median crest factor | Group median partial THD (%) | Nearest group RMS (A) | Nearest group crest factor |
| --- | --- | --- | --- | --- | --- | --- |
| 1-2s / 200ms (primary) | 89 | 0 | 1.39201 | 1.37513 | 4.53888 | 1.41479 |
| 1-2s / 20ms | 89 | 0 | 1.39117 | 1.37418 | 4.53847 | 1.41418 |
| 3-4s / 200ms | 89 | 0 | 1.39177 | 1.37372 | 4.53022 | 1.41521 |
| 3-4s / 20ms | 89 | 0 | 1.39122 | 1.37334 | 4.53026 | 1.41481 |

Across these configurations, the public group-median crest factor remains
1.3912–1.3920
and partial THD remains 1.373%–1.375%.
These tested window changes do not close the median gaps relative to local unflagged
crest factor 1.3638 and partial THD 2.942%.

This tests sensitivity to two plausible window lengths and two steady-state positions. It
does not discover the actual firmware algorithm, test every windowing convention, establish
an ON/OFF detector, or reproduce a local waveform. `window_sensitivity.csv` preserves all
per-record/per-configuration features and any flags for audit.

## Channel and signal audit evidence

The pre-event audit interval is the first 60 ms; the main steady interval is seconds 1–2.
RMS ratios below are unscaled channel values, so the scale factors do not cause the contrast.

| Check | Minimum | Median | Maximum |
| --- | --- | --- | --- |
| channel0_pre_to_steady_rms | 1.00542 | 1.01952 | 1.03924 |
| channel1_pre_to_steady_rms | 0.000459483 | 0.00118075 | 0.0186696 |
| voltage_rms_v | 220.269 | 224.038 | 229.355 |
| mains_frequency_hz | 49.9497 | 50.0158 | 50.2665 |
| steady_rms_cv | 5.22116e-05 | 0.000483608 | 0.00240166 |

Guards: channel 0 pre/steady RMS between 0.8 and 1.2; channel 1 pre/steady RMS below 0.2;
scaled voltage 180–270 V; no source sample at digital full scale; steady-window RMS coefficient
of variation at most 5%. These are declared screening choices, not independently certified
calibration tolerances. No main-analysis recording failed them. They support the stated channel
inference but cannot prove it against original acquisition wiring. The source card contradicts
the inference; that conflict must stay visible when presenting the report to others.

## Measurement-equivalence checklist for the hardware teammate

| Required information | Current status | Why it changes the conclusion |
| --- | --- | --- |
| Kettle make/model, rated voltage and wattage | Not supplied | Different resistances and ratings explain RMS differences |
| Exact ESP32 module and ADC/conditioning schematic | Not confirmed in repository | Establishes actual acquisition path |
| Calibration equation, DC-bias procedure and trusted-meter comparison | Not supplied | Needed to judge ampere agreement |
| Actual sample rate and missed-sample/jitter logs | 4 kHz is planned, not measured here | Timing errors affect harmonic extraction |
| Firmware feature source and exact pre/post/startup/steady windows | Not supplied | Needed for peak, RMS and startup equivalence |
| FFT/DFT normalization, harmonic indexing and mains-frequency tracking | Not supplied | Needed for h1 and ratio equivalence |
| Signed raw current and independent ON/OFF timestamps | Not supplied | Needed to diagnose flags and evaluate event detection |
| Local noise floor, clipping checks and sensor frequency response | Not supplied | Needed to interpret small harmonics and near-zero events |

Recommended sequence: confirm the acquisition metadata; capture signed current with an
independent switching log; compute the local CSV fields again from those waveforms; apply the
same extractor to both sources; predeclare tolerances from reference-meter/sensor uncertainty;
then assess agreement on recordings not used to select thresholds. Keep a separate local test
set for any later classifier. No tolerance is invented from whichever dataset looks closest.

## Reproduction from a fresh checkout

All figures and numerical tables are in this repository; no download is needed to review them.
To reproduce the waveform analysis, download only the exact 89 kettle files (21,404,692 bytes,
about 21.4 MB), not the full WHITED mirror. The immutable mirror revision, source URLs, sizes
and SHA-256 values are in [source_manifest.json](../source_manifest.json).

From the repository root in PowerShell (Python 3.13 was used):

```powershell
cd kettle_validation_lab
python -m venv .venv_compare
.\.venv_compare\Scripts\python.exe -m pip install -r public_comparison\requirements.txt
.\.venv_compare\Scripts\python.exe public_comparison\download_sources.py --destination ..\..\datasets\WHITED\mirror
.\.venv_compare\Scripts\python.exe public_comparison\verify.py
.\.venv_compare\Scripts\python.exe public_comparison\compare.py
```

For macOS/Linux use `python3` for environment creation and `.venv_compare/bin/python` for
subsequent commands, with forward slashes. The downloader verifies the pinned hashes before
writing completion receipts, and the extractor verifies them again. Partial or corrupt files
are not used. Public waveform archives are not committed to GitHub.

The synthetic tests verify mathematical/reader behavior, not hardware accuracy. Test results
are recorded in [verification.json](verification.json) and the accompanying test log. Individual
feature rows are in [local_features.csv](local_features.csv) and [whited_features.csv](whited_features.csv).
The machine-readable provenance is in [comparison.json](comparison.json); session, range,
nearest-reference and window-sensitivity tables are also saved as CSV files beside this report.
