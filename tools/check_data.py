"""Consistency checks for data/local (run by CI; needs numpy only).

- labels.csv: required columns, unique (log_file, boot, event), known label_source, appliance in
  appliances.csv, and every label points at an ON event with a complete raw dump that local.py
  would use (same reader, so training and this check cannot disagree)
- sessions.csv: exactly one row per log file, and its counts match the logs
- appliances.csv: unique ids
Exit code 1 and one line per problem if anything is wrong.
"""
import csv,json,sys
from collections import Counter
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1];LOCAL=ROOT/'data/local';LOGS=LOCAL/'logs'
sys.path.insert(0,str(ROOT/'ml/model_v4/sources'))
SOURCES={'user_report','smart_plug','reference_meter','video','model'}
problems=[]
def bad(msg):problems.append(msg)

def read(name,cols):
    with open(LOCAL/name,encoding='utf-8',newline='') as f:
        r=csv.DictReader(f);rows=list(r)
    missing=[c for c in cols if c not in (r.fieldnames or [])]
    if missing:bad(f'{name}: missing columns {missing}')
    return rows

def log_counts(path):
    """ON events (excluding level changes), raw dumps and boots, as sessions.csv counts them."""
    on=raw=boots=0
    for line in open(path,encoding='utf-8'):
        if '{' not in line:continue
        try:j=json.loads(line[line.index('{'):])
        except ValueError:continue
        t=j.get('type');boots+=t=='boot';raw+=t=='raw'
        on+=t=='event' and j.get('dir')=='on'
    return on,raw,boots

def main():
    import local   # ml/model_v4/sources/local.py: the reader training uses
    apps=read('appliances.csv',['appliance','label','make','model','rated_power_w','notes'])
    ids=[a['appliance'] for a in apps]
    for a,n in Counter(ids).items():
        if n>1:bad(f'appliances.csv: duplicate appliance {a}')
    labels=read('labels.csv',['log_file','boot','event','appliance','label','label_source','other_loads_on','notes'])
    keys=Counter((r['log_file'],r['boot'],r['event']) for r in labels)
    for k,n in keys.items():
        if n>1:bad(f'labels.csv: duplicate key {k}')
    cache={}
    for i,r in enumerate(labels,start=2):
        where=f'labels.csv line {i}'
        if r['label_source'] not in SOURCES:bad(f'{where}: unknown label_source {r["label_source"]!r}')
        if r['appliance'] not in ids:bad(f'{where}: appliance {r["appliance"]!r} not in appliances.csv')
        for o in filter(None,r['other_loads_on'].split(';')):
            if o not in ids:bad(f'{where}: other_loads_on {o!r} not in appliances.csv')
        if not r['label']:bad(f'{where}: empty label')
        path=LOGS/r['log_file']
        if not path.exists():bad(f'{where}: no log {r["log_file"]}');continue
        try:boot,event=int(r['boot']),int(r['event'])
        except ValueError:bad(f'{where}: boot/event not integers');continue
        if (path,boot) not in cache:cache[(path,boot)]=local.events_with_raw(path,boot)
        found=cache[(path,boot)].get(event)
        if found is None:bad(f'{where}: no ON event {event} with a complete raw dump in boot {boot} of {r["log_file"]}');continue
        j,_=found
        if j.get('late_trigger') or not j['capture']['ok']:bad(f'{where}: event {event} is a late trigger or bad capture (local.py skips it)')
    sessions=read('sessions.csv',['log_file','date','start','end','device','firmware','model_ids','boots','amps_per_volt',
                                  'mains_v_nominal','sample_rate_hz','port','on_events','raw_events','labelled_events',
                                  'appliances','ground_truth','location','house','notes'])
    rows=Counter(s['log_file'] for s in sessions);logs={p.name for p in LOGS.glob('*.log')}
    for name in sorted(logs-set(rows)):bad(f'sessions.csv: no row for {name}')
    for name in sorted(set(rows)-logs):bad(f'sessions.csv: row for missing log {name}')
    for name,n in rows.items():
        if n>1:bad(f'sessions.csv: {n} rows for {name}')
    per_log=Counter(r['log_file'] for r in labels)
    for s in sessions:
        if s['log_file'] not in logs:continue
        on,raw,boots=log_counts(LOGS/s['log_file'])
        for col,v in (('on_events',on),('raw_events',raw),('boots',boots),('labelled_events',per_log[s['log_file']])):
            if s[col]!=str(v):bad(f'sessions.csv {s["log_file"]}: {col} is {s[col]!r}, logs say {v}')
        if s['ground_truth'] and s['ground_truth'] not in SOURCES-{'model'}:bad(f'sessions.csv {s["log_file"]}: unknown ground_truth {s["ground_truth"]!r}')
    print(f'labels {len(labels)}, sessions {len(sessions)}, appliances {len(apps)}, logs {len(logs)}: '
          +('OK' if not problems else f'{len(problems)} problem(s)'))
    for p in problems:print('  '+p)
    return 1 if problems else 0

if __name__=='__main__':sys.exit(main())
