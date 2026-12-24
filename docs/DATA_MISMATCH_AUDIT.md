# Data mismatch audit — 2026-09-07

**Update:** the recording source was saved after this initial review. It is now
31,368 bytes and has been inspected. The WHITED recordings have also been
downloaded and their feature results reproduced. See the superseding
[firmware findings](FIRMWARE_RECORDING_REVIEW.md) and
[download status](PUBLIC_DATA_DOWNLOADS.md). The initial observations below are
retained as history, not the current firmware/data availability status.

## Status

The workspace was fast-forwarded from `900f226` to GitHub `main` at `f5ba50d`.
The incoming changes contain the reproducible WHITED comparison and reports.
The local untracked `archive/currentespcode/code` file was preserved, but it is **0 bytes**.
No recording firmware is tracked in the fetched branch. Consequently, this
review cannot yet identify a recording-code defect or establish that the code
produced the supplied dataset.

This is an independent review of the checked-in feature tables and extractor,
not a rerun of the 89 public waveform recordings. Those waveform files are not
present at the configured local download path. The existing lab's 39 tests were
rerun successfully; the new public comparison suite was not rerun in this audit.

## Rechecked numerical evidence

Medians below were recalculated directly from `local_features.csv` and
`whited_features.csv`. Local values use the declared sensitivity subset of 96
events, excluding four pre-existing flags for this table only. All original
records remain intact. Public reference: `WKF-818B_r9_MK2`, ten recordings,
selected by nearest loaded-current median rather than known appliance identity.

| Measure | Local median | Public reference median | Interpretation |
| --- | --- | --- | --- |
| Loaded RMS | 4.46714 A | 4.53888 A | Local is 1.58% lower; not a calibration error estimate |
| Steady peak | 6.09249 A | 6.42586 A | Local is 5.19% lower |
| Crest factor | 1.36378 | 1.41479 | Local is 3.61% lower |
| Fundamental, candidate peak units | 6.29048 A | 6.41862 A | Normalization still requires firmware confirmation |
| Third-harmonic ratio | 0.0224135 | 0.00742504 | Local is about 3.02 times this reference |
| Fifth-harmonic ratio | 0.0175605 | 0.00373319 | Local is about 4.70 times this reference |
| Seventh-harmonic ratio | 0.008222 | 0.00406535 | Local is about 2.02 times this reference |
| Partial THD | 2.9422% | 0.9344% | Local is about 3.15 times this reference |

The public groups themselves differ: group-median current spans roughly
3.623–11.914 A and partial THD spans roughly 0.934–3.176%. The local THD lies
inside that public group range. Comparing only against the nearest-current
kettle does not establish how this particular local kettle should behave.

## What this says about possible causes

**A single multiplicative calibration factor cannot explain all the differences.**
For a consistently processed waveform, multiplying every current sample by the
same nonzero factor scales RMS, peak and harmonic amplitudes equally. It leaves
peak/RMS, harmonic/fundamental ratios and partial THD unchanged. The observed
shape-ratio differences therefore require something beyond uniform gain alone.
This does not rule out calibration errors combined with another effect.

Plausible causes remain different actual appliance/supply waveforms, analog
frequency response or distortion, clipping, DC removal, inconsistent peak/RMS
windows, sample timing and harmonic extraction. The summaries do not distinguish
these possibilities. Lower crest factor by itself does not prove clipping.

The local median of `h1 / (sqrt(2) * loaded_rms)` is about **0.9991** in the 96-row
view. That is consistent with a candidate peak-normalized fundamental for a
largely sinusoidal load, but is not proof of the firmware's normalization or
calibration. It does not suggest an obvious whole-dataset sqrt(2) conversion
mistake by itself.

## Comparison implementation reviewed

`public_comparison/features.py` explicitly resamples to 4 kHz with an anti-alias
filter, estimates mains frequency, fits DC plus sine/cosine components at H1,
H3, H5 and H7, and calculates RMS and absolute peak from the same DC-adjusted
window. Its main configuration summarizes five 200 ms windows in seconds 1–2.
This is an exploratory extractor, not evidence of equivalence with the missing
ESP32 extractor.

The existing report's alternate 20/200 ms and early/late public windows change
the reported public medians only slightly. That reduces support for those
specific public-window choices being the entire explanation; it does not test
the unknown local windowing or FFT algorithm.

The public current-channel interpretation remains an explicitly documented
inference that contradicts the mirror description. Its scaling is not a trusted
reference calibration for the local device. The official WHITED page also
documents version changes, reinforcing the need to use the pinned sources:
[WHITED project](https://www.cs.cit.tum.de/dis/resources/whited/).

## Firmware checks once source is saved

1. Confirm the source version actually generated these 100 records; obtain its
   board/module, libraries, ADC reference, gain and calibration assumptions.
2. Trace ADC decoding, signed-current conversion and bias removal. Check whether
   offsets or gains are applied differently to RMS, peak and harmonics.
3. Inspect measured versus assumed sample timing, buffering and serial logging;
   check for dropped samples and unreported acquisition gaps.
4. Trace pre-event, post-event, startup and steady buffer indices, especially
   OFF handling and any copying/overwriting of pre-event samples.
5. Check whether peak and RMS use the same samples and DC convention, whether
   peak means absolute peak, and whether rolling values include transition data.
6. Inspect fundamental tracking, FFT/DFT frequency/bin selection, window
   normalization and harmonic denominators. Suppress or flag ratios when the
   fundamental is too small to support them.
7. Explain why recorded startup durations have only 0/20 ms values, and review
   debounce/lockout/event sequencing for records 6, 22, 26 and 36.
8. Replay known synthetic signals through the actual feature implementation,
   then calculate both extractors on the same real calibrated waveform.

A specific defect should be demonstrated with code and a reproducing input
before changing measurements or final firmware. The next required input is the
nonempty recording source in `archive/currentespcode/code` (or its actual sketch/project
files), followed by a local raw capture and hardware/calibration metadata.
