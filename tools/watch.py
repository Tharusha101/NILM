"""Print one short line per event from a growing monitor log (for live watching).

Usage: tail -n 0 -F data/local/logs/<name>.log | python -u tools/watch.py
Prints events, finished devices, boots, disconnects, and status lines only when
the detector threshold rises above 0.2 A (a sign of inflated noise).
"""
import json,sys

for line in sys.stdin:
    t=line[11:19]
    if 'serial disconnected' in line or 'recording ended' in line:print(t,'!!',line.strip()[24:120],flush=True);continue
    if '{' not in line:continue
    try:j=json.loads(line[line.index('{'):])
    except ValueError:continue
    ty=j.get('type')
    if ty=='event':
        s=f"{t} {j['dir'].upper()} #{j['event']} {j['device_a']:.2f}A"
        if 'before_a' in j:s+=f" (before {j['before_a']:.2f})"
        if j.get('kind')=='level_change':s+=' LEVEL_CHANGE'
        s+=f" label={j['label']} reason={j['reason']}"
        if 'candidate' in j:s+=f" cand={j['candidate']} score={j['score']:.2f}"
        if j.get('merged'):s+=' merged'
        if j.get('late_trigger'):s+=' LATE'
        if not j.get('capture',{'ok':True})['ok']:s+=' CAPTURE_BAD'
        print(s,flush=True)
    elif ty=='device_off':
        print(f"{t}   device {j['device_id']} {j['label']} ran {j['duration_s']}s {j['current_a']:.2f}A {j['energy_vah']:.2f}VAh ({j['closed_by']})",flush=True)
    elif ty=='boot':print(t,'BOOT self_test',j['self_test'],'boot_current',j['boot_current_a'],flush=True)
    elif ty=='status' and j.get('threshold_a',0)>0.2:
        print(f"{t} status: threshold {j['threshold_a']:.2f}A noise {j['noise_a']:.3f} transients {j.get('transients',0)}",flush=True)
