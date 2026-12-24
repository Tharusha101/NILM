"""Figures for paper/ from a study run.   python -m experiments.figures experiments/runs/study-001"""
import argparse
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "paper/figures"
BLUE, ORANGE, AQUA, GRAY, INK, INK2 = "#257de0", "#f47230", "#00b894", "#9c9c9c", "#191919", "#666666"
plt.rcParams.update({"font.size": 8, "font.family": "serif", "axes.edgecolor": INK2, "axes.labelcolor": INK,
                     "xtick.color": INK2, "ytick.color": INK2, "axes.spines.top": False,
                     "axes.spines.right": False, "axes.grid": True, "grid.color": "#e6e6e6",
                     "grid.linewidth": 0.5, "lines.linewidth": 1.5, "legend.frameon": False,
                     "pdf.fonttype": 42})
W = 3.45  # IEEE column width, inches


def far_curve(r, setting, method, grid):
    sel = (r.held == "real") if setting == "real" else (r.held != "real")
    kn, un = r[sel & (r.kind == "known")], r[sel & (r.kind == "unknown")]
    by = "target" if setting == "real" else "unit"
    curves = []
    for (h, f), kh in kn.groupby(["held", "fold"]):
        uh = un[(un.held == h) & (un.fold == f)]
        curves.append([(uh[method] >= np.quantile(kh[method], 1 - c)).groupby(uh[by]).mean().mean() for c in grid])
    return np.mean(curves, axis=0)


def fig_open_set(run, study):
    r = pd.read_csv(run / "e2_scores.csv", keep_default_na=False)
    grid = np.linspace(0.3, 1.0, 36)
    fig, axes = plt.subplots(1, 2, figsize=(W, 1.75), sharey=True)
    titles = {"real": "(a) 17 unseen types", "loco": "(b) Held-out known class"}
    for ax, s in zip(axes, ("real", "loco")):
        for m, c, name in (("msp", BLUE, "Max. probability"), ("proto", ORANGE, "Prototype distance")):
            ax.plot(grid, far_curve(r, s, m, grid), color=c, label=name)
        g = study["e2_open_set"][s]["shipped_gate"]
        ax.plot([g["coverage"]], [g["type_far"]], "o", color=INK, ms=4, zorder=5)
        ax.annotate("v4 gate", (g["coverage"], g["type_far"]), xytext=(-4, 6), textcoords="offset points",
                    ha="right", fontsize=7, color=INK)
        ax.set_title(titles[s], fontsize=8, color=INK)
        ax.set_xlabel("Known events answered")
        ax.set_xlim(0.3, 1); ax.set_ylim(0, 1)
    axes[0].set_ylabel("Unknowns accepted\n(type-weighted)")
    axes[0].legend(loc="upper left", fontsize=7, handlelength=1.2)
    fig.tight_layout(pad=0.3)
    fig.savefig(OUT / "open_set.pdf")


def fig_few_shot(study):
    e = study["e3_few_shot"]
    k = np.array(sorted(int(x) for x in e))
    m = np.array([e[str(i)]["unit_mean_accuracy"] for i in k])
    lo = np.array([e[str(i)]["unit_ci"][0] for i in k]); hi = np.array([e[str(i)]["unit_ci"][1] for i in k])
    fig, ax = plt.subplots(figsize=(W * 0.5, 1.75))
    ax.fill_between(k, lo, hi, color=BLUE, alpha=0.18, linewidth=0)
    ax.plot(k, m, "o-", color=BLUE, ms=4)
    for i, v in zip(k, m):
        ax.annotate(f"{v:.2f}", (i, v), xytext=(0, -11), textcoords="offset points", ha="center", fontsize=7)
    ax.set_xticks(k); ax.set_ylim(0.4, 1.02)
    ax.set_xlabel("Labelled events, k"); ax.set_ylabel("Board accuracy")
    fig.tight_layout(pad=0.3)
    fig.savefig(OUT / "few_shot.pdf")


def fig_features(study):
    e = study["e4_features"]
    names = ["all"] + [n for n in e if n.startswith("without")] + [n for n in e if n.startswith("only")]
    y = np.arange(len(names))[::-1]
    fig, ax = plt.subplots(figsize=(W * 0.5, 2.5))
    ax.plot([e[n]["public_macro_f1"] for n in names], y, "o", color=BLUE, ms=4, label="Public")
    ax.plot([e[n]["local_accuracy"] for n in names], y, "s", color=ORANGE, ms=4, label="Board")
    ax.axvline(e["all"]["public_macro_f1"], color=GRAY, lw=0.8, ls="--")
    ax.set_yticks(y)
    ax.set_yticklabels([n.replace("harmonic_", "harm. ").replace("without", "−").replace("only", "only")
                        for n in names], fontsize=7)
    ax.set_xlim(0, 1); ax.grid(axis="y", visible=False)
    ax.legend(loc="lower center", bbox_to_anchor=(0.3, 1.0), ncol=2, fontsize=6.5, handletextpad=0.1, columnspacing=0.6)
    fig.tight_layout(pad=0.3)
    fig.savefig(OUT / "features.pdf")


def main(run):
    OUT.mkdir(parents=True, exist_ok=True)
    study = json.loads((run / "study.json").read_text())
    fig_open_set(run, study); fig_few_shot(study); fig_features(study)
    print("figures in", OUT)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("run", type=Path)
    main(cli.parse_args().run)
