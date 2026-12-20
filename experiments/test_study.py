import unittest

import numpy as np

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


if __name__ == "__main__":
    unittest.main()
