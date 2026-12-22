"""How well does the model recognise an appliance it has never seen?

train.py holds out one local EVENT at a time, so the other recordings of the same
appliance stay in training. That answers "does it know my kettle?". This script holds out
every recording of one local APPLIANCE at a time, which answers "what happens when I plug
in something new?". It needs only the tracked reports/features_v4.csv, exports nothing and
leaves the deployed model alone.
"""
import json
import numpy as np
import train as T

SPEC=T.CANDIDATES[2]   # the deployed configuration (train_report.json, "selected")

def main():
    report=json.loads((T.OUT/'train_report.json').read_text())
    assert report['selected']==SPEC,'train_report.json selected another configuration'
    rows,names,known,_,_=T.load();rows=[r for r in rows if r['cls'] in known]
    x=T.mat(rows,names);y,g,app,ds,variant=(np.array([r[k] for r in rows]) for k in ('cls','group','mode','dataset','variant'))
    local=ds=='LOCAL';result={}
    for a in sorted(set(app[local])):
        own=local&(app==a);test=own&(variant=='clean')
        model=T.build(SPEC).fit(x[~own],y[~own],sample_weight=T.weights(y[~own],g[~own]))
        prob=model.predict_proba(x[test]);pred=model.classes_[prob.argmax(1)];ok=pred==y[test];accepted=T.gate(prob)
        result[a]=dict(events=int(test.sum()),correct=int(ok.sum()),accepted_correct=int((ok&accepted).sum()),
                       accepted_wrong=int((~ok&accepted).sum()),predicted=sorted(set(pred.tolist())))
        print(f"{a:8s} {result[a]}")
    total={k:sum(r[k] for r in result.values()) for k in ('events','correct','accepted_correct','accepted_wrong')}
    print('total   ',total)
    (T.OUT/'new_appliance.json').write_text(json.dumps(dict(spec=SPEC,per_appliance=result,total=total),indent=2)+'\n')

if __name__=='__main__':main()
