"""Provisional current-change detector for chronological RMS windows."""
import csv
import math
from dataclasses import asdict, dataclass


@dataclass(frozen=True)
class DetectorConfig:
    trigger_a: float = 0.5
    release_a: float = 0.15
    persistence_windows: int = 3
    warmup_windows: int = 5
    lockout_windows: int = 2
    baseline_alpha: float = 0.05

    def __post_init__(self):
        if not all(math.isfinite(v) for v in [self.trigger_a, self.release_a, self.baseline_alpha]):
            raise ValueError("Configuration must contain finite numbers.")
        if not 0 <= self.release_a < self.trigger_a:
            raise ValueError("Require 0 <= release_a < trigger_a.")
        if not 0 < self.baseline_alpha <= 1:
            raise ValueError("baseline_alpha must lie in (0, 1].")
        for name in ["persistence_windows", "warmup_windows", "lockout_windows"]:
            value = getattr(self, name)
            if isinstance(value, bool) or not isinstance(value, int) or value < (0 if name == "lockout_windows" else 1):
                raise ValueError(f"Invalid {name}.")


class EventDetector:
    def __init__(self, config=None):
        self.config = config or DetectorConfig()
        self.baseline = None
        self.warmup = []
        self.candidate = []
        self.direction = None
        self.lockout = 0
        self.last_time = None

    def push(self, timestamp_s, rms_a):
        """Consume one RMS window; return an event dict or None.

        Window timestamps denote their ends. A stable initial load is required.
        The baseline freezes above release_a; confirmation requires
        persistence_windows consecutive observations above trigger_a.
        """
        if not math.isfinite(timestamp_s) or not math.isfinite(rms_a) or rms_a < 0:
            raise ValueError("Timestamps and RMS must be finite; RMS cannot be negative.")
        if self.last_time is not None and timestamp_s <= self.last_time:
            raise ValueError("Timestamps must be strictly increasing.")
        self.last_time = timestamp_s
        cfg = self.config
        if self.baseline is None:
            self.warmup.append(rms_a)
            if len(self.warmup) == cfg.warmup_windows:
                self.baseline = sum(self.warmup) / len(self.warmup)
            return None
        if self.lockout:
            self.lockout -= 1
            return None
        delta = rms_a - self.baseline
        direction = "ON" if delta > 0 else "OFF"
        if abs(delta) <= cfg.release_a:
            self.candidate.clear()
            self.direction = None
            self.baseline += cfg.baseline_alpha * delta
            return None
        if abs(delta) < cfg.trigger_a:
            self.candidate.clear()
            # Freeze the baseline inside the hysteresis band.
            return None
        if direction != self.direction:
            self.candidate.clear()
        self.direction = direction
        self.candidate.append((timestamp_s, rms_a))
        if len(self.candidate) < cfg.persistence_windows:
            return None
        after = sum(value for _, value in self.candidate) / len(self.candidate)
        event = {
            "type": direction, "first_changed_window_end_s": self.candidate[0][0],
            "confirmed_timestamp_s": timestamp_s, "before_rms": self.baseline,
            "after_rms": after, "delta_rms": after - self.baseline,
        }
        self.baseline = after
        self.candidate.clear()
        self.direction = None
        self.lockout = cfg.lockout_windows
        return event


def read_windows(path, input_format="rms", sample_rate_hz=4000, window_samples=80):
    """Read RMS windows or calibrated signed current; no ADC conversion assumed.

    Current must already be calibrated and bias corrected. Final partial windows
    fail explicitly instead of being silently discarded.
    """
    if input_format not in {"rms", "samples"}:
        raise ValueError("input_format must be rms or samples.")
    if not math.isfinite(sample_rate_hz) or sample_rate_hz <= 0:
        raise ValueError("sample_rate_hz must be positive and finite.")
    if isinstance(window_samples, bool) or not isinstance(window_samples, int) or window_samples < 1:
        raise ValueError("window_samples must be a positive integer.")
    field = "rms_a" if input_format == "rms" else "current_a"
    previous = None
    count = 0
    block = []
    with open(path, newline="", encoding="utf-8-sig") as stream:
        reader = csv.DictReader(stream)
        if reader.fieldnames != ["timestamp_s", field]:
            raise ValueError(f"Expected headers timestamp_s,{field}; event-summary CSVs are not time series.")
        for line, row in enumerate(reader, 2):
            if None in row or any(value is None for value in row.values()):
                raise ValueError(f"Wrong column count at line {line}.")
            try:
                timestamp, value = float(row["timestamp_s"]), float(row[field])
            except (TypeError, ValueError) as exc:
                raise ValueError(f"Invalid number at line {line}.") from exc
            if not math.isfinite(timestamp) or not math.isfinite(value):
                raise ValueError(f"Non-finite value at line {line}.")
            if previous is not None:
                interval = timestamp - previous
                if interval <= 0:
                    raise ValueError("Timestamps must be strictly increasing.")
                expected_interval = (1 if input_format == "samples" else window_samples) / sample_rate_hz
                if abs(interval - expected_interval) > expected_interval * 0.1:
                    raise ValueError(f"Timing gap/jitter exceeds 10% at line {line}; split discontinuous captures.")
            previous = timestamp
            count += 1
            if input_format == "rms":
                if value < 0:
                    raise ValueError("RMS cannot be negative.")
                yield timestamp, value
            else:
                block.append(value)
                if len(block) == window_samples:
                    yield timestamp, math.hypot(*block) / math.sqrt(window_samples)
                    block.clear()
    if not count:
        raise ValueError("Capture contains no data.")
    if block:
        raise ValueError("Incomplete final sample window; retain raw data and prepare an explicit trimmed copy.")


def detect(windows, config=None):
    detector = EventDetector(config)
    events = []
    count = 0
    for timestamp, rms in windows:
        count += 1
        event = detector.push(timestamp, rms)
        if event:
            events.append(event)
    if count < detector.config.warmup_windows:
        raise ValueError("Capture shorter than detector warmup.")
    return {"config": asdict(detector.config), "window_count": count,
            "event_count": len(events), "events": events,
            "pending_candidate_windows": len(detector.candidate),
            "appliance_classification": "not performed"}
