"""Experiments for the paper (paper/). One command, fixed seeds, one JSON out.

    python -m experiments.study experiments/runs/study-001

Inputs: the tracked v4 feature table only (no public waveform cache, no board).
All public evaluation holds out whole appliance units (groups); every variant of a
held-out unit (clean / synthetic background / gain) stays on the test side.

E1  Device-path augmentation: which training variants transfer to the real board?
E2  Open-set rejection: confidence vs distance scores, at matched known coverage.
E3  Few-shot adaptation with k labelled events per local appliance.
E4  Feature-group ablation.
E5  Leave-one-day-out / leave-one-house-out on local board events (needs >= 2 days / houses).

Options: --only e5 (comma list) runs selected experiments; --table PATH uses another feature
table (experiments/refresh.py writes one after new board data).

Local events (26, one board, two days, labels reported by the user) are a small,
non-independent sample. Intervals below resample whole appliances/units, not events.
"""
import argparse
import csv
import hashlib
import json
import platform
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd
import sklearn
from scipy.spatial.distance import cdist
from sklearn.cluster import KMeans
from sklearn.metrics import f1_score, roc_auc_score
from sklearn.preprocessing import StandardScaler

from ml.model_v4 import train as v4

REPORT = json.loads((v4.OUT / "train_report.json").read_text())
FEATURES, CLASSES, SPEC = REPORT["features"], REPORT["classes"], REPORT["selected"]
TABLE = v4.OUT / "features_v4.csv"
SEED = REPORT["seed"]
SEEDS = [SEED + i for i in range(5)]
B = 1000  # bootstrap resamples
ROOT = Path(__file__).resolve().parents[1]
SESSIONS = ROOT / "data/local/sessions.csv"
EXPERIMENTS = ("e1", "e2", "e3", "e4", "e5")

GROUPS = {  # feature families for E4 (indices into FEATURES)
    "amplitude": ["steady_rms_a", "steady_peak_a", "crest_factor", "h1_peak_a"],
    "harmonic_mag": ["h3_ratio", "h5_ratio", "h7_ratio", "thd_h3_h5_h7", "h2_ratio", "h4_ratio",
                     "h6_ratio", "h9_ratio", "h11_ratio", "h13_ratio", "thd_h2_h13"],
    "harmonic_phase": ["h3_cos", "h3_sin", "h5_cos", "h5_sin", "h7_cos", "h7_sin"],
    "shape": ["dc_ratio", "form_factor", "half_asymmetry", "conduction_fraction"],
    "startup": ["startup_peak_ratio", "cycle1_ratio", "cycle2_ratio", "cycle3_ratio",
                "cycle5_ratio", "cycle10_ratio", "settle_cycles"],
}
assert sorted(sum(GROUPS.values(), [])) == sorted(FEATURES)

# Local appliance -> class used by the model (blender = universal motor = Mixer).
LOCAL_CLASS = {"Kettle": "Heater", "Toaster": "Heater", "Heater": "Heater", "Fan": "Fan", "Blender": "Mixer"}


def session_info(path=SESSIONS):
    """log file name -> {"date", "house"} (blank strings stay blank)."""
    with open(path, encoding="utf-8", newline="") as f:
        return {r["log_file"]: {"date": r.get("date", "").strip(), "house": r.get("house", "").strip()}
                for r in csv.DictReader(f)}


def load(table=None):
    df = pd.read_csv(table or TABLE, keep_default_na=False)
    ok = df.reason == ""
    for term in v4.EXCLUDE_SOURCES:
        ok &= ~df.source.str.contains(term, regex=False)
    df = df.loc[ok].reset_index(drop=True)
    df[FEATURES] = df[FEATURES].astype(np.float32)
    df["target"] = df.label.replace(REPORT["class_map"])
    df["known"] = df.target.isin(CLASSES)
    df["local"] = df.dataset == "LOCAL"
    # A local "unit" is the physical appliance, not the event.
    df["unit"] = df.group.where(~df.local, "local/" + df["mode"])
    df["event"] = df.source  # all variants of one capture share the source
    # Day and house of a local event: its log file's row in sessions.csv; "" if unknown.
    info = session_info()
    log = df.source.str.removeprefix("LOCAL/").str.split("#").str[0]
    for field in ("date", "house"):
        df[field] = [info.get(l, {}).get(field, "") if loc else "" for l, loc in zip(log, df.local)]
    # Local events whose log file has no sessions.csv row are never held out by E5: say so.
    missing = sorted(set(l for l, loc in zip(log, df.local) if loc and l not in info))
    df.attrs["local_logs_without_session"] = missing
    if missing:
        print(f"WARNING: {len(missing)} local log file(s) have no row in data/local/sessions.csv "
              f"({', '.join(missing)}); their events stay in every E5 training fold and are never held out",
              file=sys.stderr)
    return df


def parse_only(text):
    """Validated, ordered tuple of experiment names from a comma list (spaces/case ignored);
    ValueError if empty or unknown."""
    chosen = tuple(x.strip().lower() for x in text.split(",") if x.strip())
    if not chosen or any(x not in EXPERIMENTS for x in chosen):
        raise ValueError(f"--only takes a comma list of {', '.join(EXPERIMENTS)}")
    return tuple(x for x in EXPERIMENTS if x in chosen)


def public_folds(df):
    """Three folds of whole public units, balanced per class (same rule as benchmark.py)."""
    pub = df[df.known & ~df.local & (df.variant == "clean")]
    units = pub[["target", "unit"]].drop_duplicates().sort_values(["target", "unit"])
    assert not units.unit.duplicated().any()
    fold = dict(zip(units.unit, units.groupby("target").cumcount() % 3))
    return df.unit.map(fold)


def fit(train, seed, cols=FEATURES):
    model = v4.build(dict(SPEC), jobs=-1)
    model.set_params(random_state=seed)
    y, g = train.target.to_numpy(), train.unit.to_numpy()
    model.fit(train[cols].to_numpy(np.float32), y, sample_weight=v4.weights(y, g))
    return model


def predict(model, test, cols=FEATURES):
    p = np.zeros((len(test), len(CLASSES)))
    p[:, [CLASSES.index(c) for c in model.classes_]] = model.predict_proba(test[cols].to_numpy(np.float32))
    return p


def boot(values_by_unit, rng, stat=np.mean):
    """Percentile 95% interval, resampling units. values_by_unit: array of per-unit values."""
    v = np.asarray(values_by_unit, dtype=float)
    idx = rng.integers(0, len(v), (B, len(v)))
    s = np.array([stat(v[i]) for i in idx])
    return [float(np.percentile(s, 2.5)), float(np.percentile(s, 97.5))]


def unit_balanced(test, correct):
    """Mean over units of per-unit accuracy, then over classes (each class equal)."""
    t = test.assign(c=np.asarray(correct, float))
    per_unit = t.groupby(["target", "unit"]).c.mean()
    return float(per_unit.groupby(level=0).mean().mean()), per_unit


# ---------------------------------------------------------------- E1
AUG = {"clean": ["clean"], "clean+gain": ["clean", "gain"],
       "clean+background": ["clean", "background"], "all (v4)": ["clean", "gain", "background"]}


def e1(df, fold, rng):
    pub = df[df.known & ~df.local]
    local = df[df.local & (df.variant == "clean")]
    unknown = df[~df.known & ~df.local & (df.variant == "clean")]
    out = {}
    for name, variants in AUG.items():
        res = {"public": {v: [] for v in ("clean", "gain", "background")}, "local_acc": [],
               "local_cov": [], "local_ok": [], "unknown_far": []}
        local_units = []
        for seed in SEEDS:
            pred_rows = []
            for k in range(3):
                train = pub[(fold[pub.index] != k) & pub.variant.isin(variants)]
                test = pub[fold[pub.index] == k]
                p = predict(fit(train, seed), test)
                pred_rows.append(test.assign(best=np.array(CLASSES)[p.argmax(1)]))
            pr = pd.concat(pred_rows)
            for v in res["public"]:
                t = pr[pr.variant == v]
                res["public"][v].append(f1_score(t.target, t.best, average="macro"))
            model = fit(pub[pub.variant.isin(variants)], seed)
            p = predict(model, local)
            best, acc = np.array(CLASSES)[p.argmax(1)], v4.gate(p)
            ok = best == local.target.to_numpy()
            res["local_acc"].append(float(ok.mean()))
            res["local_cov"].append(float(acc.mean()))
            res["local_ok"].append(float((ok & acc).mean()))
            local_units.append(local.assign(c=ok).groupby("unit").c.mean())
            pu = predict(model, unknown)
            a = pd.Series(v4.gate(pu), index=unknown.index)
            res["unknown_far"].append(float(a.groupby(unknown.target).mean().mean()))
        lu = pd.concat(local_units, axis=1).mean(axis=1)
        out[name] = {
            "public_macro_f1": {v: [float(np.mean(x)), float(np.std(x))] for v, x in res["public"].items()},
            "local_accuracy": [float(np.mean(res["local_acc"])), float(np.std(res["local_acc"]))],
            "local_accuracy_ci_units": boot(lu.to_numpy(), rng),
            "local_per_unit": lu.round(3).to_dict(),
            "local_coverage": float(np.mean(res["local_cov"])),
            "local_accepted_correct": float(np.mean(res["local_ok"])),
            "unknown_type_far": [float(np.mean(res["unknown_far"])), float(np.std(res["unknown_far"]))],
        }
        print("E1", name, {k: v for k, v in out[name].items() if k != "local_per_unit"}, flush=True)
    return out


# ---------------------------------------------------------------- E2
class Scores:
    """Known-ness scores, higher = more confident the event is a known class.
    Distances use the training rows only (standardised features)."""

    def __init__(self, train, seed, prototypes=8):
        self.scale = StandardScaler().fit(train[FEATURES].to_numpy(np.float32))
        z = self.scale.transform(train[FEATURES].to_numpy(np.float32))
        y = train.target.to_numpy()
        self.ref = {c: z[y == c] for c in np.unique(y)}
        zn = z / np.linalg.norm(z, axis=1, keepdims=True)
        self.ref_l2 = zn
        self.proto = {}
        for c, zc in self.ref.items():
            m = min(prototypes, len(np.unique(zc, axis=0)))
            self.proto[c] = KMeans(m, n_init=4, random_state=seed).fit(zc).cluster_centers_
        self.n_proto = sum(len(v) for v in self.proto.values())

    def __call__(self, test, prob):
        z = self.scale.transform(test[FEATURES].to_numpy(np.float32))
        o = np.sort(prob, axis=1)
        best = np.array(CLASSES)[prob.argmax(1)]
        knn = np.full(len(z), np.inf)
        proto = np.full(len(z), np.inf)
        for c in np.unique(best):
            m = best == c
            if c in self.ref:
                knn[m] = cdist(z[m], self.ref[c]).min(1)
                proto[m] = cdist(z[m], self.proto[c]).min(1)
        zn = z / np.linalg.norm(z, axis=1, keepdims=True)
        l2nn = 1 - (zn @ self.ref_l2.T).max(1)  # cosine distance to the nearest training row
        return {"msp": o[:, -1], "margin": o[:, -1] - o[:, -2], "knn": -knn,
                "l2nn": -l2nn, "proto": -proto,
                # simple fusion: probability times a distance kernel (no tuning on test data)
                "msp*proto": o[:, -1] * np.exp(-proto / np.median(proto[np.isfinite(proto)]))}


def far_at_coverage(sk, su, unknown_type, cov):
    """Threshold set on the known scores so `cov` of known events are answered;
    returns type-weighted false acceptance of unknowns at that threshold."""
    thr = np.quantile(sk, 1 - cov)
    acc = su >= thr
    return float(pd.Series(acc).groupby(np.asarray(unknown_type)).mean().mean())


def aurc(score, correct):
    order = np.argsort(-score)
    c = np.asarray(correct, float)[order]
    risk = 1 - np.cumsum(c) / np.arange(1, len(c) + 1)
    return float(risk.mean())


def e2(df, fold, rng):
    """Two unknown sources: (a) 17 real unknown appliance types, model on all known
    public classes; (b) leave-one-class-out: each known class in turn becomes unknown.
    Known test rows come from held-out public units (3 folds)."""
    pub = df[df.known & ~df.local]
    clean = df.variant == "clean"
    real_unknown = df[~df.known & ~df.local & clean]
    methods = ["msp", "margin", "knn", "l2nn", "proto", "msp*proto"]
    rows = []
    for k in range(3):
        train_all = pub[fold[pub.index] != k]
        test_known = pub[(fold[pub.index] == k) & clean[pub.index]]
        for held in [None] + CLASSES:
            train = train_all if held is None else train_all[train_all.target != held]
            kt = test_known if held is None else test_known[test_known.target != held]
            ut = real_unknown if held is None else pub[(pub.target == held) & clean[pub.index]]
            model = fit(train, SEED)
            sc = Scores(train, SEED)
            pk, pu = predict(model, kt), predict(model, ut)
            s_k, s_u = sc(kt, pk), sc(ut, pu)
            correct = np.array(CLASSES)[pk.argmax(1)] == kt.target.to_numpy()
            for t, s, kind in ((kt, s_k, "known"), (ut, s_u, "unknown")):
                part = t[["target", "unit"]].assign(kind=kind, fold=k, held=held or "real",
                                                    gate=v4.gate(pk if kind == "known" else pu))
                if kind == "known":
                    part = part.assign(correct=correct)
                for m in methods:
                    part[m] = s[m]
                rows.append(part)
        print("E2 fold", k, "done", flush=True)
    r = pd.concat(rows, ignore_index=True)

    def score_task(kh, uh, m, by):
        lab, sc = np.r_[np.ones(len(kh)), np.zeros(len(uh))], np.r_[kh[m], uh[m]]
        auc = roc_auc_score(lab, sc)
        # Type-weighted: each known class and each unknown type carries equal total weight,
        # so one unknown type with many recordings cannot dominate.
        wk = 1 / kh.groupby("target").target.transform("size").to_numpy() / kh.target.nunique()
        wu = 1 / uh.groupby(by)[by].transform("size").to_numpy() / uh[by].nunique()
        wauc = roc_auc_score(lab, sc, sample_weight=np.r_[wk, wu])
        return (auc, wauc), {c: far_at_coverage(kh[m], uh[m], uh[by], c) for c in (0.6, 0.8, 0.9)}

    # Every task = (held-out class or "real", fold): its own model, known and unknown rows.
    summary = {}
    for setting in ("real", "loco"):
        sel = (r.held == "real") if setting == "real" else (r.held != "real")
        kn, un = r[sel & (r.kind == "known")], r[sel & (r.kind == "unknown")]
        by = "target" if setting == "real" else "unit"  # LOCO: each held unit counts once
        res = {}
        for m in methods:
            aucs, waucs, fars = [], [], {c: [] for c in (0.6, 0.8, 0.9)}
            for key, kh in kn.groupby(["held", "fold"]):
                uh = un[(un.held == key[0]) & (un.fold == key[1])]
                (a, wa), f = score_task(kh, uh, m, by)
                aucs.append(a); waucs.append(wa)
                for c in fars:
                    fars[c].append(f[c])
            res[m] = {"auroc": float(np.mean(aucs)), "auroc_type_weighted": float(np.mean(waucs)),
                      "type_far_at_coverage": {c: float(np.mean(v)) for c, v in fars.items()},
                      "aurc_known": float(np.mean([aurc(kh[m].to_numpy(), kh.correct.to_numpy())
                                                   for _, kh in kn.groupby(["held", "fold"])]))}
        res["shipped_gate"] = {"coverage": float(kn.gate.mean()),
                               "answered_accuracy": float(kn.correct[kn.gate].mean()),
                               "type_far": float(np.mean([g.groupby(by).gate.mean().mean()
                                                          for _, g in un.groupby(["held", "fold"])]))}
        summary[setting] = res

    # Paired bootstrap of AUROC(m) - AUROC(msp) on real unknowns: resample known units and
    # unknown types, same draw for every method and fold; average over the 3 folds.
    kn = r[(r.kind == "known") & (r.held == "real")]
    un = r[(r.kind == "unknown") & (r.held == "real")]
    ku, ut = kn.unit.unique(), un.target.unique()
    diffs = {m: [] for m in methods if m != "msp"}
    kf = {f: kn[kn.fold == f] for f in range(3)}
    uf = {f: un[un.fold == f] for f in range(3)}
    for _ in range(B):
        bu, bt = rng.choice(ku, len(ku)), rng.choice(ut, len(ut))
        acc = {m: [] for m in diffs}
        for f in range(3):
            kk = kf[f].set_index("unit").loc[[u for u in bu if u in set(kf[f].unit)]]
            uu = uf[f].set_index("target").loc[bt]
            lab = np.r_[np.ones(len(kk)), np.zeros(len(uu))]
            base = roc_auc_score(lab, np.r_[kk.msp, uu.msp])
            for m in diffs:
                acc[m].append(roc_auc_score(lab, np.r_[kk[m], uu[m]]) - base)
        for m in diffs:
            diffs[m].append(np.mean(acc[m]))
    summary["real"]["auroc_minus_msp_ci"] = {m: [float(np.percentile(d, 2.5)), float(np.percentile(d, 97.5))]
                                             for m, d in diffs.items()}
    summary["real"]["per_type_accept_at_80"] = {}
    for m in ("msp", "proto"):
        acc = []
        for f in range(3):
            thr = np.quantile(kf[f][m], 0.2)
            acc.append((uf[f][m] >= thr).groupby(uf[f].target).mean())
        summary["real"]["per_type_accept_at_80"][m] = pd.concat(acc, axis=1).mean(axis=1).round(3).to_dict()
    summary["counts"] = {"known_rows": int(len(kn)), "unknown_rows_per_fold": int(len(uf[0])),
                         "unknown_types": int(len(ut)), "known_units": int(len(ku)),
                         "prototypes_per_class": 8}
    print("E2", json.dumps({s: {m: round(v["auroc"], 3) for m, v in summary[s].items() if "auroc" in v}
                            for s in ("real", "loco")}), flush=True)
    return summary, r


# ---------------------------------------------------------------- E3
def e3(df, rng, draws=40):
    """k labelled events per local appliance (all variants of those events) are added to
    the public training set; the other events of that appliance are the query."""
    pub = df[df.known & ~df.local]
    loc = df[df.local]
    events = loc[loc.variant == "clean"][["event", "unit", "target"]].drop_duplicates()
    out = {}
    for k in (0, 1, 2, 3):
        accs, oks, per_k = [], [], []
        for d in range(draws if k else 1):
            support = []
            for u, ev in events.groupby("unit"):
                n = min(k, len(ev) - 1)  # always leave one query event
                support += list(rng.choice(ev.event.to_numpy(), n, replace=False)) if n > 0 else []
            train = pd.concat([pub, loc[loc.event.isin(support)]])
            query = loc[(loc.variant == "clean") & ~loc.event.isin(support)]
            p = predict(fit(train, SEED + d), query)
            ok = np.array(CLASSES)[p.argmax(1)] == query.target.to_numpy()
            accs.append(ok.mean())
            oks.append((ok & v4.gate(p)).mean())
            per_k.append(query.assign(c=ok).groupby("unit").c.mean())
        pu = pd.concat(per_k, axis=1).mean(axis=1)
        out[k] = {"accuracy": [float(np.mean(accs)), float(np.std(accs))],
                  "accepted_correct": [float(np.mean(oks)), float(np.std(oks))],
                  "unit_mean_accuracy": float(pu.mean()), "unit_ci": boot(pu.to_numpy(), rng),
                  "per_unit": pu.round(3).to_dict(), "draws": draws if k else 1}
        print("E3 k=", k, out[k]["accuracy"], out[k]["unit_ci"], flush=True)
    return out


# ---------------------------------------------------------------- E4
def e4(df, fold, rng):
    pub = df[df.known & ~df.local]
    local = df[df.local & (df.variant == "clean")]
    sets = {"all": FEATURES}
    for g, cols in GROUPS.items():
        sets["without " + g] = [f for f in FEATURES if f not in cols]
    for g, cols in GROUPS.items():
        sets["only " + g] = cols
    out = {}
    for name, cols in sets.items():
        f1s, unit_scores = [], []
        for k in range(3):
            train, test = pub[fold[pub.index] != k], pub[(fold[pub.index] == k) & (pub.variant == "clean")]
            p = predict(fit(train, SEED, cols), test, cols)
            best = np.array(CLASSES)[p.argmax(1)]
            f1s.append((test.target.to_numpy(), best))
            unit_scores.append(test.assign(c=best == test.target.to_numpy()))
        y = np.concatenate([a for a, _ in f1s]); b = np.concatenate([b for _, b in f1s])
        ub, per_unit = unit_balanced(pd.concat(unit_scores), pd.concat(unit_scores).c)
        p = predict(fit(pub, SEED, cols), local, cols)
        lacc = float((np.array(CLASSES)[p.argmax(1)] == local.target.to_numpy()).mean())
        out[name] = {"n_features": len(cols), "public_macro_f1": float(f1_score(y, b, average="macro")),
                     "public_unit_balanced_accuracy": ub, "local_accuracy": lacc}
        print("E4", name, out[name], flush=True)
    return out

# ---------------------------------------------------------------- E5
def holdout_folds(df, key):
    """Leave-one-<key>-out folds over local events; key is "date" or "house".

    Returns (folds, info). Each fold is (value, train_mask, test_mask) over df.index:
      train = all public rows + local rows whose key differs from `value` (every variant);
      test  = clean local known rows with key == value.
    Local rows with a blank key (e.g. house not recorded) are one "unknown" group: they are
    never held out, always stay in training, and do not count as a day/house. Fewer than two
    named values -> no folds and info["status"] == "insufficient <key>s".
    """
    loc = df.local & df.known
    named = sorted(set(df.loc[loc & (df[key] != ""), key]))
    info = {"values": named, "local_events_unknown": int(((df[key] == "") & loc & (df.variant == "clean")).sum())}
    if len(named) < 2:
        info["status"] = f"insufficient {'days' if key == 'date' else 'houses'}"
        return [], info
    info["status"] = "ok"
    folds = []
    for v in named:
        test = loc & (df[key] == v) & (df.variant == "clean")
        if not test.any():
            continue
        train = df.known & (~df.local | (df[key] != v))
        folds.append((v, train.to_numpy(), test.to_numpy()))
    return folds, info


def e5(df, rng):
    """Train on all public known rows + local events of the other days (houses); test on the
    held-out day (house). Intervals resample appliance units, not events."""
    out = {}
    for name, key in (("leave_one_day_out", "date"), ("leave_one_house_out", "house")):
        folds, info = holdout_folds(df, key)
        res = {"status": info["status"], "folds": len(folds), key + "s": info["values"],
               "local_events_unknown_" + key: info["local_events_unknown"]}
        if folds:
            parts, detail = [], {}
            for v, tr, te in folds:
                test = df[te]
                p = predict(fit(df[tr], SEED), test)
                best = np.array(CLASSES)[p.argmax(1)]
                part = test[["event", "unit", "target"]].assign(
                    ok=best == test.target.to_numpy(), acc=v4.gate(p), fold=v)
                part["acc_ok"] = part.ok & part.acc
                parts.append(part)
                detail[v] = {"events": int(len(part)), "accuracy": float(part.ok.mean()),
                             "coverage": float(part.acc.mean()), "accepted_correct": float(part.acc_ok.mean())}
            r = pd.concat(parts)
            per_unit = r.groupby("unit")[["ok", "acc", "acc_ok"]].mean()
            res.update({
                "events": int(len(r)), "units": int(len(per_unit)),
                "accuracy": float(r.ok.mean()), "coverage": float(r.acc.mean()),
                "accepted_correct": float(r.acc_ok.mean()),
                "accepted_accuracy": float(r.ok[r.acc].mean()) if r.acc.any() else None,
                "unit_mean_accuracy": float(per_unit.ok.mean()),
                "accuracy_ci_units": boot(per_unit.ok.to_numpy(), rng),
                "coverage_ci_units": boot(per_unit.acc.to_numpy(), rng),
                "accepted_correct_ci_units": boot(per_unit.acc_ok.to_numpy(), rng),
                "per_appliance": {u: {"events": int((r.unit == u).sum()), "accuracy": float(row.ok),
                                      "coverage": float(row.acc)} for u, row in per_unit.iterrows()},
                "per_fold": detail})
        out[name] = res
        print("E5", name, {k: v for k, v in res.items() if k not in ("per_appliance", "per_fold")}, flush=True)
    return out


def main(dest, only=EXPERIMENTS, table=None):
    dest.mkdir(parents=True, exist_ok=False)
    rng = np.random.default_rng(SEED)
    df = load(table)
    table = table or TABLE
    fold = public_folds(df)
    t0 = time.time()
    res = {"meta": {"seed": SEED, "seeds_e1": SEEDS, "bootstrap": B, "experiments": list(only), "table": Path(table).name, "python": platform.python_version(),
                    "sklearn": sklearn.__version__, "numpy": np.__version__,
                    "table_sha256": hashlib.sha256(table.read_bytes()).hexdigest(),
                    "model_spec": SPEC, "classes": CLASSES,
                    "rows": {"public_known_clean": int((df.known & ~df.local & (df.variant == "clean")).sum()),
                             "public_units": int(df[df.known & ~df.local].unit.nunique()),
                             "unknown_clean": int((~df.known & ~df.local & (df.variant == "clean")).sum()),
                             "local_events": int((df.local & (df.variant == "clean")).sum()),
                             "local_units": int(df[df.local].unit.nunique()),
                             "local_logs_without_session": df.attrs.get("local_logs_without_session", [])}}}
    scores = None
    # E1-E4 share one rng stream in this order (numbers must not change when E5 exists);
    # skipping one with --only therefore changes the later ones' bootstrap draws.
    if "e1" in only:
        res["e1_augmentation"] = e1(df, fold, rng)
    if "e2" in only:
        res["e2_open_set"], scores = e2(df, fold, rng)
    if "e3" in only:
        res["e3_few_shot"] = e3(df, rng)
    if "e4" in only:
        res["e4_features"] = e4(df, fold, rng)
    if "e5" in only:
        res["e5_heldout"] = e5(df, np.random.default_rng(SEED + 5))
    res["meta"]["seconds"] = round(time.time() - t0, 1)
    (dest / "study.json").write_text(json.dumps(res, indent=2, allow_nan=False) + "\n")
    if scores is not None:
        scores.to_csv(dest / "e2_scores.csv", index=False, float_format="%.6g")
    print("wrote", dest)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    cli.add_argument("output", type=Path, help="new directory")
    cli.add_argument("--only", default=",".join(EXPERIMENTS),
                     help="comma list of experiments to run, e.g. e5 (default: all)")
    cli.add_argument("--table", type=Path, default=None, help="feature table (default: the tracked v4 table)")
    args = cli.parse_args()
    try:
        chosen = parse_only(args.only)
    except ValueError as e:
        cli.error(str(e))
    main(args.output, chosen, args.table)
