# Recording firmware review — 2026-09-07

Updated 2026-09-08: the user corrected the board to **ESP32-C3 SuperMini**.
The previous WROOM-specific pin-conflict finding is withdrawn. Additional
H3-specific float32, ADC-quantization and timing tests are documented in
[the third-harmonic review](THIRD_HARMONIC_REVIEW.md).

## Conclusion

The supplied sketch has acquisition and portability concerns that need attention,
and its feature definitions differ from the public extractor. **The available
evidence does not prove that a recording-code defect caused the local/public
feature gap.** Different physical kettles and measurement chains remain plausible.

Reviewed source: `archive/currentespcode/code`, 31,368 bytes, SHA-256
`dc924328e477e20ec930fff15e5cfd00dd037e7103909fedad0c6c123352633c`.
The file became available after the first audit. It has not been modified or
flashed. Whether this exact revision produced the 100 CSV records remains to
be confirmed. The ADC library implementation and version are not supplied.

## Findings with source locations

### 1. Board correction: no WROOM-specific pin conflict

Lines 9–12 specify SCK=4, MISO=5, MOSI=6, CS=7. The corrected board is an
ESP32-C3 SuperMini, consistent with the sketch's stated chip family. GPIO6/7 are
general-purpose pins on the C3; the WROOM-specific flash-conflict warning from
the earlier board identification does not apply. GPIO12–17 are the C3 pins
normally associated with flash. This does not independently verify physical
wiring or the ADC library. No pin remapping is justified solely by the previous
WROOM warning. [Espressif C3 GPIO documentation](https://docs.espressif.com/projects/esp-idf/en/stable/esp32c3/api-reference/peripherals/gpio.html).

### 2. Sampling is not isolated from processing and logging

`loop()` (1493 onward) calls `processSample()` synchronously and advances
`lastSampleTime` by 250 us even when work ran late. Candidate messages, event
analysis and CSV printing run in this same call chain. If those operations
overrun a deadline, later reads are taken back-to-back to catch up; they cannot
recover the historical samples that should have been taken during the pause.

This is a real design limitation, with its actual frequency and impact still
unmeasured. Serial blocking depends on library buffering and output length;
this review does not assume every print causes a gap. Analysis/large batch
printing occurs after the current event buffer is complete, so it does not
retroactively alter that buffer, but can interrupt subsequent monitoring and
the rolling pre-event history. Candidate/confirmation logging occurs during
capture and deserves direct timing measurement.

The `measuredSampleRate` counter (1522) reports reads per approximate second,
not per-sample spacing, actual elapsed-time-normalized frequency, or losses.
An average near 4,000 does not establish uniformly spaced samples.

The isolated scheduler probe demonstrates the policy after an assumed 5 ms
pause and 10 us loop time: it produces 10 us catch-up intervals despite a
250 us target. These are illustrative assumptions, not measured board timings.

### 3. Harmonics are fixed to 50 Hz, with limited noise validity checks

`goertzelMagnitude()` uses the nominal 4 kHz sample rate. Calls at lines 995,
1002, 1009 and 1016 request exactly 50/150/250/350 Hz. The firmware neither
tracks mains frequency nor adjusts these frequencies from measured timing.
Public extraction fits a measured fundamental instead. Direct finite-window
Goertzel magnitudes can have leakage even when the queried frequency is adjusted,
unless windowing/projection is also addressed.

An ideal pure 50.2665 Hz sine in the sketch's 1,600-sample window produces about
0.4673% apparent partial THD under the fixed-50 calculation in double precision.
An ideal 60 Hz sine in that window nearly cancels at 50 Hz; the H1 guard then
leaves zero ratios/THD. Thus a zero THD result can mean an invalid fundamental
rather than a clean waveform. This fixed-50 design must not be applied unchanged
to PLAID's US recordings.

Ratios are allowed whenever H1 >0.001 A (1024), without checking baseline noise,
SNR, clipping or steady-state validity. That can produce misleading ratios in
very weak OFF windows, consistent with a possible mechanism for flagged events
26/36, but their cause is not proven without raw samples.

### 4. Feature windows differ, but peak/RMS windows are consistent here

Indices are zero-based half-open; durations assume genuinely uniform 4 kHz:

| Feature | ON window | OFF window |
| --- | --- | --- |
| Before RMS | [0,640), 160 ms | [0,640), 160 ms |
| After RMS | [2800,4000), 300 ms | [2800,4000), 300 ms |
| Steady peak and crest-factor RMS | [2800,4000), 300 ms | [0,640), 160 ms |
| Harmonics | [2400,4000), 400 ms | [0,640), 160 ms |
| Startup peak | [720,2800), 520 ms | Zero by convention |

Peak and the crest-factor denominator **do use the same window** in this source.
That particular suspected mismatch is not present. ON harmonics use a longer
window than ON RMS/peak, and all differ from the public median of five 200 ms
windows in seconds 1–2. A changing signal could therefore change cross-feature
relationships even though every stored arithmetic identity passes validation.

The nominal onset at index 720 is only an approximation based on the trigger
cycle. `calculateStartupDuration()` reports the first of three stable 80-sample
blocks, multiplied by a hard-coded 20 ms (491). This explains the discrete
startup-duration resolution; 0/20 ms alone is not proof of a detector defect.

### 5. Candidate confirmation and final feature validity are separate

The candidate is confirmed against its frozen baseline, but `analyseEvent()`
recomputes before/after RMS and stores the result without checking that the
final delta still exceeds the event threshold or matches the assigned direction.
There is also no steady-window quality flag. Thus a confirmed candidate is not
automatically a valid full-load feature example. The two near-zero recorded OFF
deltas are below the 0.25 A candidate threshold; this is not necessarily a
contradiction because the compared baselines/windows are different.

Strong cycles need not be consecutive: weak cycles increment a separate counter
without resetting `candidateStrongCycles`. Up to two weak cycles between strong
ones can survive. This is a behavior to document/test, not inherently wrong
unless consecutive confirmation is intended. The routine can reject even after
confirmation if the signal returns during the 800 ms post-capture interval, so
short pulses may disappear from stored events by design.

### 6. Calibration and diagnosis need better provenance

The sketch assumes VREF=3.3 V, applies 13.18 A/V and estimates one static ADC
midpoint at startup. A comment cites a clamp-meter correction, but no reference
log, ADC library version, per-window DC estimate, clipping counts or raw sample
export accompanies the CSV. A single linear calibration factor cannot explain
crest-factor/harmonic-ratio differences because it cancels from those ratios.
Drift, distortion and different real appliances remain untested explanations.

The `2/count` Goertzel normalization confirms that this source intends H1 as
peak amplitude. Its THD is the H3/H5/H7 root-sum-square divided by H1: partial
THD, not full-spectrum THD. Those conventions match the comparison's intended
mapping, conditional on this being the source revision used for the recordings.

## Checks actually completed

- Downloaded and SHA-256-verified all 89 pinned WHITED kettle recordings.
- Re-extracted the eight primary features for every recording; maximum absolute
  difference from the committed table was `4.62e-14`.
- Ran the eight public-comparison tests successfully; the original 39 lab tests
  passed in the preceding review.
- Compared fixed-50 Goertzel and the public frequency-fitted extractor on
  identical DC-adjusted 200 ms samples from all 89 recordings.
- Ran synthetic frequency and scheduler assertions. No embedded build, actual
  ADC test or physical sample-timing measurement was performed.

For the nearest-current public group, fitted partial THD is **0.9344%**, versus
**0.9248%** with fixed-50 Goertzel on those same samples. Local unflagged THD is
**2.9422%**. This controlled calculation does **not** reproduce the local gap;
the estimator difference alone on these inputs is insufficient. It deliberately
does not emulate the sketch's ADC, float32 arithmetic, static offset, ON/OFF
window timing or serial interruptions, so those factors remain open.

Evidence and commands, from `kettle_validation_lab/`:

```powershell
python firmware_audit\probe.py
.\.venv_compare\Scripts\python.exe firmware_audit\compare_same_signal.py
```

Outputs: `firmware_audit/probe_results.json` and
`firmware_audit/same_signal_results.json`. Source hashes are recorded in both.

## Next implementation sequence

1. Confirm the exact board, wiring, library and whether this sketch generated
   the CSV. Preserve this source revision before changes.
2. In a separate acquisition experiment, isolate timed reads from processing and
   logging; record actual timing, overruns, raw ADC windows and calibration.
3. Define one mains-aware, DC-consistent feature specification and validate it
   using shared waveforms. Flag invalid low-SNR/clipped/transition windows rather
   than assigning trustworthy zero ratios.
4. Add final direction/delta/steady-quality checks as flags before deciding
   exclusions, retaining all raw observations and independent event labels.
5. Compare features against a trusted reference on the same physical load;
   public datasets are additional examples, not calibration standards.

Do not repair the old CSV by scaling it to the nearest public kettle. Fix and
verify acquisition first, then collect a separately versioned validation session.
