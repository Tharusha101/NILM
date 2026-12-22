// Runs recorded waveforms through the firmware's own background subtraction and model.
// Input records: [f32 fs][f32 amps[4800]]. Output per record: label|reason|score|f0,f1,...
#include <cstdint>
#include <cstdio>
#include "../NILM_Monitor/background.h"
#include "../NILM_Monitor/nilm_model.h"
int main(int argc, char **argv) {
  unsigned failures = 0;
  if (!NilmModel::selfTest(failures)) { std::fprintf(stderr, "model self-test: %u FAILED\n", failures); return 1; }
  if (argc != 2) return 2;
  FILE *f = std::fopen(argv[1], "rb");
  if (!f) return 3;
  std::printf("%s\n", NilmModel::modelId());
  static float x[4800], d[4800]; float fs;
  while (std::fread(&fs, 4, 1, f) == 1 && std::fread(x, 4, 4800, f) == 4800) {
    Background::subtract(x, d, 4800, 1360, 8, 2800, 0.05f);   // same constants as config.h
    NilmModel::Result r;
    NilmModel::classify(d, 4800, 1360, 1680, fs, r);
    std::printf("%s|%s|%.3f|", r.accepted ? NilmModel::label(r.best) : "unknown", r.reason, r.score);
    for (unsigned i = 0; i < NilmModel::FEATURE_COUNT; ++i) std::printf(i ? ",%.6g" : "%.6g", r.features[i]);
    std::printf("\n");
  }
  return 0;
}
