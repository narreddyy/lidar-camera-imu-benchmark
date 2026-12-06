#!/usr/bin/env python3
"""Makes the paper figures from the benchmark results (PNG + PDF).

Run on the LAPTOP with the evo environment active, after evaluate_all.py:
    source ~/evo_env/bin/activate
    python3 "/media/nishwanth/One Touch/RATdata/scripts/make_figures.py"

Writes to RATdata/results/figures/:
  traj_<dataset>_<seq>.png/.pdf   top view, estimate coloured by position error (ATE), one panel per algorithm,
                                  for the easiest and hardest sequence of each dataset (by mean ATE % of length)
  box_ate_<dataset>.png/.pdf      ATE of every run, per sequence and algorithm (box + dots)
  m3dgr_conditions.png/.pdf       M3DGR ATE per condition (dynamic, occlusion, light, dark)
  rpe_<seq>.png/.pdf + .csv       RPE of every 1 m segment along the sequence (default nya_01),
                                  to show where SR-LIVO's high RPE comes from
Options: --easy-hard "m3dgr:Varying-illu01,Dark04 ntu_viral:nya_01,eee_03"   choose the sequences yourself
         --rpe-seq nya_01                                                     sequence for the RPE figure
Errors are computed exactly as in evaluate_all.py (evo, SE(3) alignment, NTU prism correction).
"""
import argparse
import copy
import csv
import os
import shutil
import sys
import tempfile

import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.collections import LineCollection
from matplotlib.colors import LinearSegmentedColormap
from matplotlib.patches import Patch

from evo.core import metrics, sync
from evo.tools import file_interface

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import evaluate_all as ev  # same paths, ground truth lookup, prism correction  # noqa: E402

FIG = os.path.join(ev.RESULTS, "figures")
ALG_NAME = {"fastlivo2": "FAST-LIVO2", "gf2": "Ground-Fusion++", "srlivo": "SR-LIVO"}
ALG_COLOR = {"fastlivo2": "#257de0", "gf2": "#f47230", "srlivo": "#00b894"}  # fixed per algorithm in every figure
ALG_ORDER = ["fastlivo2", "gf2", "srlivo"]
DS_NAME = {"m3dgr": "M3DGR", "ntu_viral": "NTU VIRAL"}
GT_COLOR, TEXT, MUTED, GRID = "#9c9c9c", "#191919", "#666666", "#e6e6e6"
ERR_CMAP = LinearSegmentedColormap.from_list("err", ["#cfe1f7", "#257de0", "#0b2f6b"])  # one hue, light -> dark
CONDITIONS = [("Dynamic", "Dynamic"), ("Occlusion", "Occlusion"), ("Varying-illu", "Changing light"), ("Dark", "Dark")]

plt.rcParams.update({
    "font.size": 9, "axes.titlesize": 10, "axes.labelsize": 9, "axes.edgecolor": MUTED,
    "axes.labelcolor": TEXT, "xtick.color": MUTED, "ytick.color": MUTED, "text.color": TEXT,
    "axes.spines.top": False, "axes.spines.right": False, "axes.grid": True, "grid.color": GRID,
    "grid.linewidth": 0.6, "legend.frameon": False, "savefig.bbox": "tight", "savefig.dpi": 200,
})


def save(fig, name):
    os.makedirs(FIG, exist_ok=True)
    for ext in ("png", "pdf"):
        fig.savefig(os.path.join(FIG, f"{name}.{ext}"))
    plt.close(fig)
    print(f"  wrote figures/{name}.png and .pdf")


def read_csv(name):
    path = os.path.join(ev.RESULTS, name)
    if not os.path.isfile(path):
        sys.exit(f"{path} not found. Run evaluate_all.py first.")
    with open(path) as f:
        return list(csv.DictReader(f))


def load_pair(dataset, alg, seq, run):
    """Returns (ref, est) evo trajectories, synchronised and aligned like evaluate_all.py, or None."""
    _, gt = ev.find_gt(seq)
    tum = os.path.join(ev.RESULTS, alg, seq, f"run{run}_traj.tum")
    if not gt or not os.path.isfile(tum):
        return None
    tmp = tempfile.mkdtemp()
    try:
        ref_file, est_file = gt, tum
        if dataset == "ntu_viral":
            (est_file, _, ref_file), n_ok = ev.prepare_ntu(gt, tum, ev.LEVER_ARM.get((dataset, alg)), tmp)
            if n_ok < 10:
                return None
        ref = file_interface.read_tum_trajectory_file(ref_file)
        est = file_interface.read_tum_trajectory_file(est_file)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    ref, est = sync.associate_trajectories(ref, est)
    est = copy.deepcopy(est)
    est.align(ref, correct_scale=False)
    return ref, est


def ape_errors(ref, est):
    m = metrics.APE(metrics.PoseRelation.translation_part)
    m.process_data((ref, est))
    return m.error


def colored_path(ax, xy, err, norm):
    seg = np.stack([xy[:-1], xy[1:]], axis=1)
    lc = LineCollection(seg, cmap=ERR_CMAP, norm=norm, linewidth=2, capstyle="round")
    lc.set_array(0.5 * (err[:-1] + err[1:]))
    ax.add_collection(lc)
    return lc


# ---------------------------------------------------------------- 1. error-coloured trajectories
def trajectory_figure(dataset, seq, label, summary, runs):
    algs = [a for a in ALG_ORDER
            if any(s["algorithm"] == a and s["sequence"] == seq and not s["successful_runs"].startswith("0/")
                   for s in summary)]
    pairs = {}
    for a in algs:
        ok = sorted(int(r["run"]) for r in runs if r["algorithm"] == a and r["sequence"] == seq
                    and r["status"] == "SUCCESS")
        p = load_pair(dataset, a, seq, ok[0]) if ok else None
        if p:
            pairs[a] = (p, ape_errors(*p))
    if not pairs:
        print(f"  skip {seq}: no successful run")
        return
    vmax = max(np.percentile(e, 99) for _, e in pairs.values())
    norm = plt.Normalize(0, vmax)
    length = next((s["trajectory_length_m"] for s in summary if s["sequence"] == seq), "?")
    fig, axes = plt.subplots(1, len(pairs), figsize=(3.6 * len(pairs) + 0.6, 3.8), squeeze=False)
    lc = None
    for ax, (a, ((ref, est), err)) in zip(axes[0], pairs.items()):
        r, e = ref.positions_xyz, est.positions_xyz
        ax.plot(r[:, 0], r[:, 1], "--", color=GT_COLOR, linewidth=1.2, label="Ground truth")
        lc = colored_path(ax, e[:, :2], err, norm)
        ax.set_aspect("equal", adjustable="datalim")
        ax.autoscale_view()
        rmse = float(np.sqrt(np.mean(err ** 2)))
        ax.set_title(f"{ALG_NAME[a]}  (ATE {rmse:.3f} m)", color=TEXT)
        ax.set_xlabel("x (m)")
        ax.set_ylabel("y (m)")
        ax.legend(loc="best", fontsize=8)
    cb = fig.colorbar(lc, ax=axes[0].tolist(), shrink=0.85, pad=0.02)
    cb.set_label("Position error (m)")
    cb.outline.set_visible(False)
    fig.suptitle(f"{DS_NAME[dataset]} {seq}: {label}, {length} m of path (run 1, top view)", color=TEXT, y=1.02)
    save(fig, f"traj_{dataset}_{seq}")


def pick_easy_hard(summary, dataset):
    pct = {}
    for s in summary:
        if s["dataset"] == dataset and s["ate_percent_of_length"] and "_start" not in s["sequence"]:
            pct.setdefault(s["sequence"], []).append(float(s["ate_percent_of_length"]))
    if not pct:
        return []
    mean = {k: np.mean(v) for k, v in pct.items()}
    return [(min(mean, key=mean.get), "easiest"), (max(mean, key=mean.get), "hardest")]


# ---------------------------------------------------------------- 2. ATE box plots across repeats
def box_figure(dataset, runs, summary):
    seqs = sorted({r["sequence"] for r in runs if r["dataset"] == dataset and "_start" not in r["sequence"]})
    algs = [a for a in ALG_ORDER if any(r["algorithm"] == a and r["dataset"] == dataset and r["status"] == "SUCCESS"
                                        and "_start" not in r["sequence"] for r in runs)]
    failed = [a for a in ALG_ORDER if a not in algs and any(r["algorithm"] == a and r["dataset"] == dataset
                                                            for r in runs)]
    if not seqs or not algs:
        return
    width = 0.8 / len(algs)
    fig, ax = plt.subplots(figsize=(max(6, 1.0 * len(seqs) + 2), 3.6))
    rng = np.random.default_rng(0)
    for i, a in enumerate(algs):
        for j, seq in enumerate(seqs):
            v = [float(r["ate_rmse"]) for r in runs if r["algorithm"] == a and r["sequence"] == seq
                 and r["status"] == "SUCCESS" and r["ate_rmse"]]
            if not v:
                continue
            x = j - 0.4 + width * (i + 0.5)
            ax.boxplot([v], positions=[x], widths=width * 0.7, patch_artist=True, showfliers=False,
                       boxprops=dict(facecolor="white", edgecolor=ALG_COLOR[a], linewidth=1.2),
                       medianprops=dict(color=ALG_COLOR[a], linewidth=2),
                       whiskerprops=dict(color=ALG_COLOR[a]), capprops=dict(color=ALG_COLOR[a]))
            ax.scatter(x + rng.uniform(-width * 0.15, width * 0.15, len(v)), v, s=14, color=ALG_COLOR[a],
                       edgecolor="white", linewidth=0.5, zorder=3)
    lengths = {s["sequence"]: s["trajectory_length_m"] for s in summary if s["dataset"] == dataset}
    ax.set_xticks(range(len(seqs)))
    ax.set_xticklabels([f"{s}\n{lengths.get(s, '?')} m" for s in seqs], fontsize=8)
    vals = [float(r["ate_rmse"]) for r in runs if r["dataset"] == dataset and r["algorithm"] in algs
            and r["status"] == "SUCCESS" and r["ate_rmse"] and "_start" not in r["sequence"]]
    pad = 0.08 * (max(vals) - min(vals) or 0.01)
    ax.set_ylim(min(vals) - pad, max(vals) + pad)  # zoomed so the run-to-run spread is visible
    ax.set_ylabel("ATE RMSE (m)")
    ax.grid(axis="x", visible=False)
    ax.legend(handles=[Patch(color=ALG_COLOR[a], label=ALG_NAME[a]) for a in algs],
              loc="upper left", bbox_to_anchor=(1.0, 1.0))
    note = "; ".join(f"{ALG_NAME[a]} failed on every sequence" for a in failed)
    ax.set_title(f"{DS_NAME[dataset]}: ATE of every run (y-axis zoomed, does not start at 0)"
                 + (f"\n{note}" if note else ""), color=TEXT, loc="left")
    save(fig, f"box_ate_{dataset}")


# ---------------------------------------------------------------- 3. M3DGR ATE per condition
def conditions_figure(summary):
    algs = [a for a in ALG_ORDER if any(s["dataset"] == "m3dgr" and s["algorithm"] == a and "_start" not in s["sequence"]
                                        and not s["successful_runs"].startswith("0/") for s in summary)]
    failed = [a for a in ALG_ORDER if a not in algs and any(s["dataset"] == "m3dgr" and s["algorithm"] == a
                                                            for s in summary)]
    if not algs:
        return
    width = 0.8 / len(algs)
    fig, ax = plt.subplots(figsize=(6.4, 3.6))
    for i, a in enumerate(algs):
        for j, (prefix, label) in enumerate(CONDITIONS):
            v = [float(s["ate_rmse_m"].split()[0]) for s in summary if s["dataset"] == "m3dgr"
                 and s["algorithm"] == a and s["sequence"].startswith(prefix) and "_start" not in s["sequence"]
                 and s["ate_rmse_m"] != "FAILED"]
            if not v:
                continue
            x = j - 0.4 + width * (i + 0.5)
            m = float(np.mean(v))
            ax.bar(x, m, width * 0.9, color=ALG_COLOR[a], edgecolor="white", linewidth=2, zorder=2)
            ax.errorbar(x, m, yerr=[[m - min(v)], [max(v) - m]], color=TEXT, capsize=3, linewidth=1, zorder=3)
            ax.text(x, max(v) + 0.004, f"{m:.3f}", ha="center", va="bottom", fontsize=7.5, color=TEXT)
    ax.set_xticks(range(len(CONDITIONS)))
    ax.set_xticklabels([c[1] for c in CONDITIONS])
    ax.set_ylabel("ATE RMSE (m)")
    ax.set_ylim(0, ax.get_ylim()[1] * 1.12)
    ax.grid(axis="x", visible=False)
    ax.legend(handles=[Patch(color=ALG_COLOR[a], label=ALG_NAME[a]) for a in algs],
              loc="upper left", bbox_to_anchor=(1.0, 1.0))
    ax.set_title("M3DGR: ATE per condition (bar = mean of 2 sequences, whisker = their range)",
                 color=TEXT, loc="left")
    if failed:
        ax.text(0, -0.17, "; ".join(f"{ALG_NAME[a]} failed on every sequence" for a in failed),
                transform=ax.transAxes, fontsize=8, color=MUTED)
    save(fig, "m3dgr_conditions")


# ---------------------------------------------------------------- 4. RPE along one sequence
def rpe_figure(seq, runs):
    dataset, _ = ev.find_gt(seq)
    if dataset is None:
        print(f"  skip RPE figure: {seq} not found")
        return
    series, rows = {}, []
    for a in ALG_ORDER:
        ok = sorted(int(r["run"]) for r in runs if r["algorithm"] == a and r["sequence"] == seq
                    and r["status"] == "SUCCESS")
        p = load_pair(dataset, a, seq, ok[0]) if ok else None
        if not p:
            continue
        ref, est = p
        m = metrics.RPE(metrics.PoseRelation.point_distance, delta=1, delta_unit=metrics.Unit.meters,
                        all_pairs=False)
        m.process_data((ref, est))
        ids = np.array(m.delta_ids[:len(m.error)])
        t = ref.timestamps[ids] - ref.timestamps[0]
        series[a] = (t, m.error, ref, est, ids)
        rows += [(a, f"{ti:.1f}", f"{ei:.3f}") for ti, ei in zip(t, m.error)]
    if not series:
        print(f"  skip RPE figure: no successful run on {seq}")
        return
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(10, 3.8), gridspec_kw={"width_ratios": [1.6, 1]})
    for a, (t, e, _, _, _) in series.items():
        rmse = float(np.sqrt(np.mean(e ** 2)))
        ax1.scatter(t, e, s=9, color=ALG_COLOR[a], edgecolor="none", alpha=0.85,
                    label=f"{ALG_NAME[a]} (RPE {rmse:.3f} m)")
    ax1.set_xlabel("Time since the first evaluated pose (s)")
    ax1.set_ylabel("Length error of 1 m segment (m)")
    ax1.set_ylim(bottom=0)
    ax1.legend(loc="upper center", bbox_to_anchor=(0.5, -0.16), ncol=len(series), fontsize=8, markerscale=2)
    for a, (t, e, _, _, _) in series.items():  # mark a start-up jump: large errors in the first second
        early = (t < 1.0) & (e > 5 * np.median(e))
        if early.any():
            k = int(np.argmax(np.where(early, e, 0)))
            rest = float(np.sqrt(np.mean(e[t >= 1.0] ** 2)))
            ax1.annotate(f"{ALG_NAME[a]} start-up jump\nRPE without first 1 s:\n{rest:.3f} m",
                         xy=(t[k], e[k]), xytext=(0.07, 0.62), textcoords="axes fraction", fontsize=8,
                         color=TEXT, arrowprops=dict(arrowstyle="->", color=MUTED, linewidth=0.8))
    ax1.set_title(f"{DS_NAME[dataset]} {seq}: RPE of every 1 m segment (run 1)", color=TEXT, loc="left")
    ins = ax1.inset_axes([0.58, 0.45, 0.4, 0.47])  # zoom on normal segment errors
    for a, (t, e, _, _, _) in series.items():
        ins.scatter(t, e, s=5, color=ALG_COLOR[a], edgecolor="none", alpha=0.85)
    ins.set_ylim(0, 0.2)
    ins.set_xlim(ax1.get_xlim())
    ins.set_title("zoom: 0–0.2 m", fontsize=8, color=MUTED, loc="left")
    ins.tick_params(labelsize=7)
    ins.set_facecolor("white")
    worst = max(series, key=lambda a: np.sqrt(np.mean(series[a][1] ** 2)))
    t, e, ref, est, ids = series[worst]
    r = ref.positions_xyz
    ax2.plot(r[:, 0], r[:, 1], "--", color=GT_COLOR, linewidth=1, label="Ground truth")
    ax2.plot(est.positions_xyz[:, 0], est.positions_xyz[:, 1], color=ALG_COLOR[worst], linewidth=1,
             label=ALG_NAME[worst])
    order = np.argsort(e)[::-1]
    top = [k for k in order[:10] if e[k] > 3 * np.median(e)] or list(order[:3])
    ax2.scatter(r[ids[top], 0], r[ids[top], 1], s=36, facecolor="none", edgecolor=TEXT, linewidth=1.2,
                zorder=4, label=f"worst segments (> 3x median, max 10)")
    ax2.set_aspect("equal", adjustable="datalim")
    ax2.set_xlabel("x (m)")
    ax2.set_ylabel("y (m)")
    ax2.legend(loc="best", fontsize=8)
    ax2.set_title(f"Where {ALG_NAME[worst]}'s worst segments are", color=TEXT, loc="left")
    save(fig, f"rpe_{seq}")
    out = os.path.join(FIG, f"rpe_{seq}.csv")
    with open(out, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["algorithm", "time_s", "segment_error_m"])
        w.writerows(rows)
    print(f"  wrote figures/rpe_{seq}.csv")
    print(f"  {ALG_NAME[worst]} on {seq}: worst 1 m segments (median {np.median(e):.3f} m)")
    for k in order[:10]:
        print(f"    t = {t[k]:6.1f} s   error {e[k]:.3f} m")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--easy-hard", default="", help='e.g. "m3dgr:Varying-illu01,Dark04 ntu_viral:nya_01,eee_03"')
    ap.add_argument("--rpe-seq", default="nya_01")
    args = ap.parse_args()
    runs, summary = read_csv("results_runs.csv"), read_csv("results_summary.csv")
    if "trajectory_length_m" not in summary[0]:
        sys.exit("results_summary.csv has no trajectory length. Run the new evaluate_all.py first.")
    chosen = {}
    for item in args.easy_hard.split():
        ds, seqs = item.split(":")
        a, b = seqs.split(",")
        chosen[ds] = [(a, "easy"), (b, "hard")]
    for ds in ("m3dgr", "ntu_viral"):
        print(f"{DS_NAME[ds]}:")
        done = set()
        for seq, label in chosen.get(ds) or pick_easy_hard(summary, ds):
            if seq not in done:
                trajectory_figure(ds, seq, label, summary, runs)
                done.add(seq)
        box_figure(ds, runs, summary)
    print("M3DGR conditions:")
    conditions_figure(summary)
    print(f"RPE along {args.rpe_seq}:")
    rpe_figure(args.rpe_seq, runs)
    print(f"\nAll figures in {FIG}")


if __name__ == "__main__":
    main()
