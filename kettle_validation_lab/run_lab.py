"""Commands for the isolated kettle laboratory. Run from any directory."""
import argparse
import json
import sys
from pathlib import Path

from lab.detection import DetectorConfig, detect, read_windows
from lab.validation import validate

ROOT = Path(__file__).resolve().parent


def save_report(path, report, protected=()):
    path = Path(path).resolve()
    raw = (ROOT / "data" / "raw").resolve()
    if path == raw or raw in path.parents or path in {Path(p).resolve() for p in protected}:
        raise ValueError("Report output cannot overwrite raw data or the input capture.")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(report, indent=2, allow_nan=False) + "\n", encoding="utf-8")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    validation = commands.add_parser("validate", help="Validate the original kettle fixture without editing it")
    validation.add_argument("--input", type=Path, default=ROOT / "data/raw/nilm_kettle_100_events.csv")
    validation.add_argument("--output", type=Path, default=ROOT / "reports/dataset_validation.json")
    detection = commands.add_parser("detect", help="Detect changes from a continuous time-series CSV")
    detection.add_argument("input", type=Path)
    detection.add_argument("--input-format", choices=["rms", "samples"], default="rms")
    detection.add_argument("--sample-rate-hz", type=float, default=4000)
    detection.add_argument("--window-samples", type=int, default=80)
    detection.add_argument("--trigger-a", type=float, default=0.5)
    detection.add_argument("--release-a", type=float, default=0.15)
    detection.add_argument("--persistence-windows", type=int, default=3)
    detection.add_argument("--output", type=Path, default=ROOT / "reports/detected_events.json")
    demo = commands.add_parser("demo", help="Run a deterministic synthetic signal, NOT real kettle measurements")
    demo.add_argument("--output", type=Path, default=ROOT / "reports/synthetic_detection.json")
    args = parser.parse_args(argv)
    try:
        if args.command == "validate":
            report = validate(args.input)
        elif args.command == "detect":
            cfg = DetectorConfig(trigger_a=args.trigger_a, release_a=args.release_a,
                                 persistence_windows=args.persistence_windows)
            report = detect(read_windows(args.input, args.input_format, args.sample_rate_hz, args.window_samples), cfg)
            report.update({"source": str(args.input), "input_format": args.input_format,
                           "sample_rate_hz": args.sample_rate_hz, "window_samples": args.window_samples,
                           "validation_scope": "Detected candidates only; no ground-truth performance evaluation."})
        else:
            # 100 stable idle windows, 150 loaded windows, 100 idle windows.
            levels = [0.02] * 100 + [4.50] * 150 + [0.02] * 100
            windows = [((i + 1) * 0.02, level + (0.005 if i % 2 else -0.005)) for i, level in enumerate(levels)]
            report = detect(windows)
            expected = [{"type": "ON", "first_changed_window_end_s": 2.02},
                        {"type": "OFF", "first_changed_window_end_s": 5.02}]
            passed = len(report["events"]) == 2 and all(
                event["type"] == truth["type"] and abs(event["first_changed_window_end_s"] - truth["first_changed_window_end_s"]) < 1e-9
                for event, truth in zip(report["events"], expected))
            report.update({"source": "SYNTHETIC RMS SIGNAL", "expected_events": expected,
                           "synthetic_check_passed": passed,
                           "limitation": "A software demonstration; not evidence of hardware or real-world detector performance."})
        save_report(args.output, report, [args.input] if hasattr(args, "input") else [])
    except (OSError, ValueError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2
    print(json.dumps({"report": str(args.output), "status": report.get("status", "generated"),
                      "errors": len(report.get("errors", [])),
                      "review_ids": [row["global_event"] for row in report.get("review_candidates", [])],
                      "event_count": report.get("event_count")}, indent=2))
    return 1 if report.get("errors") or report.get("synthetic_check_passed") is False else 0


if __name__ == "__main__":
    raise SystemExit(main())
