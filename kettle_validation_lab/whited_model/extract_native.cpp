#include "feature_core.h"
#include <fstream>
#include <iostream>
#include <iomanip>
int main(int argc,char **argv) {
  if(argc!=2)return 2;
  std::ifstream input(argv[1],std::ios::binary);
  float x[800],y[8]={},hz=NAN;
  std::cout<<std::setprecision(9);
  while(input.read(reinterpret_cast<char*>(x),sizeof(x))) {
    const bool valid=WhitedFeatures::extract(x,4000,y,hz);
    std::cout<<valid<<','<<hz;
    for(float v:y)std::cout<<','<<v;
    std::cout<<'\n';
  }
  return input.eof()?0:3;
}
