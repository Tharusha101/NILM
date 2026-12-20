# Frozen v4 baseline · 2026-12-18

Windows, dcb0d8a, Python 3.11.15, repository .venv, numpy 2.4.6, scipy 1.17.1, sklearn 1.9.0, clang++ 22.1.6 x64. PlatformIO 6.1.19 warned another version existed. No upload, physical test, external validation or new measurement.

|Run before code edits|Actual result|
|---|---|
|tools/check_data.py|31 labels, 11 sessions, 8 appliance records, 11 logs pass integrity|
|unittest discovery in kettle_validation_lab/tests and public_comparison|39 and 8 pass respectively|
|clang++ -std=c++17 -O2 -Wall in firmware/nilm_monitor/tests|detector and tracker pass, bg_test and dump_delta compile. MSVC deprecation warnings. Detector case 6 reports zero and allows that.|
|mix_test.py using copied v3 cache and freshly compiled v4 bg_test|FAIL, IndexError line 102, six labels for nine indices. Old results preserved.|
|pio run -d firmware/nilm_monitor|Success, espressif32 6.13.0. Static RAM 94,076/327,680 B, application flash 626,278/1,310,720 B. Excludes dynamic peak, task stack headroom and power.|
|devparity.py --selftest and devparity.py|9/9 bit-identical host feature vectors. 30/30 onsets, 960/960 features at printed precision and 30/30 logged label/score/gate agreements over two v4 IDs with cached prior header. Rounding ambiguity resolved by searching midpoint per boot against outputs. No independent ground truth. Training clean rows match 0/19 complete feature vectors, 27/608 values, max score delta .058 with no changed gate.|
|Regeneration from cached snippets + frozen local subset|1,668 snippets (899 WHITED, 743 TDHA, 26 local) → 5,004 variants. 100 unstable, 62 no onset, 41 background failures. 4,801 usable before microwave exclusion. Features CSV SHA-256 0b2714852b2b38c89cf774b87fe1a39bd1fd8dd00b31213724a5aebcffedb37e.|
|train.py with legacy mapping and verify.py in disposable copy only|Reproduced uncompressed model.pkl SHA-256 10ac6b5f79bcd3844087b7ef01eb47dcb822b89e10327e4278f5e5ebd53232e6 and exported header 08c558b7d109c8c94571b7d7e8598349e15cc798b2ec3831947e07593cc044b5. 5,866 parity vectors, zero argmax differences, max score difference 2.22e−16, 9/9 host self-tests. Floating report bytes can differ.|

## Historical classification reproduced to reporting precision

See [tracked report](../../ml/model_v4/reports/train_report.json). After exclusions 3,466 known rows (107 groups, 78 local, 1,267 TDHA, 2,121 WHITED) and 945 unknown rows (17 types). LOGO here means leave one declared group out. Repeated variants are correlated. Random Forest 64/96 vs ExtraTrees 96 weighted macro F1 .737/.724/.795. Same folds chose the winner. Weighted scores use equal class mass, then equal groups within class. They are not a simple unweighted mean across groups.

- All known rows 84.51% top-1, 79.47% class/group-weighted accuracy. At .60/.10 gate, 65.52% answered and 91.55% of answers correct. On public rows of mixed training LOGO, 84.24% / 77.28% weighted. Different from earlier public-only training in ML README.
- Local clean leave-one-event-out 25/26 top-1, 23/26 accepted and correct. Repeated appliances share sessions and training. Later four blender labels and one waffle maker absent. No household generalization estimate.
- 524/945 (55.45%) unknown variants accepted vs 19.33% mean of 17 type rates. Humidifiers 446/447, air pump 29/30, monitors 28/30, TV 21/54. The by-class labelled_as field includes rejected candidates.
- Existing logs across revisions contain 1,677 status, 117 event, 98 raw, 66 transient, 55 device_off, eight boot objects. 112 event captures marked good, one failed, four without capture. For seven candidate-bearing v4-10ac6b5f79bc records, median logged inference_us 156,300, max 156,576. This interval includes feature computation and tracker update, excludes capture, separation and delivery. No CPU%, live RAM peak, detector precision/recall, true latency, energy error or board power inferred.

## Reproduction controls

For a non-destructive automated reproduction run `python -m experiments.frozen` with the original public snippet cache and pinned environment. This branch tool reconstructs the 26-label subset in temporary storage, rejects ambiguous keys and checks the table, uncompressed model, archived header and all 5,866 parity outputs. It does not need the old classifier for logged-event parity, which is a separate devparity test. Exact pickle reproduction can be platform dependent.

1. Use a disposable copy retaining layout including ml/model_v4/snippets and cache, prior header for devparity and v3 cache for mix. Copy logs read-only. Match unique LOCAL/file#event keys in the frozen table back to labels (assert 26 and no duplicate boot ambiguity). For historical replay only, filter the **copy** of labels accordingly. Do not run verify.py against the working firmware. It copies before checking.
2. In copied ml/model_v4 run the [documented native compile](../../ml/model_v4/README.md#reproduce) with -ffp-contract=off, devparity checks, sources/local.py then extract_features.py. Check hash. No raw redownload was tested. TDHA fetch and retry logs use different limits, so a fresh stream is not a fixed snapshot.
3. With those 26 rows plain train.py reproduced predictions but changed the model ID to v4-99fc090f2da2. Only the ID line differed in the header and WaffleMaker → Heater had been added to the class map. Recreate the original mapping in memory with `python -c "import train; train.CLASS_MAP.pop('WaffleMaker'); train.main()"`, then `python verify.py`. Compare raw pickle bytes inside the ZIP, not ZIP timestamps. Reconstructing the map from parsed JSON also altered pickle identity via object sharing. The current 31-label dataset remains intact.
4. Exact score agreement tests deployment arithmetic. Confidence, ground truth validity, unseen homes, supply variation and instrument accuracy are separate experiments.
