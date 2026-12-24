// Board classifier on the PC, for devparity.py. Compile with -DMODEL_HEADER="\"path/model_v4.h\"".
// Input: records of 32 little-endian float32 features. Output per record: best,score,margin.
#include <cstdio>
#include MODEL_HEADER
int main(int argc, char **argv) {
  if (argc != 2) return 2;
  FILE *f = std::fopen(argv[1], "rb");
  if (!f) return 3;
  float x[ModelV4::FEATURE_COUNT];
  while (std::fread(x, sizeof(float), ModelV4::FEATURE_COUNT, f) == ModelV4::FEATURE_COUNT) {
    double s[ModelV4::CLASS_COUNT];
    const int best = ModelV4::predict(x, s);
    double second = 0;
    for (unsigned c = 0; c < ModelV4::CLASS_COUNT; ++c) if ((int)c != best && s[c] > second) second = s[c];
    // Same float conversions as NilmModel::classify.
    const float score = best >= 0 ? (float)s[best] : 0.0f, margin = best >= 0 ? (float)(score - second) : 0.0f;
    std::printf("%d,%.9g,%.9g\n", best, score, margin);
  }
  return 0;
}
