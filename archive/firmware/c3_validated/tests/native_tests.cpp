#define NILM_HOST_TEST
#include "../NILM_C3_Validated/NILM_C3_Validated.ino"
#include <assert.h>
#include <stdio.h>

static Nilm::Sample samples[800];
static Nilm::Config cfg = {3.3/4095*13.18, 0.05, 0.05, 50};

void makeSignal(double hz, double h3, double h5 = 0, double dc = 2062, double peak = 6.36) {
  for (unsigned i = 0; i < 800; ++i) {
    const double angle = 2*Nilm::PI_VALUE*hz*i/4000;
    const double value = peak*(sin(angle)+h3*sin(3*angle)+h5*cos(5*angle));
    samples[i] = {(uint64_t)i*250, i, (uint16_t)lround(dc+value/cfg.ampsPerCount), 0};
  }
}

int main() {
  unsigned tests = 0;
  makeSignal(50, 0);
  auto f = Nilm::analyze(samples, 800, cfg);
  assert(f.flags == 0 && f.h3Ratio < 0.0002);
  assert(fabs(f.stats.rms-6.36/sqrt(2.0)) < 0.01); ++tests;

  makeSignal(50, 0.02, 0.01);
  f = Nilm::analyze(samples, 800, cfg);
  assert(f.flags == 0 && fabs(f.h3Ratio-0.02) < 0.0003 && fabs(f.h5Ratio-0.01) < 0.0003);
  assert(fabs(f.thd-sqrt(0.0005)) < 0.0003); ++tests;

  makeSignal(50.2665, 0.02, 0.01);
  f = Nilm::analyze(samples, 800, cfg);
  assert(f.flags == 0 && fabs(f.hz-50.2665) < 0.01 && fabs(f.h3Ratio-0.02) < 0.0003); ++tests;

  makeSignal(49.73, 0, 0, 2200);
  f = Nilm::analyze(samples, 800, cfg);
  assert(f.flags == 0 && f.h3Ratio < 0.0003 && fabs(f.stats.rms-6.36/sqrt(2.0)) < 0.03); ++tests;

  cfg.nominalHz = 60; makeSignal(60, 0.02);
  f = Nilm::analyze(samples, 800, cfg);
  assert(f.flags == 0 && fabs(f.hz-60) < .01 && fabs(f.h3Ratio-.02) < .0003); ++tests;
  cfg.nominalHz = 50;
  f = Nilm::analyze(samples, 800, cfg);
  assert((f.flags & Nilm::FREQUENCY) && isnan(f.h3Ratio)); ++tests;

  makeSignal(50, .02); samples[400].us += 100;
  f = Nilm::analyze(samples, 800, cfg);
  assert((f.flags & Nilm::TIMING) && isnan(f.h3Ratio)); ++tests;

  makeSignal(50, .02); samples[400].sequence += 1;
  f = Nilm::analyze(samples, 800, cfg);
  assert((f.flags & Nilm::LOST) && isnan(f.h3Ratio)); ++tests;

  makeSignal(50, .02); samples[400].raw = 4095;
  f = Nilm::analyze(samples, 800, cfg);
  assert((f.flags & Nilm::CLIPPED) && isnan(f.h3Ratio)); ++tests;

  makeSignal(50, 0, 0, 2062, .005);
  f = Nilm::analyze(samples, 800, cfg);
  assert((f.flags & Nilm::LOW_SIGNAL) && isnan(f.h3Ratio)); ++tests;

  makeSignal(50, .02); samples[399].flags = Nilm::LOST;
  f = Nilm::analyze(samples, 800, cfg);
  assert((f.flags & Nilm::LOST) && isnan(f.h3Ratio)); ++tests;

  makeSignal(50, .02);
  for (unsigned i = 400; i < 800; ++i) samples[i].raw = (uint16_t)lround(2062+(samples[i].raw-2062)*.5);
  f = Nilm::analyze(samples, 800, cfg);
  assert(f.flags != 0 && isnan(f.h3Ratio)); ++tests;

  makeSignal(50, .02);
  f = Nilm::analyze(samples, 200, cfg);
  assert((f.flags & Nilm::FIT_FAILED) && isnan(f.h3Ratio)); ++tests;

  printf("PASS: %u native tests of the actual sketch measurement code\n", tests);
  return 0;
}
