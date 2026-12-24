"""Train and evaluate the v4 model from reports/features_v4.csv.

Classes group appliances that current-only features cannot separate (all resistive
heaters are "Heater"). A class is trained only if it has >= 3 independent appliance
groups (with 2, holding one out leaves a single example appliance; v3 and v4 runs showed
such classes do not generalise), so every group can be held out once (leave-one-group-out, LOGO). Classes
with a single group are kept aside as UNKNOWN appliances: after training on every
known class, they measure how often an unseen appliance gets a confident label.

Configuration is chosen by LOGO macro F1 among a few candidates (reported, slightly
optimistic); the chosen model is refit on all known data and exported for the C3.
"""
import csv,hashlib,json,pickle,shutil,subprocess,zipfile
from collections import Counter,defaultdict
from pathlib import Path
import numpy as np
from sklearn.ensemble import RandomForestClassifier,ExtraTreesClassifier
from native import build as build_native
from sklearn.metrics import accuracy_score,balanced_accuracy_score,classification_report,confusion_matrix,f1_score

HERE=Path(__file__).resolve().parent
OUT=HERE/'reports'
FW=HERE.parents[1]/'firmware/nilm_monitor/NILM_Monitor'
SEED=20260924
ACCEPT_SCORE,ACCEPT_MARGIN=0.6,0.1
MIN_GROUPS=3

# Source label -> class. Anything not listed keeps its own name.
CLASS_MAP={
 # resistive heating: clean sine current, indistinguishable by current shape
 'Kettle':'Heater','Iron':'Heater','WaterHeater':'Heater','Toaster':'Heater','Heater':'Heater','Stove':'Heater',
 'SandwichMaker':'Heater','DeepFryer':'Heater','RiceCooker':'Heater','FlatIron':'Heater','ShoeWarmer':'Heater',
 'SolderingIron':'Heater','Desoldering':'Heater','CoffeeMachine':'Heater','FanHeater':'Heater',
 # filament lamps: resistive but with a large cold-filament inrush
 'LightBulb':'IncandescentLamp','Halogen':'IncandescentLamp','HalogenFluter':'IncandescentLamp',
 'Lamp':'IncandescentLamp',   # TDHA table lamp: crest 1.49, 4.9x switch-on surge = filament lamp
 # universal-motor tools
 'DrillingMachine':'PowerTool','JigSaw':'PowerTool','BenchGrinder':'PowerTool','MultiTool':'PowerTool',
 # small switch-mode chargers
 'PhoneCharger':'Charger',
 # local recordings (sources/local.py): blender = universal-motor kitchen appliance
 'Blender':'Mixer','WaffleMaker':'Heater',
 # TVs / monitors / displays are left as separate labels: their power electronics differ
 # too much (3 units, 0% recall when merged), so they serve as unknown-appliance tests.
}

# TDHA microwave low-heat/defrost modes start with only the cavity fan and light
# (0.22 A); the magnetron cycles in later, outside the 0.8 s capture.
EXCLUDE_SOURCES=('MicrowaveLowHeat','MicrowaveDefrosting')

def load():
    rows=[r for r in csv.DictReader(open(OUT/'features_v4.csv')) if not r['reason']
          and not any(e in r['source'] for e in EXCLUDE_SOURCES)]
    names=[k for k in rows[0] if k not in ('dataset','source','label','group','mode','variant','bg_label','gain','reason',
                                           'status','onset','pre_rms','mains_hz','stability','bg_applied','bg_pre_a','bg_residual_a','device_a')]
    assert len(names)==32,names
    for r in rows:r['cls']=CLASS_MAP.get(r['label'],r['label'])
    groups=defaultdict(set)
    for r in rows:groups[r['cls']].add(r['group'])
    known=sorted(c for c,g in groups.items() if len(g)>=MIN_GROUPS)
    unknown=sorted(c for c,g in groups.items() if len(g)<MIN_GROUPS)
    return rows,names,known,unknown,groups

def mat(rows,names):return np.array([[float(r[n]) for n in names] for r in rows],dtype=np.float32)

CANDIDATES=[
 dict(kind='rf',n_estimators=64,max_depth=10,max_features='sqrt',min_samples_leaf=1),
 dict(kind='rf',n_estimators=96,max_depth=12,max_features='sqrt',min_samples_leaf=2),
 dict(kind='et',n_estimators=96,max_depth=12,max_features=0.5,min_samples_leaf=2),
]
def build(spec,jobs=-1):
    s=dict(spec);kind=s.pop('kind')
    return (RandomForestClassifier if kind=='rf' else ExtraTreesClassifier)(random_state=SEED,n_jobs=jobs,**s)

def weights(y,g):
    """Every appliance group counts equally within its class, every class equally overall
    (TDHA gives ~200-700 rows per unit, WHITED ~30)."""
    w=np.zeros(len(y));classes=sorted(set(y))
    for c in classes:
        gs=sorted(set(g[y==c]))
        for grp in gs:
            m=(y==c)&(g==grp);w[m]=1.0/(len(classes)*len(gs)*m.sum())
    return w*len(y)

def logo(x,y,g,classes,spec):
    prob=np.zeros((len(y),len(classes)))
    for grp in sorted(set(g)):
        t=g==grp;m=build(spec).fit(x[~t],y[~t],sample_weight=weights(y[~t],g[~t]))
        p=np.zeros((t.sum(),len(classes)));p[:,[classes.index(c) for c in m.classes_]]=m.predict_proba(x[t]);prob[t]=p
    return prob

def gate(prob):
    o=np.sort(prob,axis=1);return (o[:,-1]>=ACCEPT_SCORE)&(o[:,-1]-o[:,-2]>=ACCEPT_MARGIN)

def main():
    rows,names,known,unknown,groups=load()
    kr=[r for r in rows if r['cls'] in known];ur=[r for r in rows if r['cls'] in unknown]
    x=mat(kr,names);y=np.array([r['cls'] for r in kr]);g=np.array([r['group'] for r in kr]);v=np.array([r['variant'] for r in kr])
    print(f'known classes ({len(known)}): {known}');print(f'unknown-appliance test classes ({len(unknown)}): {unknown}')
    print(f'rows: {len(kr)} known ({len(set(g))} groups), {len(ur)} unknown',flush=True)
    trials=[]
    for spec in CANDIDATES:
        prob=logo(x,y,g,known,spec);pred=np.array(known)[prob.argmax(1)]
        sw=weights(y,g);f1=f1_score(y,pred,average='macro',sample_weight=sw);trials.append((f1,spec,prob))
        print(f"  {spec}: LOGO acc {accuracy_score(y,pred):.3f}  group-balanced acc {accuracy_score(y,pred,sample_weight=sw):.3f}  macro-F1 {f1:.3f}",flush=True)
    f1,spec,prob=max(trials,key=lambda t:t[0])
    pred=np.array(known)[prob.argmax(1)];acc=gate(prob);sw=weights(y,g)
    # Unknown appliances: model trained on all known classes.
    model=build(spec,jobs=1).fit(x,y,sample_weight=weights(y,g))
    assert list(model.classes_)==known
    xu=mat(ur,names) if ur else np.zeros((0,32),np.float32)
    pu=model.predict_proba(xu) if len(xu) else np.zeros((0,len(known)));au=gate(pu) if len(pu) else np.zeros(0,bool)
    per_variant={vv:dict(n=int((v==vv).sum()),accuracy=float(np.mean(pred[v==vv]==y[v==vv])),
                         coverage=float(acc[v==vv].mean()),accepted_accuracy=float(np.mean(pred[(v==vv)&acc]==y[(v==vv)&acc])))
                 for vv in ('clean','background','gain')}
    per_group={grp:float(np.mean(pred[g==grp]==y[g==grp])) for grp in sorted(set(g))}
    ds=np.array([r['dataset'] for r in kr]);loc=(ds=='LOCAL')&(v=='clean')
    local_eval=None
    if loc.any():
        app=np.array([r['mode'] for r in kr])
        local_eval=dict(n=int(loc.sum()),accuracy=float(np.mean(pred[loc]==y[loc])),accepted=float(acc[loc].mean()),
                        accepted_correct=float(np.mean(acc[loc]&(pred[loc]==y[loc]))),
                        per_appliance={a:dict(n=int(((app==a)&loc).sum()),correct=int(((pred==y)&(app==a)&loc).sum()),
                                              accepted_correct=int((acc&(pred==y)&(app==a)&loc).sum()),
                                              mean_score=float(prob[(app==a)&loc].max(1).mean()))
                                       for a in sorted(set(app[loc]))})
    report=dict(seed=SEED,classes=known,class_map=CLASS_MAP,unknown_test_classes=unknown,features=names,selected=spec,
        candidates=[dict(spec=s,logo_macro_f1=float(f)) for f,s,_ in trials],
        rows=dict(known=len(kr),unknown=len(ur),per_class=dict(Counter(y.tolist())),groups={c:sorted(groups[c]) for c in known},
                  per_dataset=dict(Counter(r['dataset'] for r in kr))),
        logo=dict(accuracy=float(accuracy_score(y,pred)),group_balanced_accuracy=float(accuracy_score(y,pred,sample_weight=sw)),
                  balanced_accuracy=float(balanced_accuracy_score(y,pred)),
                  macro_f1=float(f1),coverage=float(acc.mean()),accepted_accuracy=float(np.mean(pred[acc]==y[acc])),
                  group_balanced_coverage=float(np.sum(sw*acc)/sw.sum()),group_balanced_accepted_accuracy=float(np.sum(sw*(acc&(pred==y)))/np.sum(sw*acc)),
                  per_variant=per_variant,
                  classification_report=classification_report(y,pred,output_dict=True,zero_division=0,sample_weight=sw),
                  confusion=dict(labels=known,matrix=confusion_matrix(y,pred,labels=known).tolist())),
        unknown_appliances=dict(n=len(ur),accepted_as_known=float(au.mean()) if len(au) else None,
                  by_class={c:dict(n=int(sum(r['cls']==c for r in ur)),accepted=float(np.mean(au[[r['cls']==c for r in ur]])),
                                   labelled_as=dict(Counter(np.array(known)[pu[[r['cls']==c for r in ur]].argmax(1)].tolist())))
                            for c in unknown}),
        per_group_accuracy=per_group,local_events=local_eval,
        excluding_local=dict(accuracy=float(np.mean(pred[ds!='LOCAL']==y[ds!='LOCAL'])),
                             group_balanced_accuracy=float(np.sum(sw*(pred==y)*(ds!='LOCAL'))/np.sum(sw*(ds!='LOCAL')))),
        caveats=['Configuration chosen by the same LOGO evaluation (slightly optimistic)',
                 'TDHA has one physical unit per appliance type; WHITED groups are filename appliance models',
                 'Variants of one recording share a group, so they never cross the train/test split',
                 'WHITED/TDHA only: accuracy on the local CT/MCP3202 chain is measured separately on the device'])
    (OUT/'train_report.json').write_text(json.dumps(report,indent=2))
    print(f"\nselected {spec}\nLOGO accuracy {report['logo']['accuracy']:.3f}  balanced {report['logo']['balanced_accuracy']:.3f}  macro-F1 {f1:.3f}")
    print(f"gate {ACCEPT_SCORE}/{ACCEPT_MARGIN}: coverage {acc.mean():.3f}, accepted accuracy {report['logo']['accepted_accuracy']:.3f}")
    for vv,d in per_variant.items():print(f"  {vv:10s} n={d['n']:5d} acc {d['accuracy']:.3f} coverage {d['coverage']:.3f} accepted-acc {d['accepted_accuracy']:.3f}")
    print('per class, each appliance group weighted equally:')
    print(classification_report(y,pred,digits=3,zero_division=0,sample_weight=sw))
    if local_eval:
        print(f"\nYOUR appliances (leave-one-event-out, clean variant): {local_eval['n']} events, top-choice correct {local_eval['accuracy']:.0%}, accepted AND correct {local_eval['accepted_correct']:.0%}")
        for a,d in local_eval['per_appliance'].items():print(f"  {a:8s} {d['n']:2d} events: top-choice correct {d['correct']}, accepted+correct {d['accepted_correct']}, mean best score {d['mean_score']:.2f}")
    print(f"public data only: accuracy {report['excluding_local']['accuracy']:.3f}, group-balanced {report['excluding_local']['group_balanced_accuracy']:.3f}")
    if len(au):print(f"unknown appliances accepted as a known class: {au.mean():.3f} of {len(au)}")
    for c,d in report['unknown_appliances']['by_class'].items():print(f"  {c:18s} n={d['n']:3d} accepted {d['accepted']:.2f} -> {d['labelled_as']}")
    blob=pickle.dumps(dict(model=model,features=names,classes=known,class_map=CLASS_MAP),protocol=4)
    digest=hashlib.sha256(blob).hexdigest()
    with zipfile.ZipFile(OUT/'model_v4.zip','w',zipfile.ZIP_DEFLATED) as z:z.writestr('model.pkl',blob)
    export(model,names,known,kr,x,digest)

def float_literal(v):
    s=format(float(v),'.9g');return s+('' if '.' in s or 'e' in s or 'n' in s else '.0')+'f'

def export(model,names,classes,kr,x,digest):
    """C3 header in the v3 layout (namespace ModelV4) plus self-test waveforms."""
    nodes=[];leaves=[];roots=[];leaf_of={}
    def q255(p):
        """Leaf probabilities as uint8 summing to exactly 255 (largest remainder)."""
        raw=p*255;q=np.floor(raw).astype(int);short=255-q.sum()
        q[np.argsort(raw-q)[::-1][:short]]+=1
        return q
    def add(tree,i):
        if tree.children_left[i]<0:
            p=tree.value[i,0].astype(float);p/=p.sum();leaves.append(q255(p));leaf_of[(len(roots),i)]=len(leaves)-1;return -len(leaves)
        n=len(nodes);nodes.append(None)
        l=add(tree,int(tree.children_left[i]));r=add(tree,int(tree.children_right[i]))
        t=np.float32(tree.threshold[i])
        if float(t)>tree.threshold[i]:t=np.nextafter(t,np.float32(-np.inf))
        nodes[n]=(t,l,r,int(tree.feature[i]));return n
    for est in model.estimators_:roots.append(add(est.tree_,0))
    assert len(nodes)<32767 and len(leaves)<32767
    Q=np.array(leaves,dtype=np.float64)
    def reference(xx):
        """Scores exactly as the C3 computes them (uint8 leaves / 255, averaged)."""
        acc=np.zeros((len(xx),len(classes)))
        for t,est in enumerate(model.estimators_):
            ids=[leaf_of[(t,int(k))] for k in est.apply(xx)];acc+=Q[ids]/255.0
        return acc/len(model.estimators_)
    L=['#pragma once','#include <cmath>','// Generated by kettle_validation_lab/model_v4/train.py. Do not edit.',
       'namespace ModelV4 {',f'constexpr unsigned CLASS_COUNT={len(classes)};',f'constexpr unsigned FEATURE_COUNT={len(names)};',
       f'constexpr unsigned TREE_COUNT={len(roots)};',f'static const char MODEL_ID[]="v4-{digest[:12]}";',
       'static const char *const LABELS[]={'+','.join(json.dumps(c) for c in classes)+'};',
       f'constexpr float ACCEPT_SCORE={ACCEPT_SCORE}f;',f'constexpr float ACCEPT_MARGIN={ACCEPT_MARGIN}f;',
       'struct Node { float threshold; short left; short right; unsigned char feature; };','// Leaf class probabilities x 255 (uint8, each row sums to 255).',
       'static const unsigned short ROOTS[]={'+','.join(map(str,roots))+'};','static const Node NODES[]={']
    L+=['{'+f'{float_literal(t)},{l},{r},{f}'+'},' for t,l,r,f in nodes]
    L+=['};','static const unsigned char LEAVES[][CLASS_COUNT]={']+['{'+','.join(str(int(v)) for v in p)+'},' for p in leaves]
    L+=['};','''
inline int predict(const float input[FEATURE_COUNT], double scores[CLASS_COUNT]) {
  for (unsigned c = 0; c < CLASS_COUNT; ++c) scores[c] = 0;
  for (unsigned f = 0; f < FEATURE_COUNT; ++f) if (!std::isfinite(input[f])) return -1;
  for (unsigned t = 0; t < TREE_COUNT; ++t) {
    int i = ROOTS[t];
    while (i >= 0) { const Node &n = NODES[i]; i = input[n.feature] <= n.threshold ? n.left : n.right; }
    for (unsigned c = 0; c < CLASS_COUNT; ++c) scores[c] += LEAVES[-i - 1][c] * (1.0 / 255.0);
  }
  int best = 0;
  for (unsigned c = 0; c < CLASS_COUNT; ++c) { scores[c] /= TREE_COUNT; if (scores[c] > scores[best]) best = c; }
  return best;
}''']
    # Self-test: one clean snippet per class, run through feature_v4.h on the PC (native) for expected values.
    snip={};import json as _j
    for path in sorted((HERE/'snippets').glob('*.npz')):
        if path.stem.startswith('tdha_local'):continue
        d=np.load(path);m=_j.loads(str(d['meta']))
        for xi,mi in zip(d['x'],m):snip.setdefault(mi['source'],[]).append(xi)
    picked=[];seen=set()
    for r in kr:
        if r['variant']=='clean' and r['cls'] not in seen and float(r['bg_applied'])==0 and r['source'] in snip:
            picked.append((r['cls'],snip[r['source']][0]));seen.add(r['cls'])
    AMP=np.float32(3.3/4095*13.18)
    codes=[np.round(w/AMP).astype(np.int16) for _,w in picked]
    waves=[c.astype(np.float32)*AMP for c in codes]
    (HERE/'cache').mkdir(exist_ok=True)
    with open(HERE/'cache/self_test.bin','wb') as f:
        for w in waves:np.array([4800,1360,1680],dtype='<u4').tofile(f);np.array([4000],dtype='<f4').tofile(f);w.astype('<f4').tofile(f)
    out=subprocess.run([str(build_native('native_extract')),str(HERE/'cache/self_test.bin')],capture_output=True,text=True,check=True).stdout.splitlines()
    feats=[];keep=[]
    for (c,_),code,line in zip(picked,codes,out):
        vals=line.split(',')
        if vals[0]=='0' and vals[5]=='0':feats.append([np.float32(t) for t in vals[9:]]);keep.append((c,code))
    probs=reference(np.array(feats,dtype=np.float32))
    L+=[f'constexpr unsigned SELF_COUNT={len(keep)};','constexpr unsigned SELF_LEN=4800;',f'constexpr float SELF_AMPS_PER_COUNT={float_literal(AMP)};','constexpr unsigned SELF_SEARCH_START=1360;','constexpr unsigned SELF_SEARCH_END=1680;']
    L+=['// Self-test waveforms as ADC codes; amps = code * SELF_AMPS_PER_COUNT.','static const short SELF_WAVE[SELF_COUNT][SELF_LEN]={']+['{'+','.join(str(int(v)) for v in w)+'},' for _,w in keep]+['};']
    L+=['static const float SELF_FEATURES[SELF_COUNT][FEATURE_COUNT]={']+['{'+','.join(float_literal(v) for v in f)+'},' for f in feats]+['};']
    L+=['static const int SELF_CLASS[SELF_COUNT]={'+','.join(str(int(p.argmax())) for p in probs)+'};','}']
    (OUT/'model_v4.h').write_text('\n'.join(L)+'\n')
    # Parity vectors: all known rows + threshold probes.
    vec=list(x)
    for t,_,_,f in nodes[:800]:
        for vv in (np.nextafter(t,np.float32(-np.inf)),t,np.nextafter(t,np.float32(np.inf))):
            r=x[len(vec)%len(x)].copy();r[f]=vv;vec.append(r)
    vec=np.asarray(vec,dtype=np.float32);vec.astype('<f4').tofile(HERE/'cache/parity_inputs.bin')
    np.savetxt(HERE/'cache/parity_reference.csv',reference(vec),delimiter=',',fmt='%.17g')
    sk=model.predict_proba(vec);rq=reference(vec)
    print(f'uint8 leaves vs sklearn: max score diff {np.abs(sk-rq).max():.4f}, argmax changes {int((sk.argmax(1)!=rq.argmax(1)).sum())} of {len(vec)}')
    size=12*len(nodes)+len(classes)*len(leaves)+2*len(roots)+2*4800*len(keep)
    print(f'exported reports/model_v4.h: {len(roots)} trees, {len(nodes)} nodes, {len(leaves)} leaves, ~{size/1024:.0f} KB incl. {len(keep)} self-test waves')

if __name__=='__main__':main()
