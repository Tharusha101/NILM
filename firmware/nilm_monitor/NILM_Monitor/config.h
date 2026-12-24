#pragma once
#include <stdint.h>
// =====================================================================
// NILM Monitor configuration. Everything you may need to change is here.
// =====================================================================

// ---- Identity (goes into every JSON record for the future dashboard) ----
#define DEVICE_NAME      "nilm-01"
#define FIRMWARE_VERSION "nilm-monitor-0.2"

// ---- MCP3202 wiring (ESP32-C3 SuperMini) ----
constexpr uint8_t PIN_SCK  = 4;
constexpr uint8_t PIN_MISO = 5;
constexpr uint8_t PIN_MOSI = 6;
constexpr uint8_t PIN_CS   = 7;
constexpr uint8_t ADC_CHANNEL_CURRENT = 0;   // CH1 is free for a future voltage sensor

// ---- Calibration ----
// Amperes per volt at the ADC input. Verify it with a clamp meter or with a
// resistive load of known wattage: AMPS_PER_VOLT_new = old * I_true / I_measured.
constexpr float ADC_VREF      = 3.3f;
constexpr float ADC_MAX       = 4095.0f;
constexpr float AMPS_PER_VOLT = 13.18f;
constexpr float AMPS_PER_COUNT = ADC_VREF / ADC_MAX * AMPS_PER_VOLT;
// Codes at or beyond these limits are treated as clipped.
constexpr uint16_t ADC_CLIP_LOW  = 2;
constexpr uint16_t ADC_CLIP_HIGH = 4093;

// ---- Mains (no voltage sensor yet: power/energy are ESTIMATES) ----
// Estimated power = MAINS_NOMINAL_V * device RMS current (apparent power, VA).
// For heaters VA ~= W. For electronics and motors real W is lower.
constexpr float MAINS_NOMINAL_V = 230.0f;

// ---- Sampling (do not change without retraining the model) ----
constexpr uint32_t SAMPLE_RATE_HZ   = 4000;
constexpr uint32_t SAMPLE_PERIOD_US = 250;
constexpr uint16_t CYCLE_SAMPLES    = 80;     // one 50 Hz cycle

// ---- Event capture (buffer layout is what the model expects) ----
constexpr uint16_t PRE_EVENT_SAMPLES  = 1600; // 400 ms
constexpr uint16_t POST_EVENT_SAMPLES = 3200; // 800 ms
constexpr uint16_t EVENT_BUFFER_SIZE  = PRE_EVENT_SAMPLES + POST_EVENT_SAMPLES;
constexpr uint16_t APPROX_EVENT_ONSET = PRE_EVENT_SAMPLES - CYCLE_SAMPLES;
// The model searches for the exact onset in [start, end) of the buffer.
constexpr uint16_t ONSET_SEARCH_START = APPROX_EVENT_ONSET - 2 * CYCLE_SAMPLES;
constexpr uint16_t ONSET_SEARCH_END   = APPROX_EVENT_ONSET + 2 * CYCLE_SAMPLES;
// A step this large inside the reference window means the switch happened during
// the previous event's blind time; the event is flagged "late_trigger".
constexpr float LATE_TRIGGER_STEP_A = 0.25f;
// Steady window used to measure a device's current (well after any onset).
constexpr uint16_t STEADY_WINDOW_START = 2800;
constexpr uint16_t STEADY_WINDOW_LEN   = 800;

// ---- Event detector (validated in the 2026-09-24 kettle tests) ----
// Adaptive threshold (2026-09-24 session): a 0.17 A fan was invisible at a fixed
// 0.25 A, but a fixed 0.15 A fires on a laptop charger's wandering current.
// Threshold = max(MIN, MULTIPLIER x average distance of cycle RMS from baseline).
// 0.15 -> 0.10 A (2026-09-27): the fan on speed 1 draws 0.14 A and was never detected.
// Idle cycle noise is < 0.01 A; the model's own onset rule is 0.10 A.
constexpr float    EVENT_THRESHOLD_MIN_A  = 0.10f;
constexpr float    NOISE_MULTIPLIER       = 4.0f;
constexpr float    NOISE_ALPHA            = 0.02f;  // ~1 s averaging
constexpr float    NOISE_CAP_A            = 0.5f;   // one odd cycle cannot inflate the noise much
constexpr float    EVENT_RELEASE_RATIO    = 0.4f;   // candidate dropped below ratio x threshold
// 2026-09-27 (fan speed change / laptop charger missed): see detector.h.
constexpr uint32_t NOISE_FREEZE_MS        = 2000;   // no noise learning after spikes/events
constexpr float    LEVEL_ALPHA            = 0.2f;   // fast level average per cycle (~100 ms)
constexpr uint32_t LEVEL_HOLD_MS          = 1000;   // a new level must hold this long ...
constexpr uint32_t LEVEL_RECENT_MS        = 5000;   // ... and have changed within this window
// 2026-09-27 blender: 6.9 A start decaying to 1.1 A over ~2 s gave false OFF events.
constexpr uint32_t SETTLE_MS              = 3000;   // after an event the device may still settle
constexpr float    SETTLE_FRACTION        = 0.25f;  // opposite steps below this x the event are drift
constexpr uint8_t  EVENT_CONFIRM_CYCLES   = 4;
constexpr uint8_t  MAX_WEAK_CYCLES        = 2;
// 2026-09-24 session: two switches landed in the ~2.7 s blind time after an event.
// Cooldown cut from 700 ms (the tracker merges re-triggers from ramping loads).
constexpr uint32_t EVENT_COOLDOWN_MS      = 300;
constexpr uint32_t REJECT_COOLDOWN_MS     = 250;
constexpr float    DETECTOR_NOISE_FLOOR_A = 0.03f;
constexpr float    BASELINE_ALPHA         = 0.01f;

// ---- Background subtraction ----
// Subtract the pre-event waveform when the load already running exceeds this.
constexpr float    BG_SUBTRACT_MIN_A = 0.05f;
constexpr uint8_t  BG_REFERENCE_CYCLES = 8;     // cycles averaged into the template

// ---- Device tracking ----
constexpr float    IDLE_CURRENT_A        = 0.10f;  // below this, nothing is running
constexpr uint32_t IDLE_CLOSE_ALL_MS     = 3000;   // idle this long closes all devices
constexpr uint32_t STAGED_MERGE_MS       = 6000;   // ON steps this close = one device
constexpr float    OFF_MATCH_MAX_REL_ERR = 0.35f;  // OFF size vs device current
constexpr float    OFF_MATCH_MIN_ABS_A   = 0.20f;  // tolerance floor for small devices
// 2026-09-27 (laptop charger ramps 0.17 -> 0.4 A after switch-on): see tracker.h.
constexpr uint32_t RAMP_WINDOW_MS        = 30000;  // follow a ramping device this long after its ON
constexpr uint32_t RAMP_HOLD_MS          = 3000;   // untracked current must persist this long
constexpr float    RECONCILE_MARGIN_A    = 0.15f;  // tracked-vs-measured mismatch ignored below this

// ---- Output ----
constexpr uint32_t STATUS_INTERVAL_MS = 10000;
constexpr uint32_t INFO_INTERVAL_MS   = 600000;   // periodic "info" record (fw, model, calibration, thresholds)
constexpr bool     INCLUDE_FEATURES   = true;    // 32 model features per ON event (for retraining)
constexpr bool     DUMP_RAW_DEFAULT   = false;   // raw ADC buffer per event (serial command "raw on")
