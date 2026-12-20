import io
import unittest

from experiments.power_budget import budget, meter_power, trace_power


class PowerBudgetTests(unittest.TestCase):
    def test_meter_units(self):
        self.assertAlmostEqual(meter_power(10, 600), 60)
        self.assertAlmostEqual(meter_power(1 / 6, 600), 1)

    def test_multiply_paired_samples_before_integrating(self):
        # Average power over two equal segments is 7 mW, not mean(V) * mean(I).
        s = io.StringIO("time_s,voltage_v,current_ma\n0,2,5\n0.5,4,1\n1,2,5\n")
        result = trace_power(s, 2)
        self.assertAlmostEqual(result["mean_mw"], 7)
        self.assertAlmostEqual(result["energy_mwh"], 7 / 3600)
        self.assertEqual(result["observed_peak_mw"], 10)

    def test_reject_missing_and_invalid_meter_data(self):
        for row in ("2,3,1", "0,3,1", "1,3,nan", "1,0,1", "1,3,-1"):
            with self.subTest(row=row), self.assertRaises(ValueError):
                trace_power(io.StringIO("time_s,voltage_v,current_ma\n0,3,1\n"+row+"\n"), 1)
        with self.assertRaises(ValueError):
            trace_power(io.StringIO("time_s,voltage_v,current_ma\n0,3,1\n"), 1)
        for energy, seconds in [(0, 600), (2, 0), (float("nan"), 60)]:
            with self.assertRaises(ValueError):
                meter_power(energy, seconds)

    def test_continuous_harvest_and_quiet_hours(self):
        for hours, required, buffer, balance in [(0, 1.25, 0, 30), (8, 1.875, 10, 10),
                                                 (12, 2.5, 15, 0), (16, 3.75, 20, -10)]:
            with self.subTest(hours=hours):
                result = budget(1, hours, 0.8, 2.5)
                self.assertAlmostEqual(result["min_harvest_mw"], required)
                self.assertAlmostEqual(result["min_buffer_mwh"], buffer)
                self.assertAlmostEqual(result["daily_margin_mwh"], balance)

    def test_no_harvest_or_invalid_assumptions(self):
        day = budget(1, 24, 0.8, 2.5)
        self.assertIsNone(day["min_harvest_mw"])
        self.assertEqual(day["daily_margin_mwh"], -30)
        self.assertIsNone(budget(1, 8, 0.8)["daily_margin_mwh"])
        for args in [(1, 25, 1), (1, -1, 1), (1, 8, 1.1), (1, 8, 0), (1, 8, .9, -1)]:
            with self.assertRaises(ValueError):
                budget(*args)
