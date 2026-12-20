import unittest

from experiments.costs import model


class CostTests(unittest.TestCase):
    def test_totals(self):
        for row in model():
            self.assertEqual(row["loaded"], row["recurring"]+row["certification_per_unit"])
            self.assertEqual(row["certification_per_unit"]*row["lot"], 2500000)
            self.assertLess(row["reseller_margin_pct"], row["direct_margin_pct"])

    def test_sensitivity(self):
        for a,b in zip(model(), model(component_factor=1.2, yield_fraction=.9)):
            self.assertGreater(b["loaded"], a["loaded"])
        with self.assertRaises(ValueError):
            list(model(yield_fraction=0))
