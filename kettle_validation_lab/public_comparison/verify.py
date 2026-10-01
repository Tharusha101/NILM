"""Run both test suites and retain actual outputs for independent review."""
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys

HERE=Path(__file__).resolve().parent
LAB=HERE.parent
logs=[]
results=[]
for name,args in [('existing_lab',['-s','tests']),('public_comparison',['-s','public_comparison','-p','test_*.py'])]:
    command=[sys.executable,'-m','unittest','discover',*args,'-v']
    result=subprocess.run(command,cwd=LAB,capture_output=True,text=True)
    output=result.stdout+result.stderr
    logs.append(name+'\n'+output)
    count=re.search(r'Ran (\d+) tests?',output)
    results.append(dict(suite=name,exit_code=result.returncode,tests=int(count.group(1)) if count else None))
    print(name,results[-1],flush=True)
out=HERE/'reports'
out.mkdir(exist_ok=True)
(out/'test_results.txt').write_text('\n\n'.join(logs),encoding='utf-8')
data=json.loads((out/'comparison.json').read_text())
raw=LAB/'data/raw/nilm_kettle_100_events.csv'
original=LAB.parent/'archive/NILM_ESP32_Codex_Starter/data/nilm_kettle_100_events.csv'
hashes=[hashlib.sha256(p.read_bytes()).hexdigest() for p in [raw,original]]
raw_ok=all(h==data['local_source_sha256'] for h in hashes)
record=dict(suites=results,raw_files_unchanged=raw_ok,local_raw_sha256=hashes[0],
            public_recordings_analyzed=len(data['sources']),
            public_quality_flagged_recordings=len(data['public_quality_flags']),
            extraction_failures=data['extraction_failures'],
            note='Software checks only; hardware calibration and feature parity remain unverified.')
(out/'verification.json').write_text(json.dumps(record,indent=2),encoding='utf-8')
sys.exit(0 if raw_ok and all(r['exit_code']==0 and r['tests'] for r in results) else 1)
