"""Train an exploratory current-only appliance model from PLAID v2."""
from __future__ import annotations

import csv
import hashlib
import json
import math
import pickle
from pathlib import Path
import sys
import zipfile

import numpy as np
from scipy.signal import resample_poly
from sklearn.ensemble import ExtraTreesClassifier
from sklearn.metrics import accuracy_score, balanced_accuracy_score, classification_report, confusion_matrix
from sklearn.model_selection import train_test_split
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

HERE = Path(__file__).resolve().parent
LAB = HERE.parent
REPO = LAB.parent
DATA = REPO.parent / "datasets"
PLAID_ROOT = DATA / "PLAID" / "v2"
WHITED_TABLE = LAB / "public_comparison" / "reports" / "whited_features.csv"
REPORTS = LAB / "public_model" / "reports"
FS = 4000
FEATURES = [
    "loaded_rms_a", "steady_peak_a", "crest_factor", "h1_peak_a",
    "h3_ratio", "h5_ratio", "h7_ratio", "partial_thd",
]


def estimate_frequency(voltage: np.ndarray, fs: int) -> float:
    voltage = voltage - voltage.mean()
    if len(voltage) < fs // 5:
        raise ValueError("voltage region is too short for frequency estimation")
    freqs = np.fft.rfftfreq(len(voltage), 1 / fs)
    amp = np.abs(np.fft.rfft(voltage))
    band = (freqs >= 45) & (freqs <= 65)
    return float(freqs[band][np.argmax(amp[band])])


def window_features(current: np.ndarray, fs: int, f0: float) -> dict[str, float]:
    t = np.arange(len(current), dtype=float) / fs
    harmonics = [1, 3, 5, 7]
    design = np.column_stack(
        [np.ones(len(t))]
        + [fn(2 * np.pi * f0 * h * t) for h in harmonics for fn in (np.sin, np.cos)]
    )
    coeff = np.linalg.lstsq(design, current, rcond=None)[0]
    ac = current - coeff[0]
    rms = float(np.sqrt(np.mean(ac * ac)))
    amps = np.hypot(coeff[1::2], coeff[2::2])
    if rms <= 1e-8 or amps[0] <= 1e-8:
        raise ValueError("near-zero feature window")
    ratios = amps[1:] / amps[0]
    return {
        "loaded_rms_a": rms,
        "steady_peak_a": float(np.max(np.abs(ac))),
        "crest_factor": float(np.max(np.abs(ac)) / rms),
        "h1_peak_a": float(amps[0]),
        "h3_ratio": float(ratios[0]),
        "h5_ratio": float(ratios[1]),
        "h7_ratio": float(ratios[2]),
        "partial_thd": float(np.linalg.norm(ratios)),
    }


def extract_plaid(raw: bytes) -> dict[str, float]:
    rows = []
    for line in raw.decode("utf-8-sig").splitlines():
        if line.strip():
            values = line.split(",")
            if len(values) != 2:
                raise ValueError("PLAID row is not two-column CSV")
            rows.append((float(values[0]), float(values[1])))
    data = np.asarray(rows, dtype=float)
    if len(data) < 6000 or not np.isfinite(data).all():
        raise ValueError("PLAID recording is too short or non-finite")
    # PLAID v2 submetered recordings are 30 kHz, current then voltage.
    resampled = resample_poly(data, 2, 15, axis=0, window=("kaiser", 5.0))
    current, voltage = resampled[:, 0], resampled[:, 1]
    # PLAID recordings are not all the same duration. Use the available
    # region after a short transient margin so short kettle recordings are not
    # silently excluded.
    start = min(FS // 5, max(0, len(current) // 5))
    stop = min(len(current), start + FS)
    usable = ((stop - start) // 800) * 800
    if usable < 1600:
        raise ValueError("recording has fewer than two complete 200 ms windows")
    stop = start + usable
    region = slice(start, stop)
    f0 = estimate_frequency(voltage[region], FS)
    values = []
    for window_start in range(start, stop, 800):
        values.append(window_features(current[window_start:window_start + 800], FS, f0))
    return {name: float(np.median([item[name] for item in values])) for name in FEATURES} | {
        "mains_frequency_hz": f0,
        "analysis_windows": len(values),
    }


def load_metadata(path: Path) -> dict[str, dict]:
    raw = json.loads(path.read_text(encoding="utf-8"))
    return {str(key): value for key, value in raw.items()}


def main() -> None:
    metadata = load_metadata(PLAID_ROOT / "metadata_submetered.json")
    rows, failures = [], []
    with zipfile.ZipFile(PLAID_ROOT / "submetered.zip") as archive:
        members = [name for name in archive.namelist() if name.lower().endswith(".csv")]
        for index, member in enumerate(members, 1):
            recording_id = Path(member).stem
            try:
                features = extract_plaid(archive.read(member))
                item = metadata.get(recording_id, {})
                appliance = item.get("appliance", {}).get("type", "unknown")
                location = item.get("location", "unknown")
                rows.append({"recording_id": recording_id, "source_file": member,
                             "appliance": appliance, "location": location, **features})
            except Exception as exc:
                failures.append({"source_file": member, "error": str(exc)})
            if index % 100 == 0:
                print(f"processed {index}/{len(members)} PLAID recordings", flush=True)

    if not rows:
        raise RuntimeError("No PLAID recordings produced usable features")
    labels = np.array([row["appliance"] for row in rows])
    x = np.asarray([[row[name] for name in FEATURES] for row in rows], dtype=float)
    indices = np.arange(len(rows))
    train_idx, test_idx = train_test_split(indices, test_size=0.25, random_state=20260907,
                                           stratify=labels)
    model = make_pipeline(StandardScaler(), ExtraTreesClassifier(
        n_estimators=300, random_state=20260907, class_weight="balanced", n_jobs=-1,
    ))
    model.fit(x[train_idx], labels[train_idx])
    predicted = model.predict(x[test_idx])
    report = classification_report(labels[test_idx], predicted, output_dict=True, zero_division=0)
    matrix_labels = sorted(set(labels))

    predictions = []
    for idx, actual, guess in zip(test_idx, labels[test_idx], predicted):
        predictions.append({"recording_id": rows[idx]["recording_id"], "actual": actual,
                            "predicted": guess, "correct": bool(actual == guess)})

    whited = []
    if WHITED_TABLE.exists():
        with WHITED_TABLE.open(newline="", encoding="utf-8") as stream:
            for item in csv.DictReader(stream):
                whited.append({name: float(item[name]) for name in FEATURES} | {
                    "source_file": item["source_file"]})
    whited_predictions = []
    if whited:
        wx = np.asarray([[item[name] for name in FEATURES] for item in whited])
        guesses = model.predict(wx)
        for item, guess in zip(whited, guesses):
            whited_predictions.append({"source_file": item["source_file"],
                                       "predicted": guess})

    REPORTS.mkdir(parents=True, exist_ok=True)
    with (REPORTS / "public_model.pkl").open("wb") as stream:
        pickle.dump(model, stream, protocol=pickle.HIGHEST_PROTOCOL)
    with (REPORTS / "public_model_features.csv").open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader(); writer.writerows(rows)
    with (REPORTS / "public_model_predictions.csv").open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=["recording_id", "actual", "predicted", "correct"])
        writer.writeheader(); writer.writerows(predictions)
    result = {
        "status": "exploratory_baseline",
        "dataset": "PLAID v2 submetered",
        "source_archive_sha256": hashlib.sha256((PLAID_ROOT / "submetered.zip").read_bytes()).hexdigest(),
        "recordings_in_archive": len(members), "usable_recordings": len(rows),
        "feature_failures": len(failures), "class_count": len(matrix_labels),
        "classes": matrix_labels, "feature_names": FEATURES,
        "sampling_rate_hz": FS, "feature_window_ms": 200,
        "analysis_region": "available recording after approximately 200 ms margin, up to 1 s",
        "split": {"train": len(train_idx), "test": len(test_idx), "random_seed": 20260907},
        "accuracy": accuracy_score(labels[test_idx], predicted),
        "balanced_accuracy": balanced_accuracy_score(labels[test_idx], predicted),
        "classification_report": report,
        "confusion_matrix_labels": matrix_labels,
        "confusion_matrix": confusion_matrix(labels[test_idx], predicted, labels=matrix_labels).tolist(),
        "whited_recordings_scored": len(whited_predictions),
        "model_artifact": "reports/public_model.pkl",
        "whited_predictions": whited_predictions,
        "limitations": [
            "PLAID metadata warns that some recordings are poorly calibrated.",
            "The split is recording-stratified, not physical-appliance-instance-held-out.",
            "WHITED predictions are an external feature-space probe, not validation on ESP32 data.",
            "No local model accuracy can be claimed from the summary-only local CSV.",
        ],
        "failures": failures,
    }
    (REPORTS / "public_model_report.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({key: result[key] for key in ["usable_recordings", "feature_failures", "class_count", "accuracy", "balanced_accuracy", "whited_recordings_scored"]}, indent=2))


if __name__ == "__main__":
    main()
