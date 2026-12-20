"""A1 regression checks. Run with Python 3 and KiCad CLI. No board connected."""
import argparse
import cmath
import math
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import xml.etree.ElementTree as ET

BASE = Path(__file__).resolve().parent / 'NILM_C3_A1'
NETS = {
    '3V3': 'J2.3 R1.1 TP1.1',
    'VANA': 'R1.2 TP2.1 C7.1 C1.1 C2.1 R2.1 R9.1 U1.8 U2.8',
    'GND': 'J2.2 J3.2 TP3.1 R3.2 C1.2 C2.2 C3.2 C5.2 C6.2 C7.2 U1.4 U2.3 U2.4',
    'SCK': 'J2.4 U2.7', 'MOSI': 'J1.2 U2.5', 'MISO': 'J1.1 U2.6',
    'CS_N': 'J1.3 U2.1 R9.2',
    'AC_IN': 'J3.1 C4.1', 'AC_COUP': 'C4.2 R4.1',
    'SENSE': 'R4.2 C5.1 R5.1 U1.5', 'BIAS': 'R2.2 R3.1 C3.1 U1.3',
    'VMID': 'TP4.1 R5.2 R6.2 U1.1 U1.2', 'FB': 'U1.6 R6.1 R7.1',
    'AMP_OUT': 'U1.7 R7.2 R8.1', 'ADC0': 'U2.2 R8.2 C6.1 TP5.1',
}
NC = {'J1.4', 'J1.5', 'J1.6', 'J1.7', 'J1.8', 'J2.1', 'J2.5', 'J2.6', 'J2.7', 'J2.8'}
VALUES = dict(R1='0R / 0805', R2='47k', R3='47k', R4='2k2', R5='100k',
              R6='10k', R7='14k3', R8='100R', R9='47k', C1='100n', C2='100n',
              C3='1u', C4='1u / 16V', C5='47n', C6='4n7', C7='4u7',
              U1='MCP6002-I/SN', U2='MCP3202-BI/SN')


def check_export(xml):
    nets, nc = {}, set()
    for n in xml.findall('./nets/net'):
        pins = {t.get('ref') + '.' + t.get('pin') for t in n.findall('node')}
        name = n.get('name').lstrip('/')
        if name.startswith('unconnected-') and len(pins) == 1:
            nc.update(pins)
        else:
            nets[name] = pins
    expected = {k: set(v.split()) for k, v in NETS.items()}
    if nets != expected or nc != NC:
        raise ValueError('Unexpected wiring or NC pins: ' + str(
            {k: (expected.get(k), nets.get(k)) for k in expected.keys() | nets.keys()
             if expected.get(k) != nets.get(k)}) + ' NC: ' + str(nc ^ NC))
    parts = {c.get('ref'): c.findtext('value') for c in xml.findall('./components/comp')}
    for r, value in VALUES.items():
        if parts.get(r) != value:
            raise ValueError(f'{r}: expected {value}, found {parts.get(r)}')


def transfer(hz):
    # Zero source impedance, ideal op-amps, AC-grounded reference and unloaded ADC.
    s = 2j * math.pi * hz
    zin = 2200 + 1 / (s * 1e-6)
    yin = 1 / 100000 + s * 47e-9
    return (1 + 14300/10000) / (1 + zin * yin) / (1 + s * 100 * 4.7e-9)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    installed = Path(os.environ.get('LOCALAPPDATA', '.')) / 'Programs/KiCad/10.0/bin/kicad-cli.exe'
    parser.add_argument('--cli', default=shutil.which('kicad-cli') or str(installed))
    cli = parser.parse_args().cli
    with tempfile.TemporaryDirectory(prefix='nilm-c3-check-') as tmp:
        for tool, check, ext, extra in [('sch', 'erc', '.kicad_sch', []),
                                        ('pcb', 'drc', '.kicad_pcb',
                                         ['--schematic-parity', '--refill-zones', '--all-track-errors'])]:
            subprocess.run([cli, tool, check, *extra, '--exit-code-violations', '-o',
                            str(Path(tmp) / (check+'.txt')), str(BASE.with_suffix(ext))], check=True)
        path = str(Path(tmp) / 'design.xml')
        subprocess.run([cli, 'sch', 'export', 'netlist', '--format', 'kicadxml', '-o',
                        path, str(BASE.with_suffix('.kicad_sch'))], check=True)
        check_export(ET.parse(path))
    print('A1 topology, pinout and values verified against design intent.')
    print('Ideal small-signal estimates, no CT, ADC or board measurement')
    for f in (50, 150, 250, 350, 650, 2000, 4000):
        h = transfer(f)
        print(f'{f:4d} Hz  {abs(h):.5f} V/V   {math.degrees(cmath.phase(h)):+.2f} deg')
    estimate = 30 / abs(transfer(50))
    if abs(estimate / 13.18 - 1) > .005:
        raise ValueError('Nominal 50 Hz scaling differs by more than 0.5%')
    print(f'Nominal 30 A / 1 V example: {estimate:.5f} A/V at 50 Hz')


if __name__ == '__main__':
    main()
