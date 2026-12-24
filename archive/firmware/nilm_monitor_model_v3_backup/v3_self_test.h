#pragma once
#include <cstring>
#include "feature_v3.h"
#include "whited_model_v3.h"
// Boot self-test: stored WHITED waveforms must reproduce the PC-computed
// features bit-for-bit and the expected class. Checks arithmetic, not sensors.
namespace WhitedV3SelfTest {
inline bool run(unsigned &failures) {
  failures = 0;
  for (unsigned s = 0; s < WhitedModelV3::SELF_COUNT; ++s) {
    float out[WhitedV3::FEATURE_COUNT]; WhitedV3::Diag d{};
    const int status = WhitedV3::extract(WhitedModelV3::SELF_WAVE[s], WhitedModelV3::SELF_LEN,
        WhitedModelV3::SELF_SEARCH_START, WhitedModelV3::SELF_SEARCH_END, 4000.0f, out, d);
    bool ok = status == WhitedV3::OK &&
        std::memcmp(out, WhitedModelV3::SELF_FEATURES[s], sizeof(out)) == 0;
    double scores[WhitedModelV3::CLASS_COUNT];
    ok = ok && WhitedModelV3::predict(out, scores) == WhitedModelV3::SELF_CLASS[s];
    if (!ok) ++failures;
  }
  return failures == 0;
}
}
