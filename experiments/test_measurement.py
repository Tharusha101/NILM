import unittest
import numpy as np

from experiments.measurement import measure


class PowerTests(unittest.TestCase):
    def setUp(self):
        self.t = np.arange(4000) / 4000
        self.a = 2*np.pi*50*self.t
        self.v = 230*np.sqrt(2)*np.cos(self.a)
        self.i = 2*np.sqrt(2)*np.cos(self.a)

    def test_dc_and_units(self):
        r = measure(self.t, self.i+3, self.v-2)
        for key, expected in dict(irms=2, vrms=230, watts=460, va=460, pf=1,
                                  crest=np.sqrt(2), wh=460/3600, q1_var=0).items():
            self.assertAlmostEqual(r[key], expected, places=4)
        self.assertNotIn("wh", measure(self.t, self.i))

    def test_reactive_sign_and_export(self):
        for angle in (np.pi/3, -np.pi/3, np.pi):
            r = measure(self.t, np.sqrt(2)*2*np.cos(self.a-angle), self.v)
            self.assertAlmostEqual(r["watts"], 460*np.cos(angle), places=5)
            self.assertAlmostEqual(r["q1_var"], 460*np.sin(angle), places=4)

    def test_distortion(self):
        r = measure(self.t, self.i+np.sqrt(2)*np.cos(3*self.a), self.v)
        self.assertAlmostEqual(r["thd_2_13"], .5, places=5)
        self.assertAlmostEqual(r["harmonic_rms"][2], 1, places=5)
        self.assertAlmostEqual(r["pf"], 2/np.sqrt(5), places=5)
        self.assertAlmostEqual(r["watts"], 460, places=5)

    def test_gain_noise_and_frequency(self):
        rng = np.random.default_rng(9)
        i = 2*np.sqrt(2)*np.cos(self.t*2*np.pi*49.6)
        r = measure(self.t, 1.04*i + rng.normal(0,.003,len(i)))
        self.assertAlmostEqual(r["hz"], 49.6, delta=.01)
        self.assertAlmostEqual(r["irms"], 2.08, delta=.005)

    def test_faults(self):
        for bad in [self.t+(self.t>.4)*.0001, np.delete(self.t,50), self.t*1.04]:
            with self.assertRaises(ValueError):
                measure(bad, self.i[:len(bad)])
        for bad in [np.full(len(self.i),np.nan), self.i[:-1]]:
            with self.assertRaises(ValueError):
                measure(self.t, bad)
        with self.assertRaises(ValueError):
            measure(self.t, self.i, clipped=True)
        with self.assertRaises(ValueError):
            measure(self.t, self.i, np.array([np.inf]*len(self.i)))

    def test_one_sample_phase_delay(self):
        i = 2*np.sqrt(2)*np.cos(self.a-np.pi/3)
        r = measure(self.t, np.roll(i, 1), self.v)
        self.assertAlmostEqual(r["watts"], 460*np.cos(np.pi/3+2*np.pi/80))

    def test_no_load(self):
        r = measure(self.t, self.i*0, self.v)
        self.assertIsNone(r["pf"])
        self.assertIsNone(r["thd_2_13"])
        self.assertEqual(r["wh"], 0)
