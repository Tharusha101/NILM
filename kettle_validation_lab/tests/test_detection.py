import csv
import math
import tempfile
import unittest
from pathlib import Path

from lab.detection import DetectorConfig, EventDetector, detect, read_windows


def run_levels(levels, config=None):
    return detect(((i * 0.02, value) for i, value in enumerate(levels)), config)


class DetectionTests(unittest.TestCase):
    def test_on_off_no_duplicates(self):
        result = run_levels([0.02] * 20 + [4.5] * 100 + [0.02] * 30)
        self.assertEqual([event["type"] for event in result["events"]], ["ON", "OFF"])
        first = result["events"][0]
        self.assertAlmostEqual(first["delta_rms"], 4.48)
        self.assertAlmostEqual(first["confirmed_timestamp_s"] - first["first_changed_window_end_s"], 0.04)

    def test_stable_background_noise(self):
        self.assertEqual(run_levels([2.0 + 0.03 * math.sin(i) for i in range(1000)])["event_count"], 0)

    def test_brief_spike_rejected(self):
        self.assertEqual(run_levels([0.02] * 20 + [4.5] * 2 + [0.02] * 20)["event_count"], 0)

    def test_opposite_directions_do_not_accumulate(self):
        self.assertEqual(run_levels([2.0] * 20 + [3.0, 1.0] * 10 + [2.0] * 20)["event_count"], 0)

    def test_interrupted_persistence(self):
        self.assertEqual(run_levels([0.0] * 20 + [1.0, 1.0, 0.3] * 10)["event_count"], 0)

    def test_starts_with_load_on(self):
        self.assertEqual([e["type"] for e in run_levels([4.5] * 20 + [0.02] * 20)["events"]], ["OFF"])

    def test_lockout_then_persistent_transition(self):
        result = run_levels([0.0] * 5 + [4.5] * 3 + [0.0] * 10)
        self.assertEqual(result["event_count"], 2)
        self.assertAlmostEqual(result["events"][1]["confirmed_timestamp_s"], 0.24)

    def test_invalid_rms_and_time(self):
        for time, value in [(0, -1), (float("nan"), 1), (0, float("inf"))]:
            with self.subTest(time=time, value=value), self.assertRaises(ValueError):
                EventDetector().push(time, value)
        detector = EventDetector()
        detector.push(1, 0)
        with self.assertRaises(ValueError):
            detector.push(1, 0)

    def test_bad_configuration(self):
        for kwargs in [{"trigger_a": 0.1}, {"persistence_windows": 0}, {"baseline_alpha": 0},
                       {"lockout_windows": -1}, {"trigger_a": float("nan")}, {"warmup_windows": 1.5}]:
            with self.subTest(kwargs=kwargs), self.assertRaises(ValueError):
                DetectorConfig(**kwargs)

    def test_short_capture(self):
        with self.assertRaises(ValueError):
            run_levels([0] * 4)


class CaptureTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name) / "capture.csv"

    def write(self, headers, rows):
        with self.path.open("w", newline="", encoding="utf-8") as stream:
            writer = csv.writer(stream)
            writer.writerow(headers)
            writer.writerows(rows)

    def test_sine_rms(self):
        self.write(["timestamp_s", "current_a"], [(i / 4000, math.sqrt(2) * 4.5 * math.sin(2 * math.pi * 50 * i / 4000)) for i in range(160)])
        windows = list(read_windows(self.path, "samples"))
        self.assertEqual(len(windows), 2)
        for _, rms in windows:
            self.assertAlmostEqual(rms, 4.5)

    def test_end_to_end_sample_detection(self):
        rows = []
        for i in range(80 * 60):
            level = 4.5 if 20 <= i // 80 < 40 else 0.02
            rows.append((i / 4000, math.sqrt(2) * level * math.sin(2 * math.pi * 50 * i / 4000)))
        self.write(["timestamp_s", "current_a"], rows)
        result = detect(read_windows(self.path, "samples"))
        self.assertEqual([e["type"] for e in result["events"]], ["ON", "OFF"])

    def test_rms_input(self):
        self.write(["timestamp_s", "rms_a"], [(i * 0.02, 1) for i in range(10)])
        self.assertEqual(detect(read_windows(self.path))["event_count"], 0)

    def test_reject_event_summary(self):
        self.write(["global_event", "type", "before_rms"], [(1, "ON", 0)])
        with self.assertRaises(ValueError):
            list(read_windows(self.path))

    def test_bad_streams(self):
        for rows in [[], [(0, 1), (0, 2)], [(0, 1), (0.05, 2)], [(0, "nan")], [(0, -1)], [(0, 1, 2)], [(0,)]]:
            with self.subTest(rows=rows):
                self.write(["timestamp_s", "rms_a"], rows)
                with self.assertRaises(ValueError):
                    list(read_windows(self.path))

    def test_partial_sample_window(self):
        self.write(["timestamp_s", "current_a"], [(i / 4000, 1) for i in range(81)])
        with self.assertRaisesRegex(ValueError, "Incomplete"):
            list(read_windows(self.path, "samples"))

    def test_sample_timing_gap(self):
        self.write(["timestamp_s", "current_a"], [(0, 0), (0.001, 0)])
        with self.assertRaisesRegex(ValueError, "Timing"):
            list(read_windows(self.path, "samples"))


if __name__ == "__main__":
    unittest.main()
