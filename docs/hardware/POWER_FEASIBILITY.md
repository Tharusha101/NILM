# First experiment · Can a self-powered clamp keep sampling?

18 December 2026 · Test plan and offline arithmetic only. No device power or harvester measurement yet.

**First reading to obtain** Record the DC input energy in mWh for 600 s of quiet acquisition on the assembled monitor. Keep the existing 4,000 samples/s and 1,600-sample pre-trigger buffer. The board needs these samples even before a switch occurs. A fully sleeping recorder would lose the onset history. See [firmware settings](../../firmware/nilm_monitor/NILM_Monitor/config.h).

## T19 · Board demand

1. Use the existing low-voltage bench prototype only, disconnected from any mains installation. Leave the panel and CT installation untouched. If only a laptop is available, save a serial status log for the same period and mark energy unknown. The firmware fields total_a, now_a and est_power_va describe the external load. The 11 existing logs contain 1,677 status records and no board supply measurements. The longest first-to-last status span is 3,105.45 s, with interruptions.
2. Measure the complete DC input, including the analog front end and ADC. Document any loads outside the meter and rule out alternate supply paths. An inline USB energy meter with data passthrough can screen a fully USB-powered assembly if resolution is adequate. Record the meter's range, resolution, uncertainty, initial and final readings and actual elapsed time. A 1 mW load consumes just 0.167 mWh in ten minutes. Lengthen the run or borrow a profiler if the difference is near the instrument's resolution. An unchanged display is inconclusive.
3. Keep the installed firmware unchanged. Record boot/model IDs, board revision and raw streaming setting. After startup, run with raw streaming off and normal status reporting. Record three quiet 600 s windows. Retain the serial log and note any resets, late samples, clipping, unexpected events or drift from 4 kHz. Keep failed runs separate. A slow meter cannot validate radio peaks or peak current.
4. When a supervised isolated signal fixture is available, repeat with a fixed sequence of events and record the event count and matched quiet baseline. Separately measure startup and any future radio traffic. Do not count the same event energy twice. Report each mode and the range across repeats before estimating a representative day.

|Run|Mode|Time (s)|DC energy difference (mWh)|Average (mW)|Events|Timing and notes|
|---|---|---:|---:|---:|---:|---|
|Q1|Quiet||||||
|Q2|Quiet||||||
|Q3|Quiet||||||
|E1|Repeatable event sequence||||||

The whole development board is the first comparison point. [Espressif's measurement guidance](https://docs.espressif.com/projects/esp-idf/en/stable/esp32c3/api-guides/current-consumption-measurement-modules.html) distinguishes module current from board overhead. A borrowed [power profiler](https://www.nordicsemi.com/Products/Development-hardware/Power-Profiler-Kit-2) can characterize short bursts. Check the instrument limits for the actual board before testing.

## Convert readings to design requirements

From the project root, use [the power budget tool](../../experiments/power_budget.py). The first two commands use **illustrative values only**. Replace 10 with the difference in mWh on the DC meter, and 600 with actual seconds. A meter displaying Wh requires multiplication by 1,000 to get mWh.

```sh
python -m experiments.power_budget --meter-mwh 10 --seconds 600
python -m experiments.power_budget --load-mw 1 --harvest-mw 2.5 --gap-h 0 8 12 16
```

For an analyzer export, use `python -m experiments.power_budget --trace PATH.csv --sample-hz 1000` with the **analyzer's actual rate**. Supply time_s,voltage_v,current_ma in that exact header order with seconds relative to the run start. Use aligned unidirectional input readings. The tool integrates instantaneous V × mA between adjacent samples. It rejects nonfinite values, reversals and time steps outside ±5% of the declared period. Preserve the original export. Do not smooth away missing data.

## T20 · Supply and overnight reserve

**Measurement boundary** Harvest means usable net DC reaching storage after rectification and charging losses. Demand is measured at the device input. Assume 80% efficiency from storage to that input until measured. Set `--efficiency` to a fraction. If both values already use the same boundary, use 1 to avoid counting loss twice. Omit harvest when unknown. The tool then reports requirements without estimating a surplus.

|Illustration with 1 mW demand|Required net harvest while available|Minimum usable storage|Daily margin at 2.5 mW net|
|---|---:|---:|---:|
|Continuous harvest|1.25 mW|0 mWh for gaps|+30 mWh|
|8 h without harvest|1.875 mW|10 mWh|+10 mWh|
|12 h without harvest|2.5 mW|15 mWh|0 mWh|
|16 h without harvest|3.75 mW|20 mWh|−10 mWh|

One contiguous gap, steady load, full usable storage at gap start. A zero margin leaves no reserve. The margin is before storage limits. Real sizing must include quiescent losses, leakage, cold start, burst current, aging and uncertainty. A larger cell only postpones failure when the balance stays negative.

**Next lab test** A qualified reviewer should select a dedicated harvesting core and approved isolated 50 Hz current fixture. Retain the sensing path as a reference. Do not draw charging power from the existing measurement output. Start with zero and the low-current region, for example 0.1, 0.25, 0.5, 1 and 2 A within verified limits. Record net power, startup time from depleted storage, restart behavior, storage voltage, temperature, and any waveform or timing changes versus the reference. Compare the smallest cores at the same aperture and operating points. [TI's example](https://www.ti.com/tool/TIDA-01385) concerns a different load and CT secondary current. Its figures cannot size this clamp. Follow [safety controls](SAFETY_RISKS.md) and [qualified installation guidance](https://support.pressac.com/knowledge-base/lorawan-ct-clamp).

**Decision** Before selecting a cell or laying out a miniature PCB, replay the measured harvest curve against representative authorized multi-day current records. Require enough energy over repeated days and through the longest deficit, with no lost pre-trigger samples. If even quiet acquisition exceeds the available budget, prototype lower-power continuous capture first. If daily supply suffices but storage runs out during gaps, compare a supercapacitor with a protected rechargeable cell. A depleted device may miss the first switch after an outage. Log and test this explicitly.
