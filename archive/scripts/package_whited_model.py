"""Package the compiled logger source and the evaluated WHITED-only model."""
from pathlib import Path
import hashlib
import json
import zipfile
ROOT=Path(__file__).resolve().parents[2]
FW=ROOT/'archive/firmware/whited_logger_test'
REPORTS=ROOT/'kettle_validation_lab/whited_model/reports'
OUT=ROOT/'archive/outputs/whited_model_20260917'
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
model_report=json.loads((REPORTS/'report.json').read_text())
model_header=FW/'WHITED_Logger_Model/whited_model.h'
assert sha(model_header)==model_report['export']['header_sha256']
assert model_header.read_bytes()==(ROOT/'archive/firmware/whited_tinyml/WHITED_TinyML/whited_model.h').read_bytes()
binary=FW/'.pio/build/c3_whited_logger/firmware.bin'
verification=dict(build='SUCCESS',target='ESP32-C3 SuperMini (generic C3 DevKitM target, DIO, native USB)',
                  platform='espressif32@6.13.0',arduino_core='2.0.17',
                  program_bytes=341806,static_ram_bytes=26996,hardware_flashed=False,
                  application_binary_sha256=sha(binary),
                  source_sha256={p.name:sha(p) for p in (FW/'WHITED_Logger_Model').iterdir() if p.is_file()},
                  model_verification=json.loads((REPORTS/'verification.json').read_text()),
                  logger_feature_parity=json.loads((REPORTS/'logger_feature_parity.json').read_text()))
(FW/'BUILD_VERIFICATION.json').write_text(json.dumps(verification,indent=2)+'\n')
path=OUT/'WHITED_TinyML_Test.zip'
with zipfile.ZipFile(path,'w',zipfile.ZIP_DEFLATED,compresslevel=9) as archive:
    for p in (FW/'WHITED_Logger_Model').iterdir():
        if p.is_file():archive.write(p,p.relative_to(FW))
    for name in ['README.md','platformio.ini','BUILD_VERIFICATION.json']:archive.write(FW/name,name)
    for name in ['report.json','verification.json','logger_feature_parity.json','whited_model.zip',
                 'training_features.csv','whited_features.csv','predictions.csv','source_manifest.json']:
        archive.write(REPORTS/name,'reports/'+name)
    archive.write(ROOT/'kettle_validation_lab/whited_model/README.md','MODEL_DETAILS.md')
with zipfile.ZipFile(path) as archive:
    assert archive.testzip() is None
    assert archive.read('WHITED_Logger_Model/whited_model.h')==model_header.read_bytes()
print(path)
print('Bytes:',path.stat().st_size,'SHA256:',sha(path))
