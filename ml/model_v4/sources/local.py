"""Local recordings from the ESP32-C3 monitor -> training snippets.

Each ON event recorded with raw capture ("raw on") is the device's own 4800-sample
buffer, i.e. exactly what the model sees on the board. Labels are read from
data/local/labels.csv (see data/README.md); so far all come from what the user reported
switching (2026-09-24 and 2026-09-27), never from model output.
Charger events (ramping, partly captured), unidentified devices and late triggers are
left out. Every local event is its own group, so evaluation holds out one event at a
time ("does the model recognise my appliance from its other recordings").
"""
import csv,json
from pathlib import Path
import numpy as np

HERE=Path(__file__).resolve().parents[1]
LOCAL=HERE.parents[1]/'data/local'
LOGS=LOCAL/'logs'
OUT=HERE/'snippets'

def read_labels(path=LOCAL/'labels.csv'):
    """(log file, boot, event number) -> (label, appliance), from data/local/labels.csv.
    Only rows whose label_source is ground truth are used; never model output."""
    labels={}
    with open(path,encoding='utf-8',newline='') as f:
        for r in csv.DictReader(f):
            if r['label_source']=='model':continue
            key=(r['log_file'],int(r['boot']),int(r['event']))
            if key in labels:raise ValueError(f'duplicate label {key}')
            labels[key]=(r['label'],r['appliance'])
    return labels

LABELS=read_labels()

def events_with_raw(path,boot):
    """(event record, amps) for every ON event after the file's boot-th boot line (0 = before any)
    that has a complete raw dump. Event numbers restart at each boot."""
    ev={};out={};n=0
    for line in open(path,encoding='utf-8'):
        if '{' not in line:continue
        try:j=json.loads(line[line.index('{'):])
        except ValueError:continue
        if j['type']=='boot':n+=1
        elif n!=boot:continue
        elif j['type']=='event' and j['dir']=='on' and j.get('kind')!='level_change':ev[j['event']]=j
        elif j['type']=='raw' and len(j['codes'])==4800*3 and j['event'] in ev:
            c=j['codes'];codes=np.array([int(c[i:i+3],16) for i in range(0,len(c),3)],dtype=float)
            out[j['event']]=(ev[j['event']],((codes-j['adc_mid'])*j['amps_per_count']).astype(np.float32))
    return out

def main():
    xs=[];meta=[];missing=[]
    for (name,boot,n),(label,appliance) in sorted(LABELS.items()):
        found=events_with_raw(LOGS/name,boot).get(n)
        if found is None:missing.append((name,boot,n));continue
        j,x=found
        if j.get('late_trigger') or not j['capture']['ok']:missing.append((name,boot,n,'late/bad'));continue
        xs.append(x)
        meta.append(dict(label=label,mode=appliance,source=f'LOCAL/{name}#{n}',group=f'LOCAL_{appliance}_{name[:-4]}_{n}',
                         appliance=appliance,pre_a=float(j.get('before_a',0.0)),device_a=float(j['device_a']),
                         model_v4_label=j['label'],model_v4_candidate=j.get('candidate','')))
    np.savez_compressed(OUT/'local.npz',x=np.stack(xs),meta=json.dumps(meta))
    from collections import Counter
    print(f'local: {len(xs)} snippets',dict(Counter(m['appliance'] for m in meta)))
    if missing:print('not used:',missing)

if __name__=='__main__':main()
