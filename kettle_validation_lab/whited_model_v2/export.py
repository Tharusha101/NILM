"""Export selected v2 forest, verify native parity and package a separate replay."""
import csv,hashlib,json,pickle,shutil,subprocess,zipfile
from pathlib import Path
import numpy as np
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[1];REPORTS=HERE/'reports'
OUT=ROOT/'archive/outputs/whited_model_v2/offline_test';OUT.mkdir(parents=True,exist_ok=True)
report=json.loads((REPORTS/'report.json').read_text())
with zipfile.ZipFile(REPORTS/'model.zip') as z:bundle=pickle.loads(z.read('model.pkl'))
model=bundle['model'];fields=bundle['features'];assert len(fields)==8
nodes=[];leaves=[];roots=[]
def add(tree,i):
    if tree.children_left[i]<0:
        p=tree.value[i,0].astype(float);p/=p.sum();leaves.append(p.tolist());return -len(leaves)
    n=len(nodes);nodes.append(None)
    left=add(tree,int(tree.children_left[i]));right=add(tree,int(tree.children_right[i]))
    t=np.float32(tree.threshold[i])
    if t>tree.threshold[i]:t=np.nextafter(t,np.float32(-np.inf))
    nodes[n]=(float(t),left,right,int(tree.feature[i]));return n
for estimator in model.estimators_:roots.append(add(estimator.tree_,0))
def fl(v):
    s=format(v,'.9g');return s+('' if '.' in s or 'e' in s else '.0')+'f'
lines=['#pragma once','#include <cmath>','namespace WhitedModel {',f'constexpr unsigned CLASS_COUNT={len(model.classes_)};',
       f'constexpr unsigned TREE_COUNT={len(roots)};',f'static const char MODEL_ID[]="whited-v2-{report["model_sha256"][:12]}";',
       'static const char *const LABELS[]={'+','.join(json.dumps(str(c)) for c in model.classes_)+'};',
       'struct Node{float threshold;int left;int right;unsigned feature;};',
       'static const int ROOTS[]={'+','.join(map(str,roots))+'};','static const Node NODES[]={']
lines+=['{'+','.join([fl(t),str(l),str(r),str(f)])+'},' for t,l,r,f in nodes]
lines+=['};','static const double LEAVES[][CLASS_COUNT]={']
lines+=['{'+','.join(format(v,'.17g') for v in p)+'},' for p in leaves]
lines+=['};', '''
inline int predict(const float input[8],double scores[CLASS_COUNT]) {
  for(unsigned c=0;c<CLASS_COUNT;++c)scores[c]=0;
  for(unsigned f=0;f<8;++f)if(!std::isfinite(input[f]))return -1;
  for(unsigned t=0;t<TREE_COUNT;++t){int i=ROOTS[t];while(i>=0){const Node& n=NODES[i];i=input[n.feature]<=n.threshold?n.left:n.right;}for(unsigned c=0;c<CLASS_COUNT;++c)scores[c]+=LEAVES[-i-1][c];}
  for(unsigned c=0;c<CLASS_COUNT;++c)scores[c]/=TREE_COUNT;
  int best=0;for(unsigned c=1;c<CLASS_COUNT;++c)if(scores[c]>scores[best])best=c;
  return best;
}
}''']
(OUT/'whited_model.h').write_text('\n'.join(lines)+'\n')
for name in ['offline_predict.cpp','replay.py']:shutil.copyfile(HERE.parent/'whited_model'/name,OUT/name)
subprocess.run(['C:/Program Files/LLVM/bin/clang++.exe','-std=c++17','-O2',str(OUT/'offline_predict.cpp'),'-o',str(OUT/'offline_predict.exe')],check=True)
shutil.copyfile(REPORTS/'test_inputs.csv',OUT/'test_inputs.csv')
with (REPORTS/'features.csv').open(newline='') as f:rows=list(csv.DictReader(f))
x=np.array([[float(r[f]) for f in fields] for r in rows],dtype=np.float32)
vectors=list(x)
for t,l,r,f in nodes[:500]:
    for v in [np.nextafter(np.float32(t),np.float32(-np.inf)),np.float32(t),np.nextafter(np.float32(t),np.float32(np.inf))]:
        row=x[0].copy();row[f]=v;vectors.append(row)
vectors=np.array(vectors,dtype=np.float32)
input_text=''.join(','.join(format(float(v),'.9g') for v in row)+'\n' for row in vectors)
result=subprocess.run([str(OUT/'offline_predict.exe')],input=input_text,capture_output=True,text=True,check=True)
native=np.array([list(map(float,row)) for row in csv.reader(result.stdout.splitlines())]);reference=model.predict_proba(vectors)
assert np.array_equal(native[:,0].astype(int),np.argmax(reference,axis=1))
error=float(np.max(np.abs(native[:,1:]-reference)));assert error<1e-12
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
info=dict(model_id='whited-v2-'+report['model_sha256'][:12],classes=list(map(str,model.classes_)),features=fields,
          header_sha256=sha(OUT/'whited_model.h'),test_inputs_sha256=sha(OUT/'test_inputs.csv'),windows_executable_sha256=sha(OUT/'offline_predict.exe'))
(OUT/'model_info.json').write_text(json.dumps(info,indent=2))
subprocess.run(['python',str(OUT/'replay.py')],check=True)
verification=dict(native_vectors=len(vectors),matching_predictions=len(vectors),maximum_probability_error=error,
                  model_arrays_bytes=len(nodes)*16+len(leaves)*len(model.classes_)*8+len(roots)*4,
                  header_sha256=sha(OUT/'whited_model.h'),hardware_tested=False)
(REPORTS/'verification.json').write_text(json.dumps(verification,indent=2))
for name in ['report.json','selection.json','verification.json','predictions.csv','model.zip']:shutil.copyfile(REPORTS/name,OUT/name)
shutil.copyfile(HERE/'README.md',OUT/'README.md')
archive=OUT.parent/'WHITED_Offline_Test_v2.zip'
with zipfile.ZipFile(archive,'w',zipfile.ZIP_DEFLATED,compresslevel=9) as z:
    for p in OUT.rglob('*'):
        if p.is_file():z.write(p,p.relative_to(OUT))
with zipfile.ZipFile(archive) as z:assert z.testzip() is None
print('EXPORT:',verification);print(archive)
