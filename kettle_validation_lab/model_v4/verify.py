"""Copy the exported v4 headers into the firmware, then check C++ against the Python reference."""
import json,shutil,subprocess
from pathlib import Path
import numpy as np
from native import build
HERE=Path(__file__).resolve().parent;FW=HERE.parents[1]/'firmware/nilm_monitor/NILM_Monitor'
shutil.copyfile(HERE/'feature_v4.h',FW/'feature_v4.h');shutil.copyfile(HERE/'reports/model_v4.h',FW/'model_v4.h')
p=subprocess.run([str(build('parity')),str(HERE/'cache/parity_inputs.bin')],capture_output=True,text=True)
print(p.stderr.strip())
a=np.array([list(map(float,l.split(','))) for l in p.stdout.splitlines()]);r=np.loadtxt(HERE/'cache/parity_reference.csv',delimiter=',')
res=dict(self_test=p.returncode==0,vectors=len(a),max_abs_score_diff=float(np.abs(a-r).max()),argmax_mismatches=int((a.argmax(1)!=r.argmax(1)).sum()))
print(res);(HERE/'reports/verification.json').write_text(json.dumps(res,indent=2))
