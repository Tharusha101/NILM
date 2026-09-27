"""Add logger-compatible startup/trend features without changing v1 cohorts."""
import csv,hashlib
from pathlib import Path
import numpy as np
from scipy.signal import resample_poly
import soundfile as sf
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
FACTORS={'MK1':61.4835,'MK2':60.2,'MK3':60.9562}
with (HERE.parent/'whited_model/reports/training_features.csv').open(newline='') as f:rows=list(csv.DictReader(f))
for n,r in enumerate(rows):
    p=ROOT/'datasets_pulic/WHITED/DATEN'/r['source_file']
    assert hashlib.sha256(p.read_bytes()).hexdigest()==r['sha256']
    data,fs=sf.read(p,always_2d=True);assert fs==44100
    current=resample_poly(data,40,441,axis=0,window=('kaiser',5.0))[:,1]*FACTORS[r['kit']]
    current=(current-np.mean(current[:240])).astype(np.float32)
    onset=round(float(r['onset_s'])*4000)
    peak=float(np.max(np.abs(current[onset:onset+1000])))
    rms=np.float32(float(r['steady_rms_a']))
    r['startup_peak_250ms_a']=peak;r['startup_ratio_250ms']=float(np.float32(peak)/rms)
    for k in range(25):
        w=current[onset+k*80:onset+(k+1)*80]
        value=np.float32(np.sqrt(np.float32(np.mean(w.astype(np.float64)**2))))
        r[f'cycle_rms_{k+1:02d}_a']=float(value)
        r[f'cycle_ratio_{k+1:02d}']=float(value/rms)
    if (n+1)%100==0:print('Extended',n+1,flush=True)
out=HERE/'reports';out.mkdir(exist_ok=True)
with (out/'features.csv').open('w',newline='') as f:
    w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
print('Preserved cohort and splits:',len(rows))
