#include "../../archive/firmware/whited_tinyml/WHITED_TinyML/whited_model.h"
#include "feature_core.h"
#include <cassert>
#include <fstream>
#include <iomanip>
#include <iostream>
#include <sstream>
#include <string>
int main(int argc,char **argv) {
  double scores[WhitedModel::CLASS_COUNT];float invalid[8]={NAN};
  assert(WhitedModel::predict(invalid,scores)==-1);
  for(unsigned n=0;n<3;++n) {
    int c=WhitedModel::predict(WhitedModel::SELF_INPUT[n],scores);
    assert(c==WhitedModel::SELF_CLASS[n]);
    assert(fabs(scores[c]-WhitedModel::SELF_SCORE[n])<1e-12);
  }
  float x[800],features[8],hz;
  for(unsigned n=0;n<800;++n)x[n]=sqrtf(2.f)*sinf(2*3.14159265358979323846*50*n/4000);
  assert(WhitedFeatures::extract(x,4000,features,hz));
  assert(fabs(features[0]-1)<1e-5 && fabs(features[3]-sqrtf(2.f))<.01);
  assert(features[4]<.02);
  assert(!WhitedFeatures::extract(x,3000,features,hz));
  x[10]=NAN;assert(!WhitedFeatures::extract(x,4000,features,hz));
  if(argc!=2)return 2;
  std::ifstream input(argv[1]);std::string line,field;
  std::cout<<std::setprecision(17);
  while(std::getline(input,line)) {
    std::stringstream row(line);float values[8];
    for(unsigned i=0;i<8;++i){if(!std::getline(row,field,','))return 3;values[i]=std::stof(field);}
    const int best=WhitedModel::predict(values,scores);std::cout<<best;
    for(double score:scores)std::cout<<','<<score;
    std::cout<<'\n';
  }
}
