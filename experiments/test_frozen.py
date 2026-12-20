import tempfile
import unittest
import zipfile
from pathlib import Path

from experiments import frozen as f


class FrozenTests(unittest.TestCase):
    def test_artifact_identities(self):
        with zipfile.ZipFile(f.ML/"reports/model_v4.zip") as z:
            f.check_digest(z.read("model.pkl"), f.PKL_SHA, "model")
        f.check_digest((f.FW/"model_v4.h").read_bytes(), f.HEADER_SHA, "model header")
        self.assertEqual((f.FW/"feature_v4.h").read_text(), (f.ML/"feature_v4.h").read_text())

    def test_ambiguous_boot_refused(self):
        source = f.ML/"reports/features_v4.csv"
        labels = f.ROOT/"data/local/labels.csv"
        self.assertEqual(len(f.subset(source, labels)), 26)
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder)/"labels.csv"
            path.write_text(labels.read_text()+labels.read_text().splitlines()[1].replace(",4,",",8,")+"\n")
            with self.assertRaisesRegex(ValueError,"ambiguous"):
                f.subset(source, path)
