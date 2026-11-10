"""WHITED -> device-shaped ON-event snippets (v4: all classes, relaxed onset).

Reads the v3 cache (every main WHITED recording as calibrated 4 kHz current; see
../whited_model_v3/cache.py). v3 required a 0.25 A step and < 0.1 A before the
event; v4 keeps steps >= 0.15 A (the C3 detector's minimum) and allows up to 0.5 A of standby load before the
switch (the device removes it by background subtraction). 60 Hz recordings stay
excluded because the ESP32 feature code assumes 50 Hz mains.

WHITED recordings start ~0.1 s before the event, so the device's 400 ms pre-event
buffer is filled with that recording's own idle waveform, repeated cycle by cycle.
"""
import csv,json
from pathlib import Path
import numpy as np

HERE=Path(__file__).resolve().parents[1]
V3=HERE.parent/'whited_model_v3'
OUT=HERE/'snippets'
BUF,PRE_ON,BLOCK=4800,1520,80
STEP_A,MAX_PRE_A=0.15,0.5   # 0.15 A = the C3 detector's minimum step

def onset_of(x):
    """First 80-sample block whose RMS exceeds the idle level by STEP_A, confirmed for 4 blocks."""
    base=x[:240];pre=float(np.sqrt(np.mean((base-base.mean())**2)))
    r=np.sqrt(np.mean((x[:len(x)//BLOCK*BLOCK].reshape(-1,BLOCK)-base.mean())**2,axis=1))
    thr=pre+STEP_A
    for k in range(3,len(r)-4):
        if np.all(r[k:k+4]>thr):return k*BLOCK,pre
    return None,pre

def main():
    rng=np.random.default_rng(20260924)
    arr=np.load(V3/'cache/current_4k.npy')
    meta=list(csv.DictReader(open(V3/'cache/meta.csv')))
    xs=[];info=[];skipped={}
    for m,cur in zip(meta,arr):
        x=cur[np.isfinite(cur)].astype(np.float64)
        why=m['reason']
        if not why:
            onset,pre=onset_of(x)
            if onset is None:why='no_step_0.15A'
            elif pre>MAX_PRE_A:why='pre_load_above_0.5A'
            elif onset<240:why='onset_too_early'
            elif onset-160+BUF-PRE_ON>len(x):why='recording_too_short'
        if why:skipped[why]=skipped.get(why,0)+1;continue
        # Idle cycles before the onset, repeated to fill the device's pre-event buffer.
        idle=x[:(onset-80)//BLOCK*BLOCK];idle=idle-0 if len(idle) else idle
        pos=PRE_ON+int(rng.integers(-80,61))
        need=pos-onset
        fill=np.tile(idle,need//len(idle)+2)[-need:] if need>0 else np.empty(0)
        y=np.concatenate([fill,x])[max(0,-need):][:BUF]
        if len(y)<BUF:skipped['recording_too_short']=skipped.get('recording_too_short',0)+1;continue
        xs.append(y.astype(np.float32))
        info.append(dict(label=m['label'],mode='',source=f"WHITED/{m['source_file']}",group=f"{m['label']}_{m['model']}",
                         region=m['region'],kit=m['kit'],pre_a=pre))
    OUT.mkdir(exist_ok=True)
    np.savez_compressed(OUT/'whited.npz',x=np.stack(xs),meta=json.dumps(info))
    from collections import Counter
    c=Counter(i['label'] for i in info)
    print(f'WHITED: {len(xs)} ON snippets, {len(c)} classes; skipped {skipped}')
    print(dict(sorted(c.items(),key=lambda kv:-kv[1])))

if __name__=='__main__':main()
