"""Select on development-only group CV; old holdout is diagnostic, not fresh."""
import csv,json,pickle,zipfile,hashlib
from pathlib import Path
import numpy as np
from sklearn.ensemble import ExtraTreesClassifier,RandomForestClassifier
from sklearn.metrics import accuracy_score,f1_score,classification_report
HERE=Path(__file__).resolve().parent;OUT=HERE/'reports'
BASE=['steady_rms_a','steady_peak_a','crest_factor','h1_peak_a','h3_ratio','h5_ratio','h7_ratio','thd_h3_h5_h7']
EXT=BASE+['startup_peak_250ms_a','startup_ratio_250ms']+[f'cycle_ratio_{k:02d}' for k in range(1,26)]
with (OUT/'features.csv').open(newline='') as f:rows=list(csv.DictReader(f))
development=[r for r in rows if r['split']!='test'];test=[r for r in rows if r['split']=='test']
classes=sorted({r['label'] for r in development});y=np.array([r['label'] for r in development])
groups=np.array([r['group'] for r in development]);rng=np.random.default_rng(20260919)
class_groups={c:list(rng.permutation(sorted(set(groups[y==c])))) for c in classes}
# Three deterministic group holdouts, with every class represented on each side.
folds=[]
for k in range(3):
    held={g[k%len(g)] for g in class_groups.values()}
    valid=np.array([g in held for g in groups]);train=~valid
    assert not(set(groups[train])&set(groups[valid]))
    folds.append((train,valid))
assert not(set(groups)&{r['group'] for r in test})
assert not({r['sha256'] for r in development}&{r['sha256'] for r in test})
specs=[dict(kind='extra',trees=16,depth=10,leaf=2,max_features='sqrt',features='base')]
for kind in ['extra','forest']:
    for features in ['base','extended']:
        for depth in [8,14]:
            specs.append(dict(kind=kind,trees=64,depth=depth,leaf=1,max_features=1.0,features=features))
def build(s):
    cls=ExtraTreesClassifier if s['kind']=='extra' else RandomForestClassifier
    return cls(n_estimators=s['trees'],max_depth=s['depth'],min_samples_leaf=s['leaf'],max_features=s['max_features'],class_weight='balanced',random_state=20260919,n_jobs=1)
trials=[]
for spec in specs:
    fields=BASE if spec['features']=='base' else EXT
    x=np.array([[float(r[f]) for f in fields] for r in development],dtype=np.float32)
    metrics=[]
    for train,valid in folds:
        m=build(spec).fit(x[train],y[train]);pred=m.predict(x[valid])
        metrics.append(dict(macro_f1=float(f1_score(y[valid],pred,average='macro',zero_division=0)),accuracy=float(accuracy_score(y[valid],pred))))
    trials.append(dict(spec=spec,folds=metrics,mean_macro_f1=float(np.mean([v['macro_f1'] for v in metrics])),mean_accuracy=float(np.mean([v['accuracy'] for v in metrics]))))
    print(trials[-1],flush=True)
selected=max(range(len(trials)),key=lambda i:trials[i]['mean_macro_f1']);spec=specs[selected]
# Selection is persisted before evaluating the already-exposed holdout.
(OUT/'selection.json').write_text(json.dumps(dict(trials=trials,selected=selected,heldout_groups=[[str(g) for g in sorted(set(groups[v]))] for _,v in folds]),indent=2))
fields=BASE if spec['features']=='base' else EXT
x=np.array([[float(r[f]) for f in fields] for r in development],dtype=np.float32)
model=build(spec).fit(x,y)
xt=np.array([[float(r[f]) for f in fields] for r in test],dtype=np.float32)
probs=model.predict_proba(xt);pred=model.predict(xt);actual=np.array([r['label'] for r in test])
sorted_p=np.sort(probs,axis=1);accept=(sorted_p[:,-1]>=.6)&(sorted_p[:,-1]-sorted_p[:,-2]>=.1)
output=[]
for i,r in enumerate(test):output.append(dict(source_file=r['source_file'],actual=r['label'],candidate=pred[i],label=pred[i] if accept[i] else 'unknown',score=float(sorted_p[i,-1]),margin=float(sorted_p[i,-1]-sorted_p[i,-2]),correct=bool(pred[i]==actual[i])))
with (OUT/'predictions.csv').open('w',newline='') as f:
    w=csv.DictWriter(f,fieldnames=list(output[0]));w.writeheader();w.writerows(output)
with (OUT/'test_inputs.csv').open('w',newline='') as f:
    w=csv.DictWriter(f,fieldnames=list(test[0]));w.writeheader();w.writerows(test)
blob=pickle.dumps(dict(model=model,features=fields),protocol=4)
with zipfile.ZipFile(OUT/'model.zip','w',zipfile.ZIP_DEFLATED) as z:z.writestr('model.pkl',blob)
report=dict(features=fields,classes=list(map(str,model.classes_)),selected_spec=spec,development_rows=len(development),old_holdout_rows=len(test),
            grouped_cv_baseline=trials[0],grouped_cv_selected=trials[selected],
            old_holdout_accuracy=float(accuracy_score(actual,pred)),old_holdout_macro_f1=float(f1_score(actual,pred,average='macro',zero_division=0)),
            accepted=int(accept.sum()),accepted_correct=int(np.sum((pred==actual)&accept)),unknown=int((~accept).sum()),
            classification_report=classification_report(actual,pred,output_dict=True,zero_division=0),
            model_sha256=hashlib.sha256(blob).hexdigest(),
            caveat='Old holdout already inspected; descriptive comparison only. CV used for selection is not an unbiased final estimate. No fresh independent test or hardware test.')
(OUT/'report.json').write_text(json.dumps(report,indent=2))
print('FINAL',json.dumps(report,indent=2))
