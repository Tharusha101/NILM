"""Stream the pinned WHITED kettle subset to CSV without resampling.

Twenty million samples exceed worksheet capacity, so use streaming CSV rather
than constructing an Excel workbook. Requires public_comparison requirements.
"""
import argparse
import csv
import hashlib
import json
from pathlib import Path
import shutil
import sys
import zipfile

import numpy as np
import soundfile as sf

ROOT = Path(__file__).resolve().parents[2]
COMPARISON = ROOT / 'kettle_validation_lab/public_comparison'
sys.path.insert(0, str(COMPARISON))
from features import FACTORS, NAME


def sha(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source', type=Path, default=ROOT.parent/'datasets/WHITED/mirror')
    parser.add_argument('--output', type=Path, default=ROOT.parent/'datasets/WHITED/csv_export')
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    manifest = json.loads((COMPARISON/'source_manifest.json').read_text())
    summary = COMPARISON/'reports/whited_features.csv'
    with summary.open(newline='') as stream:
        summaries = {row['source_file']: row for row in csv.DictReader(stream)}
    # Verify every source before authoring any data files.
    for entry in manifest['files']:
        path = args.source/entry['file']
        assert path.stat().st_size == entry['size'] and sha(path) == entry['sha256'], path
        info = sf.info(path)
        assert (info.samplerate, info.channels, info.subtype) == (44100, 2, 'PCM_16'), path
        assert summaries[path.name]['sha256'] == entry['sha256'], path

    waveform = args.output/'whited_kettle_waveforms.csv'
    records = []
    total = 0
    with waveform.open('w', encoding='utf-8', newline='') as output:
        writer = csv.writer(output, lineterminator='\n')
        writer.writerow(['recording_id', 'sample_index', 'time_s',
                         'channel0_pcm16', 'channel1_pcm16', 'voltage_v', 'current_a'])
        for recording_id, entry in enumerate(manifest['files'], 1):
            path = args.source/entry['file']
            raw, fs = sf.read(path, dtype='int16', always_2d=True)
            match = NAME.fullmatch(path.stem)
            assert match is not None
            vfactor, ifactor = FACTORS[match.group(3)]
            # Exact decoded PCM is retained. Physical values use the existing
            # analysis's inferred channel order and kit-specific scale factors.
            v = raw[:, 0].astype(np.float64)/32768*vfactor
            i = raw[:, 1].astype(np.float64)/32768*ifactor
            writer.writerows((recording_id, n, format(n/fs, '.12f'), int(row[0]), int(row[1]),
                              format(v[n], '.12g'), format(i[n], '.12g'))
                             for n, row in enumerate(raw))
            records.append(dict(recording_id=recording_id, source_file=path.name,
                                source_sha256=entry['sha256'], source_url=entry['source_url'],
                                samples=len(raw), sample_rate_hz=fs, duration_s=len(raw)/fs,
                                voltage_scale=vfactor, current_scale=ifactor,
                                quality_flags=summaries[path.name]['quality_flags']))
            total += len(raw)
            if recording_id % 10 == 0 or recording_id == len(manifest['files']):
                print(f'Exported {recording_id}/{len(manifest["files"])} recordings', flush=True)
    index = args.output/'whited_kettle_recordings.csv'
    with index.open('w', encoding='utf-8', newline='') as output:
        writer = csv.DictWriter(output, fieldnames=list(records[0]), lineterminator='\n')
        writer.writeheader()
        writer.writerows(records)
    shutil.copyfile(summary, args.output/'whited_kettle_features.csv')
    shutil.copyfile(COMPARISON/'source_manifest.json', args.output/'source_manifest.json')

    # Independently re-read all exported rows: verify record boundaries, exact
    # raw PCM samples, timestamps and physical scaling against the FLACs.
    with waveform.open(newline='') as stream:
        reader = csv.reader(stream)
        next(reader)
        for record in records:
            raw, fs = sf.read(args.source/record['source_file'], dtype='int16', always_2d=True)
            count = len(raw)
            rows = np.array([next(reader) for _ in range(count)], dtype=np.float64)
            assert np.all(rows[:, 0] == record['recording_id'])
            assert np.array_equal(rows[:, 1], np.arange(count))
            assert np.array_equal(rows[:, 3:5], raw)
            assert np.max(np.abs(rows[:, 2]-np.arange(count)/fs)) <= 5.1e-13
            for col, channel, scale in [(5, 0, record['voltage_scale']), (6, 1, record['current_scale'])]:
                assert np.allclose(rows[:, col], raw[:, channel]/32768*scale, rtol=6e-12, atol=1e-12)
        assert next(reader, None) is None
    print('Verified every exported row against source recordings', flush=True)
    report = dict(recordings=len(records), waveform_rows=total, sample_rate_hz=44100,
                  original_pcm_preserved=True, resampled=False,
                  all_rows_verified_against_sources=True,
                  waveform_sha256=sha(waveform), waveform_bytes=waveform.stat().st_size,
                  channel_assignment='Inferred channel 0 voltage, channel 1 current; source README differs',
                  mirror_revision=manifest['mirror_revision'])
    (args.output/'verification.json').write_text(json.dumps(report, indent=2)+'\n')
    (args.output/'README.md').write_text('''# WHITED kettle CSV export

All 89 pinned kettle recordings; 20,016,990 waveform rows at the original
44,100 samples/s. No filtering, resampling, DC removal or row exclusions.

- whited_kettle_waveforms.csv: one row per original stereo sample.
- whited_kettle_recordings.csv: join recording_id to source filename, hash,
  download URL, sample count, scale factors and existing analysis quality flags.
- whited_kettle_features.csv: existing 89-row derived comparison summary.
  This is not raw waveform data or the ESP32 event CSV schema. It uses 4 kHz
  resampling and medians of five 200 ms windows in seconds 1-2. Harmonic ratios
  are fractions: 0.022 means 2.2%; THD includes H3/H5/H7 only.

sample_index starts at 0 and time_s = sample_index / 44100 independently for
each recording. Recordings are separate captures, not one continuous signal.
These times are relative sample times, not wall-clock timestamps.

channel0_pcm16 and channel1_pcm16 preserve exact signed 16-bit decoded FLAC
values. Normalized channel amplitude = PCM / 32768. voltage_v and current_a
multiply these by the kit factors in the recording index. Physical values are
written to 12 significant digits; exact PCM and factors permit reconstruction.
time_s is rounded to 12 decimal places; sample_index preserves exact timing.

Channel 0 as voltage and channel 1 as current follows the project's earlier
waveform/baseline inference. The mirror README lists the opposite order.
Do not treat inferred channel identity or supplied factors as independently
verified hardware calibration. Both raw channels and quality flags are kept.

The combined waveform CSV exceeds Excel's worksheet row capacity. Read it
in chunks with Python or filter by recording_id; the feature summary and
recording index can be opened directly in Excel. For pandas, specify
chunksize=200000 when calling read_csv on the waveform file.

Every original file was SHA-256 verified against source_manifest.json.
Every exported row was read back and checked against decoded source PCM,
recording boundaries, sample indexes, timestamps and physical scaling.
See verification.json. Source files and analysis were not modified.
''', encoding='utf-8')
    archive = args.output/'WHITED_kettle_CSV.zip'
    with zipfile.ZipFile(archive, 'w', zipfile.ZIP_DEFLATED, compresslevel=6, allowZip64=True) as output:
        for path in [waveform, index, args.output/'whited_kettle_features.csv',
                     args.output/'source_manifest.json', args.output/'verification.json', args.output/'README.md']:
            output.write(path, path.name)
    with zipfile.ZipFile(archive) as check:
        assert check.testzip() is None
    print(json.dumps(report, indent=2), flush=True)
    print(f'ZIP: {archive} ({archive.stat().st_size} bytes)', flush=True)


if __name__ == '__main__':
    main()
