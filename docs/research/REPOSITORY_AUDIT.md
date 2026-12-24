# Repository audit · 18 December 2026

**Disposition** Preserve the prototype. Suitable for waveform replay and supervised, isolated laboratory research. Hold household installations, accuracy claims, publication as a validated system and sale.

Audited the clean local checkout of [Tharusha101/NILM](https://github.com/Tharusha101/NILM), branch restructure at dcb0d8a2345d7260db19769893c982f726d00a0e. Local main was 6ae6095. Work branched to codex/nilm-evidence. No assumption that the remote or a particular physical unit matches this tree.

## Scope and evidence

All 274 tracked files were read programmatically for inventory, including parsing JSON, traversing CSVs and compiling active Python source. Detailed review focused on the live acquisition-to-output path, training, report provenance, validation and tests. Generated arrays and archive binaries were treated as artifacts, not line-by-line source reviews. The ignored public tree contained 10,047 files (10,581,526,292 bytes). Cached snippets support replay. No independent origin or consent verification of that entire collection.

| Area at base | Evidence and interpretation |
|---|---|
| firmware/ (20) | Only firmware/nilm_monitor/platformio.ini selects the active C3 sketch. Follow config.h → MCP3202.h → NILM_Monitor.ino → detector/background → nilm_model/feature_v4/model_v4 → tracker. See [implementation](CURRENT_SYSTEM_ARCHITECTURE.md). Firmware README's 6-class 92%, 388 KB flash and mix figures are legacy. |
| ml/ (36) | Former kettle_validation_lab/model_v4 is now ml/model_v4. WHITED depends on ml/whited_model_v3/cache.py and ignored arrays. TDHA uses partial ranged downloads, CSV scaling and polyphase 5/64 resampling, discards most raw voltage. Local raw events are selected by boot, event and user label. Extraction and group weighting audited against exported header and JSON. |
| data/ (15) | Eleven logs, labels, appliances and sessions plus README. Raw dumps are triggered excerpts. The last two logs contain only headers. No house IDs or independent continuous truth. Missing make/model data cannot be inferred from amplitude. |
| tools/ (5) | Current equivalent of scripts/ is tools/. Desktop viewer renders VA/VAh, exports logs, accepts serial data. check_data validates links. watch, record and analyze are acquisition aids, not reference instruments. No deployed web API. |
| hardware/ (1), docs/ (17) | Handoff, capture contract, planning and dated audits. No signed schematic, netlist, sensor serials, acquisition clock characterization, calibration certificate, approved PCB or enclosure. Historical ADC and H3 audit addressed a different logger. |
| kettle_validation_lab/ (91) | Historical detector/validator, public comparison, public model, WHITED v1/v2, firmware audit and test reports. Keep separate. The v1 report's grouped 37/80 correct and 28/30 among answers illustrate the coverage problem. Do not pool across tasks. |
| archive/ (82) | Earlier acquisition, v3 rollback headers, model demos, packaging scripts, starter CSV and offline experiments. Reference only. Keep v3 cache dependency distinct from archived firmware. |
| Other (12) | Root guide, launcher, requirements, attributes, CI and metadata. CI builds and exercises part of the host path. Local execution establishes no hosted CI result. No root licence, ownership grant or combined dataset distribution clearance found. |

## Historical chain

The September kettle CSV and starter copy hash to 6af2b857b1ed763a018a52bd51be68c9656c4207a295f630874e00792bf60cee (SHA-256). Five sessions, 100 summaries, 50 each direction. Preserve flags 6, 22, 26, 36. The [comparison report](../../kettle_validation_lab/public_comparison/reports/REPORT.md) compares 89 WHITED kettle files in nine groups with 100 summaries. Unflagged local loaded median 4.467 A and partial THD 2.942% versus nearest-current group's 4.539 A and 0.9344% partial THD. The 1.375% figure is a median across groups. Neither establishes calibration. See [H3 review](../THIRD_HARMONIC_REVIEW.md) for the unresolved sensor/window confound. Preserve [lab results](../../kettle_validation_lab/reports/RESULTS.md) and historical reports as written.

## Decision

The strongest evidence is arithmetic reproducibility. The weakest link is what the selected examples represent. Prioritize independently timestamped truth, held-out identities, unknown acceptance and quality-aware measurement. Preserve legacy v4 as the comparator. Read [verified baseline](VERIFIED_BASELINE.md) and [ranked findings](TECHNICAL_DEBT.md) before changing thresholds.
