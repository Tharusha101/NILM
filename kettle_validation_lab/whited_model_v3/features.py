"""Current-only, C3-portable features for WHITED ON events (v3 experiment).

Every feature uses only the calibrated current at 4 kHz: block RMS, sums, and
single-frequency DFT projections (equivalent to a Goertzel with phase).
"""
import csv
from pathlib import Path
import numpy as np

HERE=Path(__file__).resolve().parent
CACHE=HERE/'cache'
FS=4000.0; BLOCK=80; N=800; STEADY_OFFSET=1200
BASE=['steady_rms_a','steady_peak_a','crest_factor','h1_peak_a','h3_ratio','h5_ratio','h7_ratio','thd_h3_h5_h7']
HARM=[f'h{k}_ratio' for k in (2,4,6,9,11,13)]+['thd_h2_h13']
PHASE=[f'h{k}_{t}' for k in (3,5,7) for t in ('cos','sin')]
SHAPE=['dc_ratio','form_factor','half_asymmetry','conduction_fraction']
DRIFT=['drift_1s','drift_2s','drift_3s']
TRANS=['startup_peak_ratio','cycle1_ratio','cycle2_ratio','cycle3_ratio','cycle5_ratio','cycle10_ratio','settle_cycles']
SETS={'base':BASE,'harm':BASE+HARM,'harm_phase':BASE+HARM+PHASE,
      'steady_all':BASE+HARM+PHASE+SHAPE,'all':BASE+HARM+PHASE+SHAPE+TRANS,'all_drift':BASE+HARM+PHASE+SHAPE+TRANS+DRIFT}
N_IDX=np.arange(N)

def project(x,hz):
    w=2*np.pi*hz/FS
    c=np.dot(x,np.cos(w*N_IDX));s=np.dot(x,np.sin(w*N_IDX))
    return 2*np.hypot(c,s)/N,np.arctan2(-s,c)

def onset_of(current,pre):
    usable=len(current)//BLOCK*BLOCK
    rms=np.sqrt(np.mean(current[:usable].reshape(-1,BLOCK)**2,axis=1))
    strong=rms>max(.25,pre+.25)
    # First run of four strong blocks (the logger also tolerates isolated spikes).
    for k in range(3,len(strong)-3):
        if strong[k:k+4].all():return k*BLOCK,rms
    return None,rms

def extract(current):
    current=current[np.isfinite(current)].astype(np.float64)
    current=current-np.mean(current[:240])
    pre=float(np.sqrt(np.mean(current[:240]**2)))
    if pre>.1:return None,'pre_event_current_above_0.1A'
    onset,rms=onset_of(current,pre)
    if onset is None:return None,'no_confirmed_onset'
    x=current[onset+STEADY_OFFSET:onset+STEADY_OFFSET+N]
    if len(x)!=N:return None,'short_steady_window'
    q=np.sqrt(np.mean(x.reshape(4,200)**2,axis=1))
    f={}
    f['stable']=float(max(q)-min(q)<=.3*np.mean(q))
    r=float(np.sqrt(np.mean(x**2)));pk=float(np.max(np.abs(x)))
    if r<.05:return None,'steady_rms_below_0.05A'
    hz=max((49+.1*k for k in range(21)),key=lambda h:project(x,h)[0])
    a1,p1=project(x,hz)
    amps={};phs={}
    for k in range(2,14):amps[k],phs[k]=project(x,hz*k)
    f.update(steady_rms_a=r,steady_peak_a=pk,crest_factor=pk/r,h1_peak_a=a1)
    for k in (3,5,7):f[f'h{k}_ratio']=amps[k]/a1
    f['thd_h3_h5_h7']=np.sqrt(sum(amps[k]**2 for k in (3,5,7)))/a1
    for k in (2,4,6,9,11,13):f[f'h{k}_ratio']=amps[k]/a1
    f['thd_h2_h13']=np.sqrt(sum(amps[k]**2 for k in range(2,14)))/a1
    for k in (3,5,7):
        d=phs[k]-k*p1
        f[f'h{k}_cos']=np.cos(d);f[f'h{k}_sin']=np.sin(d)
    f['dc_ratio']=float(np.mean(x))/a1
    f['form_factor']=r/float(np.mean(np.abs(x)))
    pos,neg=float(np.max(x)),float(-np.min(x))
    f['half_asymmetry']=(pos-neg)/max(pos,neg)
    f['conduction_fraction']=float(np.mean(np.abs(x)>.1*pk))
    b0=onset//BLOCK
    f['startup_peak_ratio']=float(np.max(np.abs(current[onset:onset+1000])))/r
    for c in (1,2,3,5,10):f[f'cycle{c}_ratio']=float(rms[b0+c-1])/r
    tail=rms[b0:b0+15]/r
    off=np.flatnonzero(np.abs(tail-1)>.1)
    f['settle_cycles']=float(off[-1]+1) if len(off) else 0.0
    # Slow thermal drift: 200 ms RMS at 1/2/3 s after onset relative to the 300 ms window.
    for sec in (1,2,3):
        w=current[onset+sec*4000:onset+sec*4000+N]
        f[f'drift_{sec}s']=float(np.sqrt(np.mean(w**2)))/r if len(w)==N else float('nan')
    f['onset_s']=onset/FS;f['mains_hz_est']=hz
    return f,''

def main():
    arr=np.load(CACHE/'current_4k.npy')
    with (CACHE/'meta.csv').open(newline='') as s:meta=list(csv.DictReader(s))
    cols=sorted({c for v in SETS.values() for c in v}|{'stable','onset_s','mains_hz_est'})
    out=[]
    for m,cur in zip(meta,arr):
        row=dict(m)
        if not row['reason']:
            f,why=extract(cur)
            if f is None:row['reason']=why
            else:row.update(f)
        row.update({c:row.get(c,'') for c in cols})
        out.append(row)
    with (HERE/'reports/features.csv').open('w',newline='') as s:
        w=csv.DictWriter(s,fieldnames=list(out[0]));w.writeheader();w.writerows(out)
    from collections import Counter
    print(Counter(r['reason'] or 'usable' for r in out))
    print('unstable among usable:',sum(1 for r in out if not r['reason'] and r['stable']==0.0))

if __name__=='__main__':main()
