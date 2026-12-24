// Host CycleDetector exercise only. Supply one centered RMS current per 20 ms.
// The busy interval omits serial, inference and analysis. Print cycle indices,
// not wall-clock estimates. Reset at every explicit discontinuity.
#include <cmath>
#include <cstdio>
#include <deque>
#include "../firmware/nilm_monitor/NILM_Monitor/config.h"
#include "../firmware/nilm_monitor/NILM_Monitor/detector.h"

static Detector::CycleDetector fresh() {
  Detector::CycleDetector d({EVENT_THRESHOLD_MIN_A, NOISE_MULTIPLIER, NOISE_ALPHA,
    NOISE_CAP_A, EVENT_RELEASE_RATIO, BASELINE_ALPHA, EVENT_CONFIRM_CYCLES,
    MAX_WEAK_CYCLES, EVENT_COOLDOWN_MS, REJECT_COOLDOWN_MS, NOISE_FREEZE_MS,
    LEVEL_ALPHA, LEVEL_HOLD_MS, LEVEL_RECENT_MS, SETTLE_MS, SETTLE_FRACTION});
  d.block(500);
  return d;
}

int main() {
  auto detector = fresh();
  std::deque<float> last;
  unsigned reset, tick=0, first=0, size=0;
  float rms=0, before=0;
  int countdown=0;
  while (std::scanf("%u %f", &reset, &rms)==2) {
    if (!std::isfinite(rms) || rms < 0) return 1;
    if (reset) { tick=0; countdown=0; detector=fresh(); last.clear(); }
    ++tick;
    const uint32_t now=tick*20;
    if (rms < DETECTOR_NOISE_FLOOR_A) rms=0;
    auto meanRms=[&]() {
      double sq=0;
      for (float v:last) sq+=v*v;
      return last.empty()?0.f:float(std::sqrt(sq/last.size()));
    };
    // As in processSample, finish the pending post buffer before onCycle.
    last.push_back(rms);
    if (last.size()>10) last.pop_front();
    const bool done=countdown>0 && --countdown==0 && detector.captureDone(now);
    const auto action=detector.onCycle(rms,now,done,tick>=20);
    if (done) {
      std::printf("%u %s capture\n",first,detector.isOn()?"ON":"OFF");
      const float level=meanRms();
      detector.eventAnalysed(level,now,level-before);
    } else if (action==Detector::START) {
      countdown=POST_EVENT_SAMPLES/CYCLE_SAMPLES;
      before=detector.reportedLevel();
      first=size;
    } else if (action==Detector::REJECT) {
      countdown=0;
    } else if (action==Detector::LEVEL_CHANGE) {
      std::printf("%u %s level\n",size,detector.levelChangeDelta()>0?"ON":"OFF");
    }
    ++size;
  }
  return std::feof(stdin)?0:2;
}
