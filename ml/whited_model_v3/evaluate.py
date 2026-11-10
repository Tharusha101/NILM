"""Leave-one-appliance-model-out evaluation: every group is held out exactly once."""
import csv,json,sys
from pathlib import Path
import numpy as np
from sklearn.ensemble import ExtraTreesClassifier,RandomForestClassifier
from sklearn.metrics import accuracy_score,balanced_accuracy_score,f1_score
from features import SETS

HERE=Path(__file__).resolve().parent
SEED=20260924
V1_CLASSES=['HairDryer','Iron','Kettle','LEDLight','Mixer','PowerSupply','Toaster','VacuumCleaner','WaterHeater']

def load(min_groups=3,classes=None,stable_only=True):
    with (HERE/'reports/features.csv').open(newline='') as s:rows=[r for r in csv.DictReader(s) if not r['reason']]
    if stable_only:rows=[r for r in rows if r['stable']=='1.0']
    groups={}
    for r in rows:groups.setdefault(r['label'],set()).add(r['group'])
    keep={c for c,g in groups.items() if len(g)>=min_groups and (classes is None or c in classes)}
    return [r for r in rows if r['label'] in keep]

def model_for(kind,**kw):
    cls={'et':ExtraTreesClassifier,'rf':RandomForestClassifier}[kind]
    return cls(class_weight='balanced',random_state=SEED,n_jobs=-1,**kw)

def logo(rows,fields,kind='et',**kw):
    x=np.array([[float(r[f]) for f in fields] for r in rows],dtype=np.float32)
    y=np.array([r['label'] for r in rows]);g=np.array([r['group'] for r in rows])
    pred=np.empty(len(rows),dtype=object);prob=np.zeros(len(rows))
    for grp in sorted(set(g)):
        test=g==grp
        m=model_for(kind,**kw).fit(x[~test],y[~test])
        pred[test]=m.predict(x[test]);prob[test]=m.predict_proba(x[test]).max(axis=1)
    groupacc=[np.mean(pred[g==grp]==y[g==grp]) for grp in sorted(set(g))]
    return dict(n=len(rows),classes=len(set(y)),groups=len(set(g)),
                accuracy=accuracy_score(y,pred),balanced=balanced_accuracy_score(y,pred),
                macro_f1=f1_score(y,pred,average='macro'),mean_group_acc=float(np.mean(groupacc))),pred,y,g,prob

if __name__=='__main__':
    rows=load(classes=V1_CLASSES)
    print(f'rows={len(rows)}')
    for name,fields in SETS.items():
        for kind,kw in [('et',dict(n_estimators=64,max_depth=10,min_samples_leaf=1,max_features='sqrt')),
                        ('rf',dict(n_estimators=64,max_depth=10,min_samples_leaf=1,max_features='sqrt'))]:
            res=logo(rows,fields,kind,**kw)[0]
            print(f"{name:11s} {kind} feats={len(fields):2d} acc={res['accuracy']:.3f} bal={res['balanced']:.3f} f1={res['macro_f1']:.3f} grp={res['mean_group_acc']:.3f}",flush=True)
