// Model-only smoke test. This does not acquire current or detect appliances.
#include <Arduino.h>
#include "whited_model.h"
void setup() {
  Serial.begin(115200);delay(2000);
  Serial.println("WHITED model-only self-test; no sensor acquisition");
  Serial.println(WhitedModel::MODEL_ID);
  bool passed=true;
  for(unsigned n=0;n<3;++n) {
    double scores[WhitedModel::CLASS_COUNT];
    const uint32_t start=micros();
    int best=WhitedModel::predict(WhitedModel::SELF_INPUT[n],scores);
    const uint32_t elapsed=micros()-start;
    if(best!=WhitedModel::SELF_CLASS[n] || fabs(scores[best]-WhitedModel::SELF_SCORE[n])>1e-10)passed=false;
    Serial.print("vector=");Serial.print(n);Serial.print(",label=");Serial.print(WhitedModel::LABELS[best]);
    Serial.print(",score=");Serial.print(scores[best],6);Serial.print(",inference_us=");Serial.println(elapsed);
  }
  Serial.println(passed?"MODEL_SELF_TEST=PASS":"MODEL_SELF_TEST=FAIL");
  Serial.println("Integrate whited_model.h with logger features to classify real measurements.");
}
void loop(){delay(1000);}
