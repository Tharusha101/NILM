# Publication decision · 18 December 2026

**Hold submission.** Reproducible artifact and development results exist. Independent site-level labels, calibrated reference, resource qualification, third-party replication, licensing, ethics approval and a defensible contribution beyond [Yan et al.](https://doi.org/10.1016/j.engappai.2026.115509) are missing. Failure of a prespecified gate is a result worth reporting.

## Venue checks

|Venue|Fit and evidence|Decision|
|---|---|---|
|IEEE International Instrumentation and Measurement Technology Conference|[2027 CFP](https://i2mtc.ieee-ims.org/2027/authors/call-for-papers), [full paper deadline 18 December 2026](https://i2mtc.ieee-ims.org/2027/events/full-paper-submission-deadline/). Measurement, hardware and experimental reproducibility. [Author instructions](https://i2mtc.ieee-ims.org/2027/full-paper-authors-instructions) require publication-covering registration and Xplore-compatible preparation. [Registration](https://i2mtc.ieee-ims.org/2027/registration-information) lists placeholder base fees at check. No separate OA amount or guaranteed future indexing verified.|Do not rush today's deadline. Consider a subsequent call only when published, confirm presentation, indexing, eligibility, fees and page terms afresh.|
|[Sensors](https://www.mdpi.com/journal/sensors)|Sensor instrumentation and evaluation fit if calibrated. Publisher lists Scopus, SCIE and Ei Compendex. [Open-access APC](https://www.mdpi.com/journal/sensors/apc) CHF 2,600 on acceptance at check, before possible taxes/discounts. [Author rules](https://www.mdpi.com/journal/sensors/instructions) include ethics, data and reproducibility. Ordinary submission, no single conference deadline found.|Candidate full paper if evidence and funding support it. Confirm index status independently, data-sharing exceptions and current AI disclosure requirements before submission.|
|[IEEE Transactions on Instrumentation and Measurement](https://ieee-ims.org/publication/ieee-tim)|Stretch venue if measurement science and uncertainty dominate, supported by related N13, N37–39. No special issue assumed. Current independent indexing, applicable page/overlength and optional OA fees not established here.|Do not budget or choose until current publisher schedule and institutional agreements are verified.|

No simultaneous submission. Obtain author approval and contribution declarations, research ethics and de-identification review, publication rights, funding and conflict disclosures. Recheck generative-assistance disclosure, repository archival, data licensing, conference extensions, reuse and embargo rules for chosen venue. Track blinded manuscript and public artifacts separately.

## Paper blueprint for evidence review

**Title A** Unknown-load rejection at fixed coverage on a 50 Hz embedded monitor across household and sensor shifts

**Title B** What synchronized voltage changes in event-based appliance monitoring under a microcontroller memory budget

**Abstract plan** State task and risk of confidently naming a new load. Specify the paired detector, held-out homes, units and unknown families and locked operating point. Give effect and interval for type-weighted rejection, known coverage, latency, memory, missing time and independent Wh error only when observed. Conclude within tested conditions.

**I. Introduction.** An appliance label can be wrong even when the aggregate current measurement is precise. A user acts on the displayed decisions, so selective accuracy without coverage leaves a key risk unmeasured. Event sensing from one current channel is attractive on low-cost controllers, but sensor gain, phase and unseen electronics may change its safe operating point. Establish this against distinct unknown-detection, device-transfer and metering literature [N01–04, N11–13, N27, N36–41](PAPER_MATRIX.csv).

**II. Gap and objectives.** Define H1, H2 and minimum useful effect exactly as in the [protocol](RESEARCH_PROPOSAL.md). Include the published normalized-distance comparator, a score-only coverage match and an unmodified device comparator. Distinguish new findings from implementations of known methods.

**III. Measurement system.** Publish as-built diagram, range and phase limits, bandwidth, sample counter and fault semantics, ADC calibration, filter delay, uncertainty propagation, synchronized truth, power budget and device compiler flags. Describe any deviation from [architecture B](../hardware/HARDWARE_ARCHITECTURE.md).

**IV. Dataset and experiment.** Include flow diagram from eligible homes through exclusions and consent. Report distinct units, labels, negative hours, annotation disagreement, unseen families and number of simultaneous transitions. Lock site and family holdouts, feature selection, donor ancestry, personalization support order, seeds and final test custodian. Include data statement and digest-only manifests if raw sharing is restricted.

**V. Results.** The [development table](../experiments/EXPERIMENT_PLAN.md) is exploratory. Populate the following only after independent testing.

|Locked comparison|Sites / units|Type FAR and paired 95% change|Coverage / answered accuracy|Event F1 / FP per h|Wh MAE / SAE|p95 latency / memory / joules|
|---|---|---|---|---|---|---|
|Shipped current baseline|pending|pending|pending|pending|unavailable for current-only|pending|
|Matched score and L2NC controls|pending|pending|pending|pending|unavailable for current-only|pending|
|Current plus veto|pending|pending|pending|pending|unavailable for current-only|pending|
|Paired VI features and metrology|pending|pending|pending|pending|pending|pending|

**VI. Ablations and discussion.** Cross sensor × feature × model with fixed incidents. Separate startup, subtraction, donor policy, personalized examples, phase and gain. Discuss heater equivalence, fan misses, humidifier dominance, residual air-pump failures, omitted transients and host-to-C3 discrepancy. Report negative controls and uncertainty even when unsuccessful.

**VII. Limitations and future work.** Bound claims to geography, instrument range, observed population and uptime. Do not claim savings, general safety, fault detection or utility-meter equivalence. Require an independent rerun of public pipeline plus external holdout and released environment manifest. Format numbered citations in order of first use from [verified identifiers](REFERENCES.bib), check author names and pages against full texts and exclude unreviewed comparisons from quantitative synthesis.
