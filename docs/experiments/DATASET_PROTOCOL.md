# Immutable trial bundles · nilm-trial-1

Keep raw recordings outside Git in access-controlled encrypted storage. Use anonymous random site and device codes, no address, contact, Wi-Fi key or resident name. Keep consent linkage separately. Use one UTC-aligned acquisition with offsets preserved per bundle. A new correction creates a version with parent digest, change reason, author and review date. Never relabel raw originals. Historical labels remain exploratory.

## Folder contract for experiments.protocol

- capture.csv is the original continuous signal export. Use [capture draft](../CAPTURE_INTERFACE.md) or document a versioned adapter. For paired metrology supply timestamp_s,current_a,voltage_v,clipped. Record continuous reference power separately including uncertainty and missing intervals.
- truth.csv has timestamp_s,event_type,appliance,appliance_instance,label_source,reference_w. ON/OFF, electrical transition relative to capture start, aligned external power immediately after transition. Allowed sources are reference_meter, smart_plug, video and relay_logger. Corroborate command or visual events with power changes. Use headers only for witnessed quiet periods. Do not label from the monitor.
- predictions.csv has timestamp_s,event_type,delivered_s. Use capture-relative trigger time and separate decision arrival. Log whole hours including negative intervals. Treat reboots as boundaries. Missing delivery times stay empty.
- manifest.json example below is a template. Replace all example values and digests with observed data. Hash both files as bytes (SHA-256), sign the manifest independently and lock before scoring. Version prediction files separately with model and source digests.

```json
{
  "version": "nilm-trial-1", "session": "EXAMPLE-S1", "house": "H1",
  "recorded_at": "2026-12-18T12:00:00+05:30", "device": "D1",
  "firmware": "git-sha", "calibration": "certificate-id", "reference_meter": "asset-id",
  "appliances": {"F1":"maker and physical model"}, "fs_hz": 4000, "duration_s": 120,
  "uncertainty_s": 0.02, "tolerance_s": 0.1,
  "sha256": {"truth.csv":"digest","capture.csv":"digest"},
  "environment": {"temperature_c":null,"supply_hz":null,"background":null}
}
```

Validator checks hashes, metadata subset, label-source allowlist, model inventory, finite powers, matching window and event times. It cannot prove provenance, real simultaneity or file completeness. Record actual sample count, expected count, jitter, rail hits, polarity, ADC scales, session pauses, firmware revision, code digest, CT serial, model hash, environmental changes, clock fit residual and consent scope in the full sidecar. Require human sign-off. For windows with missing samples report lost time separately, never add artificial observations.

Before derivation freeze membership by household → physical model → unit → session → recording. Keep support examples chronologically earlier. Prohibit duplicate hashes, resampled relatives, normalization statistics, background donors, temporal context or AR features crossing outer partitions. Unknown families must also be disjoint between tuning and final trials. Produce SHA-256 manifest of every derived table, parent set, seed and tools. Old logs with blank houses must not enter a household split.
