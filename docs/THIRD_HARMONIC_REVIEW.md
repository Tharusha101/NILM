# Third-harmonic investigation — 2026-09-08

## Answer

**There are sampling and measurement-validity weaknesses in the current sketch,
but the H3 arithmetic did not reproduce the observed threefold difference when
tested on the same public signals. A causal diagnosis still requires local raw
ADC samples and acquisition timestamps.** The board is ESP32-C3 SuperMini; the
earlier WROOM-specific GPIO warning has been withdrawn.

The unchanged source hash is
`dc924328e477e20ec930fff15e5cfd00dd037e7103909fedad0c6c123352633c`.
All experiments below run on a computer. They are not a compiled ESP32 binary,
an analog-front-end simulation or measured timings from the user's hardware.

## Size of the difference

For the 96 local events without the four pre-existing review flags, median
H3/H1 is **2.24135%**. The previously selected nearest-current public kettle is
about **0.7425%**. That is roughly three times as large, but an absolute difference
of **1.50 percentage points**. It is not three times the total current. The local
median H3 peak amplitude inferred from `h1*h3_ratio` is about **0.141 A**.

The public kettle was selected for similar RMS, not because it is the same
physical kettle under the same supply voltage waveform. This comparison cannot
establish what H3 must be for the local appliance. Supply waveform distortion,
the sensor/conditioning chain and genuine appliance differences can change H3.
The lower local crest factor is also compatible with waveform-shape differences;
it does not prove analog clipping or identify its source.

## H3-specific tests completed

The host reproduction uses explicit float32 operations for the Goertzel recurrence
and magnitude formula at fixed 50/150 Hz. Synthetic ADC encoding uses the sketch's
3.3 V, 4,095-count, 13.18 A/V conversion and an assumed midpoint of 2,062, followed
by rounding to integer codes and decoding. This approximates the numeric path,
not a real ADC's transfer function, noise, actual offset or reference error.
The host `cos`/rounding is not a guarantee of bit-identical MCU `cosf` behavior.

### Controlled synthetic signals

At exactly 50 Hz, using the sketch's 640/1,600-sample lengths:

- A sine with no H3 returns essentially zero with float32 arithmetic. Adding
  idealized 12-bit quantization produces about **0.0066% H3/H1**, far below 2.24%.
- A known 2% H3 signal is recovered near **2.0000%** without ADC rounding and
  **1.9901%** with rounding. There is no observed factor-of-three normalization bug.
- A pure sine at 50.2665 Hz can produce about **0.40% apparent H3/H1** in the
  640-sample fixed-frequency measurement. Frequency mismatch matters, but this
  example does not establish the frequency or error in the local recordings.

These results depend on the stated amplitude and phase; they are examples and
regression checks, not universal error bounds.

### Same public samples through both methods

All **89 WHITED kettle files** were hash-checked and evaluated with both methods
on identical windows starting at recording second 1. Each recording was tested
with the sketch's 640-sample OFF length and 1,600-sample ON harmonic length.
This isolates estimator/quantization differences; it does not reconstruct actual
trigger-aligned OFF/ON windows from the firmware. The public comparison's channel
interpretation and kit scaling remain provisional as previously documented.

Nearest-current kettle group (`WKF-818B_r9_MK2`, ten recordings):

| Window | Frequency-fitted reference H3/H1 | Fixed-50 float32 + ideal ADC H3/H1 |
| --- | --- | --- |
| 640 samples / 160 ms | 0.7430% | 0.7255% |
| 1,600 samples / 400 ms | 0.7394% | 0.7266% |

Those results remain near 0.73%, not the local 2.24%. Normalization, numerical
precision, ideal quantization and these window-length choices do not explain
the local gap on these inputs. They do not rule out analog distortion, actual
timing irregularities, offset drift, noise or different physical input signals.

## Issues in the sketch and what they do establish

### Sampling catch-up can corrupt the assumed time axis

At `archive/currentespcode/code:1493`, the loop increments the old deadline by 250 us
and reads one new sample. After a delay, it reads repeatedly until caught up.
Those are new readings at nearly the same time, not recovered historical samples.
The harmonic calculation nevertheless treats them as uniformly spaced at 4 kHz.
The approximate per-second count at line 1522 cannot reveal that distortion.

An illustrative pure-sine experiment with a 10 us loop/read cost and a pause
after every 80 readings produces:

| Assumed periodic pause | Apparent H3/H1 |
| --- | --- |
| No pause | Essentially zero |
| 0.5 ms | 0.207% |
| 1.0 ms | 1.137% |
| 2.0 ms | 4.426% |

This demonstrates that timing distortion can create errors of the relevant
order. **It does not demonstrate that these pauses occur on the actual C3.**
The sketch does not print on every ordinary cycle; periodic pauses were selected
to test the scheduling failure mode, not measured or inferred as actual behavior.

Serial output, analysis and acquisition share the same execution path. However,
normal candidate/confirmation messages occur earlier than the selected late ON
steady windows, and OFF features use a pre-trigger window. A short isolated
print stall therefore cannot automatically be blamed for the systematic steady
H3 difference. Timing must be checked specifically within each feature window.

### Fixed frequency and no timing-validity rejection

The code always uses 50/150/250/350 Hz and nominal 4 kHz at lines 995–1016. It
does not track mains frequency, save timestamp intervals or reject gapped windows.
These are acquisition/extraction limitations that should be corrected and tested.
Simply substituting an averaged sample count for true timing is insufficient.

### Weak fundamental and zero-THD ambiguity

At line 1024, any H1 >0.001 A is allowed as a denominator. No noise/SNR or clipping
check accompanies it. Weak events can have inflated ratios, and a fundamental
below the guard leaves zero harmonic ratios, which should be marked invalid
instead of interpreted as a distortion-free signal. This matters particularly
for flagged events 26/36, but cannot explain the remaining 96 events by itself.

### What is not a demonstrated bug

- The `H3/H1` division and `2/count` peak-amplitude normalization are consistent.
- Peak and crest-factor RMS use the same samples in this sketch. ON harmonic
  and RMS windows differ, as documented in the previous review.
- A uniform current calibration multiplier cancels from H3/H1. Changing
  `AMPS_PER_VOLT` to force H3 agreement is not a valid correction.
- GPIO6/7 are not the WROOM flash-pin problem on the corrected C3 board. See
  [Espressif C3 GPIO documentation](https://docs.espressif.com/projects/esp-idf/en/stable/esp32c3/api-reference/peripherals/gpio.html).

## Decisive next experiment

1. Save an uninterrupted stable-load raw ADC block with actual acquisition
   timestamps and the midpoint/gain/reference used. Buffer first, transmit after
   capture; do not emit per-sample serial text while taking the block.
2. Record interval min/max, missed deadlines, ADC extrema and clipping counts
   for the exact harmonic window. Check continuous sampling independently of
   the approximate reads-per-second display.
3. Run the sketch's arithmetic and a frequency-aware reference on that **same
   local block**. If both return about 2.24%, the excess is already in the captured
   signal; compare a trusted instrument/raw analog waveform to distinguish real
   current distortion from sensor/conditioning/ADC effects. If only the sketch
   returns excess H3, inspect timing interpretation, DC handling and extraction.
4. Introduce acquisition/timing-quality fixes in a separate experimental firmware
   revision, keep the original raw data, and repeat the same-load test.

Actual library version/build settings, raw local waveforms and timestamps are
still missing. No source change can honestly certify a corrected H3 measurement
without that hardware test. The original sketch was preserved for comparison.

## Reproduce the current evidence

From `kettle_validation_lab` with the comparison dependencies installed:

```powershell
.\.venv_compare\Scripts\python.exe firmware_audit\h3_diagnostics.py
```

The script includes known-signal assertions and stores all synthetic cases and
178 public recording/window results in `firmware_audit/h3_results.json`.
It refuses to silently attribute results to a different source revision by
checking the source hash. Earlier THD-only probes remain separate evidence.
