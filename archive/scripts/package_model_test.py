"""Package a completed C3 build, source, model headers and verification evidence."""
import hashlib
import json
from pathlib import Path
import zipfile

ROOT = Path(__file__).resolve().parents[2]
PROJECT = ROOT / 'archive/firmware/c3_model_test'
SKETCH = PROJECT / 'NILM_C3_Model_Test'
sha = lambda path: hashlib.sha256(path.read_bytes()).hexdigest()
original = ROOT / 'archive/currentespcode/code'
assert sha(original) == 'dc924328e477e20ec930fff15e5cfd00dd037e7103909fedad0c6c123352633c'
acquisition = ROOT / 'archive/firmware/c3_validated/NILM_C3_Validated/NILM_C3_Validated.ino'
assert sha(acquisition) == '608082a72232eee9bb4cd006fd7ee51255446618863879a7da1a00fd24a99a13'
binary = PROJECT / 'NILM_C3_Model_Test_merged.bin'
report = {
    'date': '2026-09-09', 'board': 'ESP32-C3 SuperMini, 4 MB flash',
    'platform': 'espressif32@6.13.0', 'arduino_core': '2.0.17',
    'build_result': 'SUCCESS', 'app_partition_bytes': 3145728,
    'program_bytes': 1517906, 'static_ram_bytes': 185348,
    'merged_binary_flash_offset': '0x0', 'merged_binary_bytes': binary.stat().st_size,
    'merged_binary_sha256': sha(binary),
    'sketch_files_sha256': {p.name: sha(p) for p in sorted(SKETCH.iterdir()) if p.is_file()},
    'original_source_unchanged': True, 'acquisition_source_unchanged': True,
    'hardware_flashed': False, 'physical_accuracy_timing_calibration_verified': False,
    'native_model_parity': json.loads((PROJECT / 'MODEL_PARITY.json').read_text()),
}
(PROJECT / 'BUILD_VERIFICATION.json').write_text(json.dumps(report, indent=2)+'\n')
package = ROOT / 'NILM_C3_Model_Test_v0_1.zip'
with zipfile.ZipFile(package, 'w', zipfile.ZIP_DEFLATED, compresslevel=9) as archive:
    for path in sorted(SKETCH.iterdir()):
        if path.is_file(): archive.write(path, path.relative_to(PROJECT))
    for name in ['README.md', 'platformio.ini', 'MODEL_PARITY.json',
                 'BUILD_VERIFICATION.json', 'export_manifest.json', binary.name]:
        archive.write(PROJECT / name, name)
    archive.write(ROOT / 'archive/firmware/c3_validated/README.md', 'ACQUISITION_NOTES.md')
    archive.write(PROJECT / 'tests/model_parity.cpp', 'tests/model_parity.cpp')
with zipfile.ZipFile(package) as archive:
    assert archive.testzip() is None
    assert hashlib.sha256(archive.read(binary.name)).hexdigest() == sha(binary)
print(f'{package}: {package.stat().st_size} bytes; SHA256={sha(package)}')
