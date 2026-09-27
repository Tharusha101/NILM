"""Extract ON-event features from main WHITED recordings; preserve exclusion reasons."""
import csv
import hashlib
import json
from pathlib import Path
import re
import subprocess
import numpy as np
from scipy.signal import resample_poly
import soundfile as sf

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
DATA=ROOT/'datasets_pulic/WHITED/DATEN'
OUT=HERE/'reports'
FIELDS=['steady_rms_a','steady_peak_a','crest_factor','h1_peak_a','h3_ratio','h5_ratio','h7_ratio','thd_h3_h5_h7']
FACTORS={'MK1':(1033.64,61.4835),'MK2':(861.15,60.2),'MK3':(988.926,60.9562)}
PATTERN=re.compile(r'^([^_]+)_(.+)_(r\d+)_(MK[123])_(\d{14})$')

def main():
    OUT.mkdir(parents=True,exist_ok=True)
    compiler='C:/Program Files/LLVM/bin/clang++.exe'
    subprocess.run([compiler,'-std=c++17','-O2','-ffp-contract=off',str(HERE/'extract_native.cpp'),'-o',str(HERE/'extract_native.exe')],check=True)
    rows=[]; windows=[]; manifest=[]
    for n,path in enumerate(sorted(DATA.glob('*.flac'))):
        match=PATTERN.fullmatch(path.stem)
        if not match: raise ValueError(path.name)
        label,model,region,kit,timestamp=match.groups()
        if label=='Hairdryer':label='HairDryer'
        digest=hashlib.sha256(path.read_bytes()).hexdigest()
        manifest.append(dict(file=path.name,sha256=digest,bytes=path.stat().st_size))
        row=dict(source_file=path.name,sha256=digest,label=label,model=model,
                 group=label+'_'+model,region=region,kit=kit,timestamp=timestamp,
                 voltage_frequency_hz='',onset_s='',status='excluded',reason='')
        try:
            raw,fs=sf.read(path,dtype='float64',always_2d=True)
            if raw.shape[1]!=2 or fs!=44100:raise ValueError('unexpected_format')
            if np.max(np.abs(raw))>=1-1/32768:raise ValueError('digital_clipping')
            vfactor,ifactor=FACTORS[kit]
            data=resample_poly(raw,40,441,axis=0,window=('kaiser',5.0))
            v=data[:,0]*vfactor; current=data[:,1]*ifactor
            current-=np.mean(current[:240])
            # Frequency from voltage is only a 50 Hz eligibility check, not a model input.
            spectrum=np.abs(np.fft.rfft(v[4000:8000]-np.mean(v[4000:8000])))
            frequencies=np.fft.rfftfreq(4000,1/4000)
            band=(frequencies>=45)&(frequencies<=65)
            f=float(frequencies[band][np.argmax(spectrum[band])]);row['voltage_frequency_hz']=f
            if not 49<=f<=51:raise ValueError('outside_50hz_logger_scope')
            vrms=float(np.sqrt(np.mean(v[4000:8000]**2)))
            vpre=float(np.sqrt(np.mean(v[:240]**2)))
            ipre=float(np.sqrt(np.mean(current[:240]**2)))
            if not(180<=vrms<=270 and .75<=vpre/vrms<=1.25):raise ValueError('channel_voltage_check')
            if ipre>.1:raise ValueError('pre_event_current_above_0.1A')
            rms=np.sqrt(np.mean(current[:len(current)//80*80].reshape(-1,80)**2,axis=1))
            hits=np.flatnonzero(rms>max(.25,ipre+.25))
            if not len(hits):raise ValueError('below_logger_event_threshold')
            onset=int(hits[0])*80; row['onset_s']=onset/4000
            if onset<240:raise ValueError('insufficient_quiet_pre_event')
            if not np.all(rms[hits[0]:hits[0]+4]>ipre+.25):raise ValueError('unconfirmed_onset')
            start=onset+1200; window=current[start:start+800]
            if len(window)!=800:raise ValueError('short_steady_window')
            quarter=np.sqrt(np.mean(window.reshape(4,200)**2,axis=1))
            if max(quarter)-min(quarter)>.3*np.mean(quarter):raise ValueError('unstable_steady_window')
            row['status']='usable';windows.append(window.astype('<f4'))
        except ValueError as error:row['reason']=str(error)
        rows.append(row)
        if (n+1)%200==0:print('Decoded',n+1,flush=True)
    if not windows:raise RuntimeError('No usable input')
    np.asarray(windows,dtype='<f4').tofile(OUT/'windows.bin')
    result=subprocess.run([str(HERE/'extract_native.exe'),str(OUT/'windows.bin')],capture_output=True,text=True,check=True)
    native=list(csv.reader(result.stdout.splitlines())); assert len(native)==len(windows)
    iterator=iter(native)
    for row in rows:
        row.update({f:'' for f in FIELDS});row['mains_hz']=''
        if row['status']=='usable':
            values=next(iterator)
            if values[0]!='1':row['status']='excluded';row['reason']='invalid_native_features'
            else:
                row['mains_hz']=float(values[1]);row.update(zip(FIELDS,map(float,values[2:])))
    with (OUT/'whited_features.csv').open('w',newline='') as stream:
        writer=csv.DictWriter(stream,fieldnames=list(rows[0]));writer.writeheader();writer.writerows(rows)
    (OUT/'source_manifest.json').write_text(json.dumps(dict(source_root=str(DATA),files=manifest),indent=2))
    from collections import Counter
    print('Status:',Counter(r['reason'] or 'usable' for r in rows),flush=True)
    print('Usable:',Counter(r['label'] for r in rows if r['status']=='usable'),flush=True)

if __name__=='__main__':main()
