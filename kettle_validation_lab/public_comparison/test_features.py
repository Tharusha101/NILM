import hashlib
import json
from pathlib import Path
import tempfile
import unittest

import numpy as np
import soundfile as sf

from features import extract, frequency, resample_stereo, verified_source, window_features

class FeatureTests(unittest.TestCase):
    def test_invalid_analysis_configuration(self):
        for start,stop,window in [(2,1,800),(0,1,0),(0,1,5000)]:
            with self.assertRaises(ValueError):
                extract('not_read.flac',start,stop,window)

    def test_known_harmonics_and_dc(self):
        fs, f0 = 4000, 50
        t = np.arange(4000)/fs
        signal = 3 + 5*np.sin(2*np.pi*f0*t) + .5*np.sin(2*np.pi*3*f0*t) + .25*np.cos(2*np.pi*5*f0*t)
        f = window_features(signal, fs, f0)
        self.assertAlmostEqual(f['loaded_rms_a'], np.sqrt((25+.25+.0625)/2), places=10)
        self.assertAlmostEqual(f['h1_peak_a'], 5, places=10)
        self.assertAlmostEqual(f['h3_ratio'], .1, places=10)
        self.assertAlmostEqual(f['h5_ratio'], .05, places=10)
        self.assertAlmostEqual(f['partial_thd'], np.hypot(.1,.05), places=10)

    def test_frequency_off_nominal(self):
        fs = 4000
        t = np.arange(fs)/fs
        self.assertAlmostEqual(frequency(np.sin(2*np.pi*50.21*t), fs), 50.21, places=5)

    def test_anti_alias_and_amplitude(self):
        fs = 44100
        t = np.arange(fs)/fs
        low = np.sin(2*np.pi*50*t)
        high = np.sin(2*np.pi*3500*t)
        y = resample_stereo(np.column_stack([low+high, low]), fs)
        self.assertEqual(y.shape, (4000, 2))
        self.assertLess(np.sqrt(np.mean((y[400:-400,0]-y[400:-400,1])**2)), .002)
        self.assertAlmostEqual(np.sqrt(np.mean(y[400:-400,1]**2)), 1/np.sqrt(2), places=3)

    def test_invalid_signals(self):
        with self.assertRaises(ValueError):
            window_features(np.zeros(800), 4000, 50)
        with self.assertRaises(ValueError):
            resample_stereo(np.zeros((800,1)), 44100)
        with self.assertRaises(ValueError):
            resample_stereo(np.zeros((800,2)), 2000)
        with self.assertRaises(ValueError):
            window_features(np.full(800,np.nan), 4000, 50)

    def test_flac_scaling_integrity_and_channel_guard(self):
        # Synthetic fixture only: verifies reader math, not real hardware accuracy.
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)/'Kettle_Test_r1_MK2_20200101000000.flac'
            fs = 44100
            t = np.arange(int(2.2*fs))/fs
            voltage = np.sqrt(2)*230/861.15*np.sin(2*np.pi*50*t)
            current = np.sqrt(2)*5/60.2*np.sin(2*np.pi*50*t)*(t >= .1)
            def write(data):
                sf.write(path, data, fs, subtype='PCM_16')
                receipt = dict(status='complete',actual_size=path.stat().st_size,
                               sha256=hashlib.sha256(path.read_bytes()).hexdigest())
                path.with_name(path.name+'.download.json').write_text(json.dumps(receipt))
            write(np.column_stack([voltage,current]))
            result = extract(path)
            self.assertAlmostEqual(result['loaded_rms_a'], 5, places=2)
            self.assertAlmostEqual(result['voltage_rms_v'], 230, places=1)
            self.assertEqual(result['quality_flags'], '')
            write(np.column_stack([current,voltage]))
            self.assertIn('channel_order', extract(path)['quality_flags'])
            path.write_bytes(path.read_bytes()+b'corruption')
            with self.assertRaises(ValueError):
                verified_source(path)

if __name__ == '__main__':
    unittest.main()
