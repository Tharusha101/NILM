"""Train and export a compact WHITED-only model with appliance-model-disjoint splits."""
import csv
import hashlib
import json
from pathlib import Path
import pickle
import zipfile
import numpy as np
from sklearn.ensemble import ExtraTreesClassifier
from sklearn.metrics import accuracy_score, balanced_accuracy_score, classification_report, confusion_matrix, f1_score

HERE=Path(__file__).resolve().parent
OUT=HERE/'reports'
ROOT=HERE.parents[1]
DEPLOY=ROOT/'archive/firmware/whited_tinyml/WHITED_TinyML'
FIELDS=['steady_rms_a','steady_peak_a','crest_factor','h1_peak_a','h3_ratio','h5_ratio','h7_ratio','thd_h3_h5_h7']
SEED=20260917

def write_csv(path,rows):
    with path.open('w',newline='') as stream:
        writer=csv.DictWriter(stream,fieldnames=list(rows[0]));writer.writeheader();writer.writerows(rows)

def main():
    with (OUT/'whited_features.csv').open(newline='') as stream:allrows=list(csv.DictReader(stream))
    usable=[r for r in allrows if r['status']=='usable']
    class_groups={label:sorted({r['group'] for r in usable if r['label']==label}) for label in sorted({r['label'] for r in usable})}
    eligible={label:groups for label,groups in class_groups.items() if len(groups)>=3}
    rng=np.random.default_rng(SEED); split={}
    for label,groups in eligible.items():
        groups=list(rng.permutation(groups))
        split[groups[0]]='test';split[groups[1]]='validation'
        for group in groups[2:]:split[group]='train'
    rows=[dict(r,split=split[r['group']]) for r in usable if r['label'] in eligible]
    assert len(eligible)>=2
    write_csv(OUT/'training_features.csv',rows)
    x=np.asarray([[float(r[f]) for f in FIELDS] for r in rows],dtype=np.float32)
    y=np.asarray([r['label'] for r in rows]); masks={s:np.array([r['split']==s for r in rows]) for s in ['train','validation','test']}
    groups={s:{r['group'] for r in rows if r['split']==s} for s in masks}
    assert not(groups['train']&groups['validation'] or groups['train']&groups['test'] or groups['validation']&groups['test'])
    # Also guard against identical waveform hashes crossing splits.
    hashes={s:{r['sha256'] for r in rows if r['split']==s} for s in masks}
    assert not(hashes['train']&hashes['test'] or hashes['train']&hashes['validation'] or hashes['test']&hashes['validation'])
    trials=[];winner=None;best=-1
    for trees,depth in [(16,6),(16,10),(32,6),(32,10)]:
        model=ExtraTreesClassifier(n_estimators=trees,max_depth=depth,min_samples_leaf=2,
                                  class_weight='balanced',random_state=SEED,n_jobs=1)
        model.fit(x[masks['train']],y[masks['train']])
        prediction=model.predict(x[masks['validation']])
        score=f1_score(y[masks['validation']],prediction,average='macro',zero_division=0)
        trials.append(dict(trees=trees,max_depth=depth,validation_macro_f1=float(score)))
        if score>best:best=score;winner=model
    model=winner;test=masks['test']; predicted=model.predict(x[test]);classes=list(map(str,model.classes_))
    scores=model.predict_proba(x);labels=model.predict(x)
    order=np.sort(scores,axis=1);accepted=(order[:,-1]>=.6)&((order[:,-1]-order[:,-2])>=.1)
    output=[]
    for n,r in enumerate(rows):
        output.append(dict(source_file=r['source_file'],group=r['group'],split=r['split'],actual=r['label'],candidate=labels[n],
                           label=labels[n] if accepted[n] else 'unknown',score=float(order[n,-1]),margin=float(order[n,-1]-order[n,-2]),
                           correct=bool(labels[n]==r['label'])))
    write_csv(OUT/'predictions.csv',output)
    report=dict(seed=SEED,source_recordings=len(allrows),usable_recordings=len(usable),included_recordings=len(rows),
                classes=classes,features=FIELDS,split_counts={s:int(mask.sum()) for s,mask in masks.items()},
                split_groups={s:sorted(g) for s,g in groups.items()},
                excluded_class_groups={c:len(g) for c,g in class_groups.items() if c not in eligible},
                selection='Highest validation macro F1; test used once after selection; exported model not refit on test',
                trials=trials,selected_parameters=model.get_params(),
                test_accuracy=float(accuracy_score(y[test],predicted)),
                test_balanced_accuracy=float(balanced_accuracy_score(y[test],predicted)),
                test_macro_f1=float(f1_score(y[test],predicted,average='macro',zero_division=0)),
                classification_report=classification_report(y[test],predicted,labels=classes,output_dict=True,zero_division=0),
                confusion_matrix=confusion_matrix(y[test],predicted,labels=classes).tolist(),
                test_accepted_count=int(np.sum(accepted&test)),test_rejected_count=int(np.sum(~accepted&test)),
                test_accepted_accuracy=float(np.mean(labels[accepted&test]==y[accepted&test])) if np.any(accepted&test) else None,
                limitations=['Groups are filename appliance-model proxies, not independently verified physical-device IDs',
                             'Only isolated 50 Hz ON events above logger threshold; no mixed loads or OFF accuracy',
                             'Scores and rejection thresholds are uncalibrated; unseen-class rejection unvalidated',
                             'Native feature arithmetic shared; analog front end, onset alignment and local accuracy unverified'])
    model_bytes=pickle.dumps(dict(model=model,features=FIELDS),protocol=4)
    digest=hashlib.sha256(model_bytes).hexdigest();report['model_sha256']=digest
    with zipfile.ZipFile(OUT/'whited_model.zip','w',zipfile.ZIP_DEFLATED) as archive:archive.writestr('whited_model.pkl',model_bytes)
    DEPLOY.mkdir(parents=True,exist_ok=True)
    nodes=[];leaves=[];roots=[]
    def add(tree,index):
        if tree.children_left[index]<0:
            p=tree.value[index,0].astype(float);p/=p.sum();leaves.append(p.tolist());return -len(leaves)
        n=len(nodes);nodes.append(None)
        left=add(tree,int(tree.children_left[index]));right=add(tree,int(tree.children_right[index]))
        threshold=np.float32(tree.threshold[index])
        if float(threshold)>tree.threshold[index]:threshold=np.nextafter(threshold,np.float32(-np.inf))
        nodes[n]=(float(threshold),left,right,int(tree.feature[index]));return n
    for estimator in model.estimators_:roots.append(add(estimator.tree_,0))
    def float_literal(value):
        s=format(value,'.9g')
        return s+('' if '.' in s or 'e' in s else '.0')+'f'
    lines=['#pragma once','#include <cmath>','namespace WhitedModel {',
           f'constexpr unsigned CLASS_COUNT={len(classes)};',f'constexpr unsigned TREE_COUNT={len(roots)};',
           f'static const char MODEL_ID[]="whited-{digest[:12]}";',
           'static const char *const LABELS[]={' + ','.join(json.dumps(c) for c in classes)+'};',
           'struct Node { float threshold; int left; int right; unsigned feature; };',
           'static const int ROOTS[]={'+','.join(map(str,roots))+'};',
           'static const Node NODES[]={']
    lines+=['{'+','.join([float_literal(t),str(l),str(r),str(f)])+'},' for t,l,r,f in nodes]
    lines+=['};','static const double LEAVES[][CLASS_COUNT]={']
    lines+=['{'+','.join(format(v,'.17g') for v in p)+'},' for p in leaves]
    lines+=['};', '''
inline int predict(const float input[8],double scores[CLASS_COUNT]) {
  for(unsigned c=0;c<CLASS_COUNT;++c)scores[c]=0;
  for(unsigned f=0;f<8;++f)if(!std::isfinite(input[f]))return -1;
  for(unsigned t=0;t<TREE_COUNT;++t) {
    int i=ROOTS[t];
    while(i>=0){const Node &n=NODES[i];i=input[n.feature]<=n.threshold?n.left:n.right;}
    for(unsigned c=0;c<CLASS_COUNT;++c)scores[c]+=LEAVES[-i-1][c];
  }
  for(unsigned c=0;c<CLASS_COUNT;++c)scores[c]/=TREE_COUNT;
  int best=0;for(unsigned c=1;c<CLASS_COUNT;++c)if(scores[c]>scores[best])best=c;
  return best;
}
''']
    vectors=list(x)
    for threshold,_,_,feature in nodes[:300]:
        for v in [np.nextafter(np.float32(threshold),np.float32(-np.inf)),np.float32(threshold),np.nextafter(np.float32(threshold),np.float32(np.inf))]:
            row=x[0].copy();row[feature]=v;vectors.append(row)
    vectors=np.asarray(vectors,dtype=np.float32);reference=model.predict_proba(vectors)
    np.savetxt(OUT/'native_inputs.csv',vectors,delimiter=',',fmt='%.9g')
    np.savetxt(OUT/'native_reference.csv',reference,delimiter=',',fmt='%.17g')
    golden=np.flatnonzero(test)[:3]
    lines+=['static const float SELF_INPUT[3][8]={']
    lines+=['{'+','.join(float_literal(float(v)) for v in x[i])+'},' for i in golden]
    lines+=['};','static const int SELF_CLASS[3]={'+','.join(str(int(np.argmax(scores[i]))) for i in golden)+'};',
            'static const double SELF_SCORE[3]={'+','.join(format(float(np.max(scores[i])),'.17g') for i in golden)+'};','}']
    (DEPLOY/'whited_model.h').write_text('\n'.join(lines)+'\n')
    report['export']=dict(internal_nodes=len(nodes),leaves=len(leaves),approximate_model_array_bytes=16*len(nodes)+8*len(leaves)*len(classes)+4*len(roots),
                          header_sha256=hashlib.sha256((DEPLOY/'whited_model.h').read_bytes()).hexdigest(),native_parity_vectors=len(vectors))
    (OUT/'report.json').write_text(json.dumps(report,indent=2)+'\n')
    print(json.dumps({k:report[k] for k in ['classes','split_counts','test_accuracy','test_macro_f1','test_accepted_count','test_accepted_accuracy','export']},indent=2))

if __name__=='__main__':main()
