"""Summarise a NILM monitor log: timeline, model predictions and setting checks.

Usage: python tools/analyze.py logs/<name>.log [--since HH:MM] [--timeline]
"""
import json,sys
from collections import Counter,defaultdict

def load(path,since=None):
    recs=[]
    for line in open(path,encoding='utf-8'):
        if '{' not in line or line.startswith('#'):continue
        clock=line[11:19]
        if since and clock<since:continue
        try:j=json.loads(line[line.index('{'):])
        except ValueError:continue
        j['_clock']=clock;recs.append(j)
    return recs

def timeline(recs):
    for j in recs:
        t=j['_clock'];ty=j['type']
        if ty=='event':
            s=f"{t} {j['dir'].upper():3s} #{j['event']:<3d} device={j['device_a']:6.3f}A  before={j.get('before_a',float('nan')):5.2f} after={j['after_a']:5.2f}"
            if j.get('kind')=='level_change':s+='  LEVEL_CHANGE'
            if j['dir']=='on':
                s+=f"  label={j['label']:<13s} cand={j.get('candidate','-'):<13s} score={j.get('score',float('nan')):.2f} margin={j.get('margin',float('nan')):.2f} reason={j['reason']}"
                if j.get('merged'):s+=' MERGED'
            else:s+=f"  {j['reason']}"+(f" match_err={j['match_err']:.2f}" if 'match_err' in j else '')
            if j.get('late_trigger'):s+='  LATE_TRIGGER'
            if 'analysis_ms' in j:s+=f"  ({j['analysis_ms']} ms)"
            if not j.get('capture',{'ok':True})['ok']:s+=f"  CAPTURE:{j['capture']}"
            print(s)
        elif ty=='device_off':
            print(f"{t}     device {j['device_id']} {j['label']} {j['current_a']:.2f}A ran {j['duration_s']}s, {j['energy_vah']:.2f} VAh ({j['closed_by']})")
        elif ty=='transient':print(f"{t}     transient (rejected short spike)")
        elif ty=='boot':print(f"{t} BOOT self_test={j['self_test']} boot_current={j['boot_current_a']}A")

def summary(recs):
    ev=[j for j in recs if j['type']=='event'];on=[j for j in ev if j['dir']=='on'];off=[j for j in ev if j['dir']=='off']
    st=[j for j in recs if j['type']=='status'];offs=[j for j in recs if j['type']=='device_off']
    print(f"\nEvents: {len(on)} ON, {len(off)} OFF, {sum(j['type']=='transient' for j in recs)} transients, {sum(j['type']=='boot' for j in recs)} boots")
    print('ON labels :',dict(Counter(j['label'] for j in on)))
    print('ON reasons:',dict(Counter(j['reason'] for j in on)))
    cands=defaultdict(list)
    for j in on:
        if 'candidate' in j:cands[j['candidate']].append(j['score'])
    for c,v in sorted(cands.items()):print(f"  candidate {c:<13s} n={len(v):3d} score min/median/max = {min(v):.2f}/{sorted(v)[len(v)//2]:.2f}/{max(v):.2f}")
    print('OFF results:',dict(Counter(j['reason'] for j in off)))
    print('Devices closed by:',dict(Counter(j['closed_by'] for j in offs)))
    bad=[j for j in ev if not j.get('capture',{'ok':True})['ok']]
    print(f"Capture problems: {len(bad)}; status clipped={sum(j['clipped'] for j in st)} late={sum(j['late'] for j in st)}")
    if st:
        rates=[j['sample_rate_hz'] for j in st if j['sample_rate_hz']>0]
        gap=max((abs(j['now_a']-j['tracked_a']),j['_clock']) for j in st)
        print(f"Sample rate {f'{min(rates):.1f}-{max(rates):.1f} Hz' if rates else 'unknown'}; largest now-vs-tracked current gap {gap[0]:.2f} A at {gap[1]}")

    # Setting checks: each points at a config.h value or the model.
    print('\nChecks:')
    notes=[]
    n=len(on) or 1
    c=Counter(j['reason'] for j in on)
    if c['background_not_removed']/n>0.1:notes.append(f"{c['background_not_removed']} ON events refused: too much background left over (unsteady load before the switch; the v4 limit is 0.25 A).")
    if c['low_score']/n>0.2:notes.append(f"{c['low_score']} ON events below the score/margin gate: device likely outside the model's classes, or needs retraining on local data.")
    if c['unstable_steady_window']:notes.append(f"{c['unstable_steady_window']} ON events with an unsteady current 300-500 ms after switching (motors, chargers ramping).")
    tr=sum(j['type']=='transient' for j in recs)+sum(j.get('transients',0) for j in st)
    if tr>len(ev):notes.append(f"{tr} transients vs {len(ev)} events: many short spikes or loads that settle below the detection threshold (EVENT_THRESHOLD_MIN_A).")
    uo=sum(j['reason']=='off_unmatched' for j in off)
    if uo:notes.append(f"{uo} OFF events matched no running device: consider OFF_MATCH_MAX_REL_ERR, or the device's current changed while running.")
    it=sum(j['closed_by']=='idle_timeout' for j in offs)
    if it:notes.append(f"{it} devices closed by idle timeout: an OFF switch was missed.")
    mg=sum(bool(j.get('merged')) for j in on)
    if mg:notes.append(f"{mg} ON steps merged into the previous device (STAGED_MERGE_MS = 6 s): check they were really one device.")
    lt=sum(bool(j.get('late_trigger')) for j in ev)
    if lt:notes.append(f"{lt} events flagged late_trigger: switched during the previous event's blind time; their labels are unreliable.")
    am=[j['analysis_ms'] for j in ev if 'analysis_ms' in j]
    if am:print(f"Analysis time per event: max {max(am)} ms (blind time ~= 800 ms capture + this + cooldown)")
    if bad:notes.append(f"{len(bad)} events with capture problems (timing or clipping).")
    print('\n'.join('- '+x for x in notes) if notes else '- nothing unusual')

if __name__=='__main__':
    if len(sys.argv)<2:raise SystemExit(__doc__)
    since=sys.argv[sys.argv.index('--since')+1] if '--since' in sys.argv else None
    recs=load(sys.argv[1],since)
    if '--timeline' in sys.argv:timeline(recs)
    summary(recs)
