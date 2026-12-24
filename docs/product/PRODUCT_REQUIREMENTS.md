# Energy awareness for Sri Lanka · requirements v0.1

Decision hypothesis 18 December 2026. All numbers below are **proposed targets**. The current prototype supplies neither measured active energy nor household validation. [Competitor evidence](COMPETITOR_ANALYSIS.md) and [interview design](MARKET_VALIDATION.md) precede hardware freeze.

|Choice|Customer outcome|Constraint|Decision|
|---|---|---|---|
|A. Local whole-house monitor|See actual usage, spikes, daily Wh and cost scenarios when internet fails|Cheaper cloud products, needs traceable metrology|First paid proposition if validated|
|B. Automatic appliance labels|Explain a change without branch sensors|Unknown acceptance, similar heaters|Opt-in supervised research only|
|C. Personalization and analytics|Correct frequent devices and see duration|Annotation burden, drift, security|Defer learning. Test display names now|
|D. Commercial anomaly monitoring|Find after-hours waste or longer compressor cycles|Mixed phase, accountability and support|Parallel interviews. No fault alarms or revenue forecast|

**Initial segment hypothesis** Single-phase owner-occupied homes reporting high or unpredictable usage with permission for qualified installation. Compare small shops with measurable overnight loads. No segment's willingness to pay established. Sell direct through qualified contractors without a mandatory subscription. Avoid panel access by residents. No switching, protection, billing, settlement or safety alarm function.

|ID|Requirement and acceptance test|
|---|---|
|F1|Display signed live W, Vrms, Irms, PF, daily and monthly import kWh. Integrate simultaneous samples. Reference comparison before enabling Wh. Flag missing intervals and invalid data. Never turn estimated VA into W.|
|F2|30-day D-1 scenario for supported dates with transparent schedule and units, opt-out and no bill guarantee. Test block boundaries, stale rate, export and missing data. Disable unsupported tariffs.|
|F3|Local phone/desktop UI, rolling history, export, named sessions, unknowns, confidence, status, alerts, calibration ID, learning state, clock quality and last contact. Support English initially, test Sinhala and Tamil labels before sale.|
|F4|Optional hypotheses only after evidence. Initial end-to-end lab targets for ≥.2 A and isolated changes spaced ≥3 s are precision and recall ≥.95, ≤.1 false/hour, p95 delivery ≤1.5 s and maximum 2 s in declared regime. Report other cases separately.|
|F5|Optional label gate targets macro F1 ≥.80 on known groups, ≥90% among answers, ≥60% coverage and ≤10% equal-type false acceptance. Count unknowns and errors independently.|
|N1|230 V / 50 Hz single phase, proposed .5–30 A accuracy range, extend only on a qualified higher SKU. ≤2% guarded aggregate import Wh error for ≥100 Wh and PF ≥.5. Characterize low end and nonlinearity.|
|N2|2.4 GHz local Wi-Fi, no WAN needed. 1 s display refresh, p95 local update <2 s. At least 30 days of minute summaries and 12 months daily, recover offline without duplicate intervals. Report gaps after reset within 60 s.|
|N3|30-day soak with ≥99.5% usable acquisition time, ≤1 minute uncheckpointed energy lost per power cut, no silent overruns. ≤1.5 W mean input over a representative day. Five-year design and security support target, 12-month service/warranty proposal subject to statutory review.|
|N4|No universal credentials, consent before sharing, mutually authenticated device transport, signed boot, updates and recovery, ownership transfer and erasure. Test unpaired, replayed, revoked and rollback cases.|
|N5|Qualified installation, approved enclosure and accessories, written clearance and emergency support. Factory traceability by serial and sensor set. Target ≥95% first-pass yield in a 100-unit qualification lot.|
|B1|Test LKR 29,900 hardware direct excluding qualified installation and taxes. Target BOM ≤LKR 10,000 at 1,000 and loaded ≤20,930 for 30% gross margin. No volume commitment until quotes, order-intent and service evidence. See [economics](../manufacturing/ECONOMICS.md).|

Release requires safety, regulatory, accuracy, privacy, support, reliability and unit economics sign-offs together. Exclude automatic naming from the commercial claim until F4 and F5 pass independently.
