// Device path on the PC: background subtraction (firmware background.h) then
// feature_v4.h. Records: [u32 len][u32 search_start][u32 search_end][f32 fs][f32 x[len]]
// Output per record: status,onset,pre_rms,mains_hz,stability,bg_applied,bg_pre_a,bg_residual,device_a,f0..f31
#include <cstdio>
#include <cstdint>
#include <vector>
#include "../../firmware/nilm_monitor/NILM_Monitor/background.h"
#include "feature_v4.h"
int main(int argc, char **argv) {
  if (argc != 2) return 2;
  FILE *f = std::fopen(argv[1], "rb");
  if (!f) return 3;
  uint32_t h[3]; float fs;
  while (std::fread(h, 4, 3, f) == 3 && std::fread(&fs, 4, 1, f) == 1) {
    std::vector<float> x(h[0]), d(h[0]);
    if (std::fread(x.data(), 4, h[0], f) != h[0]) return 4;
    // Same calls and constants as NILM_Monitor.ino (refEnd = search start, 8 cycles, post phase at 2800, 0.05 A).
    const Background::Info bg = Background::subtract(x.data(), d.data(), h[0], h[1], 8, 2800, 0.05f);
    const float deviceA = Background::windowRms(d.data(), 2800, 800);
    float out[FeaturesV4::FEATURE_COUNT] = {0}; FeaturesV4::Diag dg{};
    const int status = FeaturesV4::extract(d.data(), h[0], h[1], h[2], fs, out, dg);
    std::printf("%d,%u,%.6g,%.6g,%.6g,%d,%.6g,%.6g,%.6g", status, dg.onset, dg.pre_rms, dg.mains_hz, dg.stability,
                bg.applied ? 1 : 0, bg.preRms, bg.residualRms, deviceA);
    for (unsigned i = 0; i < FeaturesV4::FEATURE_COUNT; ++i) std::printf(",%.9g", out[i]);
    std::printf("\n");
  }
  return 0;
}
