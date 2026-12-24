// Desktop runner for the exact header shipped with the ESP32 logger.
#include "whited_model.h"
#include <iostream>
#include <iomanip>
#include <sstream>
#include <string>
int main() {
  std::string line,field;
  std::cout<<std::setprecision(17);
  while(std::getline(std::cin,line)) {
    std::stringstream row(line);float input[8];
    for(unsigned f=0;f<8;++f) {
      if(!std::getline(row,field,','))return 2;
      try { input[f]=std::stof(field); } catch(...) { return 3; }
    }
    double scores[WhitedModel::CLASS_COUNT];
    int best=WhitedModel::predict(input,scores);
    std::cout<<best;
    for(double p:scores)std::cout<<','<<p;
    std::cout<<'\n';
  }
}
