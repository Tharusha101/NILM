"""One command from new labelled board data to updated results.

    python -m experiments.refresh experiments/runs/refresh-YYYYMMDD
    python -m experiments.refresh RUN --only e5        # fast check (~seconds)
    python -m experiments.refresh RUN --check          # prerequisites + data check only

Steps (nothing outside RUN is written unless --promote is given):
  1. prerequisites: logs, labels, the existing feature table (its public rows are reused,
     never recomputed), native_extract.exe (built with clang++ if missing);
  2. tools/check_data.py on data/local;
  3. local feature rows re-extracted from the logs' raw dumps through the same device path as
     ml/model_v4/extract_features.py (quantise -> background.h -> feature_v4.h);
  4. RUN/features_v4.csv = old public rows + new local rows;
  5. experiments.study on that table -> RUN/study/study.json (+ e2_scores.csv);
  6. experiments.figures -> RUN/figures (the paper's figures are not touched);
  7. RUN/changes.json and a printed before/after table of local events.

Local rows of events already in the old table are reused unchanged (same source, label, group),
so only new or relabelled events are extracted; --recompute-local extracts all of them again.
Per-event random draws come from a seed derived from the event's source, so a row does not depend
on which other events exist. The "background" variant needs the public snippet cache
(ml/model_v4/snippets, gitignored): without it new events get clean + gain rows only, which the
report says explicitly.
--promote copies the new table over ml/model_v4/reports/features_v4.csv; the model
(ml/model_v4/train.py, verify.py) is NOT retrained by this script.
"""
import argparse
import csv
import hashlib
import json
import shutil
import subprocess
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
V4 = ROOT / "ml/model_v4"
TABLE = V4 / "reports/features_v4.csv"
EXE = V4 / "native_extract.exe"
CLANG = "C:/Program Files/LLVM/bin/clang++.exe"
LOCAL = ROOT / "data/local"
BUILD_CMD = ["-std=c++17", "-O2", "-ffp-contract=off", "-D_CRT_SECURE_NO_WARNINGS",
             "native_extract.cpp", "-o", "native_extract.exe"]


# ------------------------------------------------------------------ prerequisites
def find_clang(which=shutil.which, exists=lambda p: Path(p).exists()):
    return CLANG if exists(CLANG) else which("clang++")


def check_prerequisites(root=ROOT, which=shutil.which, exists=lambda p: Path(p).exists(), need_extractor=True):
    """List of (name, status, advice); status is 'ok', 'missing' (blocks the run), 'buildable'
    (missing but clang++ can build it) or 'optional' (missing, run degrades and says so)."""
    v4, local = Path(root) / "ml/model_v4", Path(root) / "data/local"
    out = []

    def add(name, ok, advice, level="missing"):
        out.append((name, "ok" if ok else level, "" if ok else advice))

    logs = list((local / "logs").glob("*.log")) if exists(local / "logs") else []
    add("board logs (data/local/logs/*.log)", bool(logs), "copy the recorded .log files into data/local/logs")
    add("data/local/labels.csv", exists(local / "labels.csv"), "label events as described in data/README.md")
    add("data/local/sessions.csv", exists(local / "sessions.csv"), "one row per log file (data/README.md)")
    add("tools/check_data.py", exists(Path(root) / "tools/check_data.py"), "restore tools/check_data.py from git")
    add("existing feature table (public rows)", exists(v4 / "reports/features_v4.csv"),
        "git checkout ml/model_v4/reports/features_v4.csv (public rows cannot be rebuilt without the public "
        "waveform cache; see ml/model_v4/README.md)")
    add("ml/model_v4/train_report.json", exists(v4 / "reports/train_report.json"),
        "git checkout ml/model_v4/reports/train_report.json")
    if need_extractor:
        clang = find_clang(which, exists)
        if exists(v4 / "native_extract.exe"):
            out.append(("native_extract.exe", "ok", ""))
        elif clang:
            out.append(("native_extract.exe", "buildable",
                        f'will build: cd ml/model_v4 && "{clang}" ' + " ".join(BUILD_CMD)))
        else:
            out.append(("native_extract.exe", "missing",
                        'install LLVM (clang++) then: cd ml/model_v4 && "C:/Program Files/LLVM/bin/clang++.exe" '
                        + " ".join(BUILD_CMD) + "   (-ffp-contract=off is required: the PC must match the "
                        "board's float arithmetic)"))
    add("public snippet cache (ml/model_v4/snippets/*.npz)", bool(exists(v4 / "snippets") and
        any(p.name != "local.npz" for p in (v4 / "snippets").glob("*.npz"))),
        "optional: without it new local events get clean + gain rows only (no background variant); rebuild it "
        "with ml/model_v4/sources/whited.py and sources/tdha.py", level="optional")
    return out


def blocking(problems):
    return [p for p in problems if p[1] == "missing"]


def build_extractor(clang=None):
    clang = clang or find_clang()
    if not clang:
        raise RuntimeError("clang++ not found; see the advice from check_prerequisites")
    r = subprocess.run([clang, *BUILD_CMD], cwd=V4, capture_output=True, text=True)
    if r.returncode or not EXE.exists():
        raise RuntimeError("building native_extract.exe failed:\n" + r.stdout + r.stderr)
    return EXE


# ------------------------------------------------------------------ data helpers
def read_table(path):
    with open(path, encoding="utf-8", newline="") as f:
        r = csv.DictReader(f)
        return list(r), list(r.fieldnames)


def write_table(path, rows, fields):
    with open(path, "w", newline="", encoding="utf-8") as f:  # csv default CRLF, as extract_features.py
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)


def event_seed(source):
    """Stable per-event seed: a row never depends on which other events are in the table."""
    return int.from_bytes(hashlib.sha256(source.encode()).digest()[:8], "little")


def local_snippets(local_mod):
    """[(x, meta)] for every labelled, usable ON event; same selection as sources/local.py main().
    Returns (snippets, not_used). Raises on two labels that would share one source id."""
    xs, not_used, seen = [], [], {}
    for (name, boot, n), (label, appliance) in sorted(local_mod.LABELS.items()):
        source = f"LOCAL/{name}#{n}"
        if source in seen:
            raise ValueError(f"{source}: boots {seen[source]} and {boot} share one source id "
                             "(event numbers restart at each boot); the table key must be extended in "
                             "sources/local.py and extract_features.py first")
        seen[source] = boot
        found = local_mod.events_with_raw(local_mod.LOGS / name, boot).get(n)
        if found is None:
            not_used.append((name, boot, n, "no complete raw dump"))
            continue
        j, x = found
        if j.get("late_trigger") or not j["capture"]["ok"]:
            not_used.append((name, boot, n, "late/bad capture"))
            continue
        xs.append((x, dict(label=label, mode=appliance, source=source, group=f"LOCAL_{appliance}_{name[:-4]}_{n}",
                           dataset="LOCAL")))
    return xs, not_used


def background_pool(ef):
    """The same pool extract_features.main() draws backgrounds from, from the public snippets
    only (local.npz is skipped so new local events cannot change it). None if the cache is absent."""
    import numpy as np
    if not any(p.name != "local.npz" for p in ef.SNIP.glob("*.npz")):
        return None
    sys.path.insert(0, str(V4))
    xs, meta = ef.load_snippets()
    keep = [i for i, m in enumerate(meta) if m["dataset"] != "LOCAL"]
    xs, meta = xs[keep], [meta[i] for i in keep]
    rng = np.random.default_rng(20260924)
    pool = []
    for c in ef.BG_LABELS:
        idx = [i for i, m in enumerate(meta) if m["label"] == c and np.sqrt(np.mean(xs[i][2800:4400] ** 2)) > 0.08]
        for i in rng.permutation(idx)[:6]:
            pool.append((c, meta[i]["group"], ef.template(xs[i][2800:4400].astype(float))))
    return pool


def extract_local(new, pool, ef, workdir):
    """Feature rows (dicts) for new local snippets via native_extract.exe, 3 variants if the
    pool exists else clean + gain."""
    import numpy as np
    names = ef.feature_names()
    records, rows = [], []
    for x, m in new:
        rng = np.random.default_rng(event_seed(m["source"]))
        base = dict(dataset="LOCAL", source=m["source"], label=m["label"], group=m["group"], mode=m["mode"])
        period = ef.period(x[2800:4400])
        records.append(ef.quantise(x, rng))
        rows.append(dict(base, variant="clean", bg_label="", gain=1.0))
        if pool:
            choices = [p for p in pool if p[1] != m["group"]]
            c, _, tp = choices[rng.integers(len(choices))]
            n = np.arange(ef.BUF)
            wob = 1 + 0.01 * np.sin(2 * np.pi * n / (4000 * rng.uniform(1.5, 4)) + rng.uniform(0, 6.28))
            records.append(ef.quantise(x + tp(n / period + rng.random()) * wob, rng))
            rows.append(dict(base, variant="background", bg_label=c, gain=1.0))
        gain = float(rng.uniform(0.9, 1.1))
        records.append(ef.quantise(x * gain, rng))
        rows.append(dict(base, variant="gain", bg_label="", gain=round(gain, 4)))
    if not rows:
        return []
    path = Path(workdir) / "records.bin"
    with open(path, "wb") as f:
        for r in records:
            np.array([ef.BUF, *ef.SEARCH], dtype="<u4").tofile(f)
            np.array([4000], dtype="<f4").tofile(f)
            r.tofile(f)
    out = subprocess.run([str(EXE), str(path)], capture_output=True, text=True, check=True).stdout.splitlines()
    if len(out) != len(rows):
        raise RuntimeError(f"native_extract returned {len(out)} lines for {len(rows)} records")
    for row, line in zip(rows, out):
        v = line.split(",")
        row.update(zip(ef.DIAG, v[:9]))
        row.update(zip(names, v[9:]))
        row["reason"] = ef.STATUS[int(v[0])]
        if not row["reason"] and float(row["stability"]) > ef.STABILITY_MAX:
            row["reason"] = "unstable_steady_window"
    return rows


def merge_tables(old_rows, snippets, reuse=True):
    """(rows_to_keep_local, snippets_to_extract): old local rows are reused for events that still
    have the same source, label, mode and group (unless reuse is False)."""
    old_local = {}
    for r in old_rows:
        if r["dataset"] == "LOCAL":
            old_local.setdefault(r["source"], []).append(r)
    kept, new = [], []
    for x, m in snippets:
        prev = old_local.get(m["source"])
        same = prev and all((r["label"], r["mode"], r["group"]) == (m["label"], m["mode"], m["group"]) for r in prev)
        if reuse and same:
            kept += prev
        else:
            new.append((x, m))
    return kept, new


# ------------------------------------------------------------------ reporting
def sessions_map():
    with open(LOCAL / "sessions.csv", encoding="utf-8", newline="") as f:
        return {r["log_file"]: r for r in csv.DictReader(f)}


def event_counts(rows, sessions):
    """Usable clean local events per appliance / day / house (rows are table dicts)."""
    ev = [r for r in rows if r["dataset"] == "LOCAL" and r["variant"] == "clean" and not r["reason"]]
    log = lambda r: r["source"].removeprefix("LOCAL/").split("#")[0]
    return {"total": len(ev),
            "per_appliance": dict(Counter(r["mode"] for r in ev)),
            "per_day": dict(Counter(sessions.get(log(r), {}).get("date", "") or "unknown" for r in ev)),
            "per_house": dict(Counter(sessions.get(log(r), {}).get("house", "") or "unknown" for r in ev))}


def diff_counts(before, after):
    out = {}
    for key in ("per_appliance", "per_day", "per_house"):
        names = sorted(set(before[key]) | set(after[key]))
        out[key] = {n: [before[key].get(n, 0), after[key].get(n, 0)] for n in names}
    out["total"] = [before["total"], after["total"]]
    return out


def format_changes(d):
    lines = ["local events (usable, clean variant)      before -> after"]
    for key, title in (("per_appliance", "appliance"), ("per_day", "day"), ("per_house", "house")):
        for n, (b, a) in d[key].items():
            lines.append(f"  {title:9s} {n:28s} {b:4d} -> {a:4d}" + ("   (+%d)" % (a - b) if a != b else ""))
    lines.append(f"  {'total':38s} {d['total'][0]:4d} -> {d['total'][1]:4d}")
    return "\n".join(lines)


# ------------------------------------------------------------------ main
def main(argv=None):
    cli = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    cli.add_argument("run", type=Path, help="new run directory")
    cli.add_argument("--check", action="store_true", help="only check prerequisites and data, then stop")
    cli.add_argument("--only", default=None, help="passed to experiments.study (e.g. e5)")
    cli.add_argument("--recompute-local", action="store_true", help="re-extract every local event")
    cli.add_argument("--promote", action="store_true", help="overwrite ml/model_v4/reports/features_v4.csv")
    cli.add_argument("--skip-study", action="store_true")
    cli.add_argument("--skip-figures", action="store_true")
    args = cli.parse_args(argv)
    from experiments import study
    try:
        only = study.parse_only(args.only) if args.only else None
    except ValueError as e:
        cli.error(str(e))

    problems = check_prerequisites()
    for name, status, advice in problems:
        print(f"[{status:9s}] {name}" + (f"\n            {advice}" if advice else ""))
    if blocking(problems):
        print("\nCannot continue: fix the [missing] items above.")
        return 2
    if any(n == "native_extract.exe" and s == "buildable" for n, s, _ in problems):
        print("building native_extract.exe ...")
        try:
            build_extractor()
        except RuntimeError as e:
            print(e)
            return 2

    r = subprocess.run([sys.executable, str(ROOT / "tools/check_data.py")], cwd=ROOT, capture_output=True, text=True)
    print(r.stdout.strip() or r.stderr.strip())
    if r.returncode:
        print("tools/check_data.py failed: fix data/local first.")
        return 2
    if args.check:
        return 0
    if args.run.exists():
        print(f"{args.run} already exists; choose a new directory")
        return 2
    args.run.mkdir(parents=True)

    sys.path.insert(0, str(V4 / "sources"))
    sys.path.insert(0, str(ROOT))
    import local as local_mod
    from ml.model_v4 import extract_features as ef

    old_rows, fields = read_table(TABLE)
    snippets, not_used = local_snippets(local_mod)
    for item in not_used:
        print("not used:", item)
    kept, new = merge_tables(old_rows, snippets, reuse=not args.recompute_local)
    pool = background_pool(ef) if new else None
    mode = "no new events" if not new else ("clean+background+gain" if pool else "clean+gain only (no public snippet cache)")
    print(f"local events: {len(snippets)} usable, {len(snippets) - len(new)} reused, {len(new)} extracted ({mode})")
    new_rows = extract_local(new, pool, ef, args.run)
    order = {m["source"]: i for i, (_, m) in enumerate(snippets)}
    local_rows = sorted(kept + new_rows, key=lambda r: (order[r["source"]], ["clean", "background", "gain"].index(r["variant"])))
    public_rows = [r for r in old_rows if r["dataset"] != "LOCAL"]
    first_local = next((i for i, r in enumerate(old_rows) if r["dataset"] == "LOCAL"), 0)
    rows = public_rows[:first_local] + local_rows + public_rows[first_local:]
    table = args.run / "features_v4.csv"
    write_table(table, rows, fields)

    sessions = sessions_map()
    changes = {"before": event_counts(old_rows, sessions), "after": event_counts(rows, sessions)}
    changes["diff"] = diff_counts(changes["before"], changes["after"])
    changes.update({"background_variant": bool(pool) if new else "n/a", "extracted_events": len(new),
                    "reused_events": len(snippets) - len(new), "not_used": [list(x) for x in not_used],
                    "rejected_new_rows": dict(Counter(r["reason"] for r in new_rows if r["reason"])),
                    "table_sha256": hashlib.sha256(table.read_bytes()).hexdigest()})
    (args.run / "changes.json").write_text(json.dumps(changes, indent=2) + "\n")
    print(format_changes(changes["diff"]))

    if not args.skip_study:
        cmd = [sys.executable, "-m", "experiments.study", str(args.run / "study"), "--table", str(table)]
        if only:
            cmd += ["--only", ",".join(only)]
        print("running:", " ".join(cmd), flush=True)
        if subprocess.run(cmd, cwd=ROOT).returncode:
            print("study failed")
            return 1
        full = not only or {"e1", "e2", "e3", "e4"} <= set(only)
        if not args.skip_figures and full:
            from experiments import figures
            figures.OUT = args.run / "figures"
            figures.main(args.run / "study")
        elif not args.skip_figures:
            print("figures skipped: they need E1-E4 (run without --only)")
    if args.promote:
        shutil.copyfile(table, TABLE)
        print(f"promoted {table} -> {TABLE}; retrain with ml/model_v4/train.py and verify.py before shipping a model")
    else:
        print(f"table kept at {table} (features_v4.csv unchanged; --promote to replace it)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
