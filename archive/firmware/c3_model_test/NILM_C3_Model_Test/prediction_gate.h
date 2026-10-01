#pragma once
#include <math.h>
#include <stdint.h>
namespace PredictionGate {
// Engineering defaults for a bench test, NOT calibrated unknown-rejection performance.
constexpr double MIN_SCORE = 0.60;
constexpr double MIN_MARGIN = 0.10;
inline const char *reason(uint16_t qualityFlags, double backgroundRms,
                          int best, double score, double margin) {
  if (qualityFlags) return "invalid_measurement";
  if (!isfinite(backgroundRms) || backgroundRms > 0.10) return "background_load";
  if (best < 0 || !isfinite(score) || !isfinite(margin)) return "invalid_features";
  if (score < MIN_SCORE || margin < MIN_MARGIN) return "low_score";
  return "accepted_experimental";
}
}
