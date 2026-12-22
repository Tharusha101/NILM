// Host test: background subtraction + model, exactly as the firmware runs them.
// Input records: [u32 len][u32 search_start][u32 search_end][f32 fs][f32 x[len]]
// First output line: the model's class labels. Then per record: raw_status,raw_best,raw_acc,bg_applied,bg_status,bg_best,bg_acc,residual,device_a,period
#include <cstdint>
#include <cstdio>
#include <vector>
#include "../NILM_Monitor/background.h"
#include "../NILM_Monitor/nilm_model.h"
int main(int argc, char **argv) {
  if (argc != 2) return 1;
  FILE *f = std::fopen(argv[1], "rb");
  if (!f) return 2;
  uint32_t h[3]; float fs;
  for (unsigned c = 0; c < NilmModel::CLASS_COUNT; ++c) std::printf(c ? ",%s" : "%s", NilmModel::label(c));
  std::printf("\n");
  while (std::fread(h, 4, 3, f) == 3 && std::fread(&fs, 4, 1, f) == 1) {
    std::vector<float> x(h[0]), d(h[0]);
    if (std::fread(x.data(), 4, h[0], f) != h[0]) return 3;
    NilmModel::Result raw, sub;
    NilmModel::classify(x.data(), h[0], h[1], h[2], fs, raw);
    const Background::Info bg = Background::subtract(x.data(), d.data(), h[0], h[1], 8, 2800, 0.05f);
    NilmModel::classify(d.data(), h[0], h[1], h[2], fs, sub);
    const float dev = Background::windowRms(d.data(), 2800, 800);
    std::printf("%d,%d,%d,%d,%d,%d,%d,%.5f,%.5f,%.5f\n", raw.status, raw.best, raw.accepted, bg.applied,
                sub.status, sub.best, sub.accepted, bg.residualRms, dev, bg.period);
  }
  return 0;
}
