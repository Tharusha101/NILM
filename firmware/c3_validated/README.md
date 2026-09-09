# NILM-C3 corrected acquisition experiment v2.0.0

Use **[NILM_C3_Validated.ino](NILM_C3_Validated/NILM_C3_Validated.ino)** for an
ESP32-C3 SuperMini with the existing MCP3202 CH0 front end. The sketch is
self-contained; no MCP3202 Arduino library is required. It uses Arduino's SPI
library and direct, datasheet-defined ADC transactions.

This fixes identified software limitations; it does not certify current accuracy
or guarantee agreement with a different public kettle. Keep the original sketch
and old measurements. Capture new sessions under feature version `c3-current-v2`.

## Hardware/settings retained

| Signal/setting | Value |
| --- | --- |
| MCU | ESP32-C3 SuperMini, 160 MHz |
| MCP3202 SCK | GPIO4 |
| MCP3202 DOUT -> MCU MISO | GPIO5 |
| MCP3202 DIN <- MCU MOSI | GPIO6 |
| MCP3202 CS | GPIO7 |
| ADC channel | CH0, single-ended |
| SPI | 500 kHz, mode 0, MSB first |
| Configured ADC reference | 3.3 V; verify actual value |
| Configured current gain | 13.18 A/V, retained from original; verify calibration |
| Nominal mains | 50 Hz; set `NOMINAL_MAINS_HZ=60.0` for a confirmed 60 Hz supply |
| Sampling target | 4,000 samples/s |

Check this against your actual low-voltage wiring. No mains-side wiring changes
are specified here. Gain includes the entire conditioning stage; the CT's
nominal ratio alone is not a substitute for end-to-end calibration.

SPI mode 0 is supported by the MCP3202; mode 3 in the old sketch was not itself
a demonstrated fault. The new sketch uses explicit transaction settings and
`0x01,0xA0,0x00` framing, decoding the final twelve bits for CH0. The divisor
4,095 is retained with the prior calibration convention, rather than silently
changing the current scale. See Microchip's
[MCP3202 datasheet, section 6.1](https://ww1.microchip.com/downloads/en/DeviceDoc/21034F.pdf).

## Open and upload with Arduino IDE

1. Keep the file inside its matching `NILM_C3_Validated` folder and open it.
2. Install/select **esp32 by Espressif Systems, version 2.0.17** (the tested core).
3. Select **ESP32C3 Dev Module**, CPU **160 MHz**, flash **4 MB**, flash mode
   **DIO**, and **USB CDC On Boot: Enabled**. Use the corresponding hardware
   CDC/JTAG USB mode if your board menu exposes that option.
4. Select the connected board's port and upload. The agent has not flashed it.
5. Open Serial Monitor at **115200**, then reset the board with the kettle OFF.

The sketch contains timer-API compatibility for Arduino-ESP32 3.x, but 3.x was
not compiled/tested in this delivery. Use the pinned configuration to reproduce
the verified build.

## Build/upload with PlatformIO

From this directory:

```sh
pio run
pio run --target upload
pio device monitor
```

The included configuration pins `espressif32@6.13.0` and uses the C3 DevKitM
generic 4 MB build target with native USB and DIO overrides. This is a build
configuration for the SuperMini's C3 chip, not a claim that its board schematic
is identical to the DevKitM. No Wi-Fi/Bluetooth connection or credentials are used.

## First run

Keep current OFF during startup zero calibration. After the initial USB delay,
the sketch gives a three-second warning and takes 2,000 baseline ADC samples.
It prints the estimated midpoint/noise and stops if the no-load capture is
railed, far from the assumed mid-supply bias or excessively noisy. If it stops,
check acquisition/bias and reset with the load OFF.

Wait for the CSV header and baseline warmup, then operate the kettle normally.
It prints a row after each captured event, rather than waiting for 20 events.
Harmonic ratios and `thd` are fractions: **0.022 means 2.2%**. `h1` is peak
amplitude, and `thd` remains partial THD from H3/H5/H7 only.

Before collecting a new dataset, compare RMS against your trusted reference
meter and check sample timing. Do not adjust gain to force harmonic ratios to
match WHITED; linear gain cancels from those ratios.

## Software changes

- A 4 kHz hardware timer wakes a dedicated high-priority ADC task. The ISR does
  no SPI/Serial work. Accumulated notifications are collapsed and marked as lost;
  timing irregularities are flagged instead of accepted as ideal 250 us samples.
- Actual SPI-start timestamps, sequence numbers, missed notifications and queue
  losses are recorded. The queue buffers 4,096 readings (about 1.024 s). If
  computation/output overloads it, the loss is explicit; hardware performance
  still needs measurement.
- Candidate/confirmation messages no longer interrupt acquisition. The main
  consumer performs event analysis/output separately from the ADC task.
- RMS, steady peak, DC and H1/H3/H5/H7 use the **same 800-sample window**. A
  frequency estimate from interpolated zero crossings feeds a joint DC-plus-
  harmonics least-squares fit, using actual timestamps. Harmonics are not fixed
  to 50/150/250/350 Hz.
- Timing failures, rails, low signal, unsuitable frequency, fit failure and
  unstable steady windows prevent apparently valid harmonic-ratio output.
- Candidate confirmation requires four **consecutive** strong 50 ms windows.
  Final captured direction/delta is checked and flagged, not silently trusted.
- No raw measurements are dropped to improve public-data agreement.

This is still a provisional event detector, not an appliance classifier. It
needs a stable initial load and can miss short pulses, gradual transitions and
closely spaced events. It intentionally retains a 700 ms post-capture detection
cooldown. Four 50 ms confirmation windows take up to approximately 200 ms from
a physical transition, and the full post-trigger capture is 800 ms.

## Interpret quality flags

Flags are an integer bitmask; multiple values add together. Inspect **both**
`quality_flags` (whole capture/final event) and `feature_flags` (steady features).
Only treat a row as initially usable when both are zero; this is an integrity
screen, not proof of calibration or correct appliance labels.

| Value | Meaning |
| --- | --- |
| 1 | Irregular timestamps or SPI transaction over 100 us |
| 2 | Missed timer notifications, sequence gap or queue overflow |
| 4 | ADC codes within two counts of either digital rail |
| 8 | Insufficient RMS/fundamental relative to provisional noise thresholds |
| 16 | Unreliable frequency estimate or over 2 Hz from configured mains |
| 32 | Insufficient samples or failed numerical fit |
| 64 | Steady-window quarter RMS differs by over 15% |
| 128 | Unconfirmed candidate or final delta fails magnitude/direction check |
| 256 | Startup settling was not established within capture |

Empty numeric CSV fields mean **unavailable/invalid**, never inferred zero.
Measured RMS/peak can remain visible on flagged rows for investigation. A
quality flag outside the selected feature window may coexist with finite feature
values; do not ignore the overall flag. ADC rail checks cannot detect clipping
inside an op-amp/sensor that occurs short of the ADC rails.

The default interval guard is 250 +/-25 us. This is a declared provisional
screen, not a proven sufficient timing tolerance for a target H3 error. If it
flags repeatedly, measure the timing and investigate load/transport settings;
do not simply widen the limit to hide a sampling problem.

## Capture raw data to verify H3

Send **`r`** in Serial Monitor while no event is being captured. It stores the
next 4,800 queued samples (about 1.2 s), then explicitly pauses acquisition and
prints a raw block between `# BEGIN_RAW` and `# END_RAW`. Send **`d`** to export
the last completed capture when idle. Commands received during a capture are
ignored. Save the complete terminal log, including configuration lines.

```text
timestamp_s,raw_adc,current_a,sample_flags,sequence
```

`current_a` uses the startup midpoint; the harmonic fitter separately estimates
window DC. Raw timestamps mark SPI transaction start, not independently measured
ADC aperture time. SPI framing introduces a largely fixed subsequent delay,
whose variation still needs hardware verification.

Monitoring is paused during raw export and restarted with new baseline/history;
this is announced explicitly. A USB/serial dump is not a continuous acquisition
interval. Raw files contain extra columns and must be prepared separately for
the existing Python two-column reader; preserve all original columns and flags.

## New schema and feature windows

The CSV extends the old fields with quality/frequency/timing/ADC statistics and
candidate, confirmation and capture-end timestamps. Times are seconds since
boot, not wall-clock time or independently labeled switch times. The first
candidate timestamp is the end of the first qualifying 50 ms RMS block.

The complete event buffer is 400 ms pre-trigger +800 ms post-trigger. Before
features use its first 200 ms; after features use its last 200 ms. Startup peak
starts at the estimated first trigger block (50 ms before the candidate timestamp)
and ends before the final steady window. Startup settling uses three stable
50 ms blocks and has approximate 50 ms resolution; it is not the old 20 ms field.

**Do not append v2 rows to the original 100-event CSV.** This is a new feature
specification and schema. The old fixture-specific Python validator intentionally
will not accept these new columns/blank invalid values without a new importer.

## Verification delivered

The sketch compiled successfully for ESP32-C3 with the pinned PlatformIO/core
configuration. Native tests compile the measurement functions **from this same
`.ino` file**, rather than a Python rewrite. They check pure sine, known H3/H5,
frequency drift, changed DC, 60 Hz, timing gaps, losses, rails, low signal,
unstable windows and short input. See `BUILD_VERIFICATION.json` for the final
test count, binary resource use and source checksum.

Native tests with LLVM/Visual Studio C++ tooling available, from this directory:

```powershell
& 'C:\Program Files\LLVM\bin\clang++.exe' -std=c++17 -O2 tests\native_tests.cpp -o native_tests.exe
.\native_tests.exe
```

Compilation and native tests do not measure actual ADC timing, C3 stack/heap
headroom under load, sensor accuracy or real-world event recall. No hardware
flash or physical validation was performed for this delivery.
