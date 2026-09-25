#include <cmath>
#include <cstdint>
#include <cassert>
#include <iostream>
#include "feature_core.h"
#define PI 3.1415926535897932384626433832795
constexpr float ADC_VREF=3.3f,AMPS_PER_VOLT=13.18f;
constexpr uint16_t ADC_MAX=4095;
uint16_t eventBuffer[4800];
float rawToCurrentWithMidpoint(
    uint16_t raw,
    float midpointCounts)
{
    float centered =
        (float)raw -
        midpointCounts;

    float voltage =
        centered *
        (ADC_VREF / ADC_MAX);

    return
        voltage *
        AMPS_PER_VOLT;
}
float calculateRMS(
    uint16_t start,
    uint16_t count,
    float midpointCounts)
{
    double sumSquares = 0.0;

    for (
        uint16_t i = 0;
        i < count;
        i++
    )
    {
        float current =
            rawToCurrentWithMidpoint(
                eventBuffer[start + i],
                midpointCounts
            );

        sumSquares +=
            (double)current *
            (double)current;
    }

    return
        sqrtf(
            (float)(
                sumSquares /
                count
            )
        );
}
float calculatePeak(
    uint16_t start,
    uint16_t count,
    float midpointCounts)
{
    float peak = 0.0f;

    for (
        uint16_t i = 0;
        i < count;
        i++
    )
    {
        float current =
            fabsf(
                rawToCurrentWithMidpoint(
                    eventBuffer[start + i],
                    midpointCounts
                )
            );

        if (current > peak)
        {
            peak = current;
        }
    }

    return peak;
}
float goertzelMagnitude(
    uint16_t start,
    uint16_t count,
    float frequency,
    float midpointCounts,
    float sampleRate)
{
    float omega =
        2.0f *
        PI *
        frequency /
        sampleRate;

    float coefficient =
        2.0f *
        cosf(omega);

    float q0 = 0.0f;
    float q1 = 0.0f;
    float q2 = 0.0f;

    for (
        uint16_t i = 0;
        i < count;
        i++
    )
    {
        float sample =
            rawToCurrentWithMidpoint(
                eventBuffer[start + i],
                midpointCounts
            );

        q0 =
            coefficient *
            q1 -
            q2 +
            sample;

        q2 = q1;
        q1 = q0;
    }

    float magnitudeSquared =
        q1 * q1 +
        q2 * q2 -
        coefficient *
        q1 *
        q2;

    if (
        magnitudeSquared <
        0.0f
    )
    {
        magnitudeSquared =
            0.0f;
    }

    // Peak amplitude
    return
        sqrtf(
            magnitudeSquared
        )
        *
        (2.0f / count);
}
float estimateFundamentalHz(
    uint16_t start,
    uint16_t count,
    float midpointCounts,
    float sampleRate)
{
    float bestFrequency =
        50.0f;

    float bestMagnitude =
        -1.0f;

    for (
        int k = 0;
        k <= 20;
        k++
    )
    {
        float frequency =
            49.0f +
            0.1f *
            k;

        float magnitude =
            goertzelMagnitude(
                start,
                count,
                frequency,
                midpointCounts,
                sampleRate
            );

        if (
            magnitude >
            bestMagnitude
        )
        {
            bestMagnitude =
                magnitude;

            bestFrequency =
                frequency;
        }
    }

    return bestFrequency;
}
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
