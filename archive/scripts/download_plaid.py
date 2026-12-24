"""Download the selected PLAID v2 CSV archives; verify publisher MD5 and ZIP CRC.

Raw data lives outside the Git checkout by default. Interrupted transfers remain
as .part files and can resume. Never execute downloaded acquisition scripts.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
from pathlib import Path
import time
import urllib.request
import zipfile

API = 'https://api.figshare.com/v2/articles/10084619/versions/2'
PINNED = {
    'submetered.zip': (708127302, '698ff4d11650aa162afdbf4b35fbc6fc'),
    'aggregated.zip': (1859771721, 'c2c6f3c855897a787416e4a11e369253'),
    'metadata_submetered.json': (786778, 'd9ff7b76fd5ea837f9694b360bb200d3'),
    'metadata_aggregated.json': (393388, '4874a53e3235fe03ff0177bd5e287f49'),
}


def fetch(item, destination):
    path = destination / item['name']
    part = path.with_name(path.name + '.part')
    size, expected_md5 = PINNED[item['name']]
    if (item['size'], item['computed_md5']) != (size, expected_md5):
        raise ValueError('Publisher metadata differs from pinned release')
    if not path.exists():
        for attempt in range(3):
            try:
                offset = part.stat().st_size if part.exists() else 0
                if offset == size:
                    break
                if offset > size:
                    raise ValueError('Partial file exceeds expected size')
                headers = {'User-Agent': 'NILM-student-data-download/1.0'}
                if offset:
                    headers['Range'] = f'bytes={offset}-'
                request = urllib.request.Request(item['download_url'], headers=headers)
                with urllib.request.urlopen(request, timeout=60) as response:
                    append = offset > 0 and response.status == 206
                    if append and not response.headers.get('Content-Range', '').startswith(f'bytes {offset}-'):
                        raise ValueError('Unexpected resumed byte range')
                    with part.open('ab' if append else 'wb') as output:
                        while chunk := response.read(1024 * 1024):
                            output.write(chunk)
                if part.stat().st_size != size:
                    raise IOError(f'Incomplete transfer: {part.stat().st_size}/{size}')
                break
            except Exception as exc:
                print(f'{path.name}: attempt {attempt+1}: {exc}', flush=True)
                if attempt == 2:
                    raise
                time.sleep(2)
        candidate = part
    else:
        candidate = path
    md5, sha = hashlib.md5(), hashlib.sha256()
    with candidate.open('rb') as stream:
        while chunk := stream.read(1024 * 1024):
            md5.update(chunk)
            sha.update(chunk)
    if candidate.stat().st_size != size or md5.hexdigest() != expected_md5:
        raise ValueError(f'Integrity failure: {candidate}; retained for inspection')
    members = None
    if path.suffix == '.zip':
        with zipfile.ZipFile(candidate) as archive:
            bad = archive.testzip()
            if bad:
                raise ValueError(f'ZIP CRC failure: {bad}')
            members = len(archive.infolist())
    else:
        json.loads(candidate.read_text(encoding='utf-8'))
    if candidate == part:
        part.rename(path)
    receipt = dict(status='complete', source_url=item['download_url'], article_api=API,
                   filename=path.name, actual_size=size, publisher_md5=expected_md5,
                   sha256=sha.hexdigest(), zip_crc_checked=members is not None,
                   zip_members=members, license='CC BY 4.0')
    path.with_name(path.name + '.download.json').write_text(json.dumps(receipt, indent=2)+'\n', encoding='utf-8')
    print(f'Verified {path.name}: {size:,} bytes', flush=True)
    return receipt


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--destination', type=Path,
                        default=Path(__file__).resolve().parents[3] / 'datasets/PLAID/v2')
    args = parser.parse_args()
    args.destination.mkdir(parents=True, exist_ok=True)
    with urllib.request.urlopen(API, timeout=60) as response:
        article = json.load(response)
    (args.destination / 'article_v2.json').write_text(json.dumps(article, indent=2)+'\n', encoding='utf-8')
    files = {item['name']: item for item in article['files']}
    # Small metadata first, then two independent archive transfers.
    receipts = [fetch(files[name], args.destination) for name in PINNED if name.endswith('.json')]
    with ThreadPoolExecutor(max_workers=2) as pool:
        receipts += list(pool.map(lambda name: fetch(files[name], args.destination),
                                  [name for name in PINNED if name.endswith('.zip')]))
    (args.destination / 'download_manifest.json').write_text(json.dumps(receipts, indent=2)+'\n', encoding='utf-8')


if __name__ == '__main__':
    main()
