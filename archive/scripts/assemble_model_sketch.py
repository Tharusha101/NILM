"""Build the experimental model-test sketch from the preserved v2 acquisition source."""
from pathlib import Path

ROOT=Path(__file__).resolve().parents[2]
source=ROOT/'archive/firmware/c3_validated/NILM_C3_Validated/NILM_C3_Validated.ino'
target=ROOT/'archive/firmware/c3_model_test/NILM_C3_Model_Test/NILM_C3_Model_Test.ino'
text=source.read_text(encoding='utf-8')
text=text.replace('// NILM-C3 acquisition experiment v2.0.0; ESP32-C3 SuperMini + MCP3202 CH0.',
                  '// NILM-C3 Model Test v0.1: experimental existing PLAID model, not validated local accuracy.')
text=text.replace('#include <Arduino.h>', '#include <Arduino.h>\n#include "public_model.h"\n#include "prediction_gate.h"\n#include "model_self_test.h"')
function='''
bool modelSelfTest() {
  for (unsigned i=0;i<3;++i) {
    double scores[PublicModel::CLASS_COUNT];
    const int best=PublicModel::predict(PublicModel::SELF_INPUT[i],scores);
    if(best!=PublicModel::SELF_CLASS[i] || fabs(scores[best]-PublicModel::SELF_SCORE[i])>1e-10) return false;
  }
  return true;
}

void printPrediction(const Nilm::Features &features, uint16_t flags, double backgroundRms) {
  const double input[8] = {features.stats.rms, features.stats.peak, features.crest,
    features.h1, features.h3Ratio, features.h5Ratio, features.h7Ratio, features.thd};
  double scores[PublicModel::CLASS_COUNT] = {};
  const uint64_t start = (uint64_t)esp_timer_get_time();
  const int best = flags ? -1 : PublicModel::predict(input, scores);
  const uint32_t elapsed = (uint32_t)((uint64_t)esp_timer_get_time()-start);
  double second = 0;
  for (unsigned c=0;c<PublicModel::CLASS_COUNT;++c) if ((int)c!=best && scores[c]>second) second=scores[c];
  const double score = best<0 ? NAN : scores[best];
  const char *decision = PredictionGate::reason(flags, backgroundRms, best, score, score-second);
  const bool accepted = strcmp(decision,"accepted_experimental")==0;
  Serial.print("# PREDICTION,event="); Serial.print(eventNumber);
  Serial.print(",label="); Serial.print(accepted ? PublicModel::LABELS[best] : "unknown");
  Serial.print(",candidate="); Serial.print(best<0 ? "none" : PublicModel::LABELS[best]);
  Serial.print(",score="); printValue(score,4);
  Serial.print(",margin="); printValue(score-second,4);
  Serial.print(",reason="); Serial.print(decision);
  Serial.print(",inference_us="); Serial.print(elapsed);
  Serial.print(",model="); Serial.println(PublicModel::MODEL_ID);
}

'''
text=text.replace('void reportEvent() {',function+'void reportEvent() {')
text=text.replace('  Serial.println(",c3-current-v2");',
                  '  Serial.println(",c3-current-v2");\n  printPrediction(features, flags, isOn ? beforeRms : afterRms);')
text=text.replace('  Serial.println("# NILM-C3 v2.0.0: ESP32-C3 SuperMini / MCP3202 CH0");',
                  '  Serial.println("# NILM-C3 MODEL TEST v0.1 / ESP32-C3 SuperMini / MCP3202 CH0");\n'
                  '  Serial.println("# EXPERIMENTAL: public model failed 89/89 external kettle labels; local accuracy unknown.");\n'
                  '  Serial.println("# Test one appliance at a time. Scores are not calibrated confidence.");\n'
                  '  Serial.print("# model="); Serial.println(PublicModel::MODEL_ID);\n'
                  '  if (!modelSelfTest()) { Serial.println("# MODEL_SELF_TEST=FAIL"); for (;;) delay(1000); }\n'
                  '  Serial.println("# MODEL_SELF_TEST=PASS (3 feature vectors; not appliance accuracy)");')
assert text.count('printPrediction(features, flags')==1
target.parent.mkdir(parents=True,exist_ok=True)
target.write_text(text,encoding='utf-8')
print(target)
