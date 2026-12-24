"""Compile and compare actual exported C++ inference against the saved pipeline."""
import json
from pathlib import Path
import subprocess
import numpy as np

ROOT=Path(__file__).resolve().parents[2]
project=ROOT/'archive/firmware/c3_model_test'
compiler=Path('C:/Program Files/LLVM/bin/clang++.exe')
build=subprocess.run([str(compiler),'-std=c++17','-O2','tests/model_parity.cpp','-o','model_parity.exe'],
                     cwd=project,capture_output=True,text=True)
if build.returncode: raise RuntimeError(build.stdout+build.stderr)
with (project/'parity_inputs.csv').open('r') as source, (project/'parity_actual.csv').open('w') as target:
    run=subprocess.run([str(project/'model_parity.exe')],cwd=project,stdin=source,stdout=target,stderr=subprocess.PIPE,text=True)
if run.returncode: raise RuntimeError(run.stderr)
actual=np.loadtxt(project/'parity_actual.csv',delimiter=',')
expected=np.load(project/'parity_reference.npy')
maximum=float(np.max(np.abs(actual[:,1:]-expected)))
matches=int(np.count_nonzero(actual[:,0].astype(int)==np.argmax(expected,axis=1)))
assert maximum<1e-12,(maximum,matches)
assert matches==len(expected),(matches,len(expected))
report={'vectors':len(expected),'matching_predictions':matches,'maximum_probability_absolute_error':maximum,
        'quality_gate_and_invalid_input_assertions':6,
        'boot_golden_vectors':3,
        'scope':'Native C++ model export parity; not local classification accuracy or executed MCU inference.'}
(project/'MODEL_PARITY.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
print(json.dumps(report,indent=2))
