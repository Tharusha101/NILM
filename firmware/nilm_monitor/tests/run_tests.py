"""Build and run every host test (no board needed). Python standard library only.

Usage: python tests/run_tests.py
Needs clang++ or g++ (or set CXX). Runs the detector and tracker tests, the model's boot
self-test, and a replay: waveforms the board recorded in ../logs are classified on the PC
and must give the features, score and label the board printed at the time.
"""
import array,json,os,shutil,subprocess,sys,tempfile
from pathlib import Path

HERE=Path(__file__).resolve().parent
LOGS=HERE.parent/'logs'

def compiler():
    for c in (os.environ.get('CXX'),'clang++','g++','C:/Program Files/LLVM/bin/clang++.exe'):
        if c and shutil.which(c):return shutil.which(c)
    raise SystemExit('No C++ compiler found: install LLVM or g++, or set CXX')

def build(name,folder):
    exe=Path(folder)/f'{name}.exe'
    subprocess.run([compiler(),'-std=c++17','-O2','-ffp-contract=off','-Wall','-D_CRT_SECURE_NO_WARNINGS',str(HERE/f'{name}.cpp'),'-o',str(exe)],check=True)
    return exe

def recorded_events():
    """(name, event record, raw record) for every classified ON event with a complete waveform."""
    for path in sorted(LOGS.glob('*.log')):
        events={}
        for line in open(path,encoding='utf-8'):
            if '{' not in line:continue
            try:j=json.loads(line[line.index('{'):])
            except ValueError:continue
            if j['type']=='boot':events.clear()
            elif j['type']=='event':events[j['event']]=j
            elif j['type']=='raw' and len(j['codes'])==4800*3 and 'features' in events.get(j['event'],{}):
                yield f"{path.name}#{j['event']}",events[j['event']],j

def replay(folder):
    exe=build('replay_test',folder);records=list(recorded_events());data=Path(folder)/'replay.bin'
    with open(data,'wb') as f:
        for _,_,raw in records:
            c=raw['codes'];amps=[(int(c[i:i+3],16)-raw['adc_mid'])*raw['amps_per_count'] for i in range(0,len(c),3)]
            array.array('f',[raw['fs_hz'],*amps]).tofile(f)
    run=subprocess.run([str(exe),str(data)],capture_output=True,text=True)
    if run.returncode:print(run.stderr);return False
    model,*lines=run.stdout.splitlines();checked=bad=0
    for (name,event,_),line in zip(records,lines,strict=True):
        if event['model']!=model:continue   # recorded with an earlier model
        label,reason,score,features=line.split('|');checked+=1
        worst=max(abs(float(a)-b)/(abs(b)+1e-3) for a,b in zip(features.split(','),event['features'],strict=True))
        if label!=event['label'] or reason!=event['reason'] or abs(float(score)-event['score'])>0.005 or worst>1e-3:
            bad+=1;print(f"  FAIL {name}: PC {label}/{reason}/{score}, board {event['label']}/{event['reason']}/{event['score']}, feature error {worst:.1e}")
    print(f'model self-test: passed\nreplay: {checked-bad} of {checked} events recorded with {model} match the board')
    if not checked:print('  (no recordings from this model yet: record some with "raw on")')
    return bad==0

def main():
    ok=True
    with tempfile.TemporaryDirectory() as folder:
        for name in ('detector_test','tracker_test'):
            run=subprocess.run([str(build(name,folder))],capture_output=True,text=True);good=run.returncode==0
            print(run.stdout.strip().splitlines()[-1] if good else run.stdout);ok&=good
        for name in ('bg_test','dump_delta'):build(name,folder)   # helpers of mix_test.py: must compile
        ok&=replay(folder)
    print('ALL PASSED' if ok else 'FAILED');return 0 if ok else 1

if __name__=='__main__':sys.exit(main())
