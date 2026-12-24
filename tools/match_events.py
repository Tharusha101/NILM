"""Match board events against smart-plug ground truth; propose labels and score detection.

    python tools/match_events.py --board data/local/logs/session_X.log --plug-csv plugs_X.csv \
        [--all-loads-plugged] [--labels-out data/local/labels_proposed.csv] [--report-out report.json]

Plug ON/OFF transitions come from the plug power trace with hysteresis (power >= on_w for dwell s
-> ON at the first such sample; power < off_w for dwell s -> OFF at the first such sample), per
appliance configurable with --thresh APPLIANCE=ON_W:OFF_W:DWELL_S. Board events (dir on/off, `ts`)
are paired one-to-one with plug transitions of the same direction within --tolerance seconds,
greedily by smallest time difference. Event numbering follows data/local/labels.csv: `boot` is the
number of boot lines before the event (0 = none) and `event` restarts at each boot; only ON events
with a complete raw dump (what ml/model_v4/sources/local.py and tools/check_data.py need) are
proposed as label rows.

Scoring rules
  TP  board event paired with a plug transition (time error = board ts - plug time, signed)
  FN  plug transition with no board event (inside the time window the board logged)
  FP  board event with no plug transition, ONLY with --all-loads-plugged (every load in the house is
      on a plug); otherwise reported as `unexplained`, precision/F1 are then null
  Board 'level_change' events and events without a valid ts are not matched (counted separately).
Plug clock vs board `ts`: both should come from the same PC; use --offset-s to shift plug times.
"""
import argparse,csv,json,sys
from collections import defaultdict
from pathlib import Path
import numpy as np

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(Path(__file__).resolve().parent))
import plug_logger

SOURCE='smart_plug'
DEFAULT_ON_W,DEFAULT_OFF_W,DEFAULT_DWELL_S=5.0,3.0,2.0
LABEL_COLS=['log_file','boot','event','appliance','label','label_source','other_loads_on','notes']

# ---- board logs ----

def read_board_log(path):
    """Events of one log: dicts with log_file, boot, event, dir, ts, label, kind, has_raw. Also returns
    the time span of every record that carries a ts (the window the board was logging)."""
    ev=[];byboot={};n=0;span=[None,None];name=Path(path).name
    for line in Path(path).read_text(encoding='utf-8').splitlines():
        if '{' not in line:continue
        try:j=json.loads(line[line.index('{'):])
        except ValueError:continue
        if not isinstance(j,dict):continue
        t=j.get('type')
        ts=j.get('ts')
        if isinstance(ts,(int,float)) and ts>1e9:
            span[0]=ts if span[0] is None else min(span[0],ts);span[1]=ts if span[1] is None else max(span[1],ts)
        if t=='boot':n+=1
        elif t=='event' and 'event' in j:
            e=dict(log_file=name,boot=n,event=j['event'],dir=j.get('dir'),
                   ts=ts if isinstance(ts,(int,float)) and ts>1e9 else None,
                   label=j.get('label'),kind=j.get('kind'),has_raw=False,
                   good_capture=bool(not j.get('late_trigger') and (j.get('capture') or {}).get('ok')))
            ev.append(e)
            if e['dir']=='on' and e['kind']!='level_change':byboot[(n,e['event'])]=e   # as local.events_with_raw
        elif t=='raw' and len(j.get('codes',''))==4800*3 and (n,j.get('event')) in byboot:
            byboot[(n,j['event'])]['has_raw']=True
    return ev,span

# ---- plug transitions ----

def plug_transitions(samples,on_w,off_w,dwell):
    """samples [(t,p)] sorted -> (transitions [(t,'on'|'off')], intervals [(on_t|None,off_t|None)]).
    A trace that starts above on_w begins ON (no transition; interval start None)."""
    trans=[];ints=[];state=None;cand=None;start=None
    for t,p in samples:
        if state is None:
            state=p>=on_w
            if state:start=None
            continue
        if not state:
            if p>=on_w:
                cand=t if cand is None else cand
                if t-cand>=dwell:trans.append((cand,'on'));state=True;start=cand;cand=None
            else:cand=None
        else:
            if p<off_w:
                cand=t if cand is None else cand
                if t-cand>=dwell:trans.append((cand,'off'));state=False;ints.append((start,cand));cand=None
            else:cand=None
    if state:ints.append((start,None))
    return trans,ints

def parse_thresh(s):
    try:
        app,rest=s.split('=',1);on,off,dw=(float(x) for x in rest.split(':'))
    except ValueError:raise argparse.ArgumentTypeError(f'--thresh wants APPLIANCE=ON_W:OFF_W:DWELL_S, got {s!r}')
    if off>on:raise argparse.ArgumentTypeError('off threshold must be <= on threshold')
    return app,(on,off,dw)

def build_plugs(rows,default_thr,per_app,offset_s=0.0):
    """rows (t,plug,appliance,power) -> {plug: dict(appliance, first, last, trans, ints)}."""
    by=defaultdict(list);app={}
    for t,pl,ap,p in rows:by[pl].append((t+offset_s,p));app[pl]=ap
    plugs={}
    for pl,s in by.items():
        s.sort();on,off,dw=per_app.get(app[pl],default_thr)
        tr,iv=plug_transitions(s,on,off,dw)
        plugs[pl]=dict(appliance=app[pl],first=s[0][0],last=s[-1][0],trans=tr,ints=iv,thr=(on,off,dw))
    return plugs

def others_on(plugs,t,exclude=None):
    """Appliance ids whose plug is ON at time t (strictly after its ON, before its OFF)."""
    out=[]
    for pl,d in plugs.items():
        if pl==exclude:continue
        if any((a is None or a<t-1e-9) and (b is None or b>t) for a,b in d['ints']) and d['appliance'] not in out:
            out.append(d['appliance'])
    return sorted(out)

# ---- matching ----

def match(board,ptrans,tol):
    """board [dict(ts,dir,label)], ptrans [dict(t,dir,label)] -> list of (board_idx, plug_idx) one-to-one."""
    cand=[]
    for i,b in enumerate(board):
        for j,p in enumerate(ptrans):
            if b['dir']==p['dir'] and abs(b['ts']-p['t'])<=tol:
                mism=0 if (b.get('label') or '').lower()==(p.get('class_label') or '').lower() else 1
                cand.append((abs(b['ts']-p['t']),mism,i,j))
    cand.sort();ub=set();up=set();out=[]
    for _,_,i,j in cand:
        if i in ub or j in up:continue
        ub.add(i);up.add(j);out.append((i,j))
    return out

def stats(tp,fp,fn,unexplained,all_plugged):
    err=np.array([abs(x['dt']) for x in tp]);sg=np.array([x['dt'] for x in tp])
    r=dict(tp=len(tp),fn=len(fn))
    if all_plugged:r['fp']=len(fp)
    else:r['fp']=None;r['unexplained']=len(unexplained)
    r['recall']=len(tp)/(len(tp)+len(fn)) if tp or fn else None
    r['precision']=len(tp)/(len(tp)+len(fp)) if all_plugged and (tp or fp) else None
    pr,rc=r['precision'],r['recall']
    r['f1']=2*pr*rc/(pr+rc) if pr and rc else (0.0 if pr is not None and rc is not None else None)
    r['median_abs_err_s']=float(np.median(err)) if len(err) else None
    r['p95_abs_err_s']=float(np.percentile(err,95)) if len(err) else None
    r['median_signed_err_s']=float(np.median(sg)) if len(sg) else None
    return r

def read_csv_rows(path):
    if not Path(path).exists():return []
    with open(path,encoding='utf-8',newline='') as f:return list(csv.DictReader(f))

def analyse(board_logs,plug_rows,tol=2.0,default_thr=(DEFAULT_ON_W,DEFAULT_OFF_W,DEFAULT_DWELL_S),per_app=None,
            all_plugged=False,offset_s=0.0,edge_s=10.0,class_labels=None,require_raw=True,existing_keys=()):
    """Core: returns (report dict, proposed label rows). class_labels: appliance id -> class name."""
    class_labels=class_labels or {}
    plugs=build_plugs(plug_rows,default_thr,per_app or {},offset_s)
    if not plugs:raise ValueError('no plug data')
    events=[];wmin=wmax=None;logs=[]
    for p in board_logs:
        ev,span=read_board_log(p);events+=ev;logs.append(Path(p).name)
        for s in span:
            if s is not None:wmin=s if wmin is None else min(wmin,s);wmax=s if wmax is None else max(wmax,s)
    cov_lo=min(d['first'] for d in plugs.values());cov_hi=max(d['last'] for d in plugs.values())
    counts=dict(board_events=len(events),level_change_ignored=0,no_valid_ts=0,out_of_plug_coverage=0,
                dir_unknown=0,plug_transitions=0,plug_out_of_board_window=0)
    board=[]
    for e in events:
        if e['dir'] not in ('on','off'):counts['dir_unknown']+=1
        elif e['kind']=='level_change':counts['level_change_ignored']+=1
        elif e['ts'] is None:counts['no_valid_ts']+=1
        elif e['ts']<cov_lo-tol or e['ts']>cov_hi+tol:counts['out_of_plug_coverage']+=1
        else:board.append(e)
    warnings=[]
    valid=[e for e in events if e['dir'] in ('on','off') and e['kind']!='level_change' and e['ts'] is not None]
    if wmin is not None and (wmax<cov_lo or wmin>cov_hi):
        warnings.append(f'plug coverage and board log window do not overlap (plug {cov_lo:.0f}..{cov_hi:.0f}, board {wmin:.0f}..{wmax:.0f}); '
                        'check the plug clock/timezone: try --tz-offset-h (naive plug times) or --offset-s')
    elif valid and not board:
        warnings.append('every board event with a timestamp is outside plug coverage; check --tz-offset-h and --offset-s')
    ptr=[]
    for pl,d in plugs.items():
        for t,dr in d['trans']:
            counts['plug_transitions']+=1
            if wmin is None or t<wmin-edge_s or t>wmax+edge_s:counts['plug_out_of_board_window']+=1;continue
            ptr.append(dict(t=t,dir=dr,plug=pl,appliance=d['appliance'],class_label=class_labels.get(d['appliance'])))
    pairs=match(board,ptr,tol)
    mb={i:j for i,j in pairs};mp={j for _,j in pairs}
    tp=[];fn=[];unmatched=[];proposals=[];skipped=defaultdict(int)
    for i,j in pairs:
        b,p=board[i],ptr[j]
        oth=others_on(plugs,p['t'],exclude=p['plug'])
        rec=dict(appliance=p['appliance'],dir=b['dir'],dt=b['ts']-p['t'],others=bool(oth),other_list=oth,
                 log_file=b['log_file'],boot=b['boot'],event=b['event'])
        tp.append(rec)
        if b['dir']=='on' and b['kind']!='level_change':
            key=(b['log_file'],str(b['boot']),str(b['event']))
            if key in existing_keys:skipped['already_labelled']+=1
            elif require_raw and not (b['has_raw'] and b['good_capture']):skipped['no_complete_raw_or_bad_capture']+=1
            else:
                app=p['appliance'];lab=class_labels.get(app) or app
                proposals.append(dict(log_file=b['log_file'],boot=b['boot'],event=b['event'],appliance=app,label=lab,
                                      label_source=SOURCE,other_loads_on=';'.join(oth),notes=f'plug {p["plug"]} dt={rec["dt"]:+.2f}s'))
    for j,p in enumerate(ptr):
        if j not in mp:
            oth=others_on(plugs,p['t'],exclude=p['plug'])
            fn.append(dict(appliance=p['appliance'],dir=p['dir'],others=bool(oth),t=p['t'],plug=p['plug']))
    lab2app=defaultdict(set)
    for a,l in class_labels.items():
        if l:lab2app[l.lower()].add(a)
    unm=[]
    for i,b in enumerate(board):
        if i in mb:continue
        oth=others_on(plugs,b['ts'])
        cand=lab2app.get((b['label'] or '').lower(),set())
        unm.append(dict(appliance=next(iter(cand)) if len(cand)==1 else None,dir=b['dir'],others=bool(oth),
                        ts=b['ts'],log_file=b['log_file'],boot=b['boot'],event=b['event'],label=b['label']))
    fp=unm if all_plugged else [];un=[] if all_plugged else unm
    def sub(f):
        return stats([x for x in tp if f(x)],[x for x in fp if f(x)],[x for x in fn if f(x)],[x for x in un if f(x)],all_plugged)
    apps=sorted({d['appliance'] for d in plugs.values()})
    rep=dict(params=dict(tolerance_s=tol,default_thresholds=dict(zip(('on_w','off_w','dwell_s'),default_thr)),
                         per_appliance_thresholds={k:list(v) for k,v in (per_app or {}).items()},
                         all_loads_plugged=all_plugged,plug_offset_s=offset_s,edge_s=edge_s),
             logs=logs,plugs={pl:dict(appliance=d['appliance'],transitions=len(d['trans']),thresholds=list(d['thr'])) for pl,d in plugs.items()},
             counts=counts,warnings=warnings,overall=sub(lambda x:True),
             by_direction={d:sub(lambda x,d=d:x['dir']==d) for d in ('on','off')},
             by_other_loads={'none':sub(lambda x:not x['others']),'some':sub(lambda x:x['others'])},
             by_direction_and_other_loads={f'{d}/{o}':sub(lambda x,d=d,o=o:x['dir']==d and x['others']==(o=='some'))
                                           for d in ('on','off') for o in ('none','some')},
             by_appliance={a:sub(lambda x,a=a:x['appliance']==a) for a in apps},
             unattributed_board_events=sum(1 for x in unm if x['appliance'] is None),
             unexplained_events=[dict(log_file=x['log_file'],boot=x['boot'],event=x['event'],dir=x['dir'],label=x['label'],ts=x['ts']) for x in un],
             false_positives=[dict(log_file=x['log_file'],boot=x['boot'],event=x['event'],dir=x['dir'],label=x['label'],ts=x['ts']) for x in fp],
             missed=[dict(plug=x['plug'],appliance=x['appliance'],dir=x['dir'],t=x['t']) for x in fn],
             proposed_label_rows=len(proposals),proposals_skipped=dict(skipped))
    return rep,proposals

def fmt(v,pct=False):
    if v is None:return '-'
    return f'{v*100:.0f}%' if pct else f'{v:.2f}' if isinstance(v,float) else str(v)

def print_table(rep,out=print):
    hdr=f'{"group":<22}{"TP":>4}{"FP":>5}{"FN":>4}{"unexpl":>7}{"prec":>6}{"rec":>6}{"F1":>6}{"med|e|s":>9}{"p95|e|s":>9}'
    out(hdr)
    def line(name,s):
        out(f'{name:<22}{s["tp"]:>4}{fmt(s["fp"]):>5}{s["fn"]:>4}{fmt(s.get("unexplained")):>7}{fmt(s["precision"],1):>6}'
            f'{fmt(s["recall"],1):>6}{fmt(s["f1"],1):>6}{fmt(s["median_abs_err_s"]):>9}{fmt(s["p95_abs_err_s"]):>9}')
    line('OVERALL',rep['overall'])
    for k,v in rep['by_direction'].items():line(f'dir {k}',v)
    for k,v in rep['by_other_loads'].items():line(f'other loads {k}',v)
    for k,v in rep['by_direction_and_other_loads'].items():line(f'  {k}',v)
    for k,v in rep['by_appliance'].items():line(f'appliance {k}',v)
    if not rep['params']['all_loads_plugged']:
        out('note: --all-loads-plugged not set: unmatched board events are "unexplained", not FP; precision/F1 not computed')
    for w in rep.get('warnings',[]):out('WARNING: '+w)
    out('counts: '+', '.join(f'{k}={v}' for k,v in rep['counts'].items()))
    out(f'label rows proposed: {rep["proposed_label_rows"]}'+(f' (skipped: {rep["proposals_skipped"]})' if rep['proposals_skipped'] else ''))

# ---- label files ----

def write_labels(path,rows,newline='\n'):
    with open(path,'w',encoding='utf-8',newline='') as f:
        w=csv.DictWriter(f,fieldnames=LABEL_COLS,lineterminator=newline);w.writeheader();w.writerows(rows)

def append_labels(path,rows):
    """Append rows not already present by (log_file,boot,event); keeps the file's line ending. Returns (added, dup)."""
    p=Path(path);raw=p.read_bytes() if p.exists() else b''
    nl='\r\n' if b'\r\n' in raw else '\n'
    have={(r['log_file'],r['boot'],r['event']) for r in read_csv_rows(p)}
    new=[r for r in rows if (r['log_file'],str(r['boot']),str(r['event'])) not in have]
    if not raw:write_labels(p,new,nl);return len(new),len(rows)-len(new)
    with open(p,'ab') as f:
        if not raw.endswith(b'\n'):f.write(nl.encode())
        import io;buf=io.StringIO();csv.DictWriter(buf,fieldnames=LABEL_COLS,lineterminator=nl).writerows(new);f.write(buf.getvalue().encode('utf-8'))
    return len(new),len(rows)-len(new)

def main(argv=None):
    ap=argparse.ArgumentParser(description=__doc__,formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--board',nargs='+',required=True,help='board log file(s)')
    ap.add_argument('--plug-csv',nargs='+',required=True,help='plug CSV(s): plug_logger.py output or any export with --map')
    ap.add_argument('--map',help='column mapping for non-native plug CSVs, e.g. "time=Time,power=Power,time_format=iso"')
    ap.add_argument('--appliance',help='appliance id for plug CSVs without an appliance column')
    ap.add_argument('--plug-name',help='plug name for CSVs without a plug column (default: file name)')
    ap.add_argument('--tz-offset-h',type=float,default=0.0,help='UTC offset of naive timestamps in generic plug CSVs')
    ap.add_argument('--offset-s',type=float,default=0.0,help='add to plug times (plug clock correction)')
    ap.add_argument('--tolerance',type=float,default=2.0)
    ap.add_argument('--on-w',type=float,default=DEFAULT_ON_W);ap.add_argument('--off-w',type=float,default=DEFAULT_OFF_W)
    ap.add_argument('--dwell',type=float,default=DEFAULT_DWELL_S,help='min seconds above/below threshold')
    ap.add_argument('--thresh',action='append',type=parse_thresh,default=[],metavar='APPLIANCE=ON_W:OFF_W:DWELL_S')
    ap.add_argument('--edge-s',type=float,default=10.0,help='slack around the board log window for counting plug transitions')
    ap.add_argument('--all-loads-plugged',action='store_true')
    ap.add_argument('--appliances',default=str(ROOT/'data/local/appliances.csv'))
    ap.add_argument('--existing-labels',default=str(ROOT/'data/local/labels.csv'))
    ap.add_argument('--labels-out',help='NEW file for proposed rows (default data/local/labels_proposed.csv unless --append-to)')
    ap.add_argument('--force',action='store_true',help='allow --labels-out to overwrite an existing file')
    ap.add_argument('--append-to',help='merge proposed rows into this labels file (duplicates by log_file,boot,event skipped)')
    ap.add_argument('--no-require-raw',action='store_true',help='also propose ON events without a complete raw dump')
    ap.add_argument('--report-out',help='write the detection report JSON here')
    a=ap.parse_args(argv)
    try:mapping=plug_logger.parse_mapping(a.map)
    except ValueError as e:ap.error(str(e))
    rows=[];skipped=0
    for p in a.plug_csv:
        try:r,s=plug_logger.read_plug_csv(p,mapping,a.appliance,a.plug_name,a.tz_offset_h)
        except (OSError,ValueError) as e:ap.error(f'cannot read plug CSV {p}: {e}')
        rows+=r;skipped+=s
    if skipped:print(f'warning: {skipped} unparseable plug rows skipped',file=sys.stderr)
    if not rows:ap.error('no usable plug rows in '+', '.join(a.plug_csv)+(' (check --map / --tz-offset-h)' if skipped else ''))
    app_rows=read_csv_rows(a.appliances)
    classes={r['appliance']:r['label'] for r in app_rows}
    known={r['appliance'] for r in app_rows}
    for ap_id in sorted({r[2] for r in rows}):
        if known and ap_id not in known:print(f'warning: appliance {ap_id!r} not in {a.appliances}; tools/check_data.py will reject its rows',file=sys.stderr)
    existing={(r['log_file'],r['boot'],r['event']) for r in read_csv_rows(a.existing_labels)}
    rep,props=analyse(a.board,rows,a.tolerance,(a.on_w,a.off_w,a.dwell),dict(a.thresh),a.all_loads_plugged,a.offset_s,a.edge_s,
                      classes,not a.no_require_raw,existing)
    print_table(rep)
    for w in rep['warnings']:print('warning: '+w,file=sys.stderr)
    if a.report_out:Path(a.report_out).write_text(json.dumps(rep,indent=2),encoding='utf-8');print(f'report: {a.report_out}')
    protected={Path(a.existing_labels).resolve()}
    if a.labels_out or not a.append_to:
        out=Path(a.labels_out or ROOT/'data/local/labels_proposed.csv')
        if out.resolve() in protected or out.resolve()==(ROOT/'data/local/labels.csv').resolve():
            ap.error('--labels-out must be a NEW file, not labels.csv; review it, then merge or use --append-to')
        if out.exists() and not a.force:ap.error(f'{out} already exists (may hold reviewed rows); choose another --labels-out or pass --force')
        write_labels(out,props);print(f'proposed rows: {out} ({len(props)})')
    if a.append_to:
        added,dup=append_labels(a.append_to,props);print(f'appended {added} row(s) to {a.append_to} ({dup} duplicate(s) skipped)')
    return 0

if __name__=='__main__':sys.exit(main())
