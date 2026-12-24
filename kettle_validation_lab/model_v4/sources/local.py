"""Local recordings from the ESP32-C3 monitor -> training snippets.

Each ON event recorded with raw capture ("raw on") is the device's own 4800-sample
buffer, i.e. exactly what the model sees on the board. Labels come ONLY from what the
user reported switching (chat, 2026-09-24 and 2026-09-27), never from model output.
Charger events (ramping, partly captured), unidentified devices and late triggers are
left out. Every local event is its own group, so evaluation holds out one event at a
time ("does the model recognise my appliance from its other recordings").
"""
import json
from pathlib import Path
import numpy as np

HERE=Path(__file__).resolve().parents[1]
LOGS=HERE.parents[1]/'firmware/nilm_monitor/logs'
OUT=HERE/'snippets'

# (log file, event number) -> (label, appliance). From the user's reports:
#  2026-09-24 13:47-13:51 kettle alone x4, then kettle x3 with the laptop charger running
#  2026-09-27 09:27 fan; 09:40-09:50 fan, heater, fan+heater; 09:51 fan, heater x2, 2nd fan
#  with the heater; 09:56-10:03 toaster; 10:08-10:10 blender x5 (with water).
LABELS={
 ('session_20260924.log',1):('Kettle','kettle'),('session_20260924.log',3):('Kettle','kettle'),
 ('session_20260924.log',5):('Kettle','kettle'),('session_20260924.log',7):('Kettle','kettle'),
 ('session_20260924.log',12):('Kettle','kettle'),('session_20260924.log',14):('Kettle','kettle'),
 ('session_20260924.log',16):('Kettle','kettle'),
 ('session_20260927.log',1):('Fan','fan'),
 ('viewer_20260927_094024.log',1):('Fan','fan'),('viewer_20260927_094024.log',13):('Fan','fan'),
 ('viewer_20260927_094024.log',18):('Fan','fan'),('viewer_20260927_094024.log',22):('Fan','fan'),
 ('viewer_20260927_094024.log',12):('Heater','heater'),('viewer_20260927_094024.log',16):('Heater','heater'),
 ('viewer_20260927_094024.log',19):('Heater','heater'),
 ('viewer_20260927_095116.log',24):('Fan','fan'),('viewer_20260927_095116.log',28):('Fan','fan2'),
 ('viewer_20260927_095116.log',25):('Heater','heater'),('viewer_20260927_095116.log',27):('Heater','heater'),
 ('viewer_20260927_095116.log',32):('Toaster','toaster'),('viewer_20260927_095116.log',34):('Toaster','toaster'),
 ('viewer_20260927_095116.log',36):('Blender','blender'),('viewer_20260927_095116.log',39):('Blender','blender'),
 ('viewer_20260927_095116.log',42):('Blender','blender'),('viewer_20260927_095116.log',46):('Blender','blender'),
 ('viewer_20260927_095116.log',49):('Blender','blender'),
 # 2026-09-27 10:17-10:21 retest: blender x4 (one with a fan running); 10:21 waffle maker (3.74 A).
 ('viewer_20260927_101731.log',1):('Blender','blender'),('viewer_20260927_101731.log',3):('Blender','blender'),
 ('viewer_20260927_101731.log',7):('Blender','blender'),('viewer_20260927_101731.log',10):('Blender','blender'),
 ('viewer_20260927_101731.log',15):('WaffleMaker','waffle_maker'),
}

def events_with_raw(path):
    """(event record, amps) for every ON event of the file's last boot that has a complete raw dump."""
    ev={};out={}
    for line in open(path,encoding='utf-8'):
        if '{' not in line:continue
        try:j=json.loads(line[line.index('{'):])
        except ValueError:continue
        if j['type']=='boot':ev.clear();out.clear()
        elif j['type']=='event' and j['dir']=='on' and j.get('kind')!='level_change':ev[j['event']]=j
        elif j['type']=='raw' and len(j['codes'])==4800*3 and j['event'] in ev:
            c=j['codes'];codes=np.array([int(c[i:i+3],16) for i in range(0,len(c),3)],dtype=float)
            out[j['event']]=(ev[j['event']],((codes-j['adc_mid'])*j['amps_per_count']).astype(np.float32))
    return out

def main():
    xs=[];meta=[];missing=[]
    for (name,n),(label,appliance) in sorted(LABELS.items()):
        found=events_with_raw(LOGS/name).get(n)
        if found is None:missing.append((name,n));continue
        j,x=found
        if j.get('late_trigger') or not j['capture']['ok']:missing.append((name,n,'late/bad'));continue
        xs.append(x)
        meta.append(dict(label=label,mode=appliance,source=f'LOCAL/{name}#{n}',group=f'LOCAL_{appliance}_{name[:-4]}_{n}',
                         appliance=appliance,pre_a=float(j.get('before_a',0.0)),device_a=float(j['device_a']),
                         model_v4_label=j['label'],model_v4_candidate=j.get('candidate','')))
    OUT.mkdir(exist_ok=True)
    np.savez_compressed(OUT/'local.npz',x=np.stack(xs),meta=json.dumps(meta))
    from collections import Counter
    print(f'local: {len(xs)} snippets',dict(Counter(m['appliance'] for m in meta)))
    if missing:print('not used:',missing)

if __name__=='__main__':main()
