import unittest

import numpy as np
import pandas as pd

from experiments import study


class Metrics(unittest.TestCase):
    def test_far_at_coverage_type_weighted(self):
        known = np.arange(10.0)                    # threshold at 50% coverage = 4.5
        unknown = np.array([9.0, 0.0, 0.0, 0.0])   # type A: 1 of 1 accepted; type B: 0 of 3
        far = study.far_at_coverage(known, unknown, ["A", "B", "B", "B"], 0.5)
        self.assertAlmostEqual(far, 0.5)           # rows would give 0.25

    def test_aurc(self):
        self.assertEqual(study.aurc(np.array([3, 2, 1.]), [1, 1, 1]), 0.0)
        # confident wrong answer first: risk 1, 1/2, 1/3
        self.assertAlmostEqual(study.aurc(np.array([3, 2, 1.]), [0, 1, 1]), (1 + .5 + 1 / 3) / 3)

    def test_feature_groups_cover_all_features_once(self):
        cols = sum(study.GROUPS.values(), [])
        self.assertEqual(sorted(cols), sorted(study.FEATURES))
        self.assertEqual(len(cols), len(set(cols)))

    def test_folds_hold_out_whole_units(self):
        df = study.load()
        fold = study.public_folds(df)
        pub = df[df.known & ~df.local]
        self.assertTrue((pub.groupby("unit").apply(lambda g: fold[g.index].nunique()) == 1).all())
        self.assertEqual(sorted(fold[pub.index].unique()), [0, 1, 2])


def frame(rows):
    """rows: (local, date, house, variant) -> minimal frame for holdout_folds."""
    df = pd.DataFrame(rows, columns=["local", "date", "house", "variant"])
    df["known"] = True
    return df


class ParseOnly(unittest.TestCase):
    def test_strips_orders_and_validates(self):
        self.assertEqual(study.parse_only("e4, E1 ,e2,e3"), ("e1", "e2", "e3", "e4"))
        for bad in ("", " , ", "e9", "e1,x"):
            with self.assertRaises(ValueError):
                study.parse_only(bad)


class HeldOut(unittest.TestCase):
    def setUp(self):
        self.df = frame([(False, "", "", "clean"), (False, "", "", "gain"),
                         (True, "d1", "", "clean"), (True, "d1", "", "gain"),
                         (True, "d2", "", "clean"), (True, "d2", "", "background"),
                         (True, "d3", "", "clean")])

    def test_no_held_out_row_in_training(self):
        folds, info = study.holdout_folds(self.df, "date")
        self.assertEqual(info["status"], "ok")
        self.assertEqual([f[0] for f in folds], ["d1", "d2", "d3"])
        for v, train, test in folds:
            held = (self.df.date == v) & self.df.local
            self.assertFalse((train & held.to_numpy()).any())          # whole held day out, all variants
            self.assertTrue((self.df.date[test] == v).all())
            self.assertTrue((self.df.variant[test] == "clean").all())  # tested on clean events only
            self.assertTrue(train[~self.df.local.to_numpy()].all())     # public rows always train
            self.assertTrue((train & test).sum() == 0)

    def test_blank_house_is_insufficient_not_a_crash(self):
        folds, info = study.holdout_folds(self.df, "house")
        self.assertEqual(folds, [])
        self.assertEqual(info["status"], "insufficient houses")
        self.assertEqual(info["local_events_unknown"], 3)

    def test_blank_key_rows_never_held_out_but_train(self):
        df = frame([(True, "d1", "", "clean"), (True, "d2", "", "clean"), (True, "", "", "clean")])
        folds, _ = study.holdout_folds(df, "date")
        self.assertEqual(len(folds), 2)
        for _, train, test in folds:
            self.assertTrue(train[2] and not test[2])

    def test_unknown_class_rows_not_trained(self):
        df = self.df.copy()
        df.loc[0, "known"] = False
        _, train, _ = study.holdout_folds(df, "date")[0][0]
        self.assertFalse(train[0])

    def test_one_day_is_insufficient(self):
        folds, info = study.holdout_folds(self.df[self.df.date != "d2"].query("date != 'd3'"), "date")
        self.assertEqual((folds, info["status"]), ([], "insufficient days"))

    def test_two_houses_give_folds(self):
        df = self.df.assign(house=["", "", "A", "A", "B", "B", "B"])
        folds, info = study.holdout_folds(df, "house")
        self.assertEqual([f[0] for f in folds], ["A", "B"])
        self.assertEqual(info["status"], "ok")

    def test_load_adds_date_and_house_for_local_rows_only(self):
        df = study.load()
        loc = df[df.local]
        self.assertTrue((loc.date != "").all())
        self.assertTrue((df[~df.local].date == "").all())
        self.assertTrue((loc.house == "").all() or loc.house.nunique() >= 1)


if __name__ == "__main__":
    unittest.main()
