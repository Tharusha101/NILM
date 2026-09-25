"""Decode every main WHITED recording once to 4 kHz calibrated current (and 50 Hz check).

Voltage is used only for the same eligibility checks as v1; it is never a model input
because the ESP32-C3 logger measures current only.
"""
import csv,hashlib,re
from pathlib import Path
import numpy as np
from scipy.signal import resample_poly
import soundfile as sf

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
DATA=ROOT/'datasets_pulic/WHITED/DATEN'
CACHE=HERE/'cache'
FACTORS={'MK1':(1033.64,61.4835),'MK2':(861.15,60.2),'MK3':(988.926,60.9562)}
PATTERN=re.compile(r'^([^_]+)_(.+)_(r\d+)_(MK[123])_(\d{14})$')

def main():
    CACHE.mkdir(exist_ok=True)
    meta=[];currents=[]
    for n,path in enumerate(sorted(DATA.glob('*.flac'))):
        label,model,region,kit,stamp=PATTERN.fullmatch(path.stem).groups()
        if label=='Hairdryer':label='HairDryer'
        row=dict(source_file=path.name,sha256=hashlib.sha256(path.read_bytes()).hexdigest(),label=label,
                 model=model,group=label+'_'+model,region=region,kit=kit,reason='')
        raw,fs=sf.read(path,dtype='float64',always_2d=True)
        vf,cf=FACTORS[kit]
        if raw.shape[1]!=2 or fs!=44100:row['reason']='unexpected_format'
        elif np.max(np.abs(raw))>=1-1/32768:row['reason']='digital_clipping'
        data=resample_poly(raw,40,441,axis=0,window=('kaiser',5.0))
        v=data[:,0]*vf;i=data[:,1]*cf
        seg=v[4000:8000]-np.mean(v[4000:8000])
        f=np.fft.rfftfreq(len(seg),1/4000);band=(f>=45)&(f<=65)
        hz=float(f[band][np.argmax(np.abs(np.fft.rfft(seg))[band])])
        vrms=float(np.sqrt(np.mean(v[4000:8000]**2)))
        if not row['reason'] and not 49<=hz<=51:row['reason']='outside_50hz'
        if not row['reason'] and not 180<=vrms<=270:row['reason']='channel_voltage_check'
        row['mains_hz']=hz
        meta.append(row);currents.append(i.astype(np.float32))
        if (n+1)%200==0:print('decoded',n+1,flush=True)
    length=max(len(c) for c in currents)
    arr=np.full((len(currents),length),np.nan,dtype=np.float32)
    for k,c in enumerate(currents):arr[k,:len(c)]=c
    np.save(CACHE/'current_4k.npy',arr)
    with (CACHE/'meta.csv').open('w',newline='') as s:
        w=csv.DictWriter(s,fieldnames=list(meta[0]));w.writeheader();w.writerows(meta)
    print('saved',arr.shape)

if __name__=='__main__':main()
