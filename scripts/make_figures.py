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
  fail_gf2_ntu_viral.png/.pdf     why Ground-Fusion++ fails on NTU VIRAL: distance from the start point over time
                                  (it drifts kilometres away) and the share of LiDAR scans that give a pose
  fail_srlivo_m3dgr.png/.pdf      why SR-LIVO fails on M3DGR: its IMU start-up check over Dynamic01
Options: --easy-hard "m3dgr:Varying-illu01,Dark04 ntu_viral:nya_01,eee_03"   choose the sequences yourself
         --rpe-seq nya_01                                                     sequence for the RPE figure
         --only failures                                                      make only the two failure figures
                                                                              (they need no ground truth or bags)
         --only traj                                                          make the trajectory figure of EVERY sequence
                                                                              (8 M3DGR + 9 NTU VIRAL; needs the ground truth)
                                                                              plus the supplementary start-offset run
         --only tuned                                                         make only the tuned-variant figures:
                                                                              box_ate_<dataset>_tuned and traj_tuned_<dataset>_<seq>
                                                                              (needs the ground truth)
         --only start                                                         make only traj_m3dgr_Dynamic01_start5s: SR-LIVO
                                                                              started 5 s into Dynamic01, next to the others
Errors are computed exactly as in evaluate_all.py (evo, SE(3) alignment, NTU prism correction).
"""
import argparse
import copy
import csv
import os
import re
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
from matplotlib.ticker import FixedLocator, FuncFormatter, NullLocator

from evo.core import metrics, sync
from evo.tools import file_interface

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import evaluate_all as ev  # same paths, ground truth lookup, prism correction  # noqa: E402

FIG = os.path.join(ev.RESULTS, "figures")
ALG_NAME = {"fastlivo2": "FAST-LIVO2", "gf2": "Ground-Fusion++", "srlivo": "SR-LIVO",
            "srlivo_tuned": "SR-LIVO (tuned)", "gf2_tuned": "Ground-Fusion++ (tuned)"}
ALG_COLOR = {"fastlivo2": "#257de0", "gf2": "#f47230", "srlivo": "#00b894",  # fixed per algorithm in every figure
             "srlivo_tuned": "#00b894", "gf2_tuned": "#f47230"}                # tuned = same algorithm, same colour
TUNED_ORDER = {"m3dgr": ["fastlivo2", "gf2", "srlivo_tuned"], "ntu_viral": ["fastlivo2", "srlivo", "gf2_tuned"]}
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
            lever = ev.LEVER_ARM.get((dataset, alg.replace("_tuned", "")))  # tuned: same body frame
            (est_file, _, ref_file), n_ok = ev.prepare_ntu(gt, tum, lever, tmp)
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
def _first_ok_run(runs, alg, seq):
    ok = sorted(int(r["run"]) for r in runs if r["algorithm"] == alg and r["sequence"] == seq
                and r["status"] == "SUCCESS")
    return ok[0] if ok else None


def _draw_trajectories(panels, title, name):
    """panels: list of (panel title, ((ref, est), err)); one shared error colour scale."""
    vmax = max(np.percentile(e, 99) for _, (_, e) in panels)
    norm = plt.Normalize(0, vmax)
    fig, axes = plt.subplots(1, len(panels), figsize=(3.6 * len(panels) + 0.6, 3.8), squeeze=False)
    lc = None
    two_lines = any(len(t) > 15 for t, _ in panels)  # long panel titles on two lines so neighbours do not overlap
    for ax, (ptitle, ((ref, est), err)) in zip(axes[0], panels):
        r, e = ref.positions_xyz, est.positions_xyz
        ax.plot(r[:, 0], r[:, 1], "--", color=GT_COLOR, linewidth=1.2, label="Ground truth")
        lc = colored_path(ax, e[:, :2], err, norm)
        ax.set_aspect("equal", adjustable="datalim")
        ax.autoscale_view()
        rmse = float(np.sqrt(np.mean(err ** 2)))
        ax.set_title(f"{ptitle}{chr(10) if two_lines else '  '}(ATE {rmse:.3f} m)", color=TEXT)
        ax.set_xlabel("x (m)")
        ax.set_ylabel("y (m)")
        ax.legend(loc="best", fontsize=8)
    cb = fig.colorbar(lc, ax=axes[0].tolist(), shrink=0.85, pad=0.02)
    cb.set_label("Position error (m)")
    cb.outline.set_visible(False)
    fig.suptitle(title, color=TEXT, y=1.08 if two_lines else 1.02)
    save(fig, name)


def trajectory_figure(dataset, seq, label, summary, runs, order=None, name=None, what=""):
    algs = [a for a in (order or ALG_ORDER)
            if any(s["algorithm"] == a and s["sequence"] == seq and not s["successful_runs"].startswith("0/")
                   for s in summary)]
    panels = []
    for a in algs:
        run = _first_ok_run(runs, a, seq)
        p = load_pair(dataset, a, seq, run) if run else None
        if p:
            panels.append((ALG_NAME[a], (p, ape_errors(*p))))
    if not panels:
        print(f"  skip {seq}: no successful run")
        return
    length = next((s["trajectory_length_m"] for s in summary if s["sequence"] == seq), "?")
    label = f"{label}, " if label else ""
    _draw_trajectories(panels, f"{DS_NAME[dataset]} {seq}: {what}{label}{length} m of path (run 1, top view)",
                       name or f"traj_{dataset}_{seq}")


def tuned_trajectory_figures(summary, runs):
    """traj_tuned_<dataset>_<seq>: every sequence on which the tuned variant succeeded, next to the algorithms
    that work with their defaults (TUNED_ORDER)."""
    for ds, order in TUNED_ORDER.items():
        tuned = [a for a in order if a.endswith("_tuned")][0]
        seqs = sorted(s["sequence"] for s in summary if s["dataset"] == ds and s["algorithm"] == tuned
                      and "_start" not in s["sequence"] and not s["successful_runs"].startswith("0/"))
        print(f"{DS_NAME[ds]}: trajectories with {ALG_NAME[tuned]} ({len(seqs)} sequences)")
        for seq in seqs:
            trajectory_figure(ds, seq, "", summary, runs, order, f"traj_tuned_{ds}_{seq}",
                              f"with {ALG_NAME[tuned]}, ")


def start_offset_figures(summary, runs):
    """Supplementary: SR-LIVO runs started later in a sequence (e.g. Dynamic01_start5s), next to the other
    algorithms on the same sequence started at 0 s. Each panel is evaluated over its own run, as in the tables."""
    for s in summary:
        seq = s["sequence"]
        if "_start" not in seq or s["successful_runs"].startswith("0/"):
            continue
        base, dataset, alg = seq.split("_start")[0], s["dataset"], s["algorithm"]
        offset = re.sub(r"(\d+)s$", r"\1 s", seq.split("_start")[1])  # "5s" -> "5 s"
        panels = []
        for a in ALG_ORDER:
            use = seq if a == alg else base
            run = _first_ok_run(runs, a, use)
            p = load_pair(dataset, a, use, run) if run else None
            if p:
                panels.append((f"{ALG_NAME[a]}, from {offset}" if use == seq else f"{ALG_NAME[a]}, from 0 s",
                               (p, ape_errors(*p))))
        if not panels:
            print(f"  skip {seq}: no successful run")
            continue
        base_len = next((x["trajectory_length_m"] for x in summary if x["sequence"] == base), "?")
        _draw_trajectories(panels, f"{DS_NAME[dataset]} {base}: {ALG_NAME[alg]} started {offset} into the bag "
                                   f"({s['trajectory_length_m']} of {base_len} m, supplementary; run 1, top view)",
                           f"traj_{dataset}_{seq}")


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
def box_figure(dataset, runs, summary, order=None, name=None):
    seqs = sorted({r["sequence"] for r in runs if r["dataset"] == dataset and "_start" not in r["sequence"]})
    order = order or ALG_ORDER
    algs = [a for a in order if any(r["algorithm"] == a and r["dataset"] == dataset and r["status"] == "SUCCESS"
                                    and "_start" not in r["sequence"] for r in runs)]
    failed = [a for a in order if a not in algs and any(r["algorithm"] == a and r["dataset"] == dataset
                                                        for r in runs)]
    # algorithms that work on some sequences but fail on others: name the failed sequences
    partly = {a: [q for q in seqs if any(r["algorithm"] == a and r["sequence"] == q for r in runs)
                  and not any(r["algorithm"] == a and r["sequence"] == q and r["status"] == "SUCCESS" for r in runs)]
              for a in algs}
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
    note = "; ".join([f"{ALG_NAME[a]} failed on every sequence" for a in failed]
                     + [f"{ALG_NAME[a]} failed on {', '.join(q)}" for a, q in partly.items() if q])
    ax.set_title(f"{DS_NAME[dataset]}: ATE of every run (y-axis zoomed, does not start at 0)"
                 + (f"\n{note}" if note else ""), color=TEXT, loc="left")
    save(fig, name or f"box_ate_{dataset}")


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


# ---------------------------------------------------------------- 5. failure figures
NTU_SEQS = ["eee_01", "eee_02", "eee_03", "nya_01", "nya_02", "nya_03", "sbs_01", "sbs_02", "sbs_03"]


def _load_tum(alg, seq, run):
    path = os.path.join(ev.RESULTS, alg, seq, f"run{run}_traj.tum")
    return np.loadtxt(path, ndmin=2) if os.path.isfile(path) and os.path.getsize(path) > 0 else None


def _metres(v, _pos=None):
    return f"{v / 1000:g} km" if v >= 1000 else f"{v:g} m"


def gf2_divergence_figure(runs):
    """Ground-Fusion++ on NTU VIRAL, from the recorded trajectories only (no ground truth needed).
    Distance from the start point = norm of the position in the algorithm's own odometry frame, which starts
    at the first pose. FAST-LIVO2 (run 1, ATE 0.05-0.09 m against ground truth) is drawn as the working reference.
    Share of scans = Ground-Fusion++ poses / FAST-LIVO2 poses; FAST-LIVO2 gives one pose per LiDAR scan (10 Hz)."""
    data = []
    for seq in NTU_SEQS:
        g_runs = sorted(int(r["run"]) for r in runs if r["algorithm"] == "gf2" and r["sequence"] == seq)
        f_runs = sorted(int(r["run"]) for r in runs if r["algorithm"] == "fastlivo2" and r["sequence"] == seq
                        and r["status"] == "SUCCESS")
        g = _load_tum("gf2", seq, g_runs[0]) if g_runs else None
        f = _load_tum("fastlivo2", seq, f_runs[0]) if f_runs else None
        if g is not None and f is not None:
            data.append((seq, g, f))
    if not data:
        print("  skip Ground-Fusion++ figure: no NTU VIRAL trajectories")
        return
    floor = 0.1  # m; the log axis cannot show 0, so poses closer than this to the start are not drawn
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(10, 3.9), gridspec_kw={"width_ratios": [1.7, 1]})
    g_end, f_max, hidden, shares = [], [], 0, []
    for seq, g, f in data:
        t0 = f[0, 0]
        for alg, traj in (("fastlivo2", f), ("gf2", g)):
            d = np.linalg.norm(traj[:, 1:4], axis=1)
            hidden += int(np.sum(d < floor))
            ax1.plot(traj[:, 0] - t0, np.where(d < floor, np.nan, d), color=ALG_COLOR[alg], linewidth=0.9,
                     alpha=0.8, zorder=3 if alg == "gf2" else 2)
        g_end.append(np.linalg.norm(g[-1, 1:4]))
        f_max.append(np.linalg.norm(f[:, 1:4], axis=1).max())
        shares.append((seq, len(g), len(f)))
    ax1.set_yscale("log")
    ax1.set_ylim(floor, 2e5)
    ax1.yaxis.set_major_locator(FixedLocator([0.1, 1, 10, 100, 1e3, 1e4, 1e5]))
    ax1.yaxis.set_major_formatter(FuncFormatter(_metres))
    ax1.yaxis.set_minor_locator(NullLocator())
    ax1.set_xlabel("Time since FAST-LIVO2's first pose (s)")
    ax1.set_ylabel("Distance from the start point")
    ax1.grid(axis="x", visible=False)
    xmax = max(f[-1, 0] - f[0, 0] for _, _, f in data)
    ax1.set_xlim(0, xmax * 1.02)
    labels = {"gf2": f"Ground-Fusion++: ends {min(g_end) / 1000:.1f}–{max(g_end) / 1000:.0f} km from the start",
              "fastlivo2": f"FAST-LIVO2: stays within {max(f_max):.0f} m of the start"}
    ax1.legend(handles=[plt.Line2D([], [], color=ALG_COLOR[a], linewidth=2, label=labels[a])
                        for a in ("gf2", "fastlivo2")], loc="upper left", fontsize=8)
    ax1.set_title(f"NTU VIRAL, all {len(data)} flights: Ground-Fusion++ drifts kilometres away",
                  color=TEXT, loc="left")
    y = np.arange(len(shares))[::-1]
    pct = [100 * n_g / n_f for _, n_g, n_f in shares]
    ax2.barh(y, pct, height=0.6, color=ALG_COLOR["gf2"], edgecolor="white", zorder=2)
    for yi, p, (_, n_g, n_f) in zip(y, pct, shares):
        ax2.text(p + 1.5, yi, f"{p:.0f}%  ({n_g} of {n_f})", va="center", fontsize=7.5, color=TEXT)
    ax2.set_yticks(y)
    ax2.set_yticklabels([s for s, _, _ in shares])
    ax2.set_xlim(0, 100)
    ax2.set_xlabel("LiDAR scans that gave a Ground-Fusion++ pose (%)")
    ax2.grid(axis="y", visible=False)
    ax2.set_title(f"It outputs a pose for only {min(pct):.0f}–{max(pct):.0f}% of scans", color=TEXT, loc="left")
    note = ("Distance = position in each algorithm's own odometry frame (run 1). "
            f"Scans = FAST-LIVO2 poses (one per 10 Hz scan). {hidden} poses under {floor:g} m not drawn (log axis).")
    fig.text(0.01, -0.04, note, fontsize=7.5, color=MUTED)
    save(fig, "fail_gf2_ntu_viral")
    print(f"  Ground-Fusion++ end distance {min(g_end) / 1000:.1f}-{max(g_end) / 1000:.1f} km; "
          f"FAST-LIVO2 max {max(f_max):.1f} m; scans with a pose {min(pct):.1f}-{max(pct):.1f}%")


# SR-LIVO's IMU start-up check on M3DGR Dynamic01 (Task 1, section 1.4.2): noise score of the accelerometer
# in a 3 s window; SR-LIVO starts only if the first window scores <= 0.6. Computed from the
# /livox/mid360/imu_ms2 messages of Dynamic01.bag; the robot starts moving 0.63 s into the bag.
SRLIVO_LIMIT, ROBOT_MOVES_S, SRLIVO_WINDOW_S = 0.6, 0.63, 3.0
SRLIVO_WINDOWS = [(0, 0.743), (1, 0.756), (2, 0.537), (3, 0.384), (5, 0.139), (10, 0.651), (20, 0.392)]


def srlivo_init_figure(summary):
    fig, ax = plt.subplots(figsize=(6.4, 3.4))
    for start, score in SRLIVO_WINDOWS:
        first = start == 0
        ax.plot([start, start + SRLIVO_WINDOW_S], [score, score], color=ALG_COLOR["srlivo"],
                linewidth=3 if first else 1.6, solid_capstyle="butt", zorder=3)
        ax.scatter(start + SRLIVO_WINDOW_S / 2, score, s=34 if first else 22, zorder=4,
                   facecolor=ALG_COLOR["srlivo"] if score > SRLIVO_LIMIT else "white",
                   edgecolor=ALG_COLOR["srlivo"], linewidth=1.3)
    ax.axhline(SRLIVO_LIMIT, color=MUTED, linestyle="--", linewidth=1, zorder=1)
    ax.text(23.9, SRLIVO_LIMIT + 0.02, f"limit {SRLIVO_LIMIT:g}: start allowed below",
            ha="right", va="bottom", fontsize=8, color=MUTED)
    ax.axvline(ROBOT_MOVES_S, color=TEXT, linewidth=0.8, zorder=1)
    ax.text(ROBOT_MOVES_S + 0.25, 0.04, f"robot starts moving ({ROBOT_MOVES_S:g} s)", fontsize=8, color=TEXT)
    ax.annotate("first window, the one SR-LIVO checks:\n0.743, start refused",
                xy=(0.3, 0.743), xytext=(5.0, 0.87), fontsize=8, color=TEXT,
                arrowprops=dict(arrowstyle="->", color=MUTED, linewidth=0.8))
    row = next((s for s in summary if s["algorithm"] == "srlivo" and s["sequence"] == "Dynamic01_start5s"), None)
    extra = (f"\nrun started here: ATE {row['ate_rmse_m'].split()[0]} m" if row and row["ate_rmse_m"] != "FAILED"
             else "")
    ax.annotate(f"window from 5 s: 0.139{extra}", xy=(6.5, 0.139), xytext=(9.0, 0.16), fontsize=8,
                color=TEXT, va="center", arrowprops=dict(arrowstyle="->", color=MUTED, linewidth=0.8))
    ax.set_xlim(-0.5, 24)
    ax.set_ylim(0, 1.0)
    ax.set_xlabel("Time in Dynamic01 (s); each line is one 3 s window")
    ax.set_ylabel("Accelerometer noise score")
    ax.grid(axis="x", visible=False)
    ax.set_title("M3DGR: SR-LIVO needs 3 s of standing still, the robot moves after 0.63 s",
                 color=TEXT, loc="left")
    fig.text(0.01, -0.09, "Filled dot = window above the limit, open dot = below. Result on M3DGR: 0 of 24 runs "
             "started (8 sequences x 3).", fontsize=7.5, color=MUTED)
    save(fig, "fail_srlivo_m3dgr")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--easy-hard", default="", help='e.g. "m3dgr:Varying-illu01,Dark04 ntu_viral:nya_01,eee_03"')
    ap.add_argument("--rpe-seq", default="nya_01")
    ap.add_argument("--only", choices=["all", "failures", "traj", "start", "tuned"], default="all")
    args = ap.parse_args()
    runs, summary = read_csv("results_runs.csv"), read_csv("results_summary.csv")
    if args.only == "failures":
        print("Failure figures:")
        gf2_divergence_figure(runs)
        srlivo_init_figure(summary)
        print(f"\nAll figures in {FIG}")
        return
    if args.only == "tuned":
        print("Tuned variants: ATE box plots")
        for ds in ("m3dgr", "ntu_viral"):
            if any(r["algorithm"].endswith("_tuned") and r["dataset"] == ds for r in runs):
                box_figure(ds, runs, summary, TUNED_ORDER[ds], f"box_ate_{ds}_tuned")
        tuned_trajectory_figures(summary, runs)
        print(f"\nAll figures in {FIG}")
        return
    if args.only == "start":
        print("Supplementary: runs started later in a sequence")
        start_offset_figures(summary, runs)
        print(f"\nAll figures in {FIG}")
        return
    if args.only == "traj":
        for ds in ("m3dgr", "ntu_viral"):
            print(f"{DS_NAME[ds]}: trajectory of every sequence")
            named = dict(pick_easy_hard(summary, ds))  # easiest / hardest keep their label in the title
            seqs = sorted({s["sequence"] for s in summary if s["dataset"] == ds and "_start" not in s["sequence"]})
            for seq in seqs:
                trajectory_figure(ds, seq, named.get(seq, ""), summary, runs)
        print("Supplementary: runs started later in a sequence")
        start_offset_figures(summary, runs)
        print(f"\nAll figures in {FIG}")
        return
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
        if any(r["algorithm"] in TUNED_ORDER[ds] and r["algorithm"].endswith("_tuned") and r["dataset"] == ds for r in runs):
            box_figure(ds, runs, summary, TUNED_ORDER[ds], f"box_ate_{ds}_tuned")
    print("Supplementary: runs started later in a sequence")
    start_offset_figures(summary, runs)
    print("M3DGR conditions:")
    conditions_figure(summary)
    print(f"RPE along {args.rpe_seq}:")
    rpe_figure(args.rpe_seq, runs)
    print("Failure figures:")
    gf2_divergence_figure(runs)
    srlivo_init_figure(summary)
    print(f"\nAll figures in {FIG}")


if __name__ == "__main__":
    main()
