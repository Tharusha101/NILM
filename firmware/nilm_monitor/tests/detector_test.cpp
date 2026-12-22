// Host tests for detector.h with cycle-RMS sequences modelled on the real
// 2026-09-24/27 recordings. The harness mimics the firmware: START begins a
// 40-cycle (800 ms) capture, then ~300 ms of analysis, then eventAnalysed().
#include <cmath>
#include <cstdio>
#include <random>
#include <string>
#include <vector>
#include "../NILM_Monitor/detector.h"

static const Detector::Config CFG{0.10f, 4.0f, 0.02f, 0.5f, 0.4f, 0.01f, 4, 2, 300, 250, 2000, 0.2f, 1000, 5000, 3000, 0.25f};
static int failures = 0;
#define CHECK(c, msg) do { if (!(c)) { std::printf("  FAIL: %s\n", msg); ++failures; } } while (0)

struct Result { int on = 0, off = 0, levelUp = 0, levelDown = 0, transients = 0; float sumChange = 0; float maxThreshold = 0; };

// Runs one cycle-RMS sequence through the detector with firmware-like timing.
Result run(const std::vector<float> &cycles, bool verbose = false) {
  Detector::CycleDetector d(CFG);
  Result r;
  int capture = -1, busy = 0;
  float before = 0;
  for (size_t k = 0; k < cycles.size(); ++k) {
    const uint32_t t = 1000 + (uint32_t)k * 20;
    const Detector::Action a = d.onCycle(cycles[k], t, busy > 0, k > 20);
    r.maxThreshold = std::fmax(r.maxThreshold, d.threshold());
    if (busy > 0 && --busy == 0) {
      float after = 0; for (int j = 1; j <= 10; ++j) after += cycles[k - j]; after /= 10;
      const float change = after - before;
      d.eventAnalysed(after, t, change); r.sumChange += change;
      (change > 0 ? r.on : r.off)++;
      if (verbose) std::printf("    %6.2fs EVENT %+.2f A\n", t / 1000.0, change);
      continue;
    }
    if (a == Detector::START) { if (capture > 0 && verbose) std::printf("    %6.2fs candidate restarted (direction flip)\n", t / 1000.0); capture = 40; before = 0; for (int j = 1; j <= 10 && k >= (size_t)j; ++j) before += cycles[k - j]; before /= 10; }
    if (a == Detector::REJECT) { capture = -1; r.transients++; if (verbose) std::printf("    %6.2fs transient\n", t / 1000.0); }
    if (a == Detector::LEVEL_CHANGE) {
      const float c = d.levelChangeDelta(); r.sumChange += c;
      (c > 0 ? r.levelUp : r.levelDown)++;
      if (verbose) std::printf("    %6.2fs LEVEL_CHANGE %+.2f A\n", t / 1000.0, c);
    }
    if (capture > 0 && --capture == 0) {
      capture = -1;
      if (d.captureDone(t)) busy = 15;   // analysis ~300 ms
      else { r.transients++; if (verbose) std::printf("    %6.2fs transient (capture)\n", t / 1000.0); }
    }
  }
  return r;
}

std::mt19937 rng(7);
std::vector<float> steady(float a, int n, float jitter = 0.005f) {
  std::normal_distribution<float> nd(0, jitter); std::vector<float> v;
  for (int i = 0; i < n; ++i) v.push_back(std::fmax(0.0f, a + nd(rng)));
  return v;
}
// Laptop charger as measured: ~0.47 A mean, cycle-to-cycle wobble plus multi-cycle
// plateaus (0.44 -> 0.74 A for ~5 cycles), see the 2026-09-24 raw captures.
std::vector<float> charger(float offset, int n, float mean = 0.47f) {
  std::normal_distribution<float> nd(0, 0.03f); std::uniform_real_distribution<float> u(0, 1);
  std::vector<float> v; int plateau = 0; float bump = 0;
  for (int i = 0; i < n; ++i) {
    if (plateau == 0 && u(rng) < 0.02f) { plateau = 5; bump = 0.1f + 0.2f * u(rng); }
    const float x = mean + nd(rng) + (plateau > 0 ? bump : 0.0f);
    if (plateau > 0) --plateau;
    v.push_back(std::sqrt(offset * offset + x * x));   // uncorrelated currents add in quadrature
  }
  return v;
}
void add(std::vector<float> &a, const std::vector<float> &b) { a.insert(a.end(), b.begin(), b.end()); }

int main() {
  std::printf("1. kettle alone: 0 -> 6.17 A -> 0\n");
  { std::vector<float> s = steady(0, 250); add(s, steady(6.17f, 500, 0.01f)); add(s, steady(0, 250));
    Result r = run(s, true);
    CHECK(r.on == 1 && r.off == 1 && r.levelUp + r.levelDown == 0 && r.transients == 0, "one ON and one OFF event, nothing else"); }

  std::printf("2. fan speed change as recorded 09:16:38/53 (0.17 -> contact break + spikes -> 0.44 -> spike -> 0.17)\n");
  { std::vector<float> s = steady(0.17f, 250);
    add(s, {0.02f, 0.9f}); add(s, steady(0.44f, 45)); add(s, {0.03f, 0.85f});   // two transients 1 s apart
    add(s, steady(0.44f, 700)); add(s, {0.81f}); add(s, steady(0.17f, 400));
    Result r = run(s, true);
    CHECK(r.on + r.levelUp >= 1 && r.off + r.levelDown >= 1, "the step up and the step down are both reported");
    CHECK(std::fabs(r.sumChange) < 0.05f, "reported changes add up to zero (back to 0.17 A)"); }

  std::printf("3. laptop charger plugged in while the fan runs (3.8 A inrush, then 0.39 A total with wander)\n");
  { std::vector<float> s = steady(0.17f, 250); add(s, {3.8f}); add(s, charger(0.17f, 3000, 0.34f));
    Result r = run(s, true);
    CHECK(r.on + r.levelUp >= 1, "the charger is reported");
    CHECK(r.on + r.levelUp + r.off + r.levelDown <= 3, "no stream of false events from its wander");
    CHECK(r.maxThreshold < 0.40f, "threshold not inflated by catching up to the new level"); }

  std::printf("4. laptop charger running alone for 2 minutes (wander only)\n");
  { std::vector<float> s = charger(0, 6000); Result r = run(s);  // transients are fine, events are not
    std::printf("    events %d, level changes %d, transients %d, max threshold %.2f A\n", r.on + r.off, r.levelUp + r.levelDown, r.transients, r.maxThreshold);
    CHECK(r.on + r.off + r.levelUp + r.levelDown <= 1, "at most one false event in 2 minutes"); }

  std::printf("5. slow drift 0.39 -> 0.21 A over 2 minutes (charger tapering)\n");
  { std::vector<float> s; for (int i = 0; i < 6000; ++i) s.push_back(0.39f - 0.18f * i / 6000.0f);
    Result r = run(s); CHECK(r.on + r.off + r.levelUp + r.levelDown == 0, "no events for slow drift"); }

  std::printf("6. KNOWN LIMITATION - fan (0.17 A) switched on while a 0.47 A charger runs\n");
  { std::vector<float> s = charger(0, 1500); add(s, charger(0.17f, 1500)); Result r = run(s);
    // Different-shaped currents add (partly) in quadrature in RMS: the total rises only
    // ~0.03-0.13 A, below the 0.15 A threshold. Needs a waveform-difference detector.
    std::printf("    reported: %d (not required)\n", r.on + r.levelUp); }

  std::printf("8. fan switched off with a one-cycle motor spike (2026-09-27 09:31)\n");
  { std::vector<float> s = steady(0.176f, 300); add(s, {0.0f, 0.24f}); add(s, steady(0.0f, 300));
    Result r = run(s, true);
    CHECK(r.off == 1 && r.transients == 0, "one OFF event, no transient");
    CHECK(std::fabs(r.sumChange + 0.176f) < 0.02f, "measured about -0.18 A (not a late 0.00)"); }

  std::printf("9. fan on speed 1 (0.14 A, ramps 0.10 -> 0.14 over 2 cycles), off again (2026-09-27 09:36)\n");
  { std::vector<float> s = steady(0, 300); add(s, {0.105f, 0.13f}); add(s, steady(0.141f, 800)); add(s, steady(0, 300));
    Result r = run(s, true);
    CHECK(r.on + r.levelUp == 1 && r.off + r.levelDown == 1, "ON and OFF reported");
    CHECK(r.maxThreshold < 0.2f, "threshold not raised by the fan"); }

  std::printf("10. blender as recorded 10:08:54: 6.9 A start decaying to 1.1 A over ~2 s, off after 12 s\n");
  { std::vector<float> s = steady(0, 300);
    add(s, {6.92f, 6.25f, 5.15f, 4.35f, 3.76f, 3.33f, 3.01f, 2.74f, 2.53f, 2.38f, 2.25f, 2.13f, 2.03f, 1.94f, 1.86f, 1.80f,
            1.74f, 1.69f, 1.59f, 1.56f, 1.46f, 1.44f, 1.40f, 1.40f, 1.35f, 1.36f, 1.34f, 1.32f, 1.30f, 1.29f, 1.27f, 1.28f,
            1.25f, 1.23f, 1.22f, 1.21f, 1.21f, 1.19f, 1.19f, 1.20f, 1.19f});
    for (int i = 0; i < 100; ++i) s.push_back(1.19f - 0.11f * i / 100.0f);   // 1.19 -> 1.08 A over 2 s (event #37 buffer)
    add(s, steady(1.08f, 450, 0.02f)); add(s, steady(0.0f, 300));
    Result r = run(s, true);
    CHECK(r.on == 1 && r.off == 1 && r.levelUp + r.levelDown == 0, "exactly one ON and one OFF, no false OFF from the settling tail"); }

  std::printf("7. idle line with ADC noise\n");
  { Result r = run(steady(0.0f, 6000, 0.003f)); CHECK(r.on + r.off + r.levelUp + r.levelDown + r.transients == 0, "nothing reported"); }

  std::printf("11. first switch after more than 24.8 days (2^31 ms) without an event\n");
  { Detector::CycleDetector d(CFG); bool started = false;
    // One cycle per simulated minute is enough to age the deadlines, then normal 20 ms cycles.
    uint32_t t = 1000; for (; t < 2300000000u; t += 60000) d.onCycle(0.0f, t, false, true);
    for (int k = 0; k < 10; ++k) started |= d.onCycle(6.0f, t += 20, false, true) == Detector::START;
    CHECK(started, "detection still works"); }

  std::printf(failures ? "detector tests: %d FAILED\n" : "detector tests: all passed\n", failures);
  return failures ? 1 : 0;
}
