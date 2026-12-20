import unittest

import numpy as np

from experiments import benchmark as b


class BenchmarkTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.frame = b.load()

    def test_frozen_cohort(self):
        rows = self.frame
        self.assertEqual(len(b.FEATURES), 32)
        self.assertEqual(len(rows[rows.local]), 26)
        self.assertEqual(sum(rows.known), 1156)
        self.assertEqual(set(rows.variant), {"clean"})
        self.assertFalse(rows.source.str.contains("MicrowaveLowHeat").any())
        self.assertTrue((rows[~rows.known].target == "Humidifier").any())

    def test_group_partitions(self):
        for key in ["public", "instance", "session", "date"]:
            tested = []
            for train, test in b.folds(self.frame, key):
                self.assertTrue(train.known.all())
                self.assertFalse(set(train.group) & set(test.group))
                self.assertFalse(set(test.index) & set(train.index))
                self.assertFalse(set(train[key]) & set(test[key]))
                self.assertEqual(set(train.target), set(b.CLASSES))
                tested.extend(test.index)
            expected = self.frame[self.frame.known & (self.frame.local == (key != "public"))]
            self.assertCountEqual(tested, expected.index)

    def test_refuse_unknown_house(self):
        with self.assertRaises(ValueError):
            list(b.folds(self.frame, "house"))

    def test_veto_uses_other_instances(self):
        x = np.array([[0.], [0.], [1.], [3.], [4.]])
        y = np.array(list("aaabb"))
        veto = b.DistanceVeto(x, y, np.array([0, 0, 1, 2, 3]))
        self.assertEqual(veto.accept(np.array([[1.5], [100.]]), np.array(["a", "a"])).tolist(),
                         [True, False])
        with self.assertRaises(ValueError):
            b.DistanceVeto(x, y, y)

    def test_type_balance_and_no_answers(self):
        r = b.metrics(["a", "a", "b"], ["x", "x", "x"], [True, True, False], unknown=True)
        self.assertEqual(r["type_far"], .5)
        self.assertAlmostEqual(r["far"], 2/3)
        self.assertIsNone(b.metrics(["a"], ["a"], [False])["answered_accuracy"])
