"""Fixed development comparison from tracked v4 features. Run as a module."""
import argparse
import hashlib
import json
import pickle
import platform
import time
from pathlib import Path

import numpy as np
import pandas as pd
import sklearn
from scipy.spatial.distance import cdist
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.metrics import accuracy_score, f1_score, recall_score
from sklearn.neural_network import MLPClassifier
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from threadpoolctl import threadpool_limits

from ml.model_v4 import train as v4

ROOT = Path(__file__).resolve().parents[1]
REPORT = json.loads((v4.OUT / "train_report.json").read_text())
FEATURES, CLASSES = REPORT["features"], REPORT["classes"]
TABLE = v4.OUT / "features_v4.csv"
SEED = REPORT["seed"]


def load():
    df = pd.read_csv(TABLE, keep_default_na=False)
    valid = (df.variant == "clean") & (df.reason == "")
    for term in v4.EXCLUDE_SOURCES:
        valid &= ~df.source.str.contains(term, regex=False)
    df = df.loc[valid].copy()  # preserve zero-based source row indices
    df[FEATURES] = df[FEATURES].astype(np.float32)
    if not np.isfinite(df[FEATURES]).all().all():
        raise ValueError("non-finite features")
    df["target"] = df.label.replace(REPORT["class_map"])
    df["known"] = df.target.isin(CLASSES)
    df["local"] = df.dataset == "LOCAL"
    df["public"] = df.group
    df["instance"] = df.group.where(~df.local, "local/" + df["mode"])
    df["session"] = df.group.where(~df.local, df.source.str.split("#").str[0])
    sessions = pd.read_csv(ROOT / "data/local/sessions.csv").set_index("log_file")
    for field in ("date", "house"):
        df[field] = df.group.where(~df.local, df.session.str.removeprefix("LOCAL/").map(sessions[field]))
    return df


def folds(frame, key):
    known = frame[frame.known]
    if key == "public":
        public = known[~known.local]
        groups = public[["target", "group"]].drop_duplicates().sort_values(["target", "group"])
        if groups.group.duplicated().any() or groups.groupby("target").size().min() < 3:
            raise ValueError("need three independent public groups per class")
        index = groups.groupby("target").cumcount() % 3
        for k in range(3):
            mask = public.group.isin(groups.loc[index == k, "group"])
            yield public[~mask], public[mask]
    elif key == "transfer":
        yield known[~known.local], known[known.local]
    elif key in ("instance", "session", "date", "house"):
        if known[key].isna().any() or known.loc[known.local, key].nunique() < 2:
            raise ValueError("insufficient or missing group IDs for " + key)
        for value in sorted(known.loc[known.local, key].unique()):
            yield known[known[key] != value], known[known[key] == value]
    else:
        raise ValueError(key)


class DistanceVeto:
    """One global radius estimated without using test rows or same-unit neighbours."""
    def __init__(self, x, y, group):
        self.scale = StandardScaler().fit(x)
        self.reference = {}
        radii = []
        for label in np.unique(y):
            z = self.scale.transform(x[y == label])
            g = group[y == label]
            if len(np.unique(g)) < 2:
                raise ValueError("no independent calibration neighbours")
            d = cdist(z, z)
            d[g[:, None] == g[None, :]] = np.inf
            radii.extend(d.min(axis=1))
            self.reference[label] = z
        self.radius = float(np.quantile(radii, .95))

    def accept(self, x, pred):
        z = self.scale.transform(x)
        accepted = np.zeros(len(x), dtype=bool)
        for label in np.unique(pred):
            subset = pred == label
            accepted[subset] = cdist(z[subset], self.reference[label]).min(axis=1) <= self.radius
        return accepted


def metrics(y, pred, accepted, unknown=False):
    y, pred, a = np.asarray(y), np.asarray(pred), np.asarray(accepted, dtype=bool)
    if not len(y):
        raise ValueError("no evaluation rows")
    result = dict(n=len(y), answered=int(a.sum()))
    if unknown:
        rates = {c: float(a[y == c].mean()) for c in np.unique(y)}
        return dict(**result, far=float(a.mean()), type_far=float(np.mean(list(rates.values()))),
                    by_type=rates)
    classes = np.unique(y)
    return dict(**result, accuracy=accuracy_score(y, pred), coverage=float(a.mean()),
                answered_accuracy=float((pred[a] == y[a]).mean()) if a.any() else None,
                macro_f1=f1_score(y, pred, labels=classes, average="macro", zero_division=0),
                recall=dict(zip(classes, recall_score(y, pred, labels=classes, average=None,
                                                      zero_division=0).tolist())))


def build(name):
    if name == "RF":
        return v4.build(v4.CANDIDATES[0], jobs=1)
    if name == "HGB":
        return HistGradientBoostingClassifier(max_iter=50, max_leaf_nodes=15, early_stopping=False,
                                               random_state=SEED)
    if name == "MLP":
        return make_pipeline(StandardScaler(), MLPClassifier(
            hidden_layer_sizes=(24,), solver="lbfgs", max_iter=600, random_state=SEED))
    return v4.build(REPORT["selected"], jobs=1)


def compare(train, test, method):
    if set(train.instance) & set(test.instance) and not test.local.all():
        raise ValueError("public instance overlap")
    if not train.known.all() or set(train.group) & set(test.group):
        raise ValueError("invalid fit partition")
    cols = FEATURES[:1] if method == "RMS" else FEATURES[:25] if method == "steady" else FEATURES
    x, z = (d[cols].to_numpy(np.float32) for d in (train, test))
    y, g = train.target.to_numpy(), train.instance.to_numpy()
    model = build(method)
    weight = v4.weights(y, g)
    kwargs = {"mlpclassifier__sample_weight": weight} if method == "MLP" else {"sample_weight": weight}
    model.fit(x, y, **kwargs)
    veto = DistanceVeto(x, y, g) if method == "veto" else None
    start = time.perf_counter_ns()
    proba = model.predict_proba(z)
    pred = model.classes_[proba.argmax(axis=1)]
    accept = v4.gate(proba)
    if veto is not None:
        accept &= veto.accept(z, pred)
    elapsed = time.perf_counter_ns() - start
    out = test[["source", "instance", "target", "known"]].copy()
    out["best"], out["score"], out["accepted"] = pred, proba.max(axis=1), accept
    out["method"] = method
    out["model_bytes"] = len(pickle.dumps((model, veto), protocol=4))
    out["batch_ns"] = elapsed
    return out


@threadpool_limits.wrap(limits=1)
def run(destination):
    df = load()
    summary = dict(seed=SEED, python=platform.python_version(), sklearn=sklearn.__version__,
                   table_sha256=hashlib.sha256(TABLE.read_bytes()).hexdigest(), results={})
    rows = []
    methods = ["ET", "veto", "RF", "HGB", "MLP", "steady", "RMS"]
    for key in ["public", "unknown", "transfer", "instance", "session", "date"]:
        if key == "unknown":
            parts = [(df[df.known & ~df.local], df[~df.known & ~df.local])]
        else:
            parts = list(folds(df, key))
        results = summary["results"][key] = {}
        for method in methods if key in ("public", "unknown") else methods[:2]:
            predictions = []
            for i, (train, test) in enumerate(parts):
                result = compare(train, test, method)
                result["fold"], result["split"] = i, key
                predictions.append(result)
            out = pd.concat(predictions)
            if not out.index.is_unique:
                raise ValueError("duplicate test rows")
            rows.append(out)
            r = metrics(out.target, out.best, out.accepted, unknown=key == "unknown")
            r["max_pickle_bytes"] = int(out.model_bytes.max())
            r["host_batch_us_per_row"] = round(out.groupby("fold").batch_ns.first().sum()/1e3/len(out), 3)
            if key != "unknown":
                r["instance_accuracy"] = float((out.target == out.best).groupby(out.instance).mean().mean())
            results[method] = r
            print(key, method, len(out), *(round(r[k], 4) for k in
                  ("accuracy", "macro_f1", "coverage", "far", "type_far") if k in r), flush=True)
    destination.mkdir(parents=True, exist_ok=False)
    pd.concat(rows).to_csv(destination / "predictions.csv", index_label="table_row", float_format="%.9g")
    (destination / "summary.json").write_text(json.dumps(summary, indent=2, allow_nan=False)+"\n")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("output", type=Path, help="new directory for metrics and fold-level predictions")
    run(cli.parse_args().output)
