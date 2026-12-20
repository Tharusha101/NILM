"""Offline test: record.py asks the board for its info record and logs it near the top.

Uses a fake serial object; no port is opened.   python -m unittest tools.test_record_header
"""
import os, sys, tempfile, unittest, json
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import types
try:
    import serial  # noqa: F401
except ImportError:  # record.py imports pyserial at module level; stub it for the test
    sys.modules['serial'] = types.ModuleType('serial')
import record

INFO = ('{"type":"info","dev":"nilm-01","t_ms":1000,"fw":"nilm-monitor-0.2","model":"m4","amps_per_volt":13.1800,'
        '"mains_v_nominal":230,"fs_hz":4000,"uptime_s":1}')


class FakeSerial:
    def __init__(self):
        self.written = []
        self.pending = b''
        self.reads = 0

    def write(self, data):
        self.written.append(data)
        if data == b'i\n':  # board answers the info request
            self.pending += (INFO + '\r\n').encode()

    def read(self, n):
        self.reads += 1
        out, self.pending = self.pending, b''
        if not out:
            import time; time.sleep(0.01)
        if self.reads > 1 and not out:
            out = b'{"type":"status","dev":"nilm-01","t_ms":2000}\r\n' if self.reads == 5 else b''
        return out


class RecordHeaderTest(unittest.TestCase):
    def test_info_requested_and_logged_after_header(self):
        fake = FakeSerial()
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, 'x.log')
            record.record('FAKE', 0.3, path, raw=True, opener=lambda p: fake)
            lines = open(path, encoding='utf-8').read().splitlines()
        self.assertIn(b'i\n', fake.written)
        self.assertTrue(any(w.startswith(b'time ') for w in fake.written))
        self.assertIn(b'raw on\n', fake.written)
        self.assertTrue(lines[0].startswith('# recording started'))
        js = [json.loads(l[l.index('{'):]) for l in lines if '{' in l]
        info = [j for j in js if j['type'] == 'info']
        self.assertEqual(len(info), 1)
        self.assertEqual(info[0]['fw'], 'nilm-monitor-0.2')
        self.assertTrue(lines[-1].startswith('# recording ended'))

    def test_send_hello_order(self):
        fake = FakeSerial()
        record.send_hello(fake, raw=False, now=1790000000.0)
        self.assertEqual(fake.written, [b'time 1790000000.000\n', b'i\n'])


if __name__ == '__main__':
    unittest.main()
