"""Read-only validation of the supplied 100-event kettle fixture."""
import csv
import hashlib
import math
import statistics
from collections import Counter
from pathlib import Path

EXPECTED_SHA256 = "6af2b857b1ed763a018a52bd51be68c9656c4207a295f630874e00792bf60cee"
HEADERS = "global_event session event appliance test_condition type before_rms after_rms delta_rms startup_peak startup_ratio startup_duration_ms steady_peak crest_factor h1 h3_ratio h5_ratio h7_ratio thd".split()
INTEGER_FIELDS = ["global_event", "session", "event"]
NUMERIC_FIELDS = INTEGER_FIELDS + HEADERS[6:]
CONDITIONS = {
    1: "normal_switch_on_off",
    2: "pre_switched_on_before_connection_then_switch_off",
    3: "direct_plug_in_unplug",
    4: "kettle_switch_on_off",
    5: "automatic_trip_after_boiling",
}


def validate(path, expected_sha256=EXPECTED_SHA256):
    """Return JSON-serializable errors, review flags and limited screening results.

    Counts, labels and session mapping intentionally apply only to this fixture.
    Set expected_sha256=None only for testing independent structural rules.
    """
    path = Path(path)
    report = {
        "dataset": path.name, "status": "fail", "errors": [],
        "review_candidates": [], "summary": {},
        "limitations": [
            "Event summaries cannot measure detector recall, duplicates, latency or false alarms.",
            "Current units and feature definitions require firmware/calibration confirmation.",
            "No raw waveforms: clipping and sample timing cannot be checked.",
            "Kettle-only data cannot validate appliance classification.",
        ],
    }

    def error(code, message, row=None):
        report["errors"].append({"code": code, "row": row, "message": message})

    try:
        payload = path.read_bytes()
    except OSError as exc:
        error("file", str(exc))
        return report
    report["sha256"] = hashlib.sha256(payload).hexdigest()
    report["expected_sha256"] = expected_sha256
    if expected_sha256 is not None and report["sha256"] != expected_sha256:
        error("checksum", "Raw file checksum differs from the supplied fixture.")
    try:
        reader = csv.reader(payload.decode("utf-8-sig").splitlines(), strict=True)
        headers = next(reader, [])
        records = list(reader)
    except (UnicodeError, csv.Error) as exc:
        error("csv", str(exc))
        return report
    report["summary"]["rows"] = len(records)
    report["summary"]["columns"] = len(headers)
    if headers != HEADERS:
        error("headers", "Expected exactly 19 unique headers in the specified order.")
        return report
    if len(records) != 100:
        error("row_count", "Expected 100 event records.")
    rows = []
    for line, record in enumerate(records, start=2):
        if len(record) != len(HEADERS):
            error("row_width", "Record has the wrong number of fields.", line)
            continue
        row = dict(zip(HEADERS, record))
        if any(not value.strip() for value in record):
            error("null", "Required field is empty.", line)
            continue
        valid = True
        for field in NUMERIC_FIELDS:
            try:
                value = float(row[field])
                if not math.isfinite(value):
                    raise ValueError("non-finite")
                if field in INTEGER_FIELDS:
                    if not value.is_integer() or value <= 0:
                        raise ValueError("expected positive integer")
                    value = int(value)
                row[field] = value
            except (ValueError, OverflowError):
                error("numeric", f"Invalid numeric value in {field}.", line)
                valid = False
        if not valid:
            continue
        rows.append(row)
        if row["appliance"] != "kettle":
            error("appliance", "This fixture must contain only kettle labels.", line)
        if row["type"] not in {"ON", "OFF"}:
            error("event_type", "Event direction must be ON or OFF.", line)
        if CONDITIONS.get(row["session"]) != row["test_condition"]:
            error("session_mapping", "Unexpected session/test-condition mapping.", line)
        if abs(row["delta_rms"] - (row["after_rms"] - row["before_rms"])) > 2e-5:
            error("delta_consistency", "delta_rms disagrees with after_rms - before_rms.", line)
        if (row["type"] == "ON" and row["delta_rms"] <= 0) or (row["type"] == "OFF" and row["delta_rms"] >= 0):
            error("direction", "Direction requires a strictly positive ON / negative OFF change.", line)
        for field in HEADERS[6:]:
            if field != "delta_rms" and row[field] < 0:
                error("nonnegative", f"{field} cannot be negative.", line)
        if row["type"] == "ON":
            if row["after_rms"] <= 0 or abs(row["startup_ratio"] - row["startup_peak"] / row["after_rms"]) > 2e-5:
                error("startup_consistency", "ON startup peak/RMS ratio is inconsistent.", line)
        elif row["type"] == "OFF" and any(row[f] != 0 for f in ["startup_peak", "startup_ratio", "startup_duration_ms"]):
            error("off_startup", "Current fixture expects zero OFF startup fields.", line)
        thd = math.hypot(*(row[f] for f in ["h3_ratio", "h5_ratio", "h7_ratio"]))
        if abs(row["thd"] - thd) > 3e-6:
            error("thd_consistency", "THD disagrees with stored harmonic ratios.", line)
        level = row["after_rms"] if row["type"] == "ON" else row["before_rms"]
        # Allow rounding propagation in very small RMS values.
        if level > 0 and abs(row["crest_factor"] - row["steady_peak"] / level) > 5e-4:
            error("crest_consistency", "Crest factor disagrees with peak/RMS beyond tolerance.", line)

    for fields in [("global_event",), ("session", "event")]:
        counts = Counter(tuple(row[f] for f in fields) for row in rows)
        if any(count > 1 for count in counts.values()):
            error("duplicate_id", f"Duplicate identifier: {', '.join(fields)}.")
    if set(row["global_event"] for row in rows) != set(range(1, 101)):
        error("global_ids", "Global event IDs must cover 1 through 100.")
    session_counts = Counter(row["session"] for row in rows)
    direction_counts = Counter(row["type"] for row in rows)
    report["summary"].update({
        "sessions": dict(sorted(session_counts.items())),
        "directions": dict(direction_counts),
        "appliances": sorted({row["appliance"] for row in rows}),
    })
    if session_counts != Counter({session: 20 for session in CONDITIONS}):
        error("session_counts", "Expected five sessions of 20 records each.")
    if direction_counts != Counter({"ON": 50, "OFF": 50}):
        error("direction_counts", "Expected 50 ON and 50 OFF records.")
    for session in CONDITIONS:
        selected = [row for row in rows if row["session"] == session]
        if set(row["event"] for row in selected) != set(range(1, 21)):
            error("session_event_ids", f"Session {session} must contain local IDs 1 through 20.")
        if Counter(row["type"] for row in selected) != Counter({"ON": 10, "OFF": 10}):
            error("session_directions", f"Session {session} must contain ten ON and ten OFF records.")
        if not selected:
            continue
        median_change = statistics.median(abs(row["delta_rms"]) for row in selected)
        for row in selected:
            reasons = []
            if abs(row["delta_rms"]) < 0.80 * median_change:
                reasons.append("Current change below 80% of this session's median magnitude.")
            if row["type"] == "OFF" and row["before_rms"] < 0.1:
                reasons.append("Near-zero OFF event: before_rms below provisional 0.1 A threshold.")
            if row["crest_factor"] > 3:
                reasons.append("Crest factor above provisional review threshold 3.")
            if row["thd"] > 0.1:
                reasons.append("THD fraction above provisional review threshold 0.1.")
            if row["startup_duration_ms"] not in {0, 20}:
                reasons.append("Startup duration outside this fixture's observed 0/20 ms values.")
            if reasons:
                report["review_candidates"].append({
                    "global_event": row["global_event"], "session": session,
                    "quality_status": "needs_review", "reasons": reasons,
                })
    report["magnitude_screening_only"] = [
        {"threshold_a": threshold,
         "at_or_above": sum(abs(row["delta_rms"]) >= threshold for row in rows),
         "below_threshold_ids": [row["global_event"] for row in rows if abs(row["delta_rms"]) < threshold]}
        for threshold in [0.1, 0.25, 0.5, 1.0]
    ]
    report["status"] = "fail" if report["errors"] else "pass_with_review_flags" if report["review_candidates"] else "pass"
    return report
