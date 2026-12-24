"""E5: measured on-device cost of the deployed v4 model, from the board's own logs.

    python -m experiments.device_cost experiments/runs/device_cost.json

inference_us is timed on the ESP32-C3 (160 MHz) around feature extraction + forest +
tracker update for ON events (NILM_Monitor.ino). Only events logged with model v4
and an accepted/rejected classification are counted. max_gap_us is the largest gap
between ADC samples during the capture (nominal 250 us at 4 kHz).
Model memory is computed from the generated header (12-byte nodes, 9-byte leaves).
"""
import argparse
import json
import re
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
LOGS = ROOT / "data/local/logs"
HEADER = ROOT / "firmware/nilm_monitor/NILM_Monitor/model_v4.h"
NODE_BYTES, LEAF_BYTES = 12, 9  # struct Node {float; short; short; uchar} padded; uint8 x 9 classes


def events():
    for log in sorted(LOGS.glob("*.log")):
        for line in log.read_text(encoding="utf-8", errors="replace").splitlines():
            i = line.find("{")
            if i < 0 or '"type":"event"' not in line:
                continue
            try:
                e = json.loads(line[i:])
            except json.JSONDecodeError:
                continue
            e["_log"] = log.name
            yield e


def model_memory():
    text = HEADER.read_text()
    nodes = len(re.findall(r"^\{[^}]*\},?$", text.split("NODES[]={", 1)[1].split("};", 1)[0], re.M))
    leaves = text.split("LEAVES[][CLASS_COUNT]={", 1)[1].split("};", 1)[0].count("{")
    trees = int(re.search(r"TREE_COUNT=(\d+)", text).group(1))
    return dict(trees=trees, nodes=nodes, leaves=leaves, node_bytes=nodes * NODE_BYTES,
                leaf_bytes=leaves * LEAF_BYTES, roots_bytes=trees * 2,
                total_bytes=nodes * NODE_BYTES + leaves * LEAF_BYTES + trees * 2)


def stats(v):
    v = np.asarray(v, float)
    return dict(n=int(len(v)), median=float(np.median(v)), p95=float(np.percentile(v, 95)),
                max=float(v.max()), min=float(v.min()))


def main(dest):
    ev = list(events())
    on_v4 = [e for e in ev if e.get("dir") == "on" and str(e.get("model", "")).startswith("v4")
             and "score" in e and "inference_us" in e]
    gaps = [e["capture"]["max_gap_us"] for e in ev if "capture" in e]
    res = dict(
        board="ESP32-C3 SuperMini, 160 MHz, Arduino core (see firmware/nilm_monitor/platformio.ini)",
        inference_us_on_events_v4=stats([e["inference_us"] for e in on_v4]),
        models_seen=sorted({e.get("model") for e in ev if e.get("model")}),
        analysis_ms=stats([e["analysis_ms"] for e in ev if "analysis_ms" in e]) if any("analysis_ms" in e for e in ev) else None,
        capture_max_gap_us=stats(gaps),
        captures_with_late_samples=int(sum(e["capture"].get("late", 0) > 0 for e in ev if "capture" in e)),
        captures_clipped=int(sum(e["capture"].get("clipped", 0) > 0 for e in ev if "capture" in e)),
        model_memory=model_memory(),
        firmware_build_bytes=dict(static_ram=94092, flash=626380, ram_total=327680, flash_total=1310720,
                                  source="pio run, docs/PROGRAMME.md (deadline-fix build)"),
    )
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(json.dumps(res, indent=2) + "\n")
    print(json.dumps(res, indent=2))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("output", type=Path)
    main(cli.parse_args().output)
