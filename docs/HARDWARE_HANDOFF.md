# Hardware teammate handoff

Your first deliverable is **reliable, documented current acquisition plus a
continuous kettle recording**. The software teammate can develop and evaluate
event detection from that recording while you improve the hardware/firmware.

## What is already available

The isolated Python lab validates 100 kettle event summaries and includes an
offline current-change detector. All 39 tests pass, and a synthetic signal
produces one ON and one OFF event. This does not validate the existing hardware
or prove that real kettle events are detected reliably.

Please investigate original events 6, 22, 26 and 36 if their waveform captures
or experiment notes still exist. They have reduced OFF current; some also have
high crest factor or THD. Do not delete or relabel them without evidence.

## Confirm before implementing board-specific acquisition

| Item | Currently reported | Evidence to commit |
| --- | --- | --- |
| Board | ESP32-C3 SuperMini, corrected by user 2026-09-08 | Board revision and selected build target |
| Sensor | CT nominally 30 A : 1 V | Part number, datasheet and approved input arrangement |
| Conditioning | MCP6002; nominal bias around 1.65 V | Schematic, component values and measured bias/gain |
| ADC | MCP3202 external SPI ADC | Actual part, reference/supply values, channel and input limits |
| Connections | Sketch uses SCK=4, MISO=5, MOSI=6, CS=7 | Verify against actual C3 SuperMini wiring; the classic ESP32 flash-pin restriction does not apply |
| Sampling | Target 4,000 samples/s | Measured rate, timing statistics and missing-sample count |
| Mains | Not confirmed | Actual frequency and nominal voltage |
| Calibration | Not supplied | Reference readings, conversion equation, coefficients and version |

Use the approved isolated measurement setup described in the starter brief.
This handoff is not a mains-wiring guide; any mains-side work requires a suitably
qualified person and the component manufacturers' requirements.

## Suggested implementation order

1. Commit the existing acquisition sketch/project before rewriting it. Include
   its build instructions, exact board selection and library/tool versions in
   `firmware/esp32/README.md`. Keep credentials out of tracked configuration.
2. Document the schematic and calibration under `hardware/`. Record conversion
   from ADC code to voltage, removal of measured bias, and calibrated signed
   current. The nominal CT ratio alone is not a complete calibration.
3. Acquire samples at the target rate with sample timing independent of logging.
   Use buffering/batched transport and report buffer overruns or dropped samples.
   Save raw ADC captures too when practical; do not label ADC codes as amperes.
4. Measure no-load noise, reference-load RMS, clipping margin and timing. Record
   the results rather than assuming 4 kHz or a nominal analog bias was achieved.
5. Export a continuous calibrated recording in
   [the agreed draft interface](CAPTURE_INTERFACE.md), with session metadata and
   an independent switching timeline. Do not send only detected events: that
   would hide misses and false alarms from software evaluation.
6. Once recording works, prototype on-device RMS/event triggering in an isolated
   firmware experiment. Compare exported RMS and event times with the Python
   output before incorporating it into final firmware.

The Python detector's 0.5 A trigger, 0.15 A release, three-window persistence and
two-window lockout are provisional. Do not treat them as measured requirements
or deploy them as a final kettle detector without recorded-data evaluation.

## First capture to hand over

- A stable initial baseline, at least several seconds before the first action.
- Normal kettle ON/OFF operation and, in a separate documented run, natural
  automatic cutoff after boiling. Follow the appliance's operating instructions.
- Idle periods before/between/after events, retained in the continuous recording.
- A manually recorded or independently instrumented event timeline with known
  clock alignment and timing uncertainty. Never derive truth labels from the
  event detector being evaluated.
- A note of other active loads, relevant kettle state, calibration/firmware
  versions, and any disconnect, reboot or missing-sample interval.

Keep sessions separate. Do not turn the existing 100 summaries into artificial
waveforms, and do not combine captures across a reboot into one continuous log.
Initial captures prove integration; separate sessions and longer no-event runs
will be needed for meaningful detection metrics.

## Done for the first hardware milestone

- Another student can build the checked-in firmware for the identified board.
- The schematic, pin table and measured current conversion are documented.
- Timing, clipping/noise observations and sample losses are reported.
- One complete capture, metadata and independent label timeline are delivered.
- The software lab reads the prepared capture and produces candidate events.

The shared next step is comparing those candidates against independent labels.
The starter brief proposes recall >=95%, duplicates <1% and stable-load false
alarms <1/hour as provisional targets; agree the matching tolerance, formulas
and sufficiently long evaluation recordings before claiming those targets.
