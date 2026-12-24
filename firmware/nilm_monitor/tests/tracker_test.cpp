// Host unit tests for tracker.h using scenarios from the 2026-09-24 hardware tests.
#include <cassert>
#include <cmath>
#include <cstdio>
#include <cstring>
#include "../NILM_Monitor/detector.h"
#include "../NILM_Monitor/tracker.h"
using namespace Tracker;
static const Config CFG{6000, 3000, 0.35f, 0.20f, 0.10f, 230.0f, 30000, 3000, 0.15f};
static int failures = 0;
#define CHECK(c) do { if (!(c)) { std::printf("FAIL line %d: %s\n", __LINE__, #c); ++failures; } } while (0)

int main() {
  {  // Kettle alone: 60 s ON, energy ~= 230 V * 6.17 A * 60 s
    DeviceTracker t(CFG); bool merged; float err;
    t.onEvent("Heater", true, 6.17f, 1000, merged);
    for (uint32_t ms = 2000; ms <= 61000; ms += 1000) t.tick(ms, 6.17f);
    CHECK(t.offEvent(6.15f, 0.01f, 61000, err) >= 0);
    Device d; uint32_t off; CloseReason why;
    CHECK(t.nextClosed(d, off, why));
    CHECK(std::strcmp(d.label, "Heater") == 0 && why == OFF_MATCHED);
    CHECK(std::fabs((off - d.onMs) / 1000.0 - 60.0) < 1e-6);
    CHECK(std::fabs(d.energyVAh - 230.0 * 6.17 * 60 / 3600) < 0.05);
    CHECK(t.activeCount() == 0);
  }
  {  // Charger staged start (two ON steps 2 s apart) + kettle; OFFs matched by size
    DeviceTracker t(CFG); bool merged; float err;
    const int charger = t.onEvent("LEDLight", true, 0.35f, 0, merged);
    CHECK(!merged);
    CHECK(t.onEvent("unknown", false, 0.30f, 2000, merged) == charger && merged);
    CHECK(std::fabs(t.device(charger).currentA - 0.65f) < 1e-6 && t.device(charger).steps == 2);
    const int kettle = t.onEvent("Heater", true, 6.20f, 20000, merged);
    CHECK(kettle != charger && !merged);
    CHECK(t.offEvent(6.18f, 0.77f, 32000, err) == kettle);
    CHECK(t.offEvent(0.77f, 0.01f, 60000, err) == charger);   // 0.77 vs 0.65 tracked: within tolerance
    CHECK(t.activeCount() == 0);
  }
  {  // OFF processed after later ticks (real firmware timing): energy stops at the OFF time
    DeviceTracker t(CFG); bool merged; float err;
    t.onEvent("Heater", true, 6.0f, 1000, merged);
    for (uint32_t ms = 2000; ms <= 12000; ms += 1000) t.tick(ms, 6.0f);  // ticks run to 12 s
    CHECK(t.offEvent(6.0f, 0.0f, 11000, err) >= 0);                      // OFF happened at 11 s
    Device d; uint32_t off; CloseReason why;
    CHECK(t.nextClosed(d, off, why) && std::fabs(d.energyVAh - 230.0 * 6.0 * 10 / 3600) < 1e-3);
  }
  {  // Staged step processed late: old current until the step, the sum afterwards
    DeviceTracker t(CFG); bool merged; float err;
    t.onEvent("unknown", false, 0.4f, 0, merged);
    t.tick(1000, 0.4f); t.tick(2000, 0.8f); t.tick(3000, 0.8f);
    t.onEvent("unknown", false, 0.4f, 1500, merged);                      // step at 1.5 s, seen at 3 s
    t.tick(4000, 0.8f);
    CHECK(t.offEvent(0.8f, 0.0f, 4000, err) >= 0);
    Device d; uint32_t off; CloseReason why;
    CHECK(t.nextClosed(d, off, why) && std::fabs(d.energyVAh - 230.0 * (0.4 * 1.5 + 0.8 * 2.5) / 3600) < 1e-4);
  }
  {  // 2026-09-27 09:29: fan 0.17 A; charger ON measured 0.095 A mid-ramp, really ~0.40 A;
     // ramp reconciliation raises it, then the 0.39 A OFF matches it by size.
    DeviceTracker t(CFG); bool merged; float err;
    const int fan = t.onEvent("unknown", false, 0.172f, 0, merged);
    for (uint32_t ms = 1000; ms <= 60000; ms += 1000) t.tick(ms, 0.176f);
    const int charger = t.onEvent("unknown", false, 0.095f, 60000, merged);
    for (uint32_t ms = 61000; ms <= 90000; ms += 1000) t.tick(ms, ms < 63000 ? 0.46f : 0.55f);
    CHECK(std::fabs(t.device(charger).currentA - (0.55f - 0.172f)) < 0.03f);   // ~0.38 A
    CHECK(std::fabs(t.device(fan).currentA - 0.172f) < 1e-6);                  // fan untouched
    CHECK(t.offEvent(0.387f, 0.177f, 90000, err) == charger);
    CHECK(t.activeCount() == 1 && t.device(fan).active);
  }
  {  // Same day without reconciliation (ramp outside the window): the OFF still closes the
     // charger because removing it explains the remaining 0.177 A, removing the fan does not.
    DeviceTracker t(CFG); bool merged; float err;
    const int fan = t.onEvent("unknown", false, 0.172f, 0, merged);
    const int charger = t.onEvent("unknown", false, 0.095f, 60000, merged);
    CHECK(t.offEvent(0.387f, 0.177f, 200000, err) == charger);
    Device d; uint32_t off; CloseReason why;
    CHECK(t.nextClosed(d, off, why) && why == OFF_MATCHED_BY_LEVEL);
    CHECK(t.device(fan).active && t.activeCount() == 1);
  }
  {  // Blender (2026-09-27): ON measured 1.55 A mid spin-up, runs at 1.08 A alone -> corrected down.
    DeviceTracker t(CFG); bool merged; float err;
    const int b = t.onEvent("unknown", false, 1.55f, 0, merged);
    for (uint32_t ms = 1000; ms <= 10000; ms += 1000) t.tick(ms, 1.08f);
    CHECK(std::fabs(t.device(b).currentA - 1.08f) < 0.01f);
    CHECK(t.offEvent(1.08f, 0.0f, 10000, err) == b && err < 0.05f);
  }
  {  // ...but not when another device runs too (RMS of mixed loads is not their sum)
    DeviceTracker t(CFG); bool merged;
    t.onEvent("Heater", true, 4.3f, 0, merged);
    const int f = t.onEvent("unknown", false, 0.17f, 60000, merged);
    for (uint32_t ms = 61000; ms <= 70000; ms += 1000) t.tick(ms, 4.25f);
    CHECK(std::fabs(t.device(f).currentA - 0.17f) < 1e-6);
  }
  {  // Reconciliation must not grow an old device: after the ramp window nothing changes.
    DeviceTracker t(CFG); bool merged;
    const int k = t.onEvent("Heater", true, 6.0f, 0, merged);
    for (uint32_t ms = 31000; ms <= 60000; ms += 1000) t.tick(ms, 6.5f);   // e.g. an unseen small load
    CHECK(std::fabs(t.device(k).currentA - 6.0f) < 1e-6);
  }
  {  // Two confident, different devices within the merge window stay separate
    DeviceTracker t(CFG); bool merged;
    const int a = t.onEvent("Heater", true, 6.2f, 0, merged);
    const int b = t.onEvent("Mixer", true, 0.5f, 1500, merged);
    CHECK(a != b && !merged && t.activeCount() == 2);
  }
  {  // Missed OFF: current falls to idle -> closed after IDLE_CLOSE
    DeviceTracker t(CFG); bool merged;
    t.onEvent("Heater", true, 6.2f, 0, merged);
    t.tick(1000, 6.2f); t.tick(2000, 0.02f); t.tick(4000, 0.02f);
    CHECK(t.activeCount() == 1);
    t.tick(5000, 0.02f);
    Device d; uint32_t off = 0; CloseReason why;
    CHECK(t.activeCount() == 0 && t.nextClosed(d, off, why) && why == OFF_IDLE_TIMEOUT);
    // It stopped when the line went idle (2 s), not when the 3 s timeout expired (5 s).
    CHECK(off == 2000 && std::fabs(d.energyVAh - 230.0 * 6.2 * 2 / 3600) < 1e-3);
  }
  {  // Late trigger, 2026-09-27 09:41:23: charger replugged (0.001 -> 0.438 A) with its inrush
     // inside the pre-event buffer. The firmware reported +0.114 A, so the 0.386 A OFF matched
     // nothing. Measured from the last reported level the step is +0.437 A and the OFF matches.
    Detector::CycleDetector det({0.10f, 4.0f, 0.02f, 0.5f, 0.4f, 0.01f, 4, 2, 300, 250, 2000, 0.2f, 1000, 5000, 3000, 0.25f});
    det.eventAnalysed(0.001f, 1000, -0.427f);
    const float step = 0.438f - det.reportedLevel();
    DeviceTracker t(CFG); bool merged; float err;
    const int c = t.onEvent("unknown", false, step, 6000, merged);
    CHECK(t.offEvent(0.386f, 0.006f, 8300, err) == c && err < 0.15f);
    DeviceTracker old(CFG);
    old.onEvent("unknown", false, 0.114f, 6000, merged);
    CHECK(old.offEvent(0.386f, 0.006f, 8300, err) < 0);
  }
  {  // A small load on a line that has long been "idle": never an OFF before its ON.
    DeviceTracker t(CFG); bool merged;
    for (uint32_t ms = 1000; ms <= 60000; ms += 1000) t.tick(ms, 0.0f);
    t.onEvent("unknown", false, 0.1f, 60000, merged);
    t.tick(61000, 0.09f);
    CHECK(t.activeCount() == 1);
    t.tick(63000, 0.09f);
    Device d; uint32_t off = 0; CloseReason why;
    CHECK(t.nextClosed(d, off, why) && off == 60000 && d.energyVAh > -1e-9);
  }
  {  // OFF that matches nothing, but leaves the line idle -> everything closed
    DeviceTracker t(CFG); bool merged; float err;
    t.onEvent("Heater", true, 6.2f, 0, merged);
    CHECK(t.offEvent(2.0f, 0.02f, 5000, err) < 0);
    Device d; uint32_t off; CloseReason why;
    CHECK(t.activeCount() == 0 && t.nextClosed(d, off, why) && why == OFF_IDLE);
  }
  {  // OFF that matches nothing while load remains -> device kept
    DeviceTracker t(CFG); bool merged; float err;
    t.onEvent("Heater", true, 6.2f, 0, merged);
    CHECK(t.offEvent(2.0f, 6.0f, 5000, err) < 0 && t.activeCount() == 1);
  }
  std::printf(failures ? "tracker tests: %d FAILED\n" : "tracker tests: all passed\n", failures);
  return failures ? 1 : 0;
}
