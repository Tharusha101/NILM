// Host checks for the exported v4 model: boot self-test and forest parity vs Python reference.
#include <cstdio>
#include "../../firmware/nilm_monitor/NILM_Monitor/v4_self_test.h"
int main(int argc, char **argv) {
  unsigned failures = 0;
  const bool self = V4SelfTest::run(failures);
  std::fprintf(stderr, "self_test=%s failures=%u of %u\n", self ? "PASS" : "FAIL", failures, ModelV4::SELF_COUNT);
  FILE *f = std::fopen(argv[1], "rb");
  float x[ModelV4::FEATURE_COUNT]; double s[ModelV4::CLASS_COUNT];
  while (std::fread(x, sizeof(x), 1, f) == 1) {
    ModelV4::predict(x, s);
    for (unsigned c = 0; c < ModelV4::CLASS_COUNT; ++c) std::printf(c ? ",%.17g" : "%.17g", s[c]);
    std::printf("\n");
  }
  return self ? 0 : 1;
}
