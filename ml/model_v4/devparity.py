"""Board vs PC feature parity on the board's own logged events.

Every ON event in data/local/logs carries the 32 features the board computed ("features",
printed %.6g) and, with "raw on", the exact ADC codes of the buffer. This script rebuilds the
board's float input from those codes exactly as NILM_Monitor.ino does, runs the PC device path
(native_extract.exe = firmware background.h + feature_v4.h) and compares.

Exact reconstruction (what the board does, see NILM_Monitor.ino):
  amps = ((float)code - adcMidpoint) * AMPS_PER_COUNT          all float32
  AMPS_PER_COUNT = 3.3f / 4095.0f * 13.18f                      (the dump prints it rounded)
  adcMidpoint    = (float)total / 2000 at boot                  (dump prints %.3f: last digit lost;
                   candidates k/2000 that print the same are tried, one value per boot)
  fs             = (3199 * 1e6f) / elapsed_us                   (dump prints %.3f; elapsed recovered)
Comparison: the PC float32 is rounded once to %.6g, as the board printed it.

  python devparity.py              logged events: exact reconstruction, breakdown, classification
  python devparity.py --naive      also show the first (wrong) reconstruction: printed adc_mid,
                                   printed amps_per_count, float64 maths
  python devparity.py --selftest   the 9 boot self-test waveforms must be bit-identical
Needs native_extract.exe (README "Reproduce") and clang++ for the classifier part.
Writes cache/devparity_events.csv (per event and feature).
"""
import csv,json,os,re,subprocess,sys
from collections import defaultdict
from pathlib import Path
import numpy as np

HERE=Path(__file__).resolve().parent;REPO=HERE.parents[1]
LOGS=REPO/'data/local/logs';FW=REPO/'firmware/nilm_monitor/NILM_Monitor'
EXE=HERE/'native_extract.exe';CACHE=HERE/'cache'
CXX=os.environ.get('CXX','C:/Program Files/LLVM/bin/clang++.exe')
f32=np.float32
APC=f32(f32(f32(3.3)/f32(4095.0))*f32(13.18))
LEN,S0,S1=4800,1360,1680
NAMES=re.sub(r'\s|"','',(HERE/'feature_v4.h').read_text().split('NAMES[FEATURE_COUNT] = {')[1].split('};')[0]).split(',')
AMPLITUDE={'steady_rms_a','steady_peak_a','h1_peak_a'}
# model id -> header with that model (the board used the model it reported)
MODELS={'v4-10ac6b5f79bc':FW/'model_v4.h','v4-4824dada0508':HERE/'cache/model_v4_before_local.h'}

def extract(xs,fss):
    """native_extract on float32 buffers -> (diag rows, float32 feature matrix)."""
    path=CACHE/'devparity_in.bin'
    with open(path,'wb') as f:
        for x,fs in zip(xs,fss):
            np.array([LEN,S0,S1],dtype='<u4').tofile(f);np.array([fs],dtype='<f4').tofile(f);np.asarray(x,dtype='<f4').tofile(f)
    out=subprocess.run([str(EXE),str(path)],capture_output=True,text=True,check=True).stdout.splitlines()
    rows=[l.split(',') for l in out]
    # %.9g round-trips float32, so this recovers the exact PC values.
    return rows,np.array([[f32(v) for v in r[9:]] for r in rows],dtype=np.float32)

def printed(v):return float(f'{float(v):.6g}')   # single rounding, as the board's printf("%.6g")

def selftest():
    h=(FW/'model_v4.h').read_text()
    amp=f32(re.search(r'SELF_AMPS_PER_COUNT=([0-9.e-]+)f',h).group(1))
    def block(name):return re.findall(r'\{([^{}]*)\}',h.split(name)[1].split('};')[0].split('={',1)[1])
    waves=[np.array(r.split(','),dtype=np.int16).astype(f32)*amp for r in block('SELF_WAVE[SELF_COUNT][SELF_LEN]')]
    ref=np.array([[f32(v.rstrip('f')) for v in r.split(',')] for r in block('SELF_FEATURES[SELF_COUNT][FEATURE_COUNT]')],dtype=np.float32)
    rows,pc=extract(waves,[4000.0]*len(waves))
    same=[np.array_equal(a.view(np.uint32),b.view(np.uint32)) for a,b in zip(pc,ref)]
    print(f'self-test waveforms: {sum(same)}/{len(same)} bit-identical (status {[r[0] for r in rows]})')
    return all(same)

def read_logs():
    """ON events that have features, a full raw dump and a v4 model, grouped by (log, boot)."""
    labels={}
    with open(REPO/'data/local/labels.csv',encoding='utf-8',newline='') as f:
        for r in csv.DictReader(f):labels[(r['log_file'],int(r['boot']),int(r['event']))]=r['appliance']
    groups=defaultdict(list)
    for p in sorted(LOGS.glob('*.log')):
        ev={};boot=0
        for line in open(p,encoding='utf-8'):
            if '{' not in line:continue
            try:j=json.loads(line[line.index('{'):])
            except ValueError:continue
            if j['type']=='boot':boot+=1;ev.clear()
            elif j['type']=='event' and j['dir']=='on' and 'features' in j:ev[j['event']]=j
            elif j['type']=='raw' and len(j['codes'])==LEN*3 and j['event'] in ev and ev[j['event']].get('model','') in MODELS:
                c=j['codes'];codes=np.array([int(c[i:i+3],16) for i in range(0,len(c),3)],dtype=np.uint16)
                groups[(p.name,boot)].append(dict(log=p.name,boot=boot,ev=ev[j['event']],raw=j,codes=codes,
                                                  appliance=labels.get((p.name,boot,j['event']),'unlabelled')))
    return groups

def board_fs(p):
    """Float fs whose %.3f print matches the dump, from integer elapsed microseconds."""
    e0=round(3199e6/p)
    for el in sorted(range(e0-3,e0+4),key=lambda e:abs(e-e0)):
        v=f32(f32(3199e6)/f32(el))
        if f'{float(v):.3f}'==f'{p:.3f}':return v
    raise ValueError(f'no elapsed_us reproduces fs {p}')

def mid_candidates(p):
    k0=round(p*2000)
    return [f32(f32(k)/f32(2000)) for k in range(k0-3,k0+4) if f'{float(f32(f32(k)/f32(2000))):.3f}'==f'{p:.3f}']

def matches(pc,board):return np.array([[printed(a)==b for a,b in zip(r,e['ev']['features'])] for r,e in zip(pc,board)])

def reconstruct(groups):
    """Exact board input per event; the midpoint candidate is chosen per boot (it is one value per boot)."""
    out=[]
    for key,recs in groups.items():
        fss=[board_fs(r['raw']['fs_hz']) for r in recs];best=None
        cands=mid_candidates(recs[0]['raw']['adc_mid']);score={}
        for mid in cands:
            xs=[(r['codes'].astype(f32)-mid)*APC for r in recs]
            rows,pc=extract(xs,fss);m=matches(pc,recs);score[float(mid)]=int(m.all(1).sum())
            if best is None or m.sum()>best[0]:best=(m.sum(),mid,rows,pc)
        print(f'  {key[0]} boot {key[1]}: printed adc_mid {recs[0]["raw"]["adc_mid"]}; events fully equal per candidate: '
              +', '.join(f'{k:.4f}: {v}/{len(recs)}' for k,v in score.items()))
        for r,row,pc in zip(recs,best[2],best[3]):r.update(pc_rows=row,pc=pc,mid=best[1])
        out+=recs
    return out

def naive(recs):
    xs=[((r['codes']-r['raw']['adc_mid'])*r['raw']['amps_per_count']).astype(f32) for r in recs]
    return extract(xs,[r['raw']['fs_hz'] for r in recs])[1]

def diff_table(recs,pc,tag):
    """Absolute differences, amplitudes divided by the fundamental, against a quantisation floor."""
    board=np.array([r['ev']['features'] for r in recs],dtype=float);pc=pc.astype(float)
    a1=board[:,NAMES.index('h1_peak_a')]
    d=np.abs(pc-board)
    for i,n in enumerate(NAMES):
        if n in AMPLITUDE:d[:,i]/=a1
    # Rounding to 1 LSB is ~uniform noise (LSB/sqrt12 per sample); a Goertzel amplitude over N=800
    # samples then has sd ~ LSB/sqrt12*sqrt(2/800). Relative to the fundamental:
    floor=float(APC)/np.sqrt(12)*np.sqrt(2/800)/a1
    # Phase features (unit vector of harmonic k): noise scales with 1/|h_k| = 1/(ratio_k * h1).
    fl=np.repeat(floor[:,None],len(NAMES),1)
    for k in (3,5,7):
        r=np.maximum(board[:,NAMES.index(f'h{k}_ratio')],1e-6)
        for s in ('cos','sin'):fl[:,NAMES.index(f'h{k}_{s}')]=floor/r
    m=matches(pc,recs)
    print(f'\n[{tag}] events with all 32 features equal at %.6g: {int(m.all(1).sum())}/{len(recs)}; '
          f'feature values equal: {int(m.sum())}/{m.size}')
    q=d/fl;w=np.unravel_index(np.argmax(q),q.shape)
    print(f'  max |diff| (amplitudes / h1, ratios as is, phases on the unit circle): {d.max():.2e}; '
          f'quantisation floor (amplitude) {floor.min():.1e}..{floor.max():.1e}')
    print(f'  worst diff / floor: {q.max():.3f} ({NAMES[w[1]]}, {recs[w[0]]["log"]} #{recs[w[0]]["ev"]["event"]}); '
          f'median over nonzero diffs {np.median(q[d>0]) if (d>0).any() else 0:.3g}')
    return d,m,floor

def breakdown(recs,m):
    def show(title,keyf):
        acc=defaultdict(lambda:[0,0])
        for r,row in zip(recs,m):k=keyf(r);acc[k][0]+=int(row.sum());acc[k][1]+=row.size
        print(f'  by {title}: '+', '.join(f'{k} {a}/{b}' for k,(a,b) in sorted(acc.items())))
    show('session',lambda r:r['log']);show('appliance',lambda r:r['appliance'])
    show('background subtracted',lambda r:'yes' if r['pc_rows'][5]=='1' else 'no')
    bad=m.shape[0]-m.sum(0)
    print('  by feature (events differing): '+(', '.join(f'{n} {b}' for n,b in zip(NAMES,bad) if b) or 'none'))

def classify(recs,feats,tag):
    """Board model (by model id) on the given feature rows -> (best, score, margin, accepted)."""
    res=[None]*len(recs)
    for mid,hdr in MODELS.items():
        idx=[i for i,r in enumerate(recs) if r['ev']['model']==mid]
        if not idx:continue
        if not hdr.exists():print(f'  [{tag}] {mid}: {hdr.name} missing, skipped');continue
        exe=CACHE/f'devparity_predict_{mid}.exe'
        if not exe.exists():
            subprocess.run([CXX,'-std=c++17','-O2','-ffp-contract=off','-D_CRT_SECURE_NO_WARNINGS',
                            f'-DMODEL_HEADER="{hdr.as_posix()}"',str(HERE/'devparity_predict.cpp'),'-o',str(exe)],check=True)
        path=CACHE/'devparity_feats.bin';np.asarray([feats[i] for i in idx],dtype='<f4').tofile(path)
        for i,line in zip(idx,subprocess.run([str(exe),str(path)],capture_output=True,text=True,check=True).stdout.splitlines()):
            b,s,mg=line.split(',');s,mg=f32(s),f32(mg)
            res[i]=(int(b),float(s),float(mg),bool(s>=f32(0.6) and mg>=f32(0.1)))
    return res

def main():
    CACHE.mkdir(exist_ok=True)
    ok=selftest()
    groups=read_logs();print(f'logged events: {sum(len(v) for v in groups.values())} in {len(groups)} log boots')
    recs=reconstruct(groups);pc=np.array([r['pc'] for r in recs])
    onset=sum(int(r['pc_rows'][1])==r['ev']['onset'] for r in recs)
    print(f'onset equal: {onset}/{len(recs)}')
    d,m,floor=diff_table(recs,pc,'exact reconstruction');breakdown(recs,m)
    variants={'board (logged %.6g)':np.array([r['ev']['features'] for r in recs],dtype=np.float32),'PC exact':pc}
    if '--naive' in sys.argv:
        nv=naive(recs);dn,mn,_=diff_table(recs,nv,'naive reconstruction');breakdown(recs,mn);variants['PC naive']=nv
    # Training rows: extract_features.py re-quantises local buffers with dither and uses fs=4000.
    tr={}
    with open(HERE/'reports/features_v4.csv',newline='') as f:
        for row in csv.DictReader(f):
            if row['dataset']=='LOCAL' and row['variant']=='clean' and not row['status'].strip('0'):tr[row['source']]=row
    # local.py takes (log, boot, event) from labels.csv; the source name has no boot, so join labelled events only.
    idx=[i for i,r in enumerate(recs) if r['appliance']!='unlabelled' and f'LOCAL/{r["log"]}#{r["ev"]["event"]}' in tr]
    if idx:
        sub=[recs[i] for i in idx];tf=np.array([[f32(tr[f'LOCAL/{r["log"]}#{r["ev"]["event"]}'][n]) for n in NAMES] for r in sub])
        diff_table(sub,tf,f'training rows (features_v4.csv LOCAL clean, {len(sub)} events)')
        full=np.array([r['ev']['features'] for r in recs],dtype=np.float32);full[idx]=tf;variants['training rows']=(full,idx)
    # Classification: board's own logged result vs the board model on each feature set.
    print('\nclassification with the board model of each event:')
    logged=[(r['ev'].get('candidate'),r['ev'].get('score'),r['ev']['reason']=='accepted') for r in recs]
    base=None
    for tag,feats in variants.items():
        only=None
        if isinstance(feats,tuple):feats,only=feats
        res=classify(recs,feats,tag)
        if only is not None:res=[c if i in only else None for i,c in enumerate(res)]
        if base is None:
            labels=[r['ev']['scores'] and list(r['ev']['scores']) for r in recs]
            agree=sum(c is not None and l[c[0]]==lg[0] and abs(c[1]-lg[1])<=0.0005 and c[3]==lg[2]
                      for c,l,lg in zip(res,labels,logged) if c)
            print(f'  {tag}: reproduces the logged label, score (%.3f) and gate for {agree}/{sum(c is not None for c in res)}')
            base=res;continue
        pairs=[(a,b) for a,b in zip(base,res) if a and b]
        lab=sum(a[0]!=b[0] for a,b in pairs);gate=sum(a[3]!=b[3] for a,b in pairs)
        ds=max(abs(a[1]-b[1]) for a,b in pairs)
        print(f'  {tag} vs board features ({len(pairs)} events): label changes {lab}, gate changes {gate}, max score change {ds:.3f}')
    with open(CACHE/'devparity_events.csv','w',newline='') as f:
        w=csv.writer(f);w.writerow(['log','boot','event','appliance','model','bg_applied','feature','board','pc','equal_at_6g','abs_diff_rel_h1'])
        for r,row,dd,mm in zip(recs,pc,d,m):
            for n,b,p,x,e in zip(NAMES,r['ev']['features'],row,dd,mm):
                w.writerow([r['log'],r['boot'],r['ev']['event'],r['appliance'],r['ev']['model'],r['pc_rows'][5],n,b,f'{float(p):.9g}',int(e),f'{x:.3g}'])
    print(f'\nper event and feature: {CACHE/"devparity_events.csv"}')
    sys.exit(0 if ok and m.all() else 1)

if __name__=='__main__':
    if '--selftest' in sys.argv:sys.exit(0 if selftest() else 1)
    main()
