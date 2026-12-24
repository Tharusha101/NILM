# Working system at dcb0d8a

```mermaid
flowchart LR
 CT[Reported 30 A / 1 V CT] --> A[MCP6002 and RC per README]
 A --> D[MCP3202 CH0]
 D --> S[C3 timer and SPI task]
 S --> R[1600 sample ring and 80 sample RMS]
 R --> E[CycleDetector]
 E --> B[4800 sample capture]
 B --> Q[Quality and template subtraction]
 Q --> M[ON features and v4 gate]
 Q --> T[DeviceTracker]
 E -->|level only| T
 M --> T
 T --> U[USB JSON lines]
 U --> V[Tk viewer and logs]
 V --> L[Manual labels and offline Python training]
 L -->|generated headers| M
```

**Identity.** Arduino ESP32-C3 DevKitM-1 build for reported SuperMini, single RISC-V core at 160 MHz, DIO, USB CDC, Arduino 2.0.17. Device nilm-01 and version nilm-monitor-0.1 are constants shared across revisions. Only the selected source and compiled model v4-10ac6b5f79bc are established. Earlier events include whited-v3-1d26fa3e641f and v4-4824dada0508. Boot checks nine embedded vectors and halts on failure.

**Acquisition.** config.h assumes 3.3 V reference, 4095 endpoint and 13.18 A/V (10.62 mA/count). Estimate midpoint from 2,000 unsynchronized ADC reads at boot with delay plus transaction time. Firmware selects SPI mode 0 at 500 kHz, SCK/MISO/MOSI/CS 4/5/6/7. The three bytes alone cost 48 µs. A timer notifies a priority-20 FreeRTOS task at 250 µs. Multiple pending ticks yield one sample and a late count. Static raw ring + event and two float event arrays alone occupy 51,200 bytes. Status accumulates RMS statistics, gaps in schedule and rail hits.

**Detection.** Every nominal 20 ms subtract cycle mean, compute RMS, zero below 0.03 A. Trigger on deviation from slow baseline (α .01) at max(0.10 A, 4 × smoothed absolute error), noise α .02, capped input .5 A, freeze 2 s. Four strong cycles, weak allowance two and release ratio .4. Reversal can restart, later cycles can still reject. A persistent level can be reported without capture. Opposite small steps during 3 s settling may be absorbed. Capture includes last 400 ms including trigger cycle, next 800 ms, busy analysis/serial output and 300 ms post-analysis cooldown (250 ms reject). Adjacent switches can collapse. Timing gate requires zero missed post ticks, gap ≤375 µs, 3800–4200 Hz, and no codes ≤2 or ≥4093. A ≥.25 A difference between early and reference windows marks late trigger. Timing coverage is weaker before trigger.

**Separation.** At pre-RMS ≥.05 A estimate period by phase advance across two 560-sample windows spaced 800 samples apart, with post-event fallback. Average eight cycles with interpolation onto a template at eight points per sample, subtract periodically and log residual. Assumes unchanged periodic loads. Estimate step via 800 samples from 2800 or a scalar level difference on late captures.

**Classification.** Only quality-passing, timely ON captures. Search [1360,1680) after 240-sample reference, reject residual >.25 A. Require peak and four RMS blocks above residual-dependent threshold, ≥.10 A. Startup first 1,000, steady 800 samples from onset+1200. Goertzel sweep 49–51 Hz in .1 Hz steps then H1–13. The 32 features include peak/RMS/crest, harmonic ratios, relative phases, two band-limited distortion measures, asymmetry, form, DC, conduction, inrush and settling. Reject stability >.6. ExtraTrees, 96 trees, depth cap 12, min leaf 2, half features, byte probabilities. Score ≥.60 and margin ≥.10. Otherwise unknown, with candidate if available. Classes Fan, HairDryer, Heater, IncandescentLamp, LEDLight, Microwave, Mixer, PowerTool, VacuumCleaner. Many heaters share one class by design.

**Tracking.** Up to eight active devices. Compatible or uncertain steps within 6 s may merge. OFF selects minimum |drop−current|/max(current,.20 A) ≤.35, then remaining-level fit, or closes all at idle. Tick reconciles ramps over 30 s with 3 s hold and .15 A mismatch. Idle <.10 A for 3 s closes all. Tracker integrates 230 × assigned RMS amperes × hours, correcting for delayed event processing. This is estimated VAh. RMS currents do not generally add. No measured voltage, signed active power, displacement, tariff, Wh or independent energy accuracy. Boot load becomes one unknown. State is volatile.

**Boundary.** Serial boot, event, raw, device_off and status plus comments, optional host epoch. No Wi-Fi, authenticated provisioning, durable journal, secure OTA or verified watchdog recovery in this sketch. See [baseline](VERIFIED_BASELINE.md).
