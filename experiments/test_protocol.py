import hashlib
import tempfile
import unittest
from pathlib import Path

from experiments.protocol import Event, score, verify, energy_error


class ProtocolTests(unittest.TestCase):
    def test_match_once_and_respect_direction(self):
        r = score([Event(1, "ON"), Event(2, "OFF")],
                  [Event(.98, "ON"), Event(1.01, "ON", 2.1), Event(2, "ON")], 3600, .05)
        self.assertEqual((r["tp"], r["fp"], r["fn"]), (1, 2, 1))
        self.assertAlmostEqual(r["p95_delivery_s"], 1.1)
        self.assertEqual(r["false_per_hour"], 2)

    def test_maximum_cardinality_before_time(self):
        r = score([Event(1, "ON"), Event(1.1, "ON")],
                  [Event(.91, "ON"), Event(1.01, "ON")], 30, .1)
        self.assertEqual(r["tp"], 2)

    def test_no_event_and_bad_time(self):
        self.assertIsNone(score([], [], 60, .1)["recall"])
        for t in (-1, float("nan"), 60):
            with self.assertRaises(ValueError):
                score([Event(t,"ON")], [], 60, .1)

    def test_inclusive_millisecond_boundary(self):
        for t in (1., 1000., 7200.):
            result = score([Event(t,"ON")], [Event(t+.1,"ON")], 8000, .1)
            self.assertEqual(result["tp"], 1)
            result = score([Event(t,"ON")], [Event(t+.100001,"ON")], 8000, .1)
            self.assertEqual(result["tp"], 0)

    def test_no_circular_labels_or_digest_changes(self):
        with tempfile.TemporaryDirectory() as td:
            p = Path(td)
            (p/"truth.csv").write_text("timestamp_s,event_type,appliance,appliance_instance,label_source,reference_w\n1,ON,fan,f1,model,30\n")
            (p/"capture.csv").write_text("recorded bytes")
            hashes = {q.name:hashlib.sha256(q.read_bytes()).hexdigest() for q in p.iterdir()}
            meta = dict(version="nilm-trial-1", recorded_at="2026-12-18T12:00:00+05:30",
                        session="s", house="h", device="d", firmware="abc", calibration="v1",
                        reference_meter="ref", appliances={"f1":"Acme 23"}, duration_s=120,
                        fs_hz=4000, uncertainty_s=.02, tolerance_s=.1, sha256=hashes)
            with self.assertRaisesRegex(ValueError, "independent"):
                verify(p, meta)
            truth = p/"truth.csv"
            truth.write_text(truth.read_text().replace("model", "reference_meter"))
            with self.assertRaisesRegex(ValueError, "digest"):
                verify(p, meta)
            hashes["truth.csv"] = hashlib.sha256(truth.read_bytes()).hexdigest()
            self.assertEqual(len(verify(p, meta)), 1)

    def test_energy_cancellation(self):
        self.assertEqual(energy_error([1,3], [2,2]), dict(mae_wh=1, sae=0))
        self.assertIsNone(energy_error([0],[1])["sae"])
