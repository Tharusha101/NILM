# NILM engineering programme

**18 December 2026 · Sri Lanka · 50 Hz**

Local baseline `dcb0d8a2345d7260db19769893c982f726d00a0e`. Experimental branch `codex/nilm-evidence`. The checkout is the source of record for this review.

**Decision** Keep the C3 and the v4 forest as the reference. Continue controlled replay and prepare a separate, isolated, simultaneous current and voltage research instrument. Hold field installation, sales, billing use, performance claims and submission of a validation paper. There has been no board upload, new physical measurement, independent replication, customer interview, purchase or approval.

**Miniature self-powered option** Start with [board power and overnight reserve](hardware/POWER_FEASIBILITY.md). This is a feasibility experiment alongside the measurement reference. Harvested power, battery life and enclosure size remain unverified.

**19 December 2026** The [A1 KiCad sensing carrier](../hardware/nilm_c3_a1/README.md) supports the T19 power measurement. It preserves the SPI pinout and provides a removable analog supply link. It has passed CAD checks only. The separate synchronized VI research instrument and harvesting experiment remain open.

## Evidence that changes a decision

|Question|Observed result|Engineering implication|
|---|---|---|
|Can the historical model be recovered?|[Frozen reproduction](research/VERIFIED_BASELINE.md) matched the feature table, uncompressed model and exported header hashes. The host matched 5,866/5,866 predicted classes and 9/9 boot vectors.|Keep v4-10ac6b5f79bc. Version the original 26-event selection and class mapping separately from today's 31 labels. Arithmetic parity does not validate labels.|
|Does the model transfer?|Historical local leave-one-event-out was 25/26. In the [new comparison](experiments/EXPERIMENT_PLAN.md) local leave-one-appliance-out was 18/26. Sampling, augmentation and weighting also differ.|Do not estimate an effect from the difference. Missing home IDs preclude a household score. Collect independent continuous reference measurements and reserve new homes.|
|Can the monitor stay silent when unsure?|Public clean group folds gave 81.86% top-1, 58.76% coverage, 92.62% accuracy among answers. Adding a distance veto took pooled unknown accepts from 164 to 10 of 315. Equal-type rates were 14.71% and 5.88%. All 10 air-pump cases were still accepted.|The improvement of 8.82 percentage points and coverage both miss the [research targets](research/RESEARCH_PROPOSAL.md). Do not deploy the veto. The exploratory CNN scored 57.88% top-1 with different preprocessing.|
|Does the detector see real starts and stops?|[600 s of one public heater](experiments/results/relay-600s.json) gave 60/60 command matches within ±100 ms, zero extras, with the detector on host cycle RMS. Median receiver time minus command time was −8.69 ms.|This checks command agreement on one load. It cannot establish electrical timing, false alarms in homes, classifier latency or accuracy during serial stalls.|
|Can this hardware report bills?|The [current chain](research/CURRENT_SYSTEM_ARCHITECTURE.md) suggests about 15.4 A ideal sine headroom, less at high crest factor. A single [recorded VI window](experiments/results/tdha-window.json) changed mean power by +0.044% after resampling.|The recorded comparison checks arithmetic only. Existing sensor output supports nominal VA and VAh. Keep kWh and cost unavailable on current-only replay. Verify range, phase, isolation and Wh against a traceable independent analyzer.|
|Is a first product viable?|At a hypothetical LKR 29,900 direct price, [estimated cost](manufacturing/UNIT_COSTS.csv) at 500 units is LKR 21,273 including certification allocation. Gross margin 28.85% falls short of 30%. At 1,000 units it is 42.49%.|Test willingness to pay for offline single-phase household awareness, installation and support separately. Obtain comparable written quotes before a hardware freeze. No demand forecast.|

## Engineering priorities

The [17-item issue register](research/TECHNICAL_DEBT.md) gives severity, evidence, effort and closure tests. Do independent work in parallel where safety and data access permit.

1. Resolve the CT identity, range, input protection and isolation with a qualified reviewer. Record the highest undistorted peak under each tested condition.
2. Calibrate synchronized current and voltage against a traceable analyzer. Keep VA, W, VAh and Wh distinct in storage and display.
3. Record continuous independent transitions, reference power, clock uncertainty and quiet periods. Include events that the device misses.
4. Freeze identity, consent and source rights. Separate homes, units, sessions, unknown families and background donors before training.
5. Compare confidence-only and distance rejection at matched coverage on unseen data. Retain failures by appliance type.
6. Measure the blind interval during capture, inference and serial writes. Sweep small steps, overlaps and changing backgrounds.
7. Propagate missing samples and clipping through tracker updates. Measure MCU timing, peak memory, power and radio contention.
8. Finish uptime and recovery tests. The deadline patch covers detector lockout. UTC rollover, full tracker slots and interrupted storage still need tests.
9. Validate offline display, access control, update recovery and privacy under loss of power and network. Conduct approved discovery interviews.
10. Obtain written regulatory scope, sensor evidence and manufacturing terms. Require test fixtures, support capacity and independent sign-off before any release.

## Work completed and next release conditions

|Phase and changed files|Delivered in this branch|Next owner action and outstanding evidence|
|---|---|---|
|0 · [Audit](research/REPOSITORY_AUDIT.md), [architecture](research/CURRENT_SYSTEM_ARCHITECTURE.md), [baseline](research/VERIFIED_BASELINE.md), [issues](research/TECHNICAL_DEBT.md), [frozen.py](../experiments/frozen.py)|Inventoried 274 tracked files at base, ran the build and legacy tests, recovered hashes in temporary storage.|Research lead to repeat on a second machine and reconcile legacy boot IDs, collection rights and missing provenance.|
|1, 12 · [Review](research/LITERATURE_REVIEW.md), [43 papers](research/PAPER_MATRIX.csv), [BibTeX](research/REFERENCES.bib), [ranked questions](research/RESEARCH_GAPS.md), [protocol](research/RESEARCH_PROPOSAL.md), [paper plan](research/PUBLICATION.md)|Selected rejection under household and sensor changes as primary and paired voltage benefit as secondary. Metadata and abstract screening have explicit gaps.|Read closest full methods, reproduce prior comparators and verify venue terms before selection. Lock the held-out evaluation with an independent custodian.|
|2, 11 · [Alternatives](product/COMPETITOR_ANALYSIS.md), [discovery](product/MARKET_VALIDATION.md), [requirements](product/PRODUCT_REQUIREMENTS.md), [commercial plan](product/COMMERCIALIZATION.md)|Defined an aggregate-first proposition, optional experimental labels, interview questions, demo and launch tests.|Product owner to compare high-usage households and small businesses with consent, check installed price and document refusals.|
|3 · [Options](hardware/ARCHITECTURE_COMPARISON.md), [interfaces](hardware/HARDWARE_ARCHITECTURE.md), [BOM](hardware/BOM.csv), [calibration](hardware/CALIBRATION_PLAN.md), [hazards](hardware/SAFETY_RISKS.md)|Compared A, B and C. Proposed B with independent isolated sensors, simultaneous conversion and the C3 at 4,000 pairs/s.|Qualified engineer to review sensor and fixture evidence, sign safe limits and arrange a calibrated laboratory before energization.|
|4–6 · [Numerics](../experiments/measurement.py), [benchmark](../experiments/benchmark.py), [CNN](../experiments/temporal.py), [relay reader](../experiments/relay.py), [C++ replay](../experiments/relay_replay.cpp), [scorer](../experiments/protocol.py), [tests](../experiments/), [results](experiments/results/)|Added synthetic checks, grouped comparisons, single-heater replay, trial validation and one-to-one scoring. [Runbook](experiments/EXPERIMENT_PLAN.md) separates development from confirmatory evidence.|Data lead to enforce the [bundle contract](experiments/DATASET_PROTOCOL.md), [metrics](experiments/METRICS.md) and [test matrix](experiments/TEST_MATRIX.csv). [Pilot](experiments/PILOT_PROTOCOL.md) depends on written approvals and consent.|
|7 · [Detector](../firmware/nilm_monitor/NILM_Monitor/detector.h), [deadline test](../firmware/nilm_monitor/tests/deadline_test.cpp), [label reader](../firmware/nilm_monitor/tests/bg_test.cpp), [mix replay](../firmware/nilm_monitor/tests/mix_test.py), [firmware notes](../firmware/nilm_monitor/README.md), [production plan](firmware/PRODUCTION_PLAN.md)|Reproduced day-25 trigger lockout before fixing it. Repaired the six-label replay of nine-class outputs and separated new runs from historical evidence.|Embedded lead to review the timer diff and test on an authorized isolated rig. Record boot identity, rollover, busy gaps, stress and power interruptions. Secure fleet functions remain design work.|
|8 · [Dashboard](../dashboard/index.html), [application](../dashboard/app.js), [styles](../dashboard/style.css), [units and tariffs](../dashboard/energy.js), [tests](../dashboard/energy.test.js), [service contract](product/MVP_SCOPE.md)|Browser checks at desktop and 390 px, history and naming, plus local log replay. Simulated data and the dated 30-day tariff scenario are labeled.|Systems lead to validate authenticated live integration, missing intervals and recovery. No live gateway or cloud connection was tested.|
|9–10 · [Applicability](compliance/READINESS.md), [matrix](compliance/CERTIFICATION_MATRIX.csv), [economics](manufacturing/ECONOMICS.md), [costs](../experiments/costs.py), [lots](manufacturing/UNIT_COSTS.csv)|Separated awareness from settlement use. Computed five volume scenarios. All certification allowances are estimates.|Compliance and quality leads to confirm applicable editions, lab scope, local approvals, production calibration, yields and traceability.|
|13 · [Plan and decisions](execution/ROADMAP.md), [weeks](execution/WEEKLY_TASKS.csv), [milestones](execution/MILESTONES.csv), [budget](execution/BUDGET.csv), [CI](../.github/workflows/ci.yml), [ignore rules](../.gitignore), [root](../README.md) and [docs](README.md) indexes|Scheduled 52 weeks and 1,024 engineering hours. Added offline checks to CI. Cash scenario LKR 2.17–9.40 million before contingency and labor.|Owner to review the first 30 days of actions, external capacity and affordability. Shift dates when evidence is delayed. No spend authorized.|

## Reproduce and inspect

Use the [pinned Python dependencies](../requirements.txt) in a 3.11 environment from the repository root. Use a fresh output path per benchmark. The commands below do not require the ignored public waveform cache. The development comparison uses the tracked v4 feature table.

```sh
python tools/check_data.py
python -m unittest discover -s experiments
python -m experiments.benchmark experiments/runs/review-001
python -m experiments.costs
node --test dashboard/energy.test.js
pio run -d firmware/nilm_monitor
python -m http.server 8797 --bind 127.0.0.1 --directory dashboard
```

Open [the local dashboard](http://127.0.0.1:8797/) while the server runs. Use the file picker to replay `data/local/logs/viewer_20260927_101731.log`. Processing stays in the browser. Stop the server with Ctrl+C. For cached inputs follow [hash reproduction](research/VERIFIED_BASELINE.md) and the [detailed experiments](experiments/EXPERIMENT_PLAN.md). Keep all new raw captures out of the checkout.

**Local verification** On Windows, 39 historical lab, eight public-comparison and 24 new Python tests passed. Four Node tests and the C++ detector, tracker and deadline suites passed. The nine model self-tests also passed. The repaired background test ran 460 clean cases plus mixtures. See the [firmware instructions](../firmware/nilm_monitor/README.md) and [workflow](../.github/workflows/ci.yml) for host commands. Hosted Linux CI was not run here.

|ESP32-C3 build|Static RAM / 327,680 B|Application flash / 1,310,720 B|
|---|---:|---:|
|Base|94,076|626,278|
|With deadline fix|94,092|626,380|

The increase is 16 B RAM and 102 B flash. Peak heap, CPU load, end-to-end latency, true energy accuracy and board power require measurements. No change to sample rate, acquisition, classifier weights or feature definitions. No edits to historical captures, archived model files or recorded results.
