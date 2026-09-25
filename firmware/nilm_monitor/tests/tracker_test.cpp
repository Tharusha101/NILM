// Host unit tests for tracker.h using scenarios from the 2026-09-24 hardware tests.
#include <cassert>
#include <cmath>
#include <cstdio>
#include <cstring>
#include "../NILM_Monitor/tracker.h"
using namespace Tracker;
static const Config CFG{6000, 3000, 0.35f, 0.20f, 0.10f, 230.0f};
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
    Device d; uint32_t off; CloseReason why;
    CHECK(t.activeCount() == 0 && t.nextClosed(d, off, why) && why == OFF_IDLE_TIMEOUT);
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
