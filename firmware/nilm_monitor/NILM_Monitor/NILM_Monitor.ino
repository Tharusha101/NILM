// =====================================================================
// NILM Monitor prototype (ESP32-C3 SuperMini + MCP3202 + CT)
//
//  sampling task (4 kHz, hardware timer)  ->  cycle RMS event detector
//     -> 400 ms before / 800 ms after capture
//     -> background subtraction (background.h)   removes loads already running
//     -> classification (nilm_model.h)            swap headers to upgrade the model
//     -> device tracking (tracker.h)              who is on, since when, energy
//     -> JSON lines on USB serial                 ready to forward to a cloud dashboard
//
// Output: one JSON object per line ("boot", "info", "event", "device_off", "status",
// "raw"). Rejected spikes are counted in status.transients. Lines starting with '#' are human notes.
// Serial commands: "time <unix_seconds>", "i" (or "info"), "status", "raw on", "raw off", "help".
//
// Board: ESP32C3 Dev Module, Arduino-ESP32 2.0.17, 160 MHz, USB CDC On Boot enabled.
// =====================================================================
#include <Arduino.h>
#include <SPI.h>
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "config.h"
#include "MCP3202.h"
#include "background.h"
#include "tracker.h"
#include "detector.h"
#include "nilm_model.h"

MCP3202 adc(PIN_CS);
float adcMidpoint = 2048.0f;

// ---------------------------------------------------------------------
// Sampling and event capture (unchanged behaviour from the tested logger)
// ---------------------------------------------------------------------
hw_timer_t *sampleTimer = NULL;
TaskHandle_t sampleTaskHandle = NULL;

uint16_t preBuffer[PRE_EVENT_SAMPLES];
uint16_t eventBuffer[EVENT_BUFFER_SIZE];
uint16_t preBufferIndex = 0;
bool preBufferFilled = false;

// Detection logic lives in detector.h (unit-tested on the PC); the sampling task
// owns the capture buffers. detMux guards detector state shared with loop().
Detector::CycleDetector detector({EVENT_THRESHOLD_MIN_A, NOISE_MULTIPLIER, NOISE_ALPHA, NOISE_CAP_A,
                                  EVENT_RELEASE_RATIO, BASELINE_ALPHA, EVENT_CONFIRM_CYCLES, MAX_WEAK_CYCLES,
                                  EVENT_COOLDOWN_MS, REJECT_COOLDOWN_MS, NOISE_FREEZE_MS,
                                  LEVEL_ALPHA, LEVEL_HOLD_MS, LEVEL_RECENT_MS, SETTLE_MS, SETTLE_FRACTION});
portMUX_TYPE detMux = portMUX_INITIALIZER_UNLOCKED;
volatile bool capturingEvent = false;
volatile bool analysisPending = false;
volatile bool eventIsOn = false;
float candidateThreshold = EVENT_THRESHOLD_MIN_A;
uint16_t postCaptureIndex = 0;
volatile uint32_t eventTriggerMs = 0;
volatile uint32_t transientCount = 0;          // rejected candidates (reported in status)
volatile bool levelChangePending = false;      // level change found by the detector
volatile float levelChangeDeltaA = 0.0f, levelChangeLevelA = 0.0f;
volatile uint32_t levelChangeMs = 0;

volatile uint32_t eventPostStartUs = 0, eventPostEndUs = 0, eventLastSampleUs = 0;
volatile uint32_t eventMaxGapUs = 0, eventLateSampleCount = 0;
volatile float eventMeasuredSampleRate = (float)SAMPLE_RATE_HZ;
uint32_t previousPhysicalSampleUs = 0;

double cycleSum = 0.0, cycleSumSquares = 0.0;
uint16_t cycleSampleCounter = 0;

// Continuous statistics for status reports (written by the sampling task).
portMUX_TYPE statMux = portMUX_INITIALIZER_UNLOCKED;
double statSumSquares = 0.0;   // sum of cycle RMS^2
uint32_t statCycles = 0;
float statMaxCycleA = 0.0f;
uint32_t statSamples = 0, statClipped = 0, statLate = 0;

inline float rawToCurrent(uint16_t raw) { return ((float)raw - adcMidpoint) * AMPS_PER_COUNT; }

void addToPreBuffer(uint16_t raw) {
  preBuffer[preBufferIndex++] = raw;
  if (preBufferIndex >= PRE_EVENT_SAMPLES) { preBufferIndex = 0; preBufferFilled = true; }
}

void copyPreEventBuffer() {
  const uint16_t firstPart = PRE_EVENT_SAMPLES - preBufferIndex;
  memcpy(&eventBuffer[0], &preBuffer[preBufferIndex], firstPart * sizeof(uint16_t));
  if (preBufferIndex > 0) memcpy(&eventBuffer[firstPart], &preBuffer[0], preBufferIndex * sizeof(uint16_t));
}

// (Re)start a capture: the last 400 ms become the pre-event part of the buffer.
void startCapture() {
  eventIsOn = detector.isOn();
  candidateThreshold = detector.candidateThreshold();
  eventTriggerMs = millis();
  copyPreEventBuffer();
  postCaptureIndex = 0;
  eventPostStartUs = eventPostEndUs = eventLastSampleUs = 0;
  eventMaxGapUs = 0; eventLateSampleCount = 0;
  capturingEvent = true;
}

void finishCycle() {
  if (cycleSampleCounter == 0) return;
  const double mean = cycleSum / cycleSampleCounter;
  double variance = cycleSumSquares / cycleSampleCounter - mean * mean;
  if (variance < 0.0) variance = 0.0;
  float cycleIrms = sqrtf((float)variance);
  if (cycleIrms < DETECTOR_NOISE_FLOOR_A) cycleIrms = 0.0f;
  cycleSum = cycleSumSquares = 0.0; cycleSampleCounter = 0;

  portENTER_CRITICAL(&statMux);
  statSumSquares += (double)cycleIrms * cycleIrms; statCycles++;
  if (cycleIrms > statMaxCycleA) statMaxCycleA = cycleIrms;
  portEXIT_CRITICAL(&statMux);

  const uint32_t now = millis();
  portENTER_CRITICAL(&detMux);
  const Detector::Action action = detector.onCycle(cycleIrms, now, analysisPending || levelChangePending, preBufferFilled);
  const float levelDelta = detector.levelChangeDelta(), level = detector.level();
  portEXIT_CRITICAL(&detMux);
  switch (action) {
    case Detector::START: startCapture(); break;
    case Detector::REJECT: capturingEvent = false; postCaptureIndex = 0; transientCount++; break;
    case Detector::LEVEL_CHANGE:
      levelChangeDeltaA = levelDelta; levelChangeLevelA = level; levelChangeMs = now; levelChangePending = true; break;
    default: break;
  }
}

void processSample(uint32_t missedTimerTicks) {
  const uint16_t raw = adc.readChannel(ADC_CHANNEL_CURRENT);
  const uint32_t sampleUs = micros();
  const uint32_t physicalGapUs = previousPhysicalSampleUs ? (uint32_t)(sampleUs - previousPhysicalSampleUs) : 0;
  previousPhysicalSampleUs = sampleUs;

  portENTER_CRITICAL(&statMux);
  statSamples++; statLate += missedTimerTicks;
  if (raw <= ADC_CLIP_LOW || raw >= ADC_CLIP_HIGH) statClipped++;
  portEXIT_CRITICAL(&statMux);

  if (capturingEvent) {
    const uint16_t destination = PRE_EVENT_SAMPLES + postCaptureIndex;
    if (postCaptureIndex == 0) { eventPostStartUs = sampleUs; eventLastSampleUs = sampleUs; }
    else {
      const uint32_t gapUs = (uint32_t)(sampleUs - eventLastSampleUs);
      if (gapUs > eventMaxGapUs) eventMaxGapUs = gapUs;
      eventLastSampleUs = sampleUs;
    }
    eventLateSampleCount += missedTimerTicks;
    if (physicalGapUs > eventMaxGapUs) eventMaxGapUs = physicalGapUs;
    if (destination < EVENT_BUFFER_SIZE) eventBuffer[destination] = raw;
    if (++postCaptureIndex >= POST_EVENT_SAMPLES) {
      eventPostEndUs = sampleUs; capturingEvent = false;
      const uint32_t elapsed = (uint32_t)(eventPostEndUs - eventPostStartUs);
      eventMeasuredSampleRate = elapsed > 0 ? ((POST_EVENT_SAMPLES - 1) * 1000000.0f) / elapsed : (float)SAMPLE_RATE_HZ;
      portENTER_CRITICAL(&detMux);
      const bool confirmed = detector.captureDone(millis());
      portEXIT_CRITICAL(&detMux);
      if (confirmed) analysisPending = true; else transientCount++;
    }
  }
  addToPreBuffer(raw);
  const float current = rawToCurrent(raw);
  cycleSum += current; cycleSumSquares += (double)current * current;
  if (++cycleSampleCounter >= CYCLE_SAMPLES) finishCycle();
}

void IRAM_ATTR onSampleTimer() {
  BaseType_t woken = pdFALSE;
  if (sampleTaskHandle != NULL) vTaskNotifyGiveFromISR(sampleTaskHandle, &woken);
  if (woken == pdTRUE) portYIELD_FROM_ISR();
}

void samplingTask(void *) {
  for (;;) {
    const uint32_t ticks = ulTaskNotifyTake(pdTRUE, portMAX_DELAY);
    if (ticks == 0) continue;
    processSample(ticks > 1 ? ticks - 1 : 0);  // never invent catch-up samples
  }
}

// ---------------------------------------------------------------------
// Monitoring state
// ---------------------------------------------------------------------
Tracker::DeviceTracker tracker({STAGED_MERGE_MS, IDLE_CLOSE_ALL_MS, OFF_MATCH_MAX_REL_ERR,
                                OFF_MATCH_MIN_ABS_A, IDLE_CURRENT_A, MAINS_NOMINAL_V,
                                RAMP_WINDOW_MS, RAMP_HOLD_MS, RECONCILE_MARGIN_A});
static float eventAmps[EVENT_BUFFER_SIZE];   // captured current (A)
static float eventDelta[EVENT_BUFFER_SIZE];  // after background removal (A)
uint32_t eventNumber = 0;
bool dumpRaw = DUMP_RAW_DEFAULT;
double epochAtBoot = 0;          // set by the "time" command; 0 = unknown
uint32_t lastInfoMs = 0;
uint32_t lastTickMs = 0, lastStatusMs = 0, transientsAtLastStatus = 0;
double intervalSumSquares = 0;   // status interval accumulators
uint32_t intervalCycles = 0;
float intervalMaxA = 0, lastSecondA = 0;
uint32_t intervalClipped = 0, intervalLate = 0, intervalSamples = 0;

void printTime(uint32_t ms) {
  Serial.printf("\"t_ms\":%lu", (unsigned long)ms);
  if (epochAtBoot > 0) Serial.printf(",\"ts\":%.3f", epochAtBoot + ms / 1000.0);
}

void printHeader(const char *type, uint32_t ms) {
  Serial.printf("{\"type\":\"%s\",\"dev\":\"%s\",", type, DEVICE_NAME);
  printTime(ms);
}

void reportClosedDevices() {
  Tracker::Device d; uint32_t offMs; Tracker::CloseReason why;
  while (tracker.nextClosed(d, offMs, why)) {
    printHeader("device_off", offMs);
    Serial.printf(",\"device_id\":%lu,\"label\":\"%s\",\"confident\":%s,\"current_a\":%.3f,"
                  "\"on_t_ms\":%lu,\"duration_s\":%.1f,\"energy_vah\":%.4f,\"steps\":%u,\"closed_by\":\"%s\"}\n",
                  (unsigned long)d.id, d.label, d.confident ? "true" : "false", d.currentA,
                  (unsigned long)d.onMs, (offMs - d.onMs) / 1000.0, d.energyVAh, d.steps,
                  Tracker::closeReasonName(why));
  }
}

// Pull the sampling task's statistics into the interval accumulators.
void collectStats() {
  portENTER_CRITICAL(&statMux);
  const double sq = statSumSquares; const uint32_t cycles = statCycles; const float mx = statMaxCycleA;
  const uint32_t samples = statSamples, clipped = statClipped, late = statLate;
  statSumSquares = 0; statCycles = 0; statMaxCycleA = 0; statSamples = statClipped = statLate = 0;
  portEXIT_CRITICAL(&statMux);
  if (cycles) lastSecondA = sqrtf((float)(sq / cycles));
  intervalSumSquares += sq; intervalCycles += cycles; intervalMaxA = fmaxf(intervalMaxA, mx);
  intervalSamples += samples; intervalClipped += clipped; intervalLate += late;
}

// Self-describing record: firmware, model, calibration and detector settings, so a log
// that was started after boot (or only passively recorded) still says what produced it.
void printInfo(uint32_t now) {
  printHeader("info", now);
  Serial.printf(",\"fw\":\"%s\",\"model\":\"%s\",\"amps_per_volt\":%.4f,\"mains_v_nominal\":%.0f,\"fs_hz\":%lu,"
                "\"uptime_s\":%lu,\"adc_mid\":%.2f,\"threshold_min_a\":%.3f,\"noise_multiplier\":%.2f,\"threshold_a\":%.3f,"
                "\"noise_a\":%.3f,\"idle_current_a\":%.3f,\"confirm_cycles\":%u,\"settle_ms\":%lu,\"cooldown_ms\":%lu,\"raw_dump\":%s}\n",
                FIRMWARE_VERSION, NilmModel::modelId(), AMPS_PER_VOLT, MAINS_NOMINAL_V, (unsigned long)SAMPLE_RATE_HZ,
                (unsigned long)(now / 1000), adcMidpoint, EVENT_THRESHOLD_MIN_A, NOISE_MULTIPLIER, detector.threshold(),
                detector.noise(), IDLE_CURRENT_A, (unsigned)EVENT_CONFIRM_CYCLES, (unsigned long)SETTLE_MS,
                (unsigned long)EVENT_COOLDOWN_MS, dumpRaw ? "true" : "false");
  lastInfoMs = now;
}

void printStatus(uint32_t now) {
  collectStats();  // counts up to now, so the sample rate and totals cover the whole interval
  const float totalA = intervalCycles ? sqrtf((float)(intervalSumSquares / intervalCycles)) : lastSecondA;
  const float seconds = (now - lastStatusMs) / 1000.0f;
  printHeader("status", now);
  Serial.printf(",\"total_a\":%.3f,\"now_a\":%.3f,\"max_cycle_a\":%.3f,\"est_power_va\":%.0f,"
                "\"tracked_a\":%.3f,\"threshold_a\":%.3f,\"noise_a\":%.3f,\"sample_rate_hz\":%.1f,\"clipped\":%lu,\"late\":%lu,\"transients\":%lu,\"running\":[",
                totalA, lastSecondA, intervalMaxA, totalA * MAINS_NOMINAL_V, tracker.trackedCurrent(), detector.threshold(), detector.noise(),
                seconds > 0 ? intervalSamples / seconds : 0.0f, (unsigned long)intervalClipped, (unsigned long)intervalLate,
                (unsigned long)(transientCount - transientsAtLastStatus));
  bool first = true;
  for (unsigned i = 0; i < Tracker::MAX_DEVICES; ++i) {
    const Tracker::Device &d = tracker.device(i);
    if (!d.active) continue;
    Serial.printf("%s{\"device_id\":%lu,\"label\":\"%s\",\"confident\":%s,\"current_a\":%.3f,\"on_for_s\":%.0f,\"energy_vah\":%.4f}",
                  first ? "" : ",", (unsigned long)d.id, d.label, d.confident ? "true" : "false", d.currentA,
                  (now - d.onMs) / 1000.0, d.energyVAh);
    first = false;
  }
  Serial.print("]}\n");
  intervalSumSquares = 0; intervalCycles = 0; intervalMaxA = 0;
  intervalSamples = intervalClipped = intervalLate = 0;
  transientsAtLastStatus = transientCount;
  lastStatusMs = now;
}

// ---------------------------------------------------------------------
// Event analysis
// ---------------------------------------------------------------------
void analyseEvent() {
  const uint32_t analysisStartMs = millis();
  ++eventNumber;
  const uint32_t eventMs = eventTriggerMs;
  const bool on = eventIsOn;

  // Capture quality.
  uint32_t clipped = 0;
  for (unsigned i = 0; i < EVENT_BUFFER_SIZE; ++i) {
    if (eventBuffer[i] <= ADC_CLIP_LOW || eventBuffer[i] >= ADC_CLIP_HIGH) ++clipped;
    eventAmps[i] = rawToCurrent(eventBuffer[i]);
  }
  const float fs = eventMeasuredSampleRate;
  const bool timingOk = eventLateSampleCount == 0 && eventMaxGapUs <= 375 && fs >= 3800.0f && fs <= 4200.0f;
  const bool captureOk = timingOk && clipped == 0;

  // Remove what was already running, measure the device that switched.
  const Background::Info bg = Background::subtract(eventAmps, eventDelta, EVENT_BUFFER_SIZE, ONSET_SEARCH_START,
                                                   BG_REFERENCE_CYCLES, STEADY_WINDOW_START, BG_SUBTRACT_MIN_A);
  const float deviceA = Background::windowRms(eventDelta, STEADY_WINDOW_START, STEADY_WINDOW_LEN);
  const float beforeA = Background::windowRms(eventAmps, ONSET_SEARCH_START - 640, 640);
  const float afterA = Background::windowRms(eventAmps, EVENT_BUFFER_SIZE - 800, 800);
  // Late trigger: the level changed between the start of the buffer and the reference window.
  const float earlyA = Background::windowRms(eventAmps, 0, 640);
  const float refA = Background::windowRms(eventAmps, ONSET_SEARCH_START - 320, 320);
  const bool lateTrigger = fabsf(refA - earlyA) >= LATE_TRIGGER_STEP_A;
  // A late trigger puts the step inside the reference window, so subtraction is wrong:
  // measure the change from the level at the start of the buffer instead.
  const float stepA = lateTrigger ? fabsf(afterA - earlyA) : deviceA;

  NilmModel::Result r;
  const uint32_t t0 = micros();
  int deviceIndex = -1; bool merged = false; float matchErr = NAN;
  const char *label = "unknown";
  const char *reason;
  if (on) {
    if (!captureOk) reason = clipped ? "clipped" : "timing";
    else if (lateTrigger) reason = "late_trigger";
    else {
      NilmModel::classify(eventDelta, EVENT_BUFFER_SIZE, ONSET_SEARCH_START, ONSET_SEARCH_END, fs, r);
      reason = r.reason;
      if (r.accepted) label = NilmModel::label(r.best);
    }
    const float currentA = r.status == NilmModel::STATUS_OK ? r.features[0] : stepA;
    deviceIndex = tracker.onEvent(label, r.accepted, currentA, eventMs, merged);
  } else {
    reason = "off_matched_by_current";
    deviceIndex = tracker.offEvent(stepA, afterA, eventMs, matchErr);
    if (deviceIndex < 0) reason = afterA < IDLE_CURRENT_A ? "off_all_idle" : "off_unmatched";
  }
  const uint32_t inferenceUs = micros() - t0;

  printHeader("event", eventMs);
  Serial.printf(",\"event\":%lu,\"dir\":\"%s\",\"device_a\":%.3f,\"before_a\":%.3f,\"after_a\":%.3f,"
                "\"bg_removed\":%s,\"bg_residual_a\":%.3f,\"mains_hz\":%.3f,\"label\":\"%s\",\"reason\":\"%s\"",
                (unsigned long)eventNumber, on ? "on" : "off", stepA, beforeA, afterA, bg.applied ? "true" : "false",
                bg.residualRms, bg.applied ? fs / bg.period : (r.status == 0 ? r.diag.mains_hz : 0.0f), label, reason);
  if (on && r.best >= 0) {
    Serial.printf(",\"candidate\":\"%s\",\"score\":%.3f,\"margin\":%.3f,\"scores\":{", NilmModel::label(r.best), r.score, r.margin);
    for (unsigned c = 0; c < NilmModel::CLASS_COUNT; ++c)
      Serial.printf("%s\"%s\":%.3f", c ? "," : "", NilmModel::label(c), r.scores[c]);
    Serial.print("}");
  }
  if (deviceIndex >= 0 && on) Serial.printf(",\"device_id\":%lu,\"merged\":%s", (unsigned long)tracker.device(deviceIndex).id, merged ? "true" : "false");
  if (!on && !isnan(matchErr) && matchErr < 1e8f) Serial.printf(",\"match_err\":%.3f", matchErr);
  if (lateTrigger) Serial.print(",\"late_trigger\":true");
  Serial.printf(",\"threshold_a\":%.3f", candidateThreshold);
  Serial.printf(",\"analysis_ms\":%lu", (unsigned long)(millis() - analysisStartMs));
  Serial.printf(",\"capture\":{\"ok\":%s,\"fs_hz\":%.2f,\"max_gap_us\":%lu,\"late\":%lu,\"clipped\":%lu},\"model\":\"%s\",\"inference_us\":%lu",
                captureOk ? "true" : "false", fs, (unsigned long)eventMaxGapUs, (unsigned long)eventLateSampleCount,
                (unsigned long)clipped, NilmModel::modelId(), (unsigned long)inferenceUs);
  if (INCLUDE_FEATURES && on && r.status == NilmModel::STATUS_OK) {
    Serial.printf(",\"onset\":%u,\"features\":[", r.diag.onset);
    for (unsigned i = 0; i < NilmModel::FEATURE_COUNT; ++i) Serial.printf("%s%.6g", i ? "," : "", r.features[i]);
    Serial.print("]");
  }
  Serial.print("}\n");
  reportClosedDevices();

  if (dumpRaw) {
    // Exact ADC codes (3 hex digits each) so events can be re-analysed or used for training.
    printHeader("raw", eventMs);
    Serial.printf(",\"event\":%lu,\"adc_mid\":%.3f,\"amps_per_count\":%.8f,\"fs_hz\":%.3f,\"pre\":%u,\"codes\":\"",
                  (unsigned long)eventNumber, adcMidpoint, AMPS_PER_COUNT, fs, PRE_EVENT_SAMPLES);
    char chunk[3 * 80 + 1];
    for (unsigned i = 0; i < EVENT_BUFFER_SIZE; i += 80) {
      for (unsigned k = 0; k < 80; ++k) snprintf(chunk + 3 * k, 4, "%03X", eventBuffer[i + k] & 0xFFF);
      Serial.print(chunk);
    }
    Serial.print("\"}\n");
  }

  // Resume detection from the new level (same rule as the tested logger).
  portENTER_CRITICAL(&detMux);
  detector.eventAnalysed(afterA, millis(), on ? stepA : -stepA);
  portEXIT_CRITICAL(&detMux);
  analysisPending = false;
}

// A new level that held without a clean capture (e.g. a rejected switching spike
// followed by a real change): no waveform, so no model label, but tracking and
// energy stay correct.
void reportLevelChange() {
  ++eventNumber;
  const float delta = levelChangeDeltaA, level = levelChangeLevelA;
  const uint32_t ms = levelChangeMs;
  levelChangePending = false;
  const bool on = delta > 0;
  int deviceIndex = -1; bool merged = false; float matchErr = NAN;
  const char *reason = "level_change_no_capture";
  if (on) deviceIndex = tracker.onEvent("unknown", false, delta, ms, merged);
  else {
    deviceIndex = tracker.offEvent(-delta, level, ms, matchErr);
    if (deviceIndex < 0) reason = level < IDLE_CURRENT_A ? "level_change_all_idle" : "level_change_unmatched";
  }
  printHeader("event", ms);
  Serial.printf(",\"event\":%lu,\"dir\":\"%s\",\"kind\":\"level_change\",\"device_a\":%.3f,\"after_a\":%.3f,\"label\":\"unknown\",\"reason\":\"%s\"",
                (unsigned long)eventNumber, on ? "on" : "off", fabsf(delta), level, reason);
  if (on && deviceIndex >= 0) Serial.printf(",\"device_id\":%lu,\"merged\":%s", (unsigned long)tracker.device(deviceIndex).id, merged ? "true" : "false");
  if (!on && !isnan(matchErr) && matchErr < 1e8f) Serial.printf(",\"match_err\":%.3f", matchErr);
  Serial.print("}\n");
  reportClosedDevices();
}

// ---------------------------------------------------------------------
// Serial commands
// ---------------------------------------------------------------------
void handleCommand(String line) {
  line.trim();
  if (line.startsWith("time ")) {
    const double epoch = atof(line.c_str() + 5);
    if (epoch > 1.6e9) { epochAtBoot = epoch - millis() / 1000.0; Serial.println("# time set"); }
    else Serial.println("# usage: time <unix_seconds>");
  } else if (line == "status") {
    printStatus(millis());
  } else if (line == "i" || line == "info") {
    printInfo(millis());
  } else if (line == "raw on") { dumpRaw = true; Serial.println("# raw dump on");
  } else if (line == "raw off") { dumpRaw = false; Serial.println("# raw dump off");
  } else if (line.length()) {
    Serial.println("# commands: time <unix_seconds> | i (info) | status | raw on | raw off");
  }
}

void readCommands() {
  static String line;
  while (Serial.available()) {
    const char c = (char)Serial.read();
    if (c == '\n' || c == '\r') { if (line.length()) handleCommand(line); line = ""; }
    else if (line.length() < 64) line += c;
  }
}

// ---------------------------------------------------------------------
// Setup / loop
// ---------------------------------------------------------------------
void setup() {
  Serial.begin(115200);
  // Default TX timeout kept: the core stops waiting once it sees no USB host,
  // and a zero timeout dropped bytes from large records while the PC was reading.
  delay(2000);

  unsigned failures = 0;
  const bool modelOk = NilmModel::selfTest(failures);

  adc.begin();
  SPI.end();
  SPI.begin(PIN_SCK, PIN_MISO, PIN_MOSI, PIN_CS);
  pinMode(PIN_CS, OUTPUT);
  digitalWrite(PIN_CS, HIGH);

  // Zero offset. AC current averages to zero, so the mean is valid even if a
  // load is already running; the spread shows whether one is.
  delay(500);
  const uint16_t N = 2000;
  uint32_t total = 0; uint16_t lo = 4095, hi = 0;
  static uint16_t cal[N];
  for (uint16_t i = 0; i < N; ++i) {
    cal[i] = adc.readChannel(ADC_CHANNEL_CURRENT);
    total += cal[i]; lo = min(lo, cal[i]); hi = max(hi, cal[i]);
    delayMicroseconds(250);
  }
  adcMidpoint = (float)total / N;
  double sq = 0;
  for (uint16_t i = 0; i < N; ++i) { const double v = (cal[i] - adcMidpoint) * AMPS_PER_COUNT; sq += v * v; }
  const float bootA = (float)sqrt(sq / N);
  const bool loadAtBoot = bootA >= IDLE_CURRENT_A;

  printHeader("boot", millis());
  Serial.printf(",\"fw\":\"%s\",\"model\":\"%s\",\"self_test\":\"%s\",\"adc_mid\":%.2f,\"adc_range\":[%u,%u],"
                "\"boot_current_a\":%.3f,\"amps_per_volt\":%.4f,\"mains_v_nominal\":%.0f,\"fs_hz\":%lu,\"classes\":[",
                FIRMWARE_VERSION, NilmModel::modelId(), modelOk ? "pass" : "fail", adcMidpoint, lo, hi, bootA,
                AMPS_PER_VOLT, MAINS_NOMINAL_V, (unsigned long)SAMPLE_RATE_HZ);
  for (unsigned c = 0; c < NilmModel::CLASS_COUNT; ++c) Serial.printf("%s\"%s\"", c ? "," : "", NilmModel::label(c));
  Serial.print("]}\n");
  if (!modelOk) {
    Serial.printf("# MODEL_SELF_TEST=FAIL failures=%u: model arithmetic differs from training; halted\n", failures);
    for (;;) delay(1000);
  }
  Serial.println("# MODEL_SELF_TEST=PASS");
  if (loadAtBoot) {
    Serial.println("# note: current flowing at boot; tracked as an unknown device");
    bool merged;
    tracker.onEvent("unknown_at_boot", false, bootA, millis(), merged);
  }

  if (xTaskCreatePinnedToCore(samplingTask, "NILM_Sampler", 6144, NULL, 20, &sampleTaskHandle, 0) != pdPASS) {
    Serial.println("# ERROR: sampling task creation failed"); for (;;) delay(1000);
  }
  sampleTimer = timerBegin(0, 80, true);
  if (sampleTimer == NULL) { Serial.println("# ERROR: hardware timer creation failed"); for (;;) delay(1000); }
  timerAttachInterrupt(sampleTimer, &onSampleTimer, true);
  timerAlarmWrite(sampleTimer, SAMPLE_PERIOD_US, true);
  timerAlarmEnable(sampleTimer);
  detector.block(millis() + 500);
  lastTickMs = lastStatusMs = lastInfoMs = millis();
  Serial.println("# monitoring started");
}

void loop() {
  if (analysisPending) analyseEvent();
  if (levelChangePending && !analysisPending) reportLevelChange();
  const uint32_t now = millis();
  if (now - lastTickMs >= 1000) {
    lastTickMs = now;
    collectStats();
    tracker.tick(now, lastSecondA);
    reportClosedDevices();
  }
  if (now - lastStatusMs >= STATUS_INTERVAL_MS) printStatus(now);
  if (now - lastInfoMs >= INFO_INTERVAL_MS) printInfo(now);
  readCommands();
  delay(1);
}
