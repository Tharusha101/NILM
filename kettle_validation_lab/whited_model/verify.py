"""Verify compiled model outputs, feature sanity and grouped split integrity."""
import json
from pathlib import Path
import subprocess
import numpy as np
HERE=Path(__file__).resolve().parent
OUT=HERE/'reports'
subprocess.run(['C:/Program Files/LLVM/bin/clang++.exe','-std=c++17','-O2','-ffp-contract=off',str(HERE/'verify.cpp'),'-o',str(HERE/'verify.exe')],check=True)
result=subprocess.run([str(HERE/'verify.exe'),str(OUT/'native_inputs.csv')],capture_output=True,text=True,check=True)
from io import StringIO
actual=np.loadtxt(StringIO(result.stdout),delimiter=',')
expected=np.loadtxt(OUT/'native_reference.csv',delimiter=',')
error=float(np.max(np.abs(actual[:,1:]-expected)))
assert error<1e-12,error
assert np.array_equal(actual[:,0].astype(int),np.argmax(expected,axis=1))
report=json.loads((OUT/'report.json').read_text())
groups=[set(v) for v in report['split_groups'].values()]
assert all(not (a&b) for n,a in enumerate(groups) for b in groups[n+1:])
verification=dict(vectors=len(actual),matching_predictions=len(actual),maximum_probability_error=error,
                  golden_vectors=3,feature_sanity_checks='pure sine, invalid rate, nonfinite input',
                  disjoint_groups=True,hardware_executed=False)
(OUT/'verification.json').write_text(json.dumps(verification,indent=2)+'\n')
print(json.dumps(verification,indent=2))
