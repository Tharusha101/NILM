// Firmware cycle-clock regressions. No wall-clock waits.
#define CHECK(x) do { if (!(x)) { std::printf("FAIL line %d: %s\n", __LINE__, #x); return 1; } } while (0)
#include <cstdio>
#include "../NILM_Monitor/config.h"
#include "../NILM_Monitor/detector.h"

static Detector::CycleDetector monitor() {
  return Detector::CycleDetector({EVENT_THRESHOLD_MIN_A, NOISE_MULTIPLIER, NOISE_ALPHA,
    NOISE_CAP_A, EVENT_RELEASE_RATIO, BASELINE_ALPHA, EVENT_CONFIRM_CYCLES,
    MAX_WEAK_CYCLES, EVENT_COOLDOWN_MS, REJECT_COOLDOWN_MS, NOISE_FREEZE_MS,
    LEVEL_ALPHA, LEVEL_HOLD_MS, LEVEL_RECENT_MS, SETTLE_MS, SETTLE_FRACTION});
}

int main() {
  auto d = monitor();
  d.block(1500);
  d.onCycle(0, 1000, false, true);
  // Expire the initial block, then skip uneventful cycles for 25 days.
  d.onCycle(0, 1520, false, true);
  constexpr uint32_t day25 = 2160000000u;
  CHECK(d.onCycle(1, day25, false, true) == Detector::START);

  auto settled = monitor();
  settled.eventAnalysed(3, 1000, 3);
  settled.onCycle(3, 5000, false, true);
  settled.onCycle(3.01f, day25, false, true);
  CHECK(settled.noise() > 0);
  CHECK(settled.onCycle(2.7f, day25 + 20, false, true) == Detector::START);

  auto wrap = monitor();
  wrap.eventAnalysed(0, UINT32_MAX - 199, -1);
  CHECK(wrap.onCycle(1, UINT32_MAX - 79, false, true) == Detector::NONE);
  CHECK(wrap.onCycle(1, 80, false, true) == Detector::NONE);
  CHECK(wrap.onCycle(1, 100, false, true) == Detector::START);
  std::puts("expired cooldown, freeze, settling and rollover passed");
}
