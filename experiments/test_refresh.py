import unittest
from pathlib import Path

from experiments import refresh


def fake_root(tmp, files):
    for f in files:
        p = Path(tmp) / f
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text("x")
    return tmp


BASE = ["data/local/logs/a.log", "data/local/labels.csv", "data/local/sessions.csv", "tools/check_data.py",
        "ml/model_v4/reports/features_v4.csv", "ml/model_v4/reports/train_report.json"]


class Prerequisites(unittest.TestCase):
    def run_check(self, files, clang):
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            fake_root(d, files)
            exists = lambda p: Path(p).exists() if str(p) != refresh.CLANG else clang
            return {n: (s, a) for n, s, a in refresh.check_prerequisites(
                d, which=lambda _: None, exists=exists)}

    def test_exe_present(self):
        r = self.run_check(BASE + ["ml/model_v4/native_extract.exe"], clang=False)
        self.assertEqual(r["native_extract.exe"][0], "ok")
        self.assertEqual(r["public snippet cache (ml/model_v4/snippets/*.npz)"][0], "optional")

    def test_exe_missing_but_buildable(self):
        r = self.run_check(BASE, clang=True)
        self.assertEqual(r["native_extract.exe"][0], "buildable")
        self.assertIn("-ffp-contract=off", r["native_extract.exe"][1])

    def test_exe_missing_no_clang_blocks_with_advice(self):
        r = self.run_check(BASE, clang=False)
        self.assertEqual(r["native_extract.exe"][0], "missing")
        self.assertIn("-ffp-contract=off", r["native_extract.exe"][1])

    def test_missing_logs_and_table_block(self):
        r = self.run_check(["data/local/labels.csv"], clang=False)
        self.assertEqual(r["board logs (data/local/logs/*.log)"][0], "missing")
        self.assertEqual(r["existing feature table (public rows)"][0], "missing")
        self.assertGreaterEqual(len(refresh.blocking([(n, s, a) for n, (s, a) in r.items()])), 2)

    def test_real_repo_has_no_blockers_without_extractor_check(self):
        self.assertEqual(refresh.blocking(refresh.check_prerequisites(need_extractor=False)), [])


class Merge(unittest.TestCase):
    def row(self, src, label="Heater", variant="clean"):
        return dict(dataset="LOCAL", source=src, label=label, mode="kettle", group="g_" + src, variant=variant,
                    reason="")

    def test_reuse_unchanged_extract_new_and_relabelled(self):
        old = [self.row("LOCAL/a#1", variant=v) for v in ("clean", "gain")] + \
              [self.row("LOCAL/a#2", label="Fan"), dict(dataset="WHITED", source="w", label="x", mode="", group="w")]
        meta = lambda s, l: dict(source=s, label=l, mode="kettle", group="g_" + s)
        snips = [(0, meta("LOCAL/a#1", "Heater")), (0, meta("LOCAL/a#2", "Heater")), (0, meta("LOCAL/a#3", "Heater"))]
        kept, new = refresh.merge_tables(old, snips)
        self.assertEqual(len(kept), 2)
        self.assertEqual([m["source"] for _, m in new], ["LOCAL/a#2", "LOCAL/a#3"])  # relabelled + new
        kept, new = refresh.merge_tables(old, snips, reuse=False)
        self.assertEqual((kept, len(new)), ([], 3))

    def test_event_seed_stable_and_distinct(self):
        self.assertEqual(refresh.event_seed("LOCAL/a#1"), refresh.event_seed("LOCAL/a#1"))
        self.assertNotEqual(refresh.event_seed("LOCAL/a#1"), refresh.event_seed("LOCAL/a#2"))

    def test_diff_counts(self):
        b = {"total": 1, "per_appliance": {"fan": 1}, "per_day": {"d1": 1}, "per_house": {"unknown": 1}}
        a = {"total": 3, "per_appliance": {"fan": 1, "kettle": 2}, "per_day": {"d1": 1, "d2": 2},
             "per_house": {"unknown": 3}}
        d = refresh.diff_counts(b, a)
        self.assertEqual(d["per_appliance"]["kettle"], [0, 2])
        self.assertEqual(d["total"], [1, 3])


class OnlyValidation(unittest.TestCase):
    def test_invalid_only_rejected_before_run_dir_created(self):
        import tempfile, contextlib, io
        with tempfile.TemporaryDirectory() as d:
            run = Path(d) / "run"
            with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
                refresh.main([str(run), "--only", "e1,zz"])
            self.assertFalse(run.exists())


if __name__ == "__main__":
    unittest.main()
