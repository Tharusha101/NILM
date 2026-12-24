"""Feed recorded feature rows into the actual ESP32 C++ model on a desktop.

Standard-library Python only. Run from the extracted offline test package.
"""
import argparse
import csv
import hashlib
import json
import math
from pathlib import Path
import shutil
import subprocess
import sys

HERE=Path(__file__).resolve().parent
FIELDS=['steady_rms_a','steady_peak_a','crest_factor','h1_peak_a','h3_ratio','h5_ratio','h7_ratio','thd_h3_h5_h7']

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--input',type=Path,default=HERE/'test_inputs.csv')
    parser.add_argument('--output',type=Path,default=HERE/'results')
    parser.add_argument('--rebuild',action='store_true')
    args=parser.parse_args()
    metadata=json.loads((HERE/'model_info.json').read_text())
    classes=metadata['classes']
    header=HERE/'whited_model.h'
    assert hashlib.sha256(header.read_bytes()).hexdigest()==metadata['header_sha256'],'Model header checksum mismatch'
    exe=HERE/('offline_predict.exe' if sys.platform=='win32' else 'offline_predict')
    if args.rebuild or not exe.exists():
        compiler=shutil.which('clang++') or shutil.which('g++')
        if not compiler and Path('C:/Program Files/LLVM/bin/clang++.exe').exists():compiler='C:/Program Files/LLVM/bin/clang++.exe'
        if not compiler:raise SystemExit('Install a C++ compiler or use the supplied Windows executable.')
        subprocess.run([compiler,'-std=c++17','-O2',str(HERE/'offline_predict.cpp'),'-o',str(exe)],check=True)
    if sys.platform=='win32' and not args.rebuild and metadata.get('windows_executable_sha256'):
        assert hashlib.sha256(exe.read_bytes()).hexdigest()==metadata['windows_executable_sha256'],'Executable checksum mismatch'
    with args.input.open(newline='',encoding='utf-8-sig') as stream:
        reader=csv.DictReader(stream)
        missing=set(FIELDS)-set(reader.fieldnames or [])
        if missing:raise SystemExit('Missing feature columns: '+', '.join(sorted(missing)))
        rows=list(reader)
    if not rows:raise SystemExit('No input rows')
    valid=[];reasons={}
    for n,row in enumerate(rows):
        try:
            values=[float(row[f]) for f in FIELDS]
            if not all(math.isfinite(v) and abs(v)<=3.4028234e38 for v in values):raise ValueError()
        except (ValueError,TypeError):reasons[n]='invalid_features';continue
        if row.get('type','ON').strip().upper()!='ON':reasons[n]='off_event_not_trained';continue
        if row.get('status','usable')!='usable':reasons[n]='excluded_measurement';continue
        if row.get('capture_valid','1')!='1':reasons[n]='invalid_measurement';continue
        try:
            if float(row.get('before_rms_a') or 0)>.1:reasons[n]='background_load';continue
        except ValueError:reasons[n]='invalid_measurement';continue
        valid.append((n,values))
    data=''.join(','.join(format(v,'.9g') for v in x)+'\n' for _,x in valid)
    run=subprocess.run([str(exe)],input=data,capture_output=True,text=True,check=True)
    predictions=list(csv.reader(run.stdout.splitlines()))
    assert len(predictions)==len(valid)
    by_index={n:p for (n,_),p in zip(valid,predictions)}
    output=[];confusion={c:{p:0 for p in classes+['unknown']} for c in classes}
    for n,row in enumerate(rows):
        actual=row.get('actual') or row.get('label') or row.get('appliance','')
        candidate='';score='';margin='';label='unknown';reason=reasons.get(n,'')
        if n in by_index:
            values=by_index[n];best=int(values[0]);scores=list(map(float,values[1:]))
            if best<0:reason='invalid_features'
            else:
                assert len(scores)==len(classes)
                candidate=classes[best];score=scores[best]
                second=max(v for c,v in enumerate(scores) if c!=best);margin=score-second
                reason='accepted_experimental' if score>=.6 and margin>=.1 else 'low_score'
                if reason=='accepted_experimental':label=candidate
        if actual in confusion:confusion[actual][label]+=1
        output.append(dict(source_file=row.get('source_file',f'row_{n+1}'),actual=actual,
                           candidate=candidate,label=label,score=score,margin=margin,reason=reason,
                           candidate_correct=(candidate==actual) if actual in classes else '',
                           accepted_correct=(label==actual) if actual in classes else ''))
    known=[r for r in output if r['actual'] in classes]
    accepted=[r for r in known if r['label']!='unknown']
    correct=sum(r['candidate_correct'] for r in known)
    accepted_correct=sum(r['accepted_correct'] for r in accepted)
    summary=dict(model_id=metadata['model_id'],rows=len(rows),labelled_supported_rows=len(known),
                 raw_top_class_correct=correct,raw_top_class_accuracy=correct/len(known) if known else None,
                 accepted=len(accepted),accepted_correct=accepted_correct,accepted_wrong=len(accepted)-accepted_correct,
                 unknown=len(known)-len(accepted),accepted_accuracy=accepted_correct/len(accepted) if accepted else None,
                 coverage=len(accepted)/len(known) if known else None,confusion_including_unknown=confusion,
                 input_sha256=hashlib.sha256(args.input.read_bytes()).hexdigest(),
                 official_holdout_replay=hashlib.sha256(args.input.read_bytes()).hexdigest()==metadata['test_inputs_sha256'],
                 scope='Recorded feature replay through actual C++ model; no ADC, detector, hardware or new independent evaluation')
    args.output.mkdir(parents=True,exist_ok=True)
    with (args.output/'predictions.csv').open('w',newline='') as stream:
        writer=csv.DictWriter(stream,fieldnames=list(output[0]));writer.writeheader();writer.writerows(output)
    (args.output/'summary.json').write_text(json.dumps(summary,indent=2)+'\n')
    print(f"Input rows: {len(rows)}; labelled supported rows: {len(known)}")
    print(f"Top-class correct: {correct}/{len(known)}")
    print(f"Accepted: {len(accepted)}; correct: {accepted_correct}; wrong: {len(accepted)-accepted_correct}; unknown: {len(known)-len(accepted)}")
    print('\nAppliance          Total  Top-correct  Accepted-correct  Unknown')
    for c in classes:
        subset=[r for r in known if r['actual']==c]
        print(f"{c:18s} {len(subset):5d} {sum(r['candidate_correct'] for r in subset):12d} {sum(r['accepted_correct'] for r in subset):17d} {sum(r['label']=='unknown' for r in subset):8d}")
    print('\nResults:',args.output)
    if summary['official_holdout_replay']:print('Replayed the existing 80-row holdout; this is not a new independent accuracy test.')

if __name__=='__main__':main()
