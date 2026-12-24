"""Reproduce v4 in a disposable directory. Never use verify.py on live headers."""
import csv
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ML = ROOT/"ml/model_v4"
FW = ROOT/"firmware/nilm_monitor/NILM_Monitor"
FEATURE_SHA = "0b2714852b2b38c89cf774b87fe1a39bd1fd8dd00b31213724a5aebcffedb37e"
PKL_SHA = "10ac6b5f79bcd3844087b7ef01eb47dcb822b89e10327e4278f5e5ebd53232e6"
HEADER_SHA = "08c558b7d109c8c94571b7d7e8598349e15cc798b2ec3831947e07593cc044b5"


def check_digest(blob, want, name):
    actual = hashlib.sha256(blob).hexdigest()
    if actual != want:
        raise ValueError(f"{name}: expected {want}, got {actual}")
    return actual


def subset(features, labels):
    """Recover only historical log/event keys. Legacy source lost the boot number."""
    with features.open(newline="", encoding="utf-8") as f:
        expected = {r["source"]: (r["label"], r["mode"]) for r in csv.DictReader(f)
                    if r["dataset"] == "LOCAL" and r["variant"] == "clean"}
    picked = {}
    with labels.open(encoding="utf-8", newline="") as f:
        for r in csv.DictReader(f):
            key = f"LOCAL/{r['log_file']}#{r['event']}"
            if key not in expected:
                continue
            if key in picked or expected[key] != (r["label"], r["appliance"]) or r["label_source"] != "user_report":
                raise ValueError("ambiguous or changed label: " + key)
            picked[key] = r
    if picked.keys() != expected.keys() or len(picked) != 26:
        raise ValueError("incomplete frozen cohort")
    return list(picked.values())


def rebuild(dest, cxx):
    source = ML/"reports/features_v4.csv"
    check_digest(source.read_bytes(), FEATURE_SHA, source.name)
    labels = subset(source, ROOT/"data/local/labels.csv")
    ml = dest/"ml/model_v4"
    local = dest/"data/local"
    fw = dest/"firmware/nilm_monitor/NILM_Monitor"
    (ml/"reports").mkdir(parents=True)
    (ml/"cache").mkdir()
    (ml/"snippets").mkdir()
    (local/"logs").mkdir(parents=True)
    fw.mkdir(parents=True)
    for name in ("train.py","extract_features.py","feature_v4.h","native_extract.cpp","parity.cpp"):
        shutil.copyfile(ML/name, ml/name)
    for header in ("background.h", "v4_self_test.h"):
        shutil.copyfile(FW/header, fw/header)
    (ml/"sources").mkdir()
    shutil.copyfile(ML/"sources/local.py", ml/"sources/local.py")
    for p in (ML/"snippets").glob("*.npz"):
        if p.name != "local.npz":
            shutil.copyfile(p, ml/"snippets"/p.name)
    if not (ml/"snippets/whited.npz").exists() or not list((ml/"snippets").glob("tdha_*.npz")):
        raise FileNotFoundError("need original WHITED and TDHA snippet caches")
    for file in {r["log_file"] for r in labels}:
        if Path(file).name != file:
            raise ValueError("invalid local log path")
        shutil.copyfile(ROOT/"data/local/logs"/file, local/"logs"/file)
    with (local/"labels.csv").open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(labels[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(labels)

    def run(*args):
        return subprocess.run(args, cwd=ml, check=True)

    flags = ["-std=c++17", "-O2", "-ffp-contract=off", "-D_CRT_SECURE_NO_WARNINGS"]
    run(cxx, *flags, "native_extract.cpp", "-o", "native_extract.exe")
    run(sys.executable, "sources/local.py")
    run(sys.executable, "extract_features.py")
    check_digest((ml/"reports"/source.name).read_bytes(), FEATURE_SHA, "regenerated features")
    run(sys.executable, "-c", "import train; train.CLASS_MAP.pop('WaffleMaker'); train.main()")
    with zipfile.ZipFile(ml/"reports/model_v4.zip") as z:
        check_digest(z.read("model.pkl"), PKL_SHA, "model.pkl")
    header = (ml/"reports/model_v4.h").read_bytes().replace(b"\r\n", b"\n").replace(b"\n", b"\r\n")
    check_digest(header, HEADER_SHA, "generated header with archived Windows line endings")
    (fw/"model_v4.h").write_bytes(header)
    (fw/"feature_v4.h").write_bytes((ml/"feature_v4.h").read_bytes().replace(b"\r\n", b"\n"))
    run(cxx, *flags, "parity.cpp", "-o", "parity.exe")
    import numpy as np
    result = subprocess.run([str(ml/"parity.exe"), "cache/parity_inputs.bin"],
                            cwd=ml, text=True, stdout=subprocess.PIPE, check=True)
    actual = np.loadtxt(result.stdout.splitlines(), delimiter=",")
    ref = np.loadtxt(ml/"cache/parity_reference.csv", delimiter=",")
    if actual.shape != (5866, 9) or ref.shape != actual.shape:
        raise ValueError("unexpected number of test vectors")
    np.testing.assert_allclose(actual, ref, atol=1e-12, rtol=0)
    np.testing.assert_array_equal(actual.argmax(axis=1), ref.argmax(axis=1))
    print(json.dumps(dict(header_sha256=HEADER_SHA, model_sha256=PKL_SHA,
                          vectors=len(ref), max_abs_error=float(np.max(abs(actual-ref))))))


if __name__ == "__main__":
    compiler = os.environ.get("CXX") or shutil.which("clang++") or (
        "C:/Program Files/LLVM/bin/clang++.exe" if os.name == "nt" else "g++")
    with tempfile.TemporaryDirectory(prefix="nilm-frozen-") as work:
        rebuild(Path(work), compiler)
