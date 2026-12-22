"""Does background subtraction let the model classify an appliance switched on
while another load is already running?

For each of the 460 WHITED recordings the v3 model uses, build a device-shaped
4800-sample buffer (onset near sample 1520, like the logger), then add a real
WHITED background waveform locked to the same mains period, with slow +/-2%
fluctuation, and quantise to the MCP3202 step. Compare the model's answer with
the answer on the same buffer without background.

Needs ../../../kettle_validation_lab/whited_model_v3/cache (see that README). Class names
come from the compiled model, so the result always describes the model in NILM_Monitor/.
The committed mix_results.json was made with model v3 (6 classes) and has not been re-run for v4.

The model was trained on these recordings, so this measures how well the
subtraction restores the clean waveform, not model accuracy.
"""
import csv,json,os,shutil,subprocess,sys
from collections import Counter,defaultdict
from pathlib import Path
import numpy as np

HERE=Path(__file__).resolve().parent
LAB=HERE.parents[2]/'kettle_validation_lab/whited_model_v3'
AMPS_PER_COUNT=3.3/4095*13.18
BUF,PRE_ON=4800,1520
rng=np.random.default_rng(7)

arr=np.load(LAB/'cache/current_4k.npy')
meta={m['source_file']:i for i,m in enumerate(csv.DictReader(open(LAB/'cache/meta.csv')))}
feats={r['source_file']:r for r in csv.DictReader(open(LAB/'reports/native_features.csv'))}
oof=list(csv.DictReader(open(LAB/'reports/oof_predictions.csv')))

def period(x):
    """Mains period (samples) from the 50 Hz phase advance over 800 samples."""
    n=np.arange(800);ref=np.exp(-2j*np.pi*n/80)
    a=np.dot(x[:800]-x[:800].mean(),ref);b=np.dot(x[800:1600]-x[800:1600].mean(),ref)
    return 800/(10+np.angle(b*np.conj(a))/(2*np.pi))

def template(src):
    """One averaged mains cycle of a steady waveform, as a callable of phase in [0,1)."""
    T=period(src);cycles=int((len(src)-2)//T)-1
    ph=np.linspace(0,1,200,endpoint=False)
    acc=np.zeros(200)
    for c in range(cycles):acc+=np.interp(c*T+ph*T,np.arange(len(src)),src)
    acc/=cycles;acc-=acc.mean()
    return lambda p:np.interp(p%1.0,np.append(ph,1.0),np.append(acc,acc[0]))

def steady(file):
    i=meta[file];x=arr[i][np.isfinite(arr[i])].astype(float);o=int(feats[file]['onset'])
    return x,o

# v3 class name -> class of the current model, where they differ.
sys.path.insert(0,str(LAB.parent/'model_v4'))
from train import CLASS_MAP

# Background pool: loads that are typically already running in a home.
BG_CLASSES=['PowerSupply','LEDLight','Laptop','Charger','TV','Fan','GameConsole','DesktopPC','Kettle']
pool=defaultdict(list)
for f,r in feats.items():
    if not r['reason'] and r['label'] in BG_CLASSES and f in meta:
        x,o=steady(f)
        if o+1200+3200<=len(x):pool[r['label']].append(f)
pool={c:v[:6] for c,v in pool.items() if v}
templates={c:[(f,template(steady(f)[0][steady(f)[1]+1200:steady(f)[1]+4400])) for f in fs] for c,fs in pool.items()}
templates['Kettle_steady']=templates['Kettle']
MOD={'Kettle_steady':0.003}  # measured: local kettle cycle RMS varied ~0.3%
bg_rms={c:[float(np.sqrt(np.mean(steady(f)[0][steady(f)[1]+1200:steady(f)[1]+2000]**2))) for f in fs] for c,fs in pool.items()}

def device_buffer(file):
    x,o=steady(file);x=x-x[:240].mean()
    pos=PRE_ON+int(rng.integers(-70,60))
    fill=pos-o
    if fill>=0:buf=np.concatenate([rng.choice(x[:240],size=fill),x])[:BUF]
    else:buf=x[-fill:][:BUF]
    T=period(x[o+1200:o+2800])
    return buf,T

records=[];cases=[]
for row in oof:
    buf,T=device_buffer(row['source_file'])
    if len(buf)<BUF:continue
    for bgc in ['none']+list(templates):
        if bgc=='none':b=np.zeros(BUF)
        else:
            k=int(rng.integers(len(templates[bgc])));f,tp=templates[bgc][k]
            if bgc.startswith('Kettle') and f==row['source_file']:continue
            n=np.arange(BUF);phase=rng.random()
            mod=1+MOD.get(bgc,0.02)*np.sin(2*np.pi*n/(4000*rng.uniform(1.5,4))+rng.random()*6.28)
            b=tp(n/T+phase)*mod
        mix=np.round((buf+b)/AMPS_PER_COUNT)*AMPS_PER_COUNT
        records.append(mix.astype('<f4'));cases.append(dict(file=row['source_file'],actual=row['actual'],bg=bgc,
                       bg_a=float(np.sqrt(np.mean(b**2)))))
with open(HERE/'mix.bin','wb') as s:
    for r in records:
        np.array([BUF,1360,1680],dtype='<u4').tofile(s);np.array([4000],dtype='<f4').tofile(s);r.tofile(s)
cxx=next((c for c in (os.environ.get('CXX'),shutil.which('clang++'),shutil.which('g++'),'C:/Program Files/LLVM/bin/clang++.exe') if c and (shutil.which(c) or Path(c).exists())),None)
if not cxx:raise SystemExit('no C++ compiler found; set CXX')
subprocess.run([cxx,'-std=c++17','-O2','-ffp-contract=off','-D_CRT_SECURE_NO_WARNINGS',str(HERE/'bg_test.cpp'),'-o',str(HERE/'bg_test.exe')],check=True)
out=subprocess.run([str(HERE/'bg_test.exe'),str(HERE/'mix.bin')],capture_output=True,text=True,check=True).stdout.splitlines()
labels=out.pop(0).split(',')
res=[]
for c,line in zip(cases,out):
    v=line.split(',');c.update(raw_status=int(v[0]),raw_best=int(v[1]),raw_acc=int(v[2]),applied=int(v[3]),
                               status=int(v[4]),best=int(v[5]),acc=int(v[6]),residual=float(v[7]),device_a=float(v[8]))
    res.append(c)
clean={c['file']:c for c in res if c['bg']=='none'}
summary={}
print(f"{'background':12s} {'n':>4s} {'bg A':>6s} {'no-sub OK':>9s} {'same as clean':>13s} {'accepted':>8s} {'acc&correct':>11s} {'residual A':>10s}")
for bgc in ['none']+list(templates):
    rows=[c for c in res if c['bg']==bgc]
    same=np.mean([c['best']==clean[c['file']]['best'] for c in rows])
    acc=np.mean([c['acc'] for c in rows])
    ok=np.mean([c['acc'] and labels[c['best']]==CLASS_MAP.get(c['actual'],c['actual']) for c in rows])
    raw_ok=np.mean([c['raw_status']==0 for c in rows])
    resid=np.median([c['residual'] for c in rows]) if bgc!='none' else 0
    bga=np.median([c['bg_a'] for c in rows])
    summary[bgc]=dict(n=len(rows),bg_a=bga,no_subtraction_classifiable=raw_ok,same_as_clean=same,accepted=acc,accepted_correct=ok,residual_a=resid)
    print(f"{bgc:12s} {len(rows):4d} {bga:6.2f} {raw_ok:9.2f} {same:13.3f} {acc:8.3f} {ok:11.3f} {resid:10.4f}")
(HERE/'mix_results.json').write_text(json.dumps(summary,indent=2))
with open(HERE/'mix_cases.csv','w',newline='') as s:
    w=csv.DictWriter(s,fieldnames=list(res[0])+['clean_best']);w.writeheader()
    for c in res:w.writerow(dict(c,clean_best=clean[c['file']]['best']))
