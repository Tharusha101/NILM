# Development experiments and laboratory plan

Run from repository root in the pinned environment. No tool here opens a serial port or commands a load.

```sh
python -m unittest discover -s experiments
python -m experiments.benchmark experiments/runs/first-run
python -m experiments.measurement "data/public/Transient dataset/WaterHeater/Water-heater_1.csv" --tdha
python -m experiments.protocol PATH_TO_NEW_TRIAL
```

The benchmark needs only tracked files and dependencies. Supply a new output directory per run. The third command requires the local TDHA file, the fourth a [trial bundle](DATASET_PROTOCOL.md). See [frozen baseline](../research/VERIFIED_BASELINE.md), [study definition](../research/RESEARCH_PROPOSAL.md) and [metrics](METRICS.md). Preserve branch, OS, package versions, code and input hashes, seed and all decisions. No historical report was regenerated in place.

**Repetition check.** A second Windows run in a separate copy containing only the source and data intended for Git, without the ignored caches, reproduced all 22 method/split summaries and 10,323 prediction rows after removing runtime fields. These rows include repeated observations across methods and splits. The SHA-256 below covers the ordered rows including scores rounded by the CSV writer, fold assignments and serialized host sizes. Use the same package versions and platform. This verifies local repeatability. An external lab has yet to replicate the result.

```python
import csv, hashlib, json
with open("experiments/runs/first-run/predictions.csv", encoding="utf-8", newline="") as f:
    rows = list(csv.DictReader(f))
for row in rows:
    del row["batch_ns"]
data = json.dumps(rows, sort_keys=True, separators=(",", ":")).encode()
assert hashlib.sha256(data).hexdigest() == "f6f1767cbec671353f0497fe23e2b94b85f1cade15066e711ce3d2d289f3a61f"
```

## Completed development comparisons · 18 Dec 2026

[Full metrics](results/development-v1.json) from the frozen table, 1,130 clean known public rows, three folds of distinct public appliance groups. Clean means legacy clean variant, including simulated half-count noise. Unknown evaluation uses another fit on all public known rows and 315 clean unknown rows. No household inference. Fixed .60/.10 gate. Macro F1 and accuracy are before abstention. The veto only affects acceptance. Model size is maximum serialized host bytes across public folds and batch time is one host pass per test fold, excluding features. Neither predicts board latency or flash.

|Fit|Top-1 %|Macro F1|Coverage %|Unknown accepted % pooled / equal type|Host bytes|µs/row|
|---|---:|---:|---:|---:|---:|---:|
|ExtraTrees 96|81.86|.745|58.76|52.06 / 14.71|1,448,070|50.7|
|Same + distance veto|81.86|.745|58.76|3.17 / 5.88|1,531,119|58.4|
|Random forest 64|78.23|.727|60.88|50.79 / 22.98|546,527|49.6|
|Histogram boosting|64.34|.512|91.50|92.06 / 86.67|847,774|107.8|
|24-unit MLP|61.68|.531|99.29|98.73 / 92.65|20,786|5.1|
|ExtraTrees without startup|56.99|.463|62.48|26.03 / 21.35|1,732,346|47.2|
|ExtraTrees RMS only|24.87|.175|69.38|32.38 / 40.66|1,807,381|32.2|

The baseline answered 664/1,130 and got 92.62% of answers right. HairDryer recall .32 and VacuumCleaner .50 expose domain weaknesses. The veto removed humidifier (149) and monitor (5) false accepts, left air pump (10/10) untouched. **H1 is not met on development data.** Equal-type improvement only 8.82 points and coverage below 60%. No tuning or firmware promotion. RF's coverage advantage merits a matched-risk comparison. Use predictions.csv filtered by rejected rows and wrong best class, keyed by source table row since TDHA filenames repeat.

On 26 labeled local clean rows, public-only 18/26 correct (14 answered), leave-one-instance-out 18/26 (15 answered, all 15 correct, zero Mixer recall), leave-one-session-out 19/26 (16 answered), leave-one-date-out 18/26 (15 answered). Fits with local data weight the whole instance. Session/date folds can share physical units. Changing samples, augmentation and weights means these are not isolated estimates of leakage versus the historical 25/26.

[Background replay](results/mix-v4.json) from the repaired host test uses the v3 selection, v4 compiled labels, 460 clean cases, 432 known plus 28 PowerSupply. Top-index agreement vs clean falls to 95.0% with the fluctuating kettle, 97.6% on the steady variant (458 cases). Agreement includes possible paired invalid indices. Mixtures have no ADC saturation simulation and include training sources. Never interpret as field accuracy.

## Additional temporal model

Run `python -m experiments.temporal experiments/runs/temporal.json` after creating the runs directory. Requires the original WHITED and TDHA v4 snippet caches and a new output path. [Run record](results/temporal.json) includes input hash, seed, iteration counts, stopping reasons and per-class recall. This exploratory comparison followed the tree experiments. No architecture selection on a blind test.

The [669-parameter CNN](../../experiments/temporal.py) uses the same public rows, group splits, class/group weights and acceptance thresholds. For each of 60 nominal cycles it takes AC RMS, absolute peak and harmonic amplitudes 1, 3, 5 and 7. Inputs use log(1 + value / 0.05 A). A 3-cycle convolution with 12 tanh filters feeds four temporal means and a nine-class softmax. The network sees the original selected snippet before the legacy ADC simulation and background subtraction. This difference prevents isolating the effect of architecture.

All four L-BFGS-B fits reached the fixed limit of 80 iterations. Known top-1 was **57.88%**, macro F1 .525, coverage 967/1,130 (85.58%) and accuracy on answers 60.81%. It accepted 270/315 unknowns (85.71%, equal-type 74.71%). Host timings of 119–125 µs/row exclude descriptor extraction. Keep the forest. This result applies to this specific preprocessing, training budget and gate.

## Independent relay command check

Run `clang++ -std=c++17 -O2 experiments/relay_replay.cpp -o experiments/relay.exe` and `python -m experiments.relay experiments/relay.exe` from root. Requires the two local TDHA WaterHeater files with suffix _2. [Fixed 600-second replay](results/relay-600s.json) used the separate sign file, never predictions, as command reference. First 600 s by receiver time, centered RMS of each original 1024-value current cycle, nominal 20 ms internal ticks, actual firmware detector, a 40-cycle capture and final ten-cycle RMS for level. Compare detector candidate receive time to relay timestamp with no estimated shift. Predictions created before reading signs. Counter jumps reset the detector.

30,013 cycles with zero observed counter breaks. 30 ON and 30 OFF references, 60 matched captures, no extra or missed events in this window at either ±100 ms primary or ±500 ms secondary. Precision, recall and F1 all 1.0 here. Maximum receive gap 109.45 ms. Median receive minus sign timestamp −8.69 ms, indicating clock/arrival ambiguity. No delivery latency result. This is independent annotation of repeated commands on one public heater, not independent electrical truth or a home-level validation. No ADC, 4 kHz resampling, analysis stalls, inference or serial delays are simulated. The same appliance family appears in development data. Do not extrapolate the zero observed false alarms to long periods.

## Power reference

[Real TDHA excerpt](results/tdha-window.json), first 12 consecutive paired cycles above 1 A, trim one cycle each end. Nominal 51.2 kHz, 10 cycles, native 226.276 V, 8.340 A, 1887.137 W and 0.104841 Wh. After 5/64 polyphase resampling 1887.974 W, +0.044%. Same source, so this checks processing consistency only. Sign, calibration and clock are unverified externally. For other aligned captures use measurement.py with timestamp_s,current_a,voltage_v,clipped, flags 0 and --fs. Omit voltage for current-only. Unit tests cover analytical sine and harmonics, noise, gain, DC, phase delay, export, malformed samples, zero load, missing time, frequency and clipping.

## Next experiments

1. Obtain qualified bench review and traceable instrumentation. Randomize order within device and supply condition, timestamp switches independently. Use [matrix](TEST_MATRIX.csv). Separate sensor calibration inputs from evaluation loads. Estimate variance before deciding confirmatory sample size.
2. Pair current-only and VI windows using the same sampling clock. Compare no subtraction vs periodic subtraction, current vs current+PF vs all VI features, then baseline vs veto. Repeat at nominal and ±10% simulated gain and across background levels. Factorial comparisons must use identical incidents including extraction failures.
3. Train alternatives only in development. Optional XGBoost/LightGBM add runtime and export cost. Histogram boosting was the first comparison. A follow-up temporal control could use a causal two-layer 1D convolution (8/16 filters, stride 2, kernel 9, global pooling) on calibrated 4 kHz snippets. Compare an explicit three-state idle/start/run tracker on continuous sequences. Neither follow-up has been run. Require clean instance splits and MCU cost before adopting.
4. Lock code, model and scoring. Independent custodian opens unused homes and device models once. Test strata and report attrition, errors and intervals even on failure. No claim until independently replicated.
