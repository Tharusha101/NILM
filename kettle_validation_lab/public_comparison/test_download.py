import hashlib
import json
from pathlib import Path
import tempfile
import unittest

from download_sources import download

class DownloadTests(unittest.TestCase):
    def test_download_hash_receipt_and_corruption(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            source=root/'source.bin'
            source.write_bytes(b'known source fixture')
            dest=root/'destination'
            dest.mkdir()
            item=dict(file='test.flac',size=source.stat().st_size,
                      sha256=hashlib.sha256(source.read_bytes()).hexdigest(),source_url=source.as_uri())
            download(item,dest)
            receipt=json.loads((dest/'test.flac.download.json').read_text())
            self.assertEqual(receipt['sha256'],item['sha256'])
            download(item,dest) # Existing verified file is reusable.
            (dest/'test.flac').write_bytes(b'corrupt')
            with self.assertRaises(ValueError):download(item,dest)
            self.assertEqual((dest/'test.flac').read_bytes(),b'corrupt')

    def test_reject_path_escape(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(ValueError):
                download(dict(file='../escape.flac'),Path(tmp))
