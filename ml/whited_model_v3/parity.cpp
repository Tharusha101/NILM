// Host checks: forest parity against sklearn and the boot self-test.
#include <cstdio>
#include <vector>
#include "../../archive/firmware/whited_logger_v3/WHITED_Logger_V3/v3_self_test.h"
int main(int argc, char **argv) {
  unsigned failures = 0;
  const bool self = WhitedV3SelfTest::run(failures);
  std::fprintf(stderr, "self_test=%s failures=%u\n", self ? "PASS" : "FAIL", failures);
  FILE *f = std::fopen(argv[1], "rb");
  float x[WhitedModelV3::FEATURE_COUNT]; double s[WhitedModelV3::CLASS_COUNT];
  while (std::fread(x, sizeof(x), 1, f) == 1) {
    WhitedModelV3::predict(x, s);
    for (unsigned c = 0; c < WhitedModelV3::CLASS_COUNT; ++c) std::printf(c ? ",%.17g" : "%.17g", s[c]);
    std::printf("\n");
  }
  return self ? 0 : 1;
}
