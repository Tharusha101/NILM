"""Add the WHITED model to a separate copy of the user's September logger."""
from pathlib import Path
import shutil
ROOT=Path(__file__).resolve().parents[2]
out=ROOT/'archive/firmware/whited_logger_test/WHITED_Logger_Model'
out.mkdir(parents=True,exist_ok=True)
text=(ROOT/'kettle_validation_lab/whited_model/reference_logger.txt').read_text()
text=text.replace('#include <MCP3202.h>','#include "MCP3202.h"\n#include "whited_model.h"')
text=text.replace('"whited_compatible,"','"on_event,"')
function='''
void reportWhitedPrediction(const float values[8], bool valid, float background) {
    double scores[WhitedModel::CLASS_COUNT];
    const uint32_t start=micros();
    int best=-1;
    const char *reason="accepted_experimental";
    if(!eventIsOn) reason="off_event_not_trained";
    else if(!valid) reason="invalid_measurement";
    else if(!isfinite(background) || background>0.1f) reason="background_load";
    else {best=WhitedModel::predict(values,scores);if(best<0)reason="invalid_features";}
    double score=NAN,margin=NAN;
    if(best>=0) {
        score=scores[best];double second=0;
        for(unsigned c=0;c<WhitedModel::CLASS_COUNT;++c)if((int)c!=best && scores[c]>second)second=scores[c];
        margin=score-second;
        if(score<0.6 || margin<0.1)reason="low_score";
    }
    const bool accepted=strcmp(reason,"accepted_experimental")==0;
    const uint32_t elapsed=micros()-start;
    Serial.print("# WHITED_PREDICTION,event=");Serial.print(totalEventNumber);
    Serial.print(",label=");Serial.print(accepted?WhitedModel::LABELS[best]:"unknown");
    Serial.print(",candidate=");Serial.print(best>=0?WhitedModel::LABELS[best]:"none");
    Serial.print(",score=");Serial.print(score,6);
    Serial.print(",margin=");Serial.print(margin,6);
    Serial.print(",reason=");Serial.print(reason);
    Serial.print(",inference_us=");Serial.print(elapsed);
    Serial.print(",model=");Serial.println(WhitedModel::MODEL_ID);
}

'''
# Insert before the function that analyzes and prints an event.
marker=text.rfind('\nvoid ',0,text.index('    totalEventNumber++;'))
assert marker>=0
text=text[:marker]+'\n'+function+text[marker:]
needle='    // UPDATE BASELINE'
point=text.index(needle,text.index('    totalEventNumber++;'))
point=text.rfind('    // =================================================',0,point)
inference='''
    const float modelFeatures[8]={steadyRms,steadyPeak,crestFactor,H1,H3ratio,H5ratio,H7ratio,THD};
    bool modelValid=captureValid && isfinite(eventMeasuredSampleRate) &&
        eventMeasuredSampleRate>=3800 && eventMeasuredSampleRate<=4200 && H1>0.001f;
    for(unsigned i=0;i<EVENT_BUFFER_SIZE;++i)
        if(eventBuffer[i]<=2 || eventBuffer[i]>=4093)modelValid=false;
    reportWhitedPrediction(modelFeatures,modelValid,beforeRms);

'''
text=text[:point]+inference+text[point:]
text=text.replace('    delay(500);','''    delay(2000);
    Serial.println("WHITED model test: 46.25% held-out accuracy; local accuracy unverified");
    Serial.println(WhitedModel::MODEL_ID);
    for(unsigned n=0;n<3;++n) {
        double scores[WhitedModel::CLASS_COUNT];
        int best=WhitedModel::predict(WhitedModel::SELF_INPUT[n],scores);
        if(best!=WhitedModel::SELF_CLASS[n] || fabs(scores[best]-WhitedModel::SELF_SCORE[n])>1e-10) {
            Serial.println("MODEL_SELF_TEST=FAIL");for(;;)delay(1000);
        }
    }
    Serial.println("MODEL_SELF_TEST=PASS");''',1)
(out/'WHITED_Logger_Model.ino').write_text(text)
shutil.copyfile(ROOT/'archive/firmware/whited_tinyml/WHITED_TinyML/whited_model.h',out/'whited_model.h')
print(out)
