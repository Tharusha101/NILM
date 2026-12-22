#include <cstdint>
#include <cstdio>
#include <vector>
#include <cstdlib>
#include "../NILM_Monitor/background.h"
// dump_delta mix.bin index -> writes delta samples of record `index` to stdout
int main(int argc,char**argv){FILE*f=std::fopen(argv[1],"rb");int want=std::atoi(argv[2]);uint32_t h[3];float fs;int k=0;
 while(std::fread(h,4,3,f)==3&&std::fread(&fs,4,1,f)==1){std::vector<float>x(h[0]),d(h[0]);std::fread(x.data(),4,h[0],f);
  if(k++==want){auto i=Background::subtract(x.data(),d.data(),h[0],h[1],8,2800,0.05f);std::fprintf(stderr,"applied=%d period=%.5f resid=%.4f\n",i.applied,i.period,i.residualRms);
   for(unsigned n=0;n<h[0];++n)std::printf("%.6f\n",d[n]);return 0;}}return 1;}
