#pragma once
#include <cstring>
#include "feature_v4.h"
#include "model_v4.h"
// Boot self-test: stored snippets (ADC codes) must reproduce the PC-computed
// features bit-for-bit and the expected class. Checks arithmetic, not sensors.
namespace V4SelfTest {
inline bool run(unsigned &failures) {
  static float wave[ModelV4::SELF_LEN];
  failures = 0;
  for (unsigned s = 0; s < ModelV4::SELF_COUNT; ++s) {
    for (unsigned i = 0; i < ModelV4::SELF_LEN; ++i) wave[i] = ModelV4::SELF_WAVE[s][i] * ModelV4::SELF_AMPS_PER_COUNT;
    float out[FeaturesV4::FEATURE_COUNT]; FeaturesV4::Diag d{};
    const int status = FeaturesV4::extract(wave, ModelV4::SELF_LEN, ModelV4::SELF_SEARCH_START,
                                           ModelV4::SELF_SEARCH_END, 4000.0f, out, d);
    bool ok = status == FeaturesV4::OK && std::memcmp(out, ModelV4::SELF_FEATURES[s], sizeof(out)) == 0;
    double scores[ModelV4::CLASS_COUNT];
    ok = ok && ModelV4::predict(out, scores) == ModelV4::SELF_CLASS[s];
    if (!ok) ++failures;
  }
  return failures == 0;
}
}
