#include "../NILM_C3_Model_Test/public_model.h"
#include "../NILM_C3_Model_Test/prediction_gate.h"
#include "../NILM_C3_Model_Test/model_self_test.h"
#include <assert.h>
#include <iostream>
#include <iomanip>
#include <sstream>
#include <string>
#include <string.h>

int main() {
  using PredictionGate::reason;
  assert(strcmp(reason(1,0,0,.9,.8),"invalid_measurement")==0);
  assert(strcmp(reason(0,.2,0,.9,.8),"background_load")==0);
  assert(strcmp(reason(0,0,0,.59,.3),"low_score")==0);
  assert(strcmp(reason(0,0,0,.8,.09),"low_score")==0);
  assert(strcmp(reason(0,0,0,.8,.3),"accepted_experimental")==0);
  double invalid[8]={NAN}, scores[PublicModel::CLASS_COUNT];
  assert(PublicModel::predict(invalid,scores)==-1);
  for (unsigned i=0;i<3;++i) {
    const int best=PublicModel::predict(PublicModel::SELF_INPUT[i],scores);
    assert(best==PublicModel::SELF_CLASS[i]);
    assert(fabs(scores[best]-PublicModel::SELF_SCORE[i])<1e-10);
  }
  std::string line;
  std::cout<<std::setprecision(17);
  while(std::getline(std::cin,line)) {
    std::stringstream row(line); double x[8]; std::string field;
    for(int i=0;i<8;++i) { if(!std::getline(row,field,',')) return 2; x[i]=std::stod(field); }
    const int best=PublicModel::predict(x,scores);
    std::cout<<best;
    for(double score:scores) std::cout<<','<<score;
    std::cout<<'\n';
  }
}
