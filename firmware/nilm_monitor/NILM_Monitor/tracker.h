#pragma once
#include <cmath>
#include <cstdint>
#include <cstring>
// Keeps the list of devices currently running: when each started, its current,
// its label and estimated energy. ON events add (or extend) a device, OFF
// events are matched to the running device whose current fits best.
// Plain C++ (no Arduino); the sketch prints what these functions report.
namespace Tracker {

constexpr unsigned MAX_DEVICES = 8;
constexpr unsigned LABEL_LEN = 20;

struct Device {
  bool active = false;
  uint32_t id = 0;
  char label[LABEL_LEN] = "";
  bool confident = false;     // label accepted by the model gate
  float currentA = 0;         // device RMS current (A)
  uint32_t onMs = 0;          // uptime when it started
  uint32_t lastOnEventMs = 0; // last ON step merged into it
  uint8_t steps = 0;          // ON steps merged (staged start-up)
  double energyVAh = 0;       // estimated apparent energy
  uint32_t accountedMs = 0;   // energy counted up to this time
};

struct Config {
  uint32_t stagedMergeMs, idleCloseMs;
  float offMaxRelErr, offMinAbsA, idleA, mainsV;
};

enum CloseReason { OFF_MATCHED, OFF_IDLE, OFF_IDLE_TIMEOUT };
inline const char *closeReasonName(CloseReason r) {
  return r == OFF_MATCHED ? "off_event" : r == OFF_IDLE ? "off_event_idle" : "idle_timeout";
}

class DeviceTracker {
 public:
  explicit DeviceTracker(const Config &c) : cfg(c) {}

  // Returns the device index the ON event was assigned to (-1 if the table is full).
  int onEvent(const char *label, bool confident, float currentA, uint32_t nowMs, bool &merged) {
    merged = false;
    // Staged start-up: a further ON step shortly after another one, from a
    // device that is not confidently something else, extends that device.
    if (lastOn >= 0 && dev[lastOn].active && nowMs - dev[lastOn].lastOnEventMs <= cfg.stagedMergeMs &&
        (!confident || !dev[lastOn].confident || std::strcmp(label, dev[lastOn].label) == 0)) {
      Device &d = dev[lastOn];
      accrue(d, nowMs);  // energy at the old current up to this step
      d.currentA += currentA; d.lastOnEventMs = nowMs; ++d.steps; merged = true;
      if (confident && !d.confident) { setLabel(d, label); d.confident = true; }
      return lastOn;
    }
    for (unsigned i = 0; i < MAX_DEVICES; ++i) {
      if (dev[i].active) continue;
      Device &d = dev[i];
      d = Device(); d.active = true; d.id = ++nextId; setLabel(d, label); d.confident = confident;
      d.currentA = currentA; d.onMs = nowMs; d.lastOnEventMs = nowMs; d.steps = 1; d.accountedMs = nowMs;
      lastOn = (int)i;
      return (int)i;
    }
    return -1;
  }

  // Matches an OFF step of size offA. Returns the closed device index, or -1.
  // If nothing matches but the remaining current is idle, closes everything
  // (the caller then drains them with nextClosed()).
  int offEvent(float offA, float totalAfterA, uint32_t nowMs, float &relErr) {
    int best = -1; relErr = 1e9f;
    for (unsigned i = 0; i < MAX_DEVICES; ++i) {
      if (!dev[i].active) continue;
      const float err = std::fabs(offA - dev[i].currentA) / std::fmax(dev[i].currentA, cfg.offMinAbsA);
      if (err < relErr) { relErr = err; best = (int)i; }
    }
    if (best >= 0 && relErr <= cfg.offMaxRelErr) { close(best, nowMs, OFF_MATCHED); return best; }
    if (totalAfterA < cfg.idleA) closeAll(nowMs, OFF_IDLE);
    return -1;
  }

  // Call regularly: integrates energy and closes devices missed while idle.
  void tick(uint32_t nowMs, float totalA) {
    for (auto &d : dev) if (d.active) accrue(d, nowMs);
    if (totalA < cfg.idleA) {
      if (!idleSinceMs) idleSinceMs = nowMs ? nowMs : 1;
      if (nowMs - idleSinceMs >= cfg.idleCloseMs) closeAll(nowMs, OFF_IDLE_TIMEOUT);
    } else {
      idleSinceMs = 0;
    }
  }

  // Devices closed since the last call, one at a time (for reporting).
  bool nextClosed(Device &d, uint32_t &offMs, CloseReason &why) {
    if (!closedCount) return false;
    --closedCount; d = closed[closedCount].d; offMs = closed[closedCount].offMs; why = closed[closedCount].why;
    return true;
  }

  const Device &device(unsigned i) const { return dev[i]; }
  float trackedCurrent() const { float s = 0; for (auto &d : dev) if (d.active) s += d.currentA; return s; }
  unsigned activeCount() const { unsigned n = 0; for (auto &d : dev) if (d.active) ++n; return n; }

 private:
  struct Closed { Device d; uint32_t offMs; CloseReason why; };
  Config cfg;
  Device dev[MAX_DEVICES];
  Closed closed[MAX_DEVICES];
  unsigned closedCount = 0;
  uint32_t nextId = 0, idleSinceMs = 0;
  int lastOn = -1;

  // Events are processed ~1 s after they happen, while ticks keep running, so
  // nowMs can be earlier than accountedMs: the negative step removes the excess.
  void accrue(Device &d, uint32_t nowMs) const {
    d.energyVAh += cfg.mainsV * d.currentA * ((int32_t)(nowMs - d.accountedMs) / 3600000.0);
    d.accountedMs = nowMs;
  }
  static void setLabel(Device &d, const char *label) {
    std::strncpy(d.label, label, LABEL_LEN - 1); d.label[LABEL_LEN - 1] = 0;
  }
  void close(int i, uint32_t nowMs, CloseReason why) {
    accrue(dev[i], nowMs);  // energy up to the exact OFF time
    if (closedCount < MAX_DEVICES) closed[closedCount++] = {dev[i], nowMs, why};
    dev[i].active = false;
    if (lastOn == i) lastOn = -1;
  }
  void closeAll(uint32_t nowMs, CloseReason why) {
    for (unsigned i = 0; i < MAX_DEVICES; ++i) if (dev[i].active) close((int)i, nowMs, why);
  }
};
}
