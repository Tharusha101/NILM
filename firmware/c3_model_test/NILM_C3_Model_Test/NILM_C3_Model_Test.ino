// NILM-C3 Model Test v0.1: experimental existing PLAID model, not validated local accuracy.
// Single-file sketch. Original currentespcode/code is preserved separately.
// Calibrate before treating amperes as accurate. No public-data matching gain.
#include <stdint.h>
#include <stddef.h>
#include <math.h>

// ---------- Shared measurement code, also compiled by native_tests.cpp ----------
namespace Nilm {
constexpr double PI_VALUE = 3.14159265358979323846;
constexpr uint32_t PERIOD_US = 250;
constexpr uint32_t JITTER_LIMIT_US = 25;  // provisional integrity guard, not accuracy spec
enum Flag : uint16_t {
  TIMING = 1, LOST = 2, CLIPPED = 4, LOW_SIGNAL = 8,
  FREQUENCY = 16, FIT_FAILED = 32, UNSTABLE = 64, FINAL_DELTA = 128,
  STARTUP_UNSETTLED = 256
};
struct Sample { uint64_t us; uint32_t sequence; uint16_t raw; uint16_t flags; };
struct Config {
  double ampsPerCount;
  double minimumRms;
  double minimumH1;
  double nominalHz;
};
struct Stats {
  double meanRaw, rms, peak, rate;
  uint32_t minInterval, maxInterval;
  uint16_t minRaw, maxRaw, flags;
};
struct Features {
  Stats stats;
  double hz, h1, h3Ratio, h5Ratio, h7Ratio, thd, crest, fitResidual;
  uint16_t flags;
};

Stats summarize(const Sample *s, size_t n, double gain) {
  Stats out = {};
  out.minRaw = 4095; out.minInterval = UINT32_MAX;
  if (!s || n < 2) { out.flags = FIT_FAILED; return out; }
  double sum = 0;
  for (size_t i = 0; i < n; ++i) {
    sum += s[i].raw;
    if (s[i].raw < out.minRaw) out.minRaw = s[i].raw;
    if (s[i].raw > out.maxRaw) out.maxRaw = s[i].raw;
    out.flags |= s[i].flags;
    if (i) {
      if (s[i].us <= s[i-1].us) { out.flags |= TIMING; continue; }
      const uint64_t dt = s[i].us - s[i-1].us;
      if (dt < out.minInterval) out.minInterval = (uint32_t)dt;
      if (dt > out.maxInterval) out.maxInterval = dt > UINT32_MAX ? UINT32_MAX : (uint32_t)dt;
      if (dt < PERIOD_US-JITTER_LIMIT_US || dt > PERIOD_US+JITTER_LIMIT_US) out.flags |= TIMING;
      if ((uint32_t)(s[i].sequence-s[i-1].sequence) != 1) out.flags |= LOST;
    }
  }
  out.meanRaw = sum / n;
  double squares = 0;
  for (size_t i = 0; i < n; ++i) {
    const double ac = (s[i].raw-out.meanRaw)*gain;
    squares += ac*ac;
    if (fabs(ac) > out.peak) out.peak = fabs(ac);
  }
  out.rms = sqrt(squares/n);
  if (s[n-1].us > s[0].us) out.rate = (n-1)*1e6/(s[n-1].us-s[0].us);
  if (out.minRaw <= 2 || out.maxRaw >= 4093) out.flags |= CLIPPED;
  return out;
}

// Positive zero crossings with hysteresis; use actual sample timestamps.
double estimateHz(const Sample *s, size_t n, const Stats &st, const Config &cfg) {
  double crossings[32]; size_t used = 0;
  bool armed = false;
  const double hysteresis = st.rms * 0.15;
  for (size_t i = 1; i < n; ++i) {
    const double a = (s[i-1].raw-st.meanRaw)*cfg.ampsPerCount;
    const double b = (s[i].raw-st.meanRaw)*cfg.ampsPerCount;
    if (a < -hysteresis) armed = true;
    if (armed && a <= 0 && b > 0 && used < 32) {
      const double t = (s[i-1].us-s[0].us) + (-a/(b-a))*(s[i].us-s[i-1].us);
      if (used == 0 || t-crossings[used-1] > 10000) crossings[used++] = t;
      armed = false;
    }
  }
  if (used < 5) return NAN;
  double periods = 0, squares = 0;
  for (size_t i = 1; i < used; ++i) {
    const double p = crossings[i]-crossings[i-1];
    periods += p; squares += p*p;
  }
  const double mean = periods/(used-1);
  if (mean <= 0 || sqrt(fmax(0, squares/(used-1)-mean*mean))/mean > 0.02) return NAN;
  // Linear regression of crossing time against cycle number reduces endpoint noise.
  double sx = 0, sy = 0, sxx = 0, sxy = 0;
  for (size_t i = 0; i < used; ++i) { sx += i; sy += crossings[i]; sxx += i*i; sxy += i*crossings[i]; }
  const double slope = (used*sxy-sx*sy)/(used*sxx-sx*sx);
  const double hz = 1e6/slope;
  return isfinite(hz) && hz >= 45 && hz <= 65 ? hz : NAN;
}

void basis(double time, double hz, double *v) {
  v[0] = 1;
  const double angle = 2*PI_VALUE*hz*time;
  const double c = cos(angle), s = sin(angle);
  double ch = 1, sh = 0; size_t index = 1;
  for (int h = 1; h <= 7; ++h) {
    const double nextC = ch*c-sh*s;
    sh = sh*c+ch*s; ch = nextC;
    if (h & 1) { v[index++] = sh; v[index++] = ch; }
  }
}

Features analyze(const Sample *samples, size_t n, const Config &cfg) {
  Features out = {};
  out.hz = out.h1 = out.h3Ratio = out.h5Ratio = out.h7Ratio = out.thd = out.crest = out.fitResidual = NAN;
  out.stats = summarize(samples, n, cfg.ampsPerCount);
  out.flags = out.stats.flags;
  if (n < 640) out.flags |= FIT_FAILED;
  if (out.stats.rms < cfg.minimumRms) out.flags |= LOW_SIGNAL;
  if (out.flags) return out;
  out.hz = estimateHz(samples, n, out.stats, cfg);
  if (!isfinite(out.hz) || fabs(out.hz-cfg.nominalHz) > 2.0) { out.flags |= FREQUENCY; return out; }

  // Joint DC + H1/H3/H5/H7 least-squares fit. A non-integer-cycle window no
  // longer relies on orthogonal fixed-50-Hz projections. All fields use this window.
  double a[9][10] = {};
  for (size_t k = 0; k < n; ++k) {
    double v[9]; basis((samples[k].us-samples[0].us)*1e-6, out.hz, v);
    const double y = (samples[k].raw-out.stats.meanRaw)*cfg.ampsPerCount;
    for (size_t i = 0; i < 9; ++i) {
      for (size_t j = i; j < 9; ++j) a[i][j] += v[i]*v[j];
      a[i][9] += v[i]*y;
    }
  }
  for (size_t i = 0; i < 9; ++i) for (size_t j = 0; j < i; ++j) a[i][j] = a[j][i];
  for (size_t i = 0; i < 9; ++i) {
    size_t pivot = i;
    for (size_t j = i+1; j < 9; ++j) if (fabs(a[j][i]) > fabs(a[pivot][i])) pivot = j;
    if (fabs(a[pivot][i]) < 1e-9) { out.flags |= FIT_FAILED; return out; }
    for (size_t j = i; j < 10; ++j) { const double tmp = a[i][j]; a[i][j] = a[pivot][j]; a[pivot][j] = tmp; }
    const double divisor = a[i][i];
    for (size_t j = i; j < 10; ++j) a[i][j] /= divisor;
    for (size_t row = 0; row < 9; ++row) if (row != i) {
      const double factor = a[row][i];
      for (size_t col = i; col < 10; ++col) a[row][col] -= factor*a[i][col];
    }
  }
  double squares = 0, residual = 0, peak = 0;
  for (size_t k = 0; k < n; ++k) {
    const double ac = (samples[k].raw-out.stats.meanRaw)*cfg.ampsPerCount-a[0][9];
    squares += ac*ac; peak = fmax(peak, fabs(ac));
    double v[9]; basis((samples[k].us-samples[0].us)*1e-6, out.hz, v);
    double predicted = 0;
    for (size_t h = 1; h < 9; ++h) predicted += a[h][9]*v[h];
    residual += (ac-predicted)*(ac-predicted);
  }
  out.stats.rms = sqrt(squares/n); out.stats.peak = peak;
  out.fitResidual = sqrt(residual/n);
  out.h1 = hypot(a[1][9], a[2][9]);
  if (out.h1 < cfg.minimumH1) { out.flags |= LOW_SIGNAL; return out; }
  out.h3Ratio = hypot(a[3][9], a[4][9])/out.h1;
  out.h5Ratio = hypot(a[5][9], a[6][9])/out.h1;
  out.h7Ratio = hypot(a[7][9], a[8][9])/out.h1;
  out.thd = sqrt(out.h3Ratio*out.h3Ratio+out.h5Ratio*out.h5Ratio+out.h7Ratio*out.h7Ratio);
  out.crest = out.stats.peak/out.stats.rms;
  // Reject substantially changing windows, without assuming a particular appliance signature.
  for (size_t k = 0; k < 4; ++k) {
    const Stats quarter = summarize(samples+k*(n/4), n/4, cfg.ampsPerCount);
    if (fabs(quarter.rms-out.stats.rms) > out.stats.rms*0.15) out.flags |= UNSTABLE;
  }
  if (out.flags) out.h3Ratio = out.h5Ratio = out.h7Ratio = out.thd = NAN;
  return out;
}
}  // namespace Nilm

#ifndef NILM_HOST_TEST
#include <Arduino.h>
#include "public_model.h"
#include "prediction_gate.h"
#include "model_self_test.h"
#include <SPI.h>
#include <esp_timer.h>
#include <esp_arduino_version.h>
#include <freertos/FreeRTOS.h>
#include <freertos/task.h>
#include <freertos/queue.h>
#if !defined(CONFIG_IDF_TARGET_ESP32C3)
#error "Select an ESP32-C3 board. This sketch retains the C3 SuperMini wiring."
#endif

// ---------------- Settings to verify against the existing hardware ----------------
constexpr int PIN_SCK = 4, PIN_MISO = 5, PIN_MOSI = 6, PIN_CS = 7;
constexpr double ADC_VREF = 3.3;
constexpr double AMPS_PER_VOLT = 13.18; // retained from supplied code; NOT independently calibrated
constexpr double NOMINAL_MAINS_HZ = 50.0; // change to 60.0 for a verified 60-Hz supply
constexpr double AMPS_PER_COUNT = ADC_VREF/4095.0*AMPS_PER_VOLT;
constexpr uint32_t SPI_CLOCK_HZ = 500000; // below MCP3202's 0.9 MHz limit at 2.7 V
constexpr size_t DETECTOR_WINDOW = 200; // 50 ms; whole RMS periods at both 50 and 60 Hz
constexpr size_t PRE_SAMPLES = 1600, POST_SAMPLES = 3200;
constexpr size_t EVENT_SAMPLES = PRE_SAMPLES+POST_SAMPLES;
constexpr size_t FEATURE_SAMPLES = 800; // same 200 ms for RMS/peak/DC/H1/H3/H5/H7
constexpr size_t QUEUE_LENGTH = 4096;
constexpr double TRIGGER_A = 0.25, RELEASE_A = 0.10;
constexpr unsigned CONFIRM_WINDOWS = 4;

static TaskHandle_t adcTaskHandle = nullptr;
static QueueHandle_t sampleQueue = nullptr;
static StaticQueue_t queueControl;
alignas(8) static uint8_t queueMemory[QUEUE_LENGTH*sizeof(Nilm::Sample)];
static hw_timer_t *sampleTimer = nullptr;
static volatile bool acquisitionEnabled = false;
static volatile bool resetTiming = true;
static volatile uint32_t queueDrops = 0, missedTicks = 0;
static Nilm::Sample preBuffer[PRE_SAMPLES], eventBuffer[EVENT_SAMPLES], rmsBlock[DETECTOR_WINDOW];
static size_t preHead = 0, preCount = 0, rmsCount = 0, postCount = 0;
static bool baselineValid = false, candidate = false, confirmed = false, isOn = false;
static bool rawCapture = false, lastCaptureAvailable = false;
static double baseline = 0, candidateBaseline = 0, zeroMidpoint = 2062, zeroNoiseRms = 0;
static unsigned strong = 0, warmupWindows = 0;
static uint64_t blockedUntil = 0;
static uint64_t confirmationUs = 0;
static uint32_t eventNumber = 0;
static Nilm::Config featureConfig = {AMPS_PER_COUNT, 0.05, 0.05, NOMINAL_MAINS_HZ};

void IRAM_ATTR sampleInterrupt() {
  BaseType_t higherPriorityWoken = pdFALSE;
  if (adcTaskHandle && acquisitionEnabled) vTaskNotifyGiveFromISR(adcTaskHandle, &higherPriorityWoken);
  if (higherPriorityWoken) portYIELD_FROM_ISR();
}

// MCP3202 datasheet 8-bit transfer framing, single-ended CH0, MSB first.
// 0x01 ends with START; 0xA0 sends SGL=1, ODD=0, MSBF=1, then receives null/B11..B8.
uint16_t readADC() {
  SPI.beginTransaction(SPISettings(SPI_CLOCK_HZ, MSBFIRST, SPI_MODE0));
  digitalWrite(PIN_CS, LOW);
  SPI.transfer(0x01);
  const uint8_t high = SPI.transfer(0xA0);
  const uint8_t low = SPI.transfer(0x00);
  digitalWrite(PIN_CS, HIGH);
  SPI.endTransaction();
  return ((uint16_t)(high & 0x0F) << 8) | low;
}

void acquire(void *) {
  uint64_t previous = 0; uint32_t sequence = 0; uint16_t pendingFlags = 0;
  for (;;) {
    const uint32_t ticks = ulTaskNotifyTake(pdTRUE, portMAX_DELAY);
    if (!acquisitionEnabled) continue;
    if (resetTiming) { previous = 0; pendingFlags = 0; resetTiming = false; }
    Nilm::Sample s = {};
    s.us = (uint64_t)esp_timer_get_time(); // start of SPI transaction, fixed framing follows
    s.raw = readADC();
    s.flags = pendingFlags; pendingFlags = 0;
    sequence += ticks; s.sequence = sequence;
    if (ticks != 1) { missedTicks += ticks-1; s.flags |= Nilm::LOST; }
    if (previous) {
      const uint64_t dt = s.us-previous;
      if (dt < Nilm::PERIOD_US-Nilm::JITTER_LIMIT_US || dt > Nilm::PERIOD_US+Nilm::JITTER_LIMIT_US) s.flags |= Nilm::TIMING;
    }
    if ((uint64_t)esp_timer_get_time()-s.us > 100) s.flags |= Nilm::TIMING;
    previous = s.us;
    if (xQueueSend(sampleQueue, &s, 0) != pdTRUE) { ++queueDrops; pendingFlags |= Nilm::LOST; }
    // If ticks accumulated during this read, the next record is marked LOST.
    // Never synthesize historical readings or pretend the gaps were uniform.
  }
}

void setTimerEnabled(bool enabled) {
#if ESP_ARDUINO_VERSION_MAJOR >= 3
  if (enabled) timerStart(sampleTimer); else timerStop(sampleTimer);
#else
  if (enabled) timerAlarmEnable(sampleTimer); else timerAlarmDisable(sampleTimer);
#endif
}

void resetMonitor() {
  preHead = preCount = rmsCount = postCount = warmupWindows = 0;
  baselineValid = candidate = confirmed = false;
  baseline = 0; strong = 0; confirmationUs = 0;
}

void printValue(double value, int precision = 6) {
  if (isfinite(value)) Serial.print(value, precision); // invalid values are empty CSV fields
}

void printHeader() {
  Serial.println("event,type,before_rms,after_rms,delta_rms,startup_peak,startup_ratio,startup_duration_ms,steady_peak,crest_factor,h1,h3_ratio,h5_ratio,h7_ratio,thd,quality_flags,feature_flags,mains_hz,sample_rate_hz,min_interval_us,max_interval_us,adc_min,adc_max,fit_residual_a,queue_drops,missed_ticks,candidate_window_end_s,confirmation_s,capture_end_s,feature_version");
}

double startupDuration(double target) {
  unsigned stable = 0;
  const size_t start = PRE_SAMPLES-DETECTOR_WINDOW;
  for (size_t pos = start; pos+DETECTOR_WINDOW <= EVENT_SAMPLES; pos += DETECTOR_WINDOW) {
    const auto st = Nilm::summarize(eventBuffer+pos, DETECTOR_WINDOW, AMPS_PER_COUNT);
    if (!st.flags && fabs(st.rms-target) <= fmax(target*0.10, featureConfig.minimumRms)) ++stable; else stable = 0;
    if (stable >= 3) return (eventBuffer[pos-2*DETECTOR_WINDOW].us-eventBuffer[start].us)*1e-3;
  }
  return NAN;
}


bool modelSelfTest() {
  for (unsigned i=0;i<3;++i) {
    double scores[PublicModel::CLASS_COUNT];
    const int best=PublicModel::predict(PublicModel::SELF_INPUT[i],scores);
    if(best!=PublicModel::SELF_CLASS[i] || fabs(scores[best]-PublicModel::SELF_SCORE[i])>1e-10) return false;
  }
  return true;
}

void printPrediction(const Nilm::Features &features, uint16_t flags, double backgroundRms) {
  const double input[8] = {features.stats.rms, features.stats.peak, features.crest,
    features.h1, features.h3Ratio, features.h5Ratio, features.h7Ratio, features.thd};
  double scores[PublicModel::CLASS_COUNT] = {};
  const uint64_t start = (uint64_t)esp_timer_get_time();
  const int best = flags ? -1 : PublicModel::predict(input, scores);
  const uint32_t elapsed = (uint32_t)((uint64_t)esp_timer_get_time()-start);
  double second = 0;
  for (unsigned c=0;c<PublicModel::CLASS_COUNT;++c) if ((int)c!=best && scores[c]>second) second=scores[c];
  const double score = best<0 ? NAN : scores[best];
  const char *decision = PredictionGate::reason(flags, backgroundRms, best, score, score-second);
  const bool accepted = strcmp(decision,"accepted_experimental")==0;
  Serial.print("# PREDICTION,event="); Serial.print(eventNumber);
  Serial.print(",label="); Serial.print(accepted ? PublicModel::LABELS[best] : "unknown");
  Serial.print(",candidate="); Serial.print(best<0 ? "none" : PublicModel::LABELS[best]);
  Serial.print(",score="); printValue(score,4);
  Serial.print(",margin="); printValue(score-second,4);
  Serial.print(",reason="); Serial.print(decision);
  Serial.print(",inference_us="); Serial.print(elapsed);
  Serial.print(",model="); Serial.println(PublicModel::MODEL_ID);
}

void reportEvent() {
  const auto before = Nilm::summarize(eventBuffer, FEATURE_SAMPLES, AMPS_PER_COUNT);
  const auto after = Nilm::summarize(eventBuffer+EVENT_SAMPLES-FEATURE_SAMPLES, FEATURE_SAMPLES, AMPS_PER_COUNT);
  const auto features = Nilm::analyze(isOn ? eventBuffer+EVENT_SAMPLES-FEATURE_SAMPLES : eventBuffer, FEATURE_SAMPLES, featureConfig);
  const auto entire = Nilm::summarize(eventBuffer, EVENT_SAMPLES, AMPS_PER_COUNT);
  const double beforeRms = isOn ? before.rms : features.stats.rms;
  const double afterRms = isOn ? features.stats.rms : after.rms;
  const double delta = afterRms-beforeRms;
  uint16_t flags = entire.flags | features.flags;
  if ((isOn && delta < TRIGGER_A) || (!isOn && delta > -TRIGGER_A) || !confirmed) flags |= Nilm::FINAL_DELTA;
  double startPeak = 0, startRatio = 0, duration = 0;
  if (isOn) {
    startPeak = 0;
    for (size_t i = PRE_SAMPLES-DETECTOR_WINDOW; i < EVENT_SAMPLES-FEATURE_SAMPLES; ++i)
      startPeak = fmax(startPeak, fabs((eventBuffer[i].raw-zeroMidpoint)*AMPS_PER_COUNT));
    startRatio = afterRms >= featureConfig.minimumRms ? startPeak/afterRms : NAN;
    duration = startupDuration(afterRms);
    if (!isfinite(duration)) flags |= Nilm::STARTUP_UNSETTLED;
  }
  Serial.print(++eventNumber); Serial.print(isOn ? ",ON," : ",OFF,");
  const double values[] = {beforeRms, afterRms, delta, startPeak, startRatio, duration,
    features.stats.peak, features.crest, features.h1, features.h3Ratio, features.h5Ratio, features.h7Ratio, features.thd};
  for (double v : values) { printValue(v); Serial.print(','); }
  Serial.print(flags); Serial.print(','); Serial.print(features.flags); Serial.print(',');
  printValue(features.hz); Serial.print(','); printValue(features.stats.rate, 3); Serial.print(',');
  Serial.print(features.stats.minInterval); Serial.print(','); Serial.print(features.stats.maxInterval); Serial.print(',');
  Serial.print(features.stats.minRaw); Serial.print(','); Serial.print(features.stats.maxRaw); Serial.print(',');
  printValue(features.fitResidual); Serial.print(','); Serial.print(queueDrops); Serial.print(','); Serial.print(missedTicks); Serial.print(',');
  printValue(eventBuffer[PRE_SAMPLES-1].us*1e-6); Serial.print(',');
  printValue(confirmationUs ? confirmationUs*1e-6 : NAN); Serial.print(',');
  printValue(eventBuffer[EVENT_SAMPLES-1].us*1e-6);
  Serial.println(",c3-current-v2");
  printPrediction(features, flags, isOn ? beforeRms : afterRms);
  baseline = afterRms; baselineValid = true;
  blockedUntil = eventBuffer[EVENT_SAMPLES-1].us+700000;
  candidate = confirmed = false; postCount = strong = 0;
  lastCaptureAvailable = true;
}

void finishRmsBlock() {
  const auto st = Nilm::summarize(rmsBlock, DETECTOR_WINDOW, AMPS_PER_COUNT);
  const uint64_t now = rmsBlock[DETECTOR_WINDOW-1].us;
  rmsCount = 0;
  if (st.flags) {
    if (!candidate) { preCount = 0; baselineValid = false; warmupWindows = 0; }
    else if (!confirmed) strong = 0;
    return;
  }
  if (!baselineValid) {
    baseline = (baseline*warmupWindows+st.rms)/(warmupWindows+1);
    if (++warmupWindows >= 4) baselineValid = true;
    return;
  }
  if (candidate) {
    if (confirmed) return; // preserve short events; final quality checks decide validity
    const double change = st.rms-candidateBaseline;
    const bool directionOK = isOn ? change > 0 : change < 0;
    if (!directionOK || fabs(change) <= RELEASE_A) {
      candidate = false; strong = 0; postCount = 0; baseline = st.rms;
      blockedUntil = now+250000;
    } else {
      strong = fabs(change) >= TRIGGER_A ? strong+1 : 0;
      if (strong >= CONFIRM_WINDOWS) { confirmed = true; confirmationUs = now; }
    }
    return;
  }
  const double change = st.rms-baseline;
  if (now >= blockedUntil && preCount == PRE_SAMPLES && fabs(change) >= TRIGGER_A) {
    for (size_t i = 0; i < PRE_SAMPLES; ++i) eventBuffer[i] = preBuffer[(preHead+i)%PRE_SAMPLES];
    candidate = true; confirmed = false; isOn = change > 0;
    candidateBaseline = baseline; strong = 1; postCount = 0; lastCaptureAvailable = false; confirmationUs = 0;
  } else if (fabs(change) <= RELEASE_A || now < blockedUntil) baseline += 0.05*change;
}

void consume(const Nilm::Sample &s) {
  if (candidate) {
    eventBuffer[PRE_SAMPLES+postCount++] = s;
    if (postCount == POST_SAMPLES) reportEvent();
  }
  preBuffer[preHead] = s; preHead = (preHead+1)%PRE_SAMPLES;
  if (preCount < PRE_SAMPLES) ++preCount;
  rmsBlock[rmsCount++] = s;
  if (rmsCount == DETECTOR_WINDOW) finishRmsBlock();
}

void dumpRaw() {
  // Intentional monitoring pause, explicitly announced. Raw data is already buffered.
  acquisitionEnabled = false; setTimerEnabled(false);
  delay(2); // allow an in-flight high-priority ADC read to finish before queue reset
  xQueueReset(sampleQueue);
  Serial.println("# MONITORING_PAUSED_FOR_RAW_EXPORT");
  Serial.print("# raw_gain_a_per_count="); printValue(AMPS_PER_COUNT, 9);
  Serial.print(" zero_midpoint="); printValue(zeroMidpoint, 6); Serial.println();
  Serial.println("# BEGIN_RAW");
  Serial.println("timestamp_s,raw_adc,current_a,sample_flags,sequence");
  for (size_t i = 0; i < EVENT_SAMPLES; ++i) {
    printValue(eventBuffer[i].us*1e-6, 6); Serial.print(','); Serial.print(eventBuffer[i].raw); Serial.print(',');
    printValue((eventBuffer[i].raw-zeroMidpoint)*AMPS_PER_COUNT, 8); Serial.print(',');
    Serial.print(eventBuffer[i].flags); Serial.print(','); Serial.println(eventBuffer[i].sequence);
    if ((i%100) == 0) delay(1);
  }
  Serial.println("# END_RAW");
  Serial.println("# MONITORING_RESTART: collecting a new baseline and pre-event history");
  printHeader(); Serial.flush();
  resetMonitor(); rawCapture = false; resetTiming = true;
  acquisitionEnabled = true; setTimerEnabled(true);
}

void setup() {
  Serial.begin(115200); delay(2000); // finite wait; never require an attached monitor
  pinMode(PIN_CS, OUTPUT); digitalWrite(PIN_CS, HIGH);
  SPI.begin(PIN_SCK, PIN_MISO, PIN_MOSI, PIN_CS);
  Serial.println("# NILM-C3 MODEL TEST v0.1 / ESP32-C3 SuperMini / MCP3202 CH0");
  Serial.println("# EXPERIMENTAL: public model failed 89/89 external kettle labels; local accuracy unknown.");
  Serial.println("# Test one appliance at a time. Scores are not calibrated confidence.");
  Serial.print("# model="); Serial.println(PublicModel::MODEL_ID);
  if (!modelSelfTest()) { Serial.println("# MODEL_SELF_TEST=FAIL"); for (;;) delay(1000); }
  Serial.println("# MODEL_SELF_TEST=PASS (3 feature vectors; not appliance accuracy)");
  Serial.println("# Keep current OFF for zero calibration in 3 seconds.");
  delay(3000);
  double sum = 0, squares = 0; uint16_t low = 4095, high = 0;
  for (unsigned i = 0; i < 2000; ++i) {
    const uint16_t raw = readADC(); sum += raw; squares += (double)raw*raw;
    if (raw < low) low = raw; if (raw > high) high = raw;
    delayMicroseconds(500);
  }
  zeroMidpoint = sum/2000;
  zeroNoiseRms = sqrt(fmax(0, squares/2000-zeroMidpoint*zeroMidpoint))*AMPS_PER_COUNT;
  featureConfig.minimumRms = fmax(0.05, 5*zeroNoiseRms);
  featureConfig.minimumH1 = fmax(0.05, 5*zeroNoiseRms*sqrt(2.0));
  Serial.print("# zero_midpoint="); printValue(zeroMidpoint);
  Serial.print(" zero_noise_rms_a="); printValue(zeroNoiseRms);
  Serial.print(" ADC_range="); Serial.print(low); Serial.print('-'); Serial.println(high);
  if (low <= 2 || high >= 4093 || zeroNoiseRms > 0.10 || zeroMidpoint < 1500 || zeroMidpoint > 2600) {
    Serial.println("# CALIBRATION_FAILED: inspect ADC/bias and ensure no load, then reset.");
    for (;;) delay(1000);
  }
  Serial.print("# amps_per_volt="); printValue(AMPS_PER_VOLT); Serial.print(" adc_vref="); printValue(ADC_VREF);
  Serial.print(" nominal_mains_hz="); printValue(NOMINAL_MAINS_HZ); Serial.println(" feature_version=c3-current-v2");
  Serial.println("# Gain/reference are configured values, not measured calibration; verify with reference meter.");
  Serial.println("# r: capture next 1.2 s then pause/export raw; d: export last complete capture.");
  Serial.println("# Flags: 1 timing,2 lost,4 rails,8 low signal,16 frequency,32 fit,64 unstable,128 delta,256 startup.");
  Serial.println("# H3/H1 and THD are FRACTIONS; empty fields mean invalid, not zero.");
  printHeader(); Serial.flush();
  sampleQueue = xQueueCreateStatic(QUEUE_LENGTH, sizeof(Nilm::Sample), queueMemory, &queueControl);
  if (!sampleQueue || xTaskCreate(acquire, "mcp3202", 4096, nullptr, configMAX_PRIORITIES-2, &adcTaskHandle) != pdPASS) {
    Serial.println("# FATAL: acquisition allocation failed"); for (;;) delay(1000);
  }
#if ESP_ARDUINO_VERSION_MAJOR >= 3
  sampleTimer = timerBegin(1000000);
  if (sampleTimer) { timerAttachInterrupt(sampleTimer, &sampleInterrupt); timerAlarm(sampleTimer, Nilm::PERIOD_US, true, 0); }
#else
  sampleTimer = timerBegin(0, 80, true);
  if (sampleTimer) { timerAttachInterrupt(sampleTimer, &sampleInterrupt, true); timerAlarmWrite(sampleTimer, Nilm::PERIOD_US, true); }
#endif
  if (!sampleTimer) { Serial.println("# FATAL: timer unavailable"); for (;;) delay(1000); }
  acquisitionEnabled = true; setTimerEnabled(true);
}

void loop() {
  if (Serial.available()) {
    const char command = Serial.read();
    if (!candidate && !rawCapture && command == 'r') {
      resetMonitor(); rawCapture = true; postCount = 0; lastCaptureAvailable = false;
    } else if (!candidate && !rawCapture && command == 'd' && lastCaptureAvailable) dumpRaw();
  }
  Nilm::Sample sample;
  if (xQueueReceive(sampleQueue, &sample, pdMS_TO_TICKS(1)) == pdTRUE) {
    if (rawCapture) {
      eventBuffer[postCount++] = sample;
      if (postCount == EVENT_SAMPLES) { lastCaptureAvailable = true; dumpRaw(); }
    } else consume(sample);
  }
}
#endif  // NILM_HOST_TEST
