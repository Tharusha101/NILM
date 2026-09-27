"""Compile the supplied logger's actual math functions and compare feature_core."""
import json
from pathlib import Path
import re
import subprocess
HERE=Path(__file__).resolve().parent
text=(HERE/'reference_logger.txt').read_text()
functions=[]
for name in ['rawToCurrentWithMidpoint','calculateRMS','calculatePeak','goertzelMagnitude','estimateFundamentalHz']:
    start=re.search(r'float '+name+r'\s*\(',text).start()
    brace=text.index('{',start);depth=1;end=brace+1
    while depth:
        if text[end]=='{':depth+=1
        if text[end]=='}':depth-=1
        end+=1
    functions.append(text[start:end])
source='''#include <cmath>
#include <cstdint>
#include <cassert>
#include <iostream>
#include "feature_core.h"
#define PI 3.1415926535897932384626433832795
constexpr float ADC_VREF=3.3f,AMPS_PER_VOLT=13.18f;
constexpr uint16_t ADC_MAX=4095;
uint16_t eventBuffer[4800];
'''+ '\n'.join(functions)+'''
int main(){
  float maximum=0;
  for(int trial=0;trial<200;++trial){
    float midpoint=2000.25f+trial%30, fs=3950+trial%101, freq=49.1f+(trial%19)*.1f;
    float current[800],out[8],hz;
    for(int i=0;i<800;++i){
      double p=2*PI*freq*i/fs+trial*.11;
      eventBuffer[i]=(uint16_t)lround(midpoint+300*sin(p)+((trial%8)*5)*sin(3*p)+12*cos(5*p));
      current[i]=rawToCurrentWithMidpoint(eventBuffer[i],midpoint);
    }
    assert(WhitedFeatures::extract(current,fs,out,hz));
    const float f=estimateFundamentalHz(0,800,midpoint,fs);
    const float h1=goertzelMagnitude(0,800,f,midpoint,fs);
    const float h3=goertzelMagnitude(0,800,f*3.0f,midpoint,fs);
    const float h5=goertzelMagnitude(0,800,f*5.0f,midpoint,fs);
    const float h7=goertzelMagnitude(0,800,f*7.0f,midpoint,fs);
    const float rms=calculateRMS(0,800,midpoint),peak=calculatePeak(0,800,midpoint);
    float expected[8]={rms,peak,peak/rms,h1,h3/h1,h5/h1,h7/h1,sqrtf(h3*h3+h5*h5+h7*h7)/h1};
    assert(f==hz);
    for(int i=0;i<8;++i){float error=fabsf(out[i]-expected[i]);maximum=fmaxf(maximum,error);assert(error<1e-6f);}
  }
  std::cout<<maximum;
}
'''
(HERE/'reference_math_test.cpp').write_text(source)
subprocess.run(['C:/Program Files/LLVM/bin/clang++.exe','-std=c++17','-O2','-ffp-contract=off',str(HERE/'reference_math_test.cpp'),'-o',str(HERE/'reference_math_test.exe')],check=True)
result=subprocess.run([str(HERE/'reference_math_test.exe')],capture_output=True,text=True,check=True)
report=dict(waveforms=200,features_per_waveform=8,maximum_absolute_difference=float(result.stdout),
            frequency_estimates_equal=True,scope='Actual supplied logger math vs feature_core; same current samples on host, not analog/detector equivalence')
(HERE/'reports/logger_feature_parity.json').write_text(json.dumps(report,indent=2)+'\n')
print(json.dumps(report,indent=2))
