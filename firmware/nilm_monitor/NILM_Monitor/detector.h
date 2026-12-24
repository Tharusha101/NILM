#pragma once
#include <cmath>
#include <cstdint>
// Cycle-RMS event detector (plain C++, unit-tested on the PC).
//
// Behaviour kept from the tested logger: a cycle whose RMS differs from the slow
// baseline by >= threshold starts a candidate; the candidate is confirmed after
// `confirmCycles` strong cycles in the same direction, or rejected ("transient").
// The threshold adapts to the line's normal wander (min thresholdMinA).
//
// Added 2026-09-27 after the fan-speed and laptop-charger misses:
//  1. Level-change catch-up: if the current settles >= threshold away from the last
//     reported level, having changed within the last few seconds, and holds for
//     levelHoldMs without an event, a LEVEL_CHANGE is reported (no waveform capture).
//     A rejected spike can no longer hide a real change in the baseline, while slow
//     drift over minutes (a charger tapering off) is not reported.
//  2. No noise learning for noiseFreezeMs after any candidate, rejection, event or
//     level change, and not while the level is away from the reported level, so
//     catching up to a new level is never mistaken for line noise.
//  3. Settling: for settleMs after an event, a step in the opposite direction must be
//     at least settleFraction of that event (a blender's 6.9 A start decays to 1.1 A
//     over ~2 s; its 0.1 A tail produced false OFF events). Smaller drift is absorbed.
namespace Detector {

struct Config {
  float thresholdMinA, noiseMultiplier, noiseAlpha, noiseCapA, releaseRatio, baselineAlpha;
  uint8_t confirmCycles, maxWeakCycles;
  uint32_t eventCooldownMs, rejectCooldownMs, noiseFreezeMs;
  float levelAlpha;          // fast level average per cycle
  uint32_t levelHoldMs;      // the new level must hold this long
  uint32_t levelRecentMs;    // ...and must have changed within this window
  uint32_t settleMs;         // after an event, the device may still be settling ...
  float settleFraction;      // ... so opposite steps smaller than this x the event are ignored
};

enum Action { NONE, START, REJECT, LEVEL_CHANGE };

class CycleDetector {
 public:
  explicit CycleDetector(const Config &c) : cfg(c), threshold_(c.thresholdMinA) {}

  // One mains cycle's RMS. `busy` = an event is being analysed (cycles ignored for
  // detection); `canStart` = the pre-event buffer is ready for a capture.
  Action onCycle(float irms, uint32_t nowMs, bool busy, bool canStart) {
    // Poll even during analysis. Expired deadlines must stay inactive after
    // another 2^31 ms of quiet operation or a millis() wrap.
    blockedUntil_.poll(nowMs);
    noiseFrozenUntil_.poll(nowMs);
    settleUntil_.poll(nowMs);
    level_ = levelValid_ ? level_ + cfg.levelAlpha * (irms - level_) : irms;
    levelValid_ = true;
    remember(nowMs);
    if (busy) return NONE;
    if (!valid_) { baseline_ = reported_ = irms; valid_ = true; return NONE; }
    if (candidate_) return update(irms, nowMs);
    // Checked first: a level that has held for levelHoldMs wins over yet another
    // candidate (a fluctuating new load can otherwise start and fail candidates forever).
    if (levelChange(nowMs)) return LEVEL_CHANGE;
    const float delta = irms - baseline_;
    const bool settling = settleUntil_.active;
    if (settling) baseline_ += 0.05f * (irms - baseline_);   // follow the settling device faster
    if (canStart && !blockedUntil_.active && std::fabs(delta) >= threshold_ &&
        !(settling && delta * settleStep_ < 0 && std::fabs(delta) < cfg.settleFraction * std::fabs(settleStep_))) {
      candidate_ = true; confirmed_ = false; on_ = delta > 0;
      candBaseline_ = baseline_; candDelta_ = delta; candThreshold_ = threshold_;
      strong_ = 1; weak_ = 0; freeze(nowMs);
      return START;
    }
    // Learn noise only while the level sits at the last reported level: a real step,
    // even one below the threshold (a 0.14 A fan, 2026-09-27 09:36), must not raise it.
    if (std::fabs(delta) < threshold_ && !noiseFrozenUntil_.active && divergedSince_ == 0 &&
        std::fabs(level_ - reported_) < 0.5f * threshold_) {
      noise_ = noise_ * (1.0f - cfg.noiseAlpha) + std::fmin(std::fabs(delta), cfg.noiseCapA) * cfg.noiseAlpha;
      threshold_ = std::fmax(cfg.thresholdMinA, cfg.noiseMultiplier * noise_);
    }
    baseline_ = baseline_ * (1.0f - cfg.baselineAlpha) + irms * cfg.baselineAlpha;
    return NONE;
  }

  // The post-event capture is complete. True: confirmed, analyse it. False: rejected.
  bool captureDone(uint32_t nowMs) {
    if (candidate_ && confirmed_) return true;
    reject(nowMs);
    return false;
  }

  // After an event was analysed: continue from the measured level.
  // stepA: the event's size, positive for ON and negative for OFF.
  void eventAnalysed(float afterA, uint32_t nowMs, float stepA = 0) {
    candidate_ = false; confirmed_ = false;
    baseline_ = reported_ = afterA; valid_ = true; divergedSince_ = 0;
    settleStep_ = stepA; settleUntil_.arm(nowMs + cfg.settleMs);
    blockedUntil_.arm(nowMs + cfg.eventCooldownMs);
    freeze(nowMs);
  }

  void block(uint32_t untilMs) { blockedUntil_.arm(untilMs); }
  bool candidateActive() const { return candidate_; }
  bool isOn() const { return on_; }
  float candidateThreshold() const { return candThreshold_; }
  float threshold() const { return threshold_; }
  float noise() const { return noise_; }
  float level() const { return level_; }
  float reportedLevel() const { return reported_; }
  float levelChangeDelta() const { return levelDelta_; }

 private:
  static constexpr unsigned HISTORY = 24;   // level every 250 ms, 6 s
  Config cfg;
  bool valid_ = false, levelValid_ = false, candidate_ = false, confirmed_ = false, on_ = false;
  float baseline_ = 0, reported_ = 0, level_ = 0, noise_ = 0, threshold_;
  float candBaseline_ = 0, candDelta_ = 0, candThreshold_ = 0, levelDelta_ = 0;
  uint8_t strong_ = 0, weak_ = 0;
  // All delays and the interval between polls must be shorter than 2^31 ms.
  struct Deadline {
    uint32_t end = 0;
    bool active = false;
    void arm(uint32_t at) { end = at; active = true; }
    void poll(uint32_t now) {
      if (active && uint32_t(now - end) < 0x80000000u) active = false;
    }
  };
  Deadline blockedUntil_, noiseFrozenUntil_, settleUntil_;
  uint32_t divergedSince_ = 0;
  float settleStep_ = 0;
  float hist_[HISTORY] = {0};
  uint32_t histMs_[HISTORY] = {0};
  unsigned histNext_ = 0, histCount_ = 0;
  uint32_t lastHistMs_ = 0;

  void freeze(uint32_t nowMs) { noiseFrozenUntil_.arm(nowMs + cfg.noiseFreezeMs); }

  void reject(uint32_t nowMs) {
    candidate_ = false; confirmed_ = false;
    blockedUntil_.arm(nowMs + cfg.rejectCooldownMs);
    freeze(nowMs);
  }

  Action update(float irms, uint32_t nowMs) {
    const float delta = irms - candBaseline_;
    const bool same = candDelta_ > 0 ? delta > 0 : delta < 0;
    // Switching spike followed by a real step the other way (a rotary switch breaking
    // contact, an inrush then a lower level): restart in the new direction at once
    // instead of rejecting and pausing, which caught the step 12 cycles late.
    if (!same && std::fabs(delta) >= candThreshold_) {
      on_ = delta > 0; candDelta_ = delta; strong_ = 1; weak_ = 0; confirmed_ = false;
      return START;
    }
    // A brief small reversal (a motor's switch-off spike, 2026-09-27 09:31) counts as a
    // weak cycle instead of rejecting the candidate outright and triggering 250 ms late.
    if (!same) {
      if (++weak_ > cfg.maxWeakCycles) { reject(nowMs); return REJECT; }
      return NONE;
    }
    if (std::fabs(delta) <= cfg.releaseRatio * candThreshold_) { reject(nowMs); return REJECT; }
    if (std::fabs(delta) >= candThreshold_) { ++strong_; weak_ = 0; }
    else if (++weak_ > cfg.maxWeakCycles) { reject(nowMs); return REJECT; }
    if (!confirmed_ && strong_ >= cfg.confirmCycles) confirmed_ = true;
    return NONE;
  }

  void remember(uint32_t nowMs) {
    if (histCount_ && (uint32_t)(nowMs - lastHistMs_) < 250) return;
    hist_[histNext_] = level_; histMs_[histNext_] = nowMs; lastHistMs_ = nowMs;
    histNext_ = (histNext_ + 1) % HISTORY; if (histCount_ < HISTORY) ++histCount_;
  }

  // Level about `ago` ms before now (oldest available if the history is shorter).
  float levelAgo(uint32_t nowMs, uint32_t ago) const {
    float v = level_;
    for (unsigned k = 1; k <= histCount_; ++k) {
      const unsigned i = (histNext_ + HISTORY - k) % HISTORY;
      v = hist_[i];
      if ((uint32_t)(nowMs - histMs_[i]) >= ago) break;
    }
    return v;
  }

  bool levelChange(uint32_t nowMs) {
    const float limit = std::fmax(cfg.thresholdMinA, threshold_);
    const float diff = level_ - reported_;
    // Settling drift opposite to the last event: absorb it into the reported level.
    if (settleUntil_.active && diff * settleStep_ < 0 &&
        std::fabs(diff) < cfg.settleFraction * std::fabs(settleStep_)) {
      reported_ = level_; divergedSince_ = 0; return false;
    }
    if (std::fabs(diff) < limit) { divergedSince_ = 0; return false; }
    if (divergedSince_ == 0) { divergedSince_ = nowMs ? nowMs : 1; return false; }
    if ((uint32_t)(nowMs - divergedSince_) < cfg.levelHoldMs || blockedUntil_.active) return false;
    // Must be a recent step, not a slow drift: the level moved within the recent window.
    if (std::fabs(level_ - levelAgo(nowMs, cfg.levelRecentMs)) < limit) {
      reported_ = level_; divergedSince_ = 0;   // slow drift: accept silently as the new reference
      return false;
    }
    levelDelta_ = diff;
    reported_ = baseline_ = level_; divergedSince_ = 0;
    blockedUntil_.arm(nowMs + cfg.eventCooldownMs);
    freeze(nowMs);
    return true;
  }
};
}
