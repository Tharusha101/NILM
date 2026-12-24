"""Screen self-power feasibility from a DC input measurement or a stated scenario."""
import argparse
import csv
import json
import math
from pathlib import Path


def _positive(value, field):
    if not math.isfinite(value) or value <= 0:
        raise ValueError(f"{field} must be finite and positive")
    return value


def meter_power(energy_mwh, seconds):
    return 3600 * _positive(energy_mwh, "energy_mwh") / _positive(seconds, "seconds")


def trace_power(stream, sample_hz):
    """Trapezoidal integration of aligned DC samples. No interpolation across outages."""
    period = 1 / _positive(sample_hz, "sample_hz")
    rows = csv.DictReader(stream)
    fields = ["time_s", "voltage_v", "current_ma"]
    if rows.fieldnames != fields:
        raise ValueError("expected " + ",".join(fields))
    start = previous = None
    energy_mws = peak = last_power = 0.0
    for row in rows:
        if None in row or None in row.values():
            raise ValueError(f"invalid columns at line {rows.line_num}")
        t, v, i = (float(row[k]) for k in fields)
        if not all(map(math.isfinite, (t, v, i))) or v <= 0 or i < 0:
            raise ValueError(f"invalid DC sample at line {rows.line_num}")
        power = v * i  # V * mA = mW
        peak = max(peak, power)
        if previous is None:
            start = t
        else:
            dt = t - previous
            if not math.isclose(dt, period, rel_tol=0.0, abs_tol=period * .05):
                raise ValueError(f"check sample rate, gap or clock at line {rows.line_num}")
            energy_mws += dt * (last_power + power) / 2
        previous, last_power = t, power
    if previous is None or previous == start:
        raise ValueError("need at least two readings")
    seconds = previous - start
    return dict(seconds=seconds, energy_mwh=energy_mws / 3600,
                mean_mw=meter_power(energy_mws / 3600, seconds), observed_peak_mw=peak)


def budget(load_mw, gap_h, efficiency, harvest_mw=None):
    """One contiguous zero-harvest gap per day. All energy figures at storage."""
    _positive(load_mw, "load_mw")
    if not 0 < efficiency <= 1 or not 0 <= gap_h <= 24:
        raise ValueError("efficiency must be in (0, 1] and gap must be in [0, 24] hours")
    if harvest_mw is not None and (not math.isfinite(harvest_mw) or harvest_mw < 0):
        raise ValueError("harvest_mw must be finite and nonnegative")
    active = 24 - gap_h
    demand = load_mw / efficiency
    return dict(gap_h=gap_h, daily_demand_mwh=demand * 24,
                min_harvest_mw=demand * 24 / active if active else None,
                min_buffer_mwh=demand * gap_h,
                daily_margin_mwh=None if harvest_mw is None else harvest_mw * active - demand * 24)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--load-mw", type=float, help="assumed average device draw")
    source.add_argument("--meter-mwh", type=float, help="DC meter energy over --seconds")
    source.add_argument("--trace", type=Path, help="paired DC CSV at --sample-hz")
    parser.add_argument("--seconds", type=float)
    parser.add_argument("--sample-hz", type=float, help="DC analyzer sample rate")
    parser.add_argument("--efficiency", type=float, default=.8, help="storage to measured input")
    parser.add_argument("--gap-h", type=float, nargs="+", default=[0, 8, 12])
    parser.add_argument("--harvest-mw", type=float, help="net input at storage while available")
    args = parser.parse_args()
    if (args.meter_mwh is None) != (args.seconds is None):
        parser.error("use --meter-mwh and --seconds together")
    if (args.trace is None) != (args.sample_hz is None):
        parser.error("use --trace and --sample-hz together")
    try:
        if args.trace is not None:
            with args.trace.open(encoding="utf-8-sig", newline="") as stream:
                reading = dict(source="dc_trace", sample_hz=args.sample_hz,
                               **trace_power(stream, args.sample_hz))
        elif args.meter_mwh is not None:
            reading = dict(source="meter_total", seconds=args.seconds, energy_mwh=args.meter_mwh,
                           mean_mw=meter_power(args.meter_mwh, args.seconds))
        else:
            reading = dict(source="assumption", mean_mw=args.load_mw)
        cases = [budget(reading["mean_mw"], gap, args.efficiency, args.harvest_mw)
                 for gap in args.gap_h]
        print(json.dumps(dict(input=reading, efficiency=args.efficiency,
                              net_harvest_mw=args.harvest_mw, scenarios=cases),
                         indent=2, allow_nan=False))
    except (OSError, ValueError, csv.Error) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
