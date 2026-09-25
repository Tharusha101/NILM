#pragma once
#include <cmath>
// Matches the new logger's 800-sample, float32 Goertzel feature arithmetic.
// Input is already midpoint-corrected current in amperes, not ADC counts.
namespace WhitedFeatures {
constexpr unsigned N=800;
inline float amplitude(const float *x, float hz, float fs) {
  const float omega=(float)(2.0*3.14159265358979323846*hz/fs);
  const float coefficient=2.0f*cosf(omega);
  float q0=0,q1=0,q2=0;
  for(unsigned i=0;i<N;++i) {q0=coefficient*q1-q2+x[i];q2=q1;q1=q0;}
  const float power=q1*q1+q2*q2-coefficient*q1*q2;
  return sqrtf(fmaxf(0,power))*(2.0f/N);
}
inline bool extract(const float *x, float fs, float out[8], float &hz) {
  double sum=0;float peak=0;
  for(unsigned i=0;i<N;++i) {
    if(!std::isfinite(x[i])) return false;
    sum+=(double)x[i]*(double)x[i];peak=fmaxf(peak,fabsf(x[i]));
  }
  out[0]=sqrtf((float)(sum/N));out[1]=peak;
  if(out[0]<0.05f || !std::isfinite(fs) || fs<3800 || fs>4200) return false;
  out[2]=peak/out[0];float best=-1;hz=50;
  for(int k=0;k<=20;++k) {
    const float candidate=49.0f+0.1f*k;
    const float a=amplitude(x,candidate,fs);
    if(a>best){best=a;hz=candidate;}
  }
  out[3]=amplitude(x,hz,fs);
  if(out[3]<0.001f) return false;
  const float h3=amplitude(x,hz*3,fs),h5=amplitude(x,hz*5,fs),h7=amplitude(x,hz*7,fs);
  out[4]=h3/out[3];out[5]=h5/out[3];out[6]=h7/out[3];
  out[7]=sqrtf(h3*h3+h5*h5+h7*h7)/out[3];
  for(unsigned i=0;i<8;++i) if(!std::isfinite(out[i])) return false;
  return true;
}
}
