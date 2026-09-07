"""Fetch only the 89 pinned kettle files needed to reproduce this report (~21 MB)."""
import argparse
import hashlib
import json
from pathlib import Path
import urllib.request

HERE = Path(__file__).resolve().parent

def download(item, dest):
    if Path(item['file']).name != item['file']:
        raise ValueError('Manifest must contain plain filenames')
    path = dest/item['file']
    part = path.with_name(path.name+'.part')
    if not path.exists():
        with urllib.request.urlopen(item['source_url'], timeout=90) as response, part.open('wb') as target:
            while chunk := response.read(1024*1024):
                target.write(chunk)
        candidate = part
    else:
        candidate = path
    digest = hashlib.sha256(candidate.read_bytes()).hexdigest()
    if candidate.stat().st_size != item['size'] or digest != item['sha256']:
        raise ValueError(f'Integrity check failed for {path.name}; file retained for inspection')
    if candidate == part:
        part.rename(path)
    receipt = dict(status='complete',actual_size=item['size'],sha256=digest,
                   url=item['source_url'],verified_against='repository source_manifest.json')
    path.with_name(path.name+'.download.json').write_text(json.dumps(receipt,indent=2),encoding='utf-8')

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--destination',type=Path,required=True)
    args = parser.parse_args()
    args.destination.mkdir(parents=True,exist_ok=True)
    manifest = json.loads((HERE/'source_manifest.json').read_text())
    for index,item in enumerate(manifest['files'],1):
        download(item,args.destination)
        print(f'{index}/{len(manifest["files"])} verified: {item["file"]}',flush=True)

if __name__ == '__main__':
    main()
