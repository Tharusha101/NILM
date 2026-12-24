# Risk register and stop gates

Treat each condition as unresolved until signed evidence exists. All mains-facing design, PCB layout, insulation, installation, removal and fault testing require qualified engineers and applicable independent laboratory review. Do not open or work on energized panels. A non-contact sensor does not make the installation safe for a consumer. Keep research on enclosed, approved, isolated sources.

|ID / initial severity|Hazard and consequence|Mitigation and release evidence|Owner|
|---|---|---|---|
|S1 Critical|Unknown CT insulation or inaccessible category data, shock|Certified assembly for intended location, qualified evaluation of separation, cable integrity, maximum service, handling and fault category|Safety engineer|
|S2 Critical|Wrong burden or open secondary, hazardous voltage and heat|Use approved inherently protected voltage-output CT with integral burden, keyed connections, reject unsafe accessory and open-circuit fault evidence gaps|Hardware lead|
|S3 Critical|Voltage reference, PSU or debugging link bridges isolation|External approved isolated accessories. End-to-end safety review including USB, common-mode stress and abnormal single fault tests|Safety lab|
|S4 Critical|Overheating, loose connection, unsuitable plastic, fire|Material traceability, stress, temperature derating, airflow, abnormal load, retention and fault protection reviewed across max ambient|Mechanical lead|
|S5 High|Surge, ESD, EFT, conducted or radiated coupling compromises operation|Lab-selected levels and environments. Verify safe recovery, alarms for data loss and immunity during radio traffic|EMC lead|
|S6 High|Saturation, reversed sensor, wrong phase, mixed conductors or unexpected export|Qualified survey and commissioning checklist, calibrated polarity/range self-check, disable invalid claims and withhold bill|Metrology lead|
|S7 High|Occupancy patterns, unauthorized access or bad firmware update|Minimize, encrypt, enforce roles, security review, incident and revocation drill before pilot|Security lead|
|S8 High|User interprets label or alert as protective or billing decision|Explicit UI and manual limits, human comprehension tests, no automatic switching or settlement|Product lead|
|S9 Medium|Supply substitution changes burden, EMC or gain|Approved parts list, change control, lot retention, requalification by risk including pilot stop|Quality lead|

**Gate order** Hold procurement of regulated samples until permit screening. Require documented hazard review before construction, independent design review before energized qualification by a laboratory, and written clearance, competent installation, support and informed consent before any site pilot. Quarantine all affected serials after a serious near miss. Sales require final reviewed product, labels, local approvals, traceable quality system and end-of-life route. [Regulatory triage](../compliance/READINESS.md).
