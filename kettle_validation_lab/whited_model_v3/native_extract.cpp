// Runs feature_v3.h over records: [u32 len][u32 search_start][u32 search_end][f32 fs][f32 x[len]]...
#include <cstdio>
#include <cstdint>
#include <vector>
#include "feature_v3.h"
int main(int argc, char **argv) {
  if (argc != 2) return 2;
  FILE *f = std::fopen(argv[1], "rb");
  if (!f) return 3;
  uint32_t head[3]; float fs;
  while (std::fread(head, 4, 3, f) == 3 && std::fread(&fs, 4, 1, f) == 1) {
    std::vector<float> x(head[0]);
    if (std::fread(x.data(), 4, head[0], f) != head[0]) return 4;
    float out[WhitedV3::FEATURE_COUNT] = {0}; WhitedV3::Diag d{};
    const int status = WhitedV3::extract(x.data(), head[0], head[1], head[2], fs, out, d);
    std::printf("%d,%u,%.9g,%.9g,%.9g,%.9g", status, d.onset, d.offset, d.pre_rms, d.mains_hz, d.stability);
    for (unsigned i = 0; i < WhitedV3::FEATURE_COUNT; ++i) std::printf(",%.9g", out[i]);
    std::printf("\n");
  }
  return 0;
}
