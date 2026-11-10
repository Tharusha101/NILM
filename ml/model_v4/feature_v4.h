#pragma once
#include <cmath>
// v4 current-only ON-event features (same 32 features as v3, relaxed gates for
// background-subtracted input and small loads). Shared verbatim by the desktop
// feature extractor and the ESP32-C3 monitor, so training and deployment use
// identical arithmetic. Input: current in amperes (any constant DC offset is
// removed here), sampled at ~4 kHz. Only float +,-,*,/ and sqrtf run per sample;
// trig is evaluated once per frequency in double, so results do not depend on
// the platform's float libm.
namespace FeaturesV4 {
constexpr unsigned FEATURE_COUNT = 32;
constexpr unsigned PRE = 240;          // baseline samples before search_start
constexpr unsigned BLOCK = 80;         // one nominal 50 Hz cycle at 4 kHz
constexpr unsigned CONFIRM_BLOCKS = 4;
constexpr unsigned STARTUP = 1000;     // startup peak window (250 ms)
constexpr unsigned STEADY_OFFSET = 1200;
constexpr unsigned N = 800;            // steady window (200 ms)
constexpr unsigned SETTLE_BLOCKS = 15;
constexpr unsigned SPAN = STEADY_OFFSET + N;  // samples needed after onset

static const char *const NAMES[FEATURE_COUNT] = {
  "steady_rms_a","steady_peak_a","crest_factor","h1_peak_a","h3_ratio","h5_ratio","h7_ratio","thd_h3_h5_h7",
  "h2_ratio","h4_ratio","h6_ratio","h9_ratio","h11_ratio","h13_ratio","thd_h2_h13",
  "h3_cos","h3_sin","h5_cos","h5_sin","h7_cos","h7_sin",
  "dc_ratio","form_factor","half_asymmetry","conduction_fraction",
  "startup_peak_ratio","cycle1_ratio","cycle2_ratio","cycle3_ratio","cycle5_ratio","cycle10_ratio","settle_cycles"};

enum Status { OK = 0, BAD_ARGS = 1, NONFINITE = 2, BACKGROUND = 3, NO_ONSET = 4, SHORT = 5, WEAK = 6, BAD_H1 = 7 };

struct Diag { unsigned onset; float offset, pre_rms, mains_hz, stability; };

struct Bin { float re, im, amp; };

// Goertzel with phase. The absolute phase reference -w(N-1) cancels in the
// relative harmonic phase computed below because w_k = k*w_1 exactly.
inline Bin goertzel(const float *x, float offset, double hz, float fs) {
  const double w = 2.0 * 3.14159265358979323846 * hz / (double)fs;
  const float c = (float)(2.0 * std::cos(w)), cw = (float)std::cos(w), sw = (float)std::sin(w);
  float s1 = 0, s2 = 0;
  for (unsigned i = 0; i < N; ++i) { const float s0 = (x[i] - offset) + c * s1 - s2; s2 = s1; s1 = s0; }
  Bin b; b.re = s1 - cw * s2; b.im = sw * s2;
  b.amp = sqrtf(b.re * b.re + b.im * b.im) * (2.0f / N);
  return b;
}

inline float blockRms(const float *x, float offset, unsigned n) {
  double sum = 0;
  for (unsigned i = 0; i < n; ++i) { const float v = x[i] - offset; sum += (double)v * (double)v; }
  return sqrtf((float)(sum / n));
}

// Onset: first sample in [search_start, search_end) whose magnitude exceeds the
// threshold peak and from which CONFIRM_BLOCKS consecutive 80-sample blocks all
// exceed the RMS threshold. Independent of how the caller's blocks were aligned.
inline int extract(const float *x, unsigned len, unsigned search_start, unsigned search_end,
                   float fs, float out[FEATURE_COUNT], Diag &d) {
  if (search_start < PRE || search_end <= search_start || !(fs >= 3800.0f && fs <= 4200.0f)) return BAD_ARGS;
  double mean = 0;
  for (unsigned i = search_start - PRE; i < search_start; ++i) { if (!std::isfinite(x[i])) return NONFINITE; mean += x[i]; }
  d.offset = (float)(mean / PRE);
  d.pre_rms = blockRms(x + search_start - PRE, d.offset, PRE);
  if (d.pre_rms > 0.25f) return BACKGROUND;       // v3: 0.1 A (refused chargers after subtraction)
  const float thr = fmaxf(0.10f, d.pre_rms + 0.10f), thr_peak = thr * 1.41421356f;  // v3: 0.25 A
  int onset = -1;
  for (unsigned n = search_start; n < search_end && n + SPAN <= len; ++n) {
    if (fabsf(x[n] - d.offset) <= thr_peak) continue;
    bool ok = true;
    for (unsigned k = 0; k < CONFIRM_BLOCKS && ok; ++k) ok = blockRms(x + n + k * BLOCK, d.offset, BLOCK) > thr;
    if (ok) { onset = (int)n; break; }
  }
  if (onset < 0) return (search_start + SPAN > len) ? SHORT : NO_ONSET;
  d.onset = (unsigned)onset;
  const float *s = x + onset + STEADY_OFFSET;
  for (unsigned i = 0; i < SPAN; ++i) if (!std::isfinite(x[onset + i])) return NONFINITE;

  double sum = 0, sum_abs = 0, sum_raw = 0; float pk = 0, pos = 0, neg = 0;
  for (unsigned i = 0; i < N; ++i) {
    const float v = s[i] - d.offset;
    sum += (double)v * (double)v; sum_abs += fabsf(v); sum_raw += v;
    pk = fmaxf(pk, fabsf(v)); pos = fmaxf(pos, v); neg = fmaxf(neg, -v);
  }
  const float rms = sqrtf((float)(sum / N));
  if (rms < 0.03f) return WEAK;                    // v3: 0.05 A
  float q[4];
  for (unsigned k = 0; k < 4; ++k) q[k] = blockRms(s + k * 200, d.offset, 200);
  const float qmax = fmaxf(fmaxf(q[0], q[1]), fmaxf(q[2], q[3])), qmin = fminf(fminf(q[0], q[1]), fminf(q[2], q[3]));
  d.stability = (qmax - qmin) / ((q[0] + q[1] + q[2] + q[3]) * 0.25f);

  double hz = 50.0; float best = -1;
  for (int k = 0; k <= 20; ++k) {
    const double f = 49.0 + 0.1 * k;
    const float a = goertzel(s, d.offset, f, fs).amp;
    if (a > best) { best = a; hz = f; }
  }
  d.mains_hz = (float)hz;
  Bin h[14];
  for (unsigned k = 1; k <= 13; ++k) h[k] = goertzel(s, d.offset, hz * k, fs);
  const float a1 = h[1].amp;
  if (!(a1 > 0.001f)) return BAD_H1;

  out[0] = rms; out[1] = pk; out[2] = pk / rms; out[3] = a1;
  out[4] = h[3].amp / a1; out[5] = h[5].amp / a1; out[6] = h[7].amp / a1;
  out[7] = sqrtf(h[3].amp * h[3].amp + h[5].amp * h[5].amp + h[7].amp * h[7].amp) / a1;
  const unsigned extra[6] = {2, 4, 6, 9, 11, 13};
  for (unsigned i = 0; i < 6; ++i) out[8 + i] = h[extra[i]].amp / a1;
  float all = 0;
  for (unsigned k = 2; k <= 13; ++k) all += h[k].amp * h[k].amp;
  out[14] = sqrtf(all) / a1;
  // Relative phase of harmonic k: z_k * conj(z_1)^k, normalised to unit length.
  const float m1 = sqrtf(h[1].re * h[1].re + h[1].im * h[1].im);
  const float ur = h[1].re / m1, ui = -h[1].im / m1;  // conj(z_1)/|z_1|
  float pr = ur, pi = ui;                              // (conj unit z_1)^k
  unsigned slot = 15;
  for (unsigned k = 2; k <= 7; ++k) {
    const float nr = pr * ur - pi * ui, ni = pr * ui + pi * ur; pr = nr; pi = ni;
    if (k == 3 || k == 5 || k == 7) {
      const float zr = h[k].re * pr - h[k].im * pi, zi = h[k].re * pi + h[k].im * pr;
      const float m = sqrtf(zr * zr + zi * zi);
      out[slot++] = m > 0 ? zr / m : 1.0f; out[slot++] = m > 0 ? zi / m : 0.0f;
    }
  }
  out[21] = (float)(sum_raw / N) / a1;
  out[22] = rms / (float)(sum_abs / N);
  out[23] = (pos - neg) / fmaxf(pos, neg);
  unsigned conducting = 0;
  for (unsigned i = 0; i < N; ++i) conducting += fabsf(s[i] - d.offset) > 0.1f * pk;
  out[24] = (float)conducting / N;

  float sp = 0;
  for (unsigned i = 0; i < STARTUP; ++i) sp = fmaxf(sp, fabsf(x[onset + i] - d.offset));
  out[25] = sp / rms;
  float cyc[SETTLE_BLOCKS];
  for (unsigned k = 0; k < SETTLE_BLOCKS; ++k) cyc[k] = blockRms(x + onset + k * BLOCK, d.offset, BLOCK) / rms;
  out[26] = cyc[0]; out[27] = cyc[1]; out[28] = cyc[2]; out[29] = cyc[4]; out[30] = cyc[9];
  float settle = 0;
  for (unsigned k = 0; k < SETTLE_BLOCKS; ++k) if (fabsf(cyc[k] - 1.0f) > 0.1f) settle = (float)(k + 1);
  out[31] = settle;
  for (unsigned i = 0; i < FEATURE_COUNT; ++i) if (!std::isfinite(out[i])) return NONFINITE;
  return OK;
}
}
