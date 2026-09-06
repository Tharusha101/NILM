import csv
import hashlib
import tempfile
import unittest
from pathlib import Path

from lab.validation import EXPECTED_SHA256, HEADERS, validate
from run_lab import save_report

RAW = Path(__file__).resolve().parents[1] / "data/raw/nilm_kettle_100_events.csv"


class ValidationTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name) / "fixture.csv"
        with RAW.open(newline="", encoding="utf-8") as stream:
            self.rows = list(csv.DictReader(stream))

    def check_mutation(self, code, change=None, headers=None):
        rows = [row.copy() for row in self.rows]
        if change:
            change(rows)
        with self.path.open("w", newline="", encoding="utf-8") as stream:
            writer = csv.DictWriter(stream, fieldnames=headers or HEADERS, extrasaction="ignore")
            writer.writeheader()
            writer.writerows(rows)
        report = validate(self.path, expected_sha256=None)
        self.assertIn(code, {error["code"] for error in report["errors"]}, report)

    def test_original_and_immutability(self):
        before = RAW.read_bytes()
        report = validate(RAW)
        self.assertEqual(report["status"], "pass_with_review_flags")
        self.assertEqual(report["errors"], [])
        self.assertEqual([r["global_event"] for r in report["review_candidates"]], [6, 22, 26, 36])
        self.assertEqual(report["summary"]["rows"], 100)
        self.assertEqual(report["summary"]["columns"], 19)
        self.assertEqual(hashlib.sha256(before).hexdigest(), EXPECTED_SHA256)
        self.assertEqual(RAW.read_bytes(), before)

    def test_headers(self):
        for headers in [HEADERS[:-1], list(reversed(HEADERS)), HEADERS[:-1] + [HEADERS[0]]]:
            with self.subTest(headers=headers):
                self.check_mutation("headers", headers=headers)

    def test_invalid_numbers(self):
        for value in ["oops", "nan", "inf", "-inf"]:
            with self.subTest(value=value):
                self.check_mutation("numeric", lambda rows: rows[0].update(h1=value))

    def test_huge_finite_harmonics_fail_without_crashing(self):
        self.check_mutation("thd_consistency", lambda rows: rows[0].update(h3_ratio="1e308"))

    def test_null(self):
        self.check_mutation("null", lambda rows: rows[0].update(h1=""))

    def test_integer_ids(self):
        self.check_mutation("numeric", lambda rows: rows[0].update(event="1.5"))

    def test_duplicate_global_id(self):
        self.check_mutation("duplicate_id", lambda rows: rows[1].update(global_event="1"))

    def test_duplicate_session_event(self):
        self.check_mutation("duplicate_id", lambda rows: rows[1].update(event="1"))

    def test_id_coverage(self):
        self.check_mutation("global_ids", lambda rows: rows[0].update(global_event="101"))
        self.check_mutation("session_event_ids", lambda rows: rows[0].update(event="21"))

    def test_wrong_event_type(self):
        self.check_mutation("event_type", lambda rows: rows[0].update(type="START"))

    def test_delta(self):
        self.check_mutation("delta_consistency", lambda rows: rows[0].update(delta_rms="1"))

    def test_direction(self):
        self.check_mutation("direction", lambda rows: rows[0].update(type="OFF"))
        self.check_mutation("direction", lambda rows: rows[1].update(type="ON"))
        self.check_mutation("direction", lambda rows: rows[0].update(delta_rms="0"))

    def test_session_mapping(self):
        self.check_mutation("session_mapping", lambda rows: rows[0].update(test_condition="unexpected"))

    def test_counts(self):
        self.check_mutation("row_count", lambda rows: rows.pop())
        self.check_mutation("session_counts", lambda rows: rows[0].update(session="2"))
        self.check_mutation("direction_counts", lambda rows: rows[0].update(type="OFF"))
        self.check_mutation("session_directions", lambda rows: rows[0].update(type="OFF"))

    def test_negative_features(self):
        for field in ["h3_ratio", "h5_ratio", "h7_ratio", "thd", "before_rms"]:
            with self.subTest(field=field):
                self.check_mutation("nonnegative", lambda rows: rows[0].update({field: "-1"}))

    def test_derived_values(self):
        for code, field in [("startup_consistency", "startup_ratio"), ("thd_consistency", "thd"), ("crest_consistency", "crest_factor")]:
            with self.subTest(field=field):
                self.check_mutation(code, lambda rows: rows[0].update({field: "99"}))

    def test_off_startup(self):
        self.check_mutation("off_startup", lambda rows: rows[1].update(startup_peak="1"))

    def test_appliance(self):
        self.check_mutation("appliance", lambda rows: rows[0].update(appliance="fan"))

    def test_checksum(self):
        self.path.write_bytes(RAW.read_bytes() + b"\n")
        self.assertIn("checksum", {e["code"] for e in validate(self.path)["errors"]})

    def test_row_width(self):
        self.path.write_text(",".join(HEADERS) + "\n1,2\n", encoding="utf-8")
        self.assertIn("row_width", {e["code"] for e in validate(self.path)["errors"]})

    def test_missing_file(self):
        self.assertEqual(validate(self.path)["errors"][0]["code"], "file")

    def test_raw_and_input_output_protection(self):
        with self.assertRaises(ValueError):
            save_report(RAW, {})
        with self.assertRaises(ValueError):
            save_report(self.path, {}, [self.path])


if __name__ == "__main__":
    unittest.main()
