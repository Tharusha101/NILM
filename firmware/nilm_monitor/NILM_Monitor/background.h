#pragma once
#include <cmath>
// Removes the load that was already running before an event, so the model
// sees only the device that switched. All loads are locked to the mains, so
// the pre-event waveform repeats with the mains period; we measure that period
// precisely, average the last few pre-event cycles and subtract that template,
// extended forward in time, from the whole buffer.
// Plain C++ (no Arduino): tested on the PC with WHITED recordings.
namespace Background {

constexpr unsigned NOMINAL_CYCLE = 80;   // samples per 50 Hz cycle at 4 kHz
constexpr unsigned PHASE_WINDOW  = 560;  // 7 nominal cycles (both windows fit before the onset)
constexpr unsigned PHASE_SPAN    = 800;  // distance between the two phase windows
constexpr unsigned SUB           = 8;    // template points per sample
constexpr unsigned TEMPLATE_MAX  = 85 * SUB + 4;

struct Info {
  bool applied = false;
  float preRms = 0;        // RMS of the load running before the event (A)
  double period = NOMINAL_CYCLE;  // measured mains period (samples)
  float residualRms = 0;   // what is left of the background after subtraction (A)
};

inline float windowRms(const float *x, unsigned start, unsigned n) {
  double mean = 0, sq = 0;
  for (unsigned i = 0; i < n; ++i) mean += x[start + i];
  mean /= n;
  for (unsigned i = 0; i < n; ++i) { const double v = x[start + i] - mean; sq += v * v; }
  return (float)std::sqrt(sq / n);
}

// 50 Hz phasor of a DC-removed window (nominal frequency; the common leakage
// term cancels when two equal-length windows are compared).
inline void phasor(const float *x, unsigned start, double &re, double &im) {
  static double c[NOMINAL_CYCLE], s[NOMINAL_CYCLE];
  static bool ready = false;
  if (!ready) {
    for (unsigned k = 0; k < NOMINAL_CYCLE; ++k) {
      c[k] = std::cos(2.0 * 3.14159265358979323846 * k / NOMINAL_CYCLE);
      s[k] = std::sin(2.0 * 3.14159265358979323846 * k / NOMINAL_CYCLE);
    }
    ready = true;
  }
  double mean = 0;
  for (unsigned i = 0; i < PHASE_WINDOW; ++i) mean += x[start + i];
  mean /= PHASE_WINDOW;
  re = 0; im = 0;
  for (unsigned i = 0; i < PHASE_WINDOW; ++i) {
    const double v = x[start + i] - mean;
    re += v * c[i % NOMINAL_CYCLE]; im -= v * s[i % NOMINAL_CYCLE];
  }
}

// Mains period in samples from the fundamental's phase advance over PHASE_SPAN.
// Prefers the window pair before the event (the background itself); falls
// back to the pair after the event if the first gives no valid period.
inline bool measurePeriodAt(const float *x, unsigned len, unsigned a, double &period) {
  if (a + PHASE_SPAN + PHASE_WINDOW > len) return false;
  double ar, ai, br, bi;
  phasor(x, a, ar, ai); phasor(x, a + PHASE_SPAN, br, bi);
  if (ar * ar + ai * ai <= 0 || br * br + bi * bi <= 0) return false;
  // arg(B * conj(A)) = w*SPAN - 2*pi*10 (wrapped); w = 2*pi/period.
  const double d = std::atan2(bi * ar - br * ai, br * ar + bi * ai);
  const double t = PHASE_SPAN / ((double)PHASE_SPAN / NOMINAL_CYCLE + d / (2.0 * 3.14159265358979323846));
  if (!(t > 76.0 && t < 84.5)) return false;
  period = t;
  return true;
}

inline bool measurePeriod(const float *x, unsigned len, unsigned preStart, unsigned postStart, double &period) {
  return measurePeriodAt(x, len, preStart, period) || measurePeriodAt(x, len, postStart, period);
}

// Catmull-Rom interpolation at fractional index t (1 <= t <= len-3).
inline float sampleAt(const float *x, double t) {
  const int i = (int)std::floor(t); const float f = (float)(t - i);
  const float p0 = x[i - 1], p1 = x[i], p2 = x[i + 1], p3 = x[i + 2];
  return p1 + 0.5f * f * (p2 - p0 + f * (2.0f * p0 - 5.0f * p1 + 4.0f * p2 - p3 + f * (3.0f * (p1 - p2) + p3 - p0)));
}

// out[n] = x[n] - background(n) for n >= refEnd - cycles*period; earlier samples
// are copied unchanged. refEnd must be at or before the earliest possible onset.
// If the running load is below minA, out = x (nothing to remove).
inline Info subtract(const float *x, float *out, unsigned len, unsigned refEnd, unsigned cycles,
                     unsigned postPhaseStart, float minA) {
  Info info;
  for (unsigned n = 0; n < len; ++n) out[n] = x[n];
  const unsigned refLen = cycles * NOMINAL_CYCLE;
  if (refEnd < refLen + 2 * NOMINAL_CYCLE) return info;
  info.preRms = windowRms(x, refEnd - refLen, refLen);
  if (info.preRms < minA) return info;
  if (refEnd < PHASE_SPAN + PHASE_WINDOW) return info;
  const unsigned prePhaseStart = refEnd - PHASE_SPAN - PHASE_WINDOW;  // ends exactly at refEnd
  if (!measurePeriod(x, len, prePhaseStart, postPhaseStart, info.period)) return info;
  const double T = info.period;
  const double first = refEnd - T;                   // start of the newest reference cycle
  const double oldest = first - (cycles - 1) * T;    // start of the oldest reference cycle
  if (oldest < 2) return info;
  // Averaged background cycle, sampled at 1/SUB sample steps (built once).
  static float tpl[TEMPLATE_MAX];
  const unsigned points = (unsigned)std::ceil(T * SUB) + 2;
  if (points > TEMPLATE_MAX) return info;
  for (unsigned i = 0; i < points; ++i) {
    float sum = 0;
    for (unsigned j = 0; j < cycles; ++j) sum += sampleAt(x, first + (double)i / SUB - j * T);
    tpl[i] = sum / cycles;
  }
  // Every later (and reference) sample: phase within the cycle -> template lookup.
  const unsigned from = (unsigned)std::ceil(oldest);
  for (unsigned n = from; n < len; ++n) {
    double phase = std::fmod((double)n - first, T);
    if (phase < 0) phase += T;
    const float pos = (float)(phase * SUB);
    const unsigned i = (unsigned)pos; const float f = pos - (float)i;
    out[n] = x[n] - (tpl[i] + f * (tpl[i + 1] - tpl[i]));
  }
  info.applied = true;
  info.residualRms = windowRms(out, refEnd - 3 * NOMINAL_CYCLE, 3 * NOMINAL_CYCLE);
  return info;
}
}
