# Firmware path and HIL acceptance

The current [architecture](../research/CURRENT_SYSTEM_ARCHITECTURE.md) remains the reference. Only elapsed-deadline handling was changed in the live detector on this experimental branch. deadline_test.cpp failed at a simulated day-25 step before the change. After the fix, expiration is latched on the first subsequent cycle, including during analysis. The signed wrap-equivalent test assumes delays and polling gaps below 2^31 ms. This does not repair serial UTC rollover or every tracker sentinel. Preserve timer frequency, ADC, trigger rule, feature ABI, labels and bit parity for v4.

## Proposed separation and ownership

|Module|Owner and interface|Failure behavior|
|---|---|---|
|Acquisition|Sole ISR/priority-task producer, monotonic sample counter, ADC frame with tick, rails, V/I, CRC and calibration ID. No logging, network or allocation on hot path.|Bounded DMA or SPSC ring with sequence gaps. Count missed interrupts separately from physical-time violations, propagate pre and post health.|
|DSP|Single worker owns phase and static template scratch. Publish immutable window summaries and calibrated P/Wh blocks with validity.|Reject bad window, never extrapolate over lost samples. Record unsupported signal and alias risk.|
|Detector|One cycle owner, publish trigger ID and pre/post buffer lease. Version every threshold. Background and level capture replayed from fixed sequences.|Two-buffer candidate only after memory profile. Explicit busy, discarded, late and restart counters.|
|Classifier|On immutable windows, signed model manifest (features, layout, units, model, hash, minimum firmware and memory). Boot golden vectors and known-good fallback.|Unknown on quality, gate or timeout. Disable label path on failed self-test, retain only separately verified measurement.|
|Tracker|One ordered consumer. Account by sample time, separate state from active aggregate integrator.|Table-full, ambiguous OFFs, stage merges and unassigned energy explicit. Never force labels to balance totals.|
|Storage|Append-only capped flash journal with record length, monotone sequence, CRC, two-slot generation counter, encrypted configuration, periodic energy checkpoint and schema migrations.|Recover last complete page, retain loss markers, wear estimate from actual write rates. Missing calibration disables Wh.|
|Communication|USB compatibility bridge, optional provisioned LAN worker with bounded queue and backoff, dedup by device/boot/stream/seq.|Drop low-priority diagnostics first. No network waits in sample path. Validate length and versions.|
|Diagnostics|Nonblocking snapshots under short critical sections, task high-water, reset reason, queue fill, watchdog liveness and counters.|Watchdog serviced by progress, safe mode after reset loop. No raw remote telemetry by default.|

## Recovery and security design, pending implementation

Use a boot-specific monotonic 64-bit axis, immutable sample index and segmented offsets to UTC from trusted time sync. Record offset uncertainty and adjustments. Never revise historical durations on a clock step. Keep local operation during Wi-Fi loss, use jittered bounded reconnects. Reconcile stored energy and event IDs before draining queues. Test worst-case flash erase while sampling before enabling storage.

Select supported SDK after compatibility spike. Review [Espressif C3 security overview](https://docs.espressif.com/projects/esp-idf/en/stable/esp32c3/security/security.html) and [provisioning API](https://docs.espressif.com/projects/esp-idf/en/latest/esp32c3/api-reference/provisioning/provisioning.html). These guides are not proof of feature support in pinned Arduino 2.0.17. Require unique device certificates, local proof of possession, protected key custody, secure boot v2, release-mode flash encryption, encrypted credentials, signed A/B OTA, anti-rollback policy and signed version-compatible model bundles. Test trial image, health confirmation and fallback before advancing anti-rollback state. Irreversible production security settings await reviewed provisioning and RMA process. Do not enable eFuses or distribute secrets from development builds.

## HIL matrix · all pending

1. Isolated known source plus logic analyzer on safe digital side. Compare 4,000 samples/s, jitter and counter truth during inference, USB disconnect, maximal raw traffic, radio scanning, packet loss and writes. Initial gate zero silent drops, quality invalidates every affected capture and no gap >375 µs in accepted captures.
2. Inject buffer wrap, simultaneous faults, overrange, flatline, resets, out-of-order records, eight/nine simultaneous devices and switches through capture boundaries. Verify health attribution, bounded queues and known-good parity. Stress timing at ~25 and ~50 days with virtual clocks and actual 30-day soak.
3. Run 100 randomized low-voltage interruptions during checkpoint, config migration, log rollover and staged OTA. Include corrupt CRC, truncated headers, wrong signature, channel mismatch, expired identity, lost time source and storage full. No unsigned boot, cross-device data, duplicated Wh or unmarked loss. Time and quantify recovery.
4. Profile peak stacks, free heap, CPU load by task, flash slots, p95 and maximum times, average and peak power and joules per inference. Release only to [product requirements](../product/PRODUCT_REQUIREMENTS.md). Archive fixture version, trace, instrument IDs, seed, initial state, boot reason, expected vs actual, result and reviewer per trial.
