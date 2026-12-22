"""Build the v4 feature table from all snippet sources (features only; no training).

Every snippet (WHITED, TDHA, ...) is passed through the same path as the ESP32-C3
monitor: ADC quantisation -> background subtraction (firmware background.h) ->
feature_v4.h, via native_extract.exe. Three variants per snippet:
  clean       quantised to the MCP3202 step with +-0.5 count noise, clipped at the ADC range
  background  + a real steady load already running (locked to the same mains period,
              1% slow wobble), so the model learns background-subtraction leftovers
  gain        clean x U(0.9, 1.1): calibration uncertainty
Output: reports/features_v4.csv (one row per variant, including rejected ones and why).
"""
import csv,json,subprocess,sys
from collections import Counter
from pathlib import Path
import numpy as np
from native import build

HERE=Path(__file__).resolve().parent
SNIP=HERE/'snippets'
AMPS_PER_COUNT=3.3/4095*13.18
ADC_HALF=2047
BUF,SEARCH=4800,(1360,1680)
BG_LABELS=['Charger','PhoneCharger','LEDLight','Lamp','TV','Monitor','Laptop','Fan','PowerSupply','DesktopPC','Kettle','Heater','Humidifier']
FEATURES=None
STATUS={0:'',1:'bad_args',2:'nonfinite',3:'background_not_removed',4:'no_onset',5:'short',6:'too_small',7:'bad_h1'}
STABILITY_MAX=0.6   # v3 used 0.3; it rejected flat irons, projectors and burst-fired heaters
MIN_STEP_A=0.15     # C3 detector minimum: smaller steps are never captured on the device
DIAG=['status','onset','pre_rms','mains_hz','stability','bg_applied','bg_pre_a','bg_residual_a','device_a']

def feature_names():
    text=(HERE/'feature_v4.h').read_text();a=text.index('NAMES[FEATURE_COUNT] = {')+24
    return [n.strip().strip('"') for n in text[a:text.index('};',a)].replace('\n','').split(',')]

def load_snippets():
    xs=[];meta=[]
    for path in sorted(SNIP.glob('*.npz')):
        if path.stem.startswith('tdha_local'):continue
        d=np.load(path);m=json.loads(str(d['meta']))
        for x,info in zip(d['x'],m):
            if path.stem=='local':   # real device captures: already the device's own buffers and trigger
                info['dataset']='LOCAL';xs.append(x);meta.append(info);continue
            # TDHA steps that start with the appliance already drawing current are internal
            # stages (e.g. a hair dryer's heater cycling while its fan runs), not switch-ons.
            if path.stem!='whited' and info['pre_a']>0.15:continue
            r=np.sqrt(np.mean(x.reshape(-1,80)**2,axis=1))
            if np.median(r[35:55])-np.median(r[:15])<MIN_STEP_A:continue   # device would not trigger
            if path.stem=='whited':info['dataset']='WHITED'
            else:
                info['dataset']='TDHA'
                unit=path.stem[5:]
                for p in ('Fan_','Hairdryer_','Microwave'):   # modes of one physical unit
                    if unit.startswith(p):unit=p.rstrip('_')
                unit=unit.replace('HalfPower','').replace('MaxPower','').replace('QuarterPower','').replace('ThreeQuarters','').replace('Power','')
                info['group']=f"TDHA_{info['label']}_{unit}"
            xs.append(x);meta.append(info)
    return np.stack(xs),meta

def period(x):
    n=np.arange(800);ref=np.exp(-2j*np.pi*n/80)
    a=np.dot(x[:800]-x[:800].mean(),ref);b=np.dot(x[800:1600]-x[800:1600].mean(),ref)
    t=800/(10+np.angle(b*np.conj(a))/(2*np.pi))
    return t if 76<t<84.5 else 80.0

def template(seg):
    T=period(seg);cycles=int((len(seg)-2)//T)-1;ph=np.linspace(0,1,200,endpoint=False)
    acc=np.mean([np.interp(c*T+ph*T,np.arange(len(seg)),seg) for c in range(cycles)],axis=0);acc-=acc.mean()
    return lambda p:np.interp(p%1.0,np.append(ph,1.0),np.append(acc,acc[0]))

def quantise(x,rng):
    q=np.round(x/AMPS_PER_COUNT+rng.normal(0,0.5,len(x)))
    return (np.clip(q,-ADC_HALF,ADC_HALF)*AMPS_PER_COUNT).astype('<f4')

def main():
    rng=np.random.default_rng(20260924)
    names=feature_names()
    x,meta=load_snippets()
    print('snippets:',len(x),dict(Counter(m['dataset'] for m in meta)),flush=True)
    periods=np.array([period(s[2800:4400]) for s in x])
    # Background pool: steady part of snippets from typical always-on / common loads.
    pool=[]
    for c in BG_LABELS:
        idx=[i for i,m in enumerate(meta) if m['label']==c and np.sqrt(np.mean(x[i][2800:4400]**2))>0.08]
        for i in rng.permutation(idx)[:6]:pool.append((c,meta[i]['group'],template(x[i][2800:4400].astype(float))))
    print('background pool:',dict(Counter(p[0] for p in pool)),flush=True)
    records=[];rows=[]
    for i,(s,m) in enumerate(zip(x,meta)):
        base=dict(dataset=m['dataset'],source=m['source'],label=m['label'],group=m['group'],mode=m.get('mode',''))
        records.append(quantise(s,rng));rows.append(dict(base,variant='clean',bg_label='',gain=1.0))
        choices=[p for p in pool if p[1]!=m['group']]
        c,g,tp=choices[rng.integers(len(choices))]
        n=np.arange(BUF);wob=1+0.01*np.sin(2*np.pi*n/(4000*rng.uniform(1.5,4))+rng.uniform(0,6.28))
        records.append(quantise(s+tp(n/periods[i]+rng.random())*wob,rng));rows.append(dict(base,variant='background',bg_label=c,gain=1.0))
        gain=float(rng.uniform(0.9,1.1))
        records.append(quantise(s*gain,rng));rows.append(dict(base,variant='gain',bg_label='',gain=round(gain,4)))
    (HERE/'cache').mkdir(exist_ok=True)
    with open(HERE/'cache/records.bin','wb') as f:
        for r in records:
            np.array([BUF,*SEARCH],dtype='<u4').tofile(f);np.array([4000],dtype='<f4').tofile(f);r.tofile(f)
    out=subprocess.run([str(build('native_extract')),str(HERE/'cache/records.bin')],capture_output=True,text=True,check=True).stdout.splitlines()
    assert len(out)==len(rows)
    for row,line in zip(rows,out):
        v=line.split(',');row.update(zip(DIAG,v[:9]));row.update(zip(names,v[9:]))
        row['reason']=STATUS[int(v[0])]
        if not row['reason'] and float(row['stability'])>STABILITY_MAX:row['reason']='unstable_steady_window'
    with open(HERE/'reports/features_v4.csv','w',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
    ok=[r for r in rows if not r['reason']]
    print(f"variants: {len(rows)}, usable: {len(ok)}; rejected: {dict(Counter(r['reason'] for r in rows if r['reason']))}")
    by=Counter((r['dataset'],r['label']) for r in ok if r['variant']=='clean')
    groups={}
    for r in ok:groups.setdefault(r['label'],set()).add(r['group'])
    print('usable clean snippets per class (groups):')
    for lab in sorted({l for _,l in by},key=lambda l:-sum(v for (d,k),v in by.items() if k==l)):
        print(f"  {lab:18s} WHITED {by.get(('WHITED',lab),0):4d}  TDHA {by.get(('TDHA',lab),0):4d}  groups {len(groups[lab])}")

if __name__=='__main__':main()
