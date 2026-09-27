#pragma once
#include <cmath>
#include <cstring>
// =====================================================================
// Model interface. The monitor sketch only uses what is declared here.
// To deploy a new model: replace feature_v3.h / whited_model_v3.h /
// v3_self_test.h with the newly generated headers (or new ones) and adapt
// this file; the acquisition, tracking and output code stay unchanged.
// Current model: WHITED v3, 32 current-only features, 6 classes.
// =====================================================================
#include "v3_self_test.h"   // includes feature_v3.h and whited_model_v3.h

namespace NilmModel {
constexpr unsigned FEATURE_COUNT = WhitedV3::FEATURE_COUNT;
constexpr unsigned CLASS_COUNT   = WhitedModelV3::CLASS_COUNT;
constexpr float MAX_UNSTABLE     = 0.3f;   // steady-window RMS variation allowed

inline const char *modelId() { return WhitedModelV3::MODEL_ID; }
inline const char *label(int c) { return (c >= 0 && c < (int)CLASS_COUNT) ? WhitedModelV3::LABELS[c] : "unknown"; }
inline const char *featureName(unsigned i) { return WhitedV3::NAMES[i]; }
inline bool selfTest(unsigned &failures) { return WhitedV3SelfTest::run(failures); }

struct Result {
  int status = -1;              // feature extractor status (0 = OK)
  int best = -1;                // best class index, -1 if none
  bool accepted = false;        // passed the score/margin gate
  const char *reason = "";      // why it was (not) accepted
  float score = NAN, margin = NAN;
  double scores[CLASS_COUNT] = {0};
  float features[FEATURE_COUNT] = {0};
  WhitedV3::Diag diag{};
};

// Classify an ON event. x = current in amperes (background already removed),
// with the event onset somewhere in [searchStart, searchEnd).
inline void classify(const float *x, unsigned len, unsigned searchStart, unsigned searchEnd, float fs, Result &r) {
  r = Result();
  r.status = WhitedV3::extract(x, len, searchStart, searchEnd, fs, r.features, r.diag);
  if (r.status == WhitedV3::BACKGROUND) { r.reason = "background_not_removed"; return; }
  if (r.status != WhitedV3::OK) { r.reason = "invalid_features"; return; }
  if (r.diag.stability > MAX_UNSTABLE) { r.reason = "unstable_steady_window"; return; }
  r.best = WhitedModelV3::predict(r.features, r.scores);
  if (r.best < 0) { r.reason = "invalid_features"; return; }
  r.score = (float)r.scores[r.best];
  double second = 0;
  for (unsigned c = 0; c < CLASS_COUNT; ++c) if ((int)c != r.best && r.scores[c] > second) second = r.scores[c];
  r.margin = (float)(r.score - second);
  r.accepted = r.score >= WhitedModelV3::ACCEPT_SCORE && r.margin >= WhitedModelV3::ACCEPT_MARGIN;
  r.reason = r.accepted ? "accepted" : "low_score";
}
}
