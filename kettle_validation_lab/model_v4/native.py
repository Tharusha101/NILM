"""Compile this folder's C++ helpers on any PC (Windows, Linux, macOS).

Uses $CXX, then clang++ or g++ on the PATH, then the default LLVM folder on Windows.
-ffp-contract=off keeps the arithmetic identical to the ESP32-C3.
"""
import os,shutil,subprocess
from pathlib import Path

HERE=Path(__file__).resolve().parent

def compiler():
    for c in (os.environ.get('CXX'),'clang++','g++','C:/Program Files/LLVM/bin/clang++.exe'):
        if c and shutil.which(c):return shutil.which(c)
    raise SystemExit('No C++ compiler found: install LLVM or g++, or set CXX')

def build(source):
    """Compile <source>.cpp to <source>.exe (the name is the same on every system)."""
    exe=HERE/f'{source}.exe'
    subprocess.run([compiler(),'-std=c++17','-O2','-ffp-contract=off','-D_CRT_SECURE_NO_WARNINGS',str(HERE/f'{source}.cpp'),'-o',str(exe)],check=True)
    return exe
