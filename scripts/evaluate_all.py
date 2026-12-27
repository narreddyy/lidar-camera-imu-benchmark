#!/usr/bin/env python3
"""Evaluates every benchmark run with evo and writes two tables.

Run on the laptop with the evo environment active:
    source ~/evo_env/bin/activate
    python3 "/media/nishwanth/One Touch/RATdata/scripts/evaluate_all.py"

For each run folder results/<algorithm>/<sequence>/ it:
  1. converts run<N>_traj.bag to run<N>_traj.tum (evo_traj), if not done yet
  2. computes ATE  = evo_ape, translation part, SE(3) alignment (-a), no scale
  3. computes RPE  = evo_rpe, point_distance, -a, delta 1 m: the length error of each 1 m segment.
     (evo's default trans_part RPE depends on the body-frame orientation; the GT markers and the
      algorithms' IMUs are mounted with different rotations, which inflates trans_part RPE to >1 m.)
  4. marks failures and finds the reason in the run log
NTU VIRAL and GrandTour (same method as NTU's official viral_eval scripts; GrandTour's own guide
(grand_tour_ros1 README) prescribes the same prism conversion):
  - the Leica ground truth is the position of a prism 0.4 m from the IMU, so each estimated pose is
    moved to the prism first: p_prism = p + R * t_prism, with t_prism from the dataset calibration
    (trans_B2prism.csv) expressed in the frame the algorithm estimates (see LEVER_ARM below);
  - the ground truth (about 20 Hz) is linearly interpolated to the estimate timestamps
    (only where a GT sample exists within 0.1 s on both sides).
  ATE without the prism correction is also written (ate_rmse_no_lever) to show its effect.
Writes results/results_runs.csv (one row per run) and results/results_summary.csv
(mean +- std over successful runs, per algorithm and sequence). Re-running is safe.
"""
import csv
import glob
import os
import re
import shutil
import statistics
import subprocess
import sys
import tempfile

import numpy as np

DATA = os.environ.get("RAT_DATA", "/media/nishwanth/One Touch/RATdata")  # set RAT_DATA to use another folder
RESULTS = os.path.join(DATA, "results")
GT_DIRS = {"m3dgr": os.path.join(DATA, "m3dgr"), "ntu_viral": os.path.join(DATA, "ntu_viral"),
           "grandtour": os.path.join(DATA, "datasets", "grandtour")}  # GT_<mission>.txt from scripts/grandtour_convert.py
PRISM_DATASETS = ("ntu_viral", "grandtour")  # ground truth = Leica prism positions

# NTU VIRAL calibration: prism position in the body (VN100 IMU) frame, and horizontal lidar in the body frame
NTU_B2PRISM = np.array([-0.293656, -0.012288, -0.273095])
NTU_T_BODY_LIDAR = np.array([-0.050, 0.000, 0.055])  # rotation is identity
GT_IMU2PRISM = np.array([-0.001055161, -0.017941355, -0.083763391])  # GrandTour prism in the livox_imu frame
# Prism position in the frame each algorithm's pose refers to:
#   FAST-LIVO2 and Ground-Fusion++ estimate the VN100 (/imu/imu) frame = NTU body frame
#   SR-LIVO's official ntu.yaml uses the Ouster IMU with identity IMU-lidar extrinsic = lidar frame
LEVER_ARM = {
    ("ntu_viral", "fastlivo2"): NTU_B2PRISM,
    ("ntu_viral", "gf2"): NTU_B2PRISM,
    ("ntu_viral", "srlivo"): NTU_B2PRISM - NTU_T_BODY_LIDAR,
    # GrandTour: all three algorithms estimate the Mid-360 IMU (livox_imu) frame. Prism position in that frame,
    # T_livox_imu_prism from tf_model.bag (identical in all 7 missions, see calib_<mission>.yaml)
    ("grandtour", "fastlivo2"): GT_IMU2PRISM,
    ("grandtour", "srlivo"): GT_IMU2PRISM,
    ("grandtour", "gf2"): GT_IMU2PRISM,
}
NTU_MAX_GAP = 0.1  # s, GT interpolation window (as viral_eval)

# Algorithm/dataset combinations that cannot work, with the reason found in the code (added to failed runs)
NOT_SUITABLE = {
    ("ntu_viral", "gf2"): "not suitable: its LIO cuts lidar frames at camera images and drops the first 2 images "
                          "per scan (lidarodom.cpp getMeasureMents, count > 2); NTU VIRAL camera is 10 Hz = lidar "
                          "rate, so most scans are never processed (237 of ~1810 on eee_03) and the filter diverges",
}
DIVERGED_M = 10.0  # ATE RMSE above this = diverged

# Known failure messages in the logs -> readable reason
REASONS = [
    (r"Too large noise of accelerometer", "IMU initialisation failed: no 3 s static period at the start"),
    # Ground-Fusion++ static IMU initialisation (static_imu_init.cc): "accelerometer noise too large", "IMU degraded"
    (r"加计测量噪声太大", "IMU start-up check failed (accelerometer noise too large at the start)"),
    (r"Wait more IMU measurements", "never initialised (waiting for IMU data)"),
    (r"pcl::IOException", "no map built (crashed while saving an empty map)"),
    (r"process has died", "a ROS node crashed"),
    (r"Segmentation fault|core dumped", "segmentation fault"),
]


def run(cmd):
    p = subprocess.run(cmd, capture_output=True, text=True)
    return p.returncode, p.stdout + p.stderr


def parse_stats(text):
    stats = {}
    for key in ("rmse", "mean", "max", "std"):
        m = re.search(rf"^\s*{key}\s+([0-9.eE+-]+)\s*$", text, re.M)
        if m:
            stats[key] = float(m.group(1))
    return stats


def read_status(path):
    st = {}
    with open(path) as f:
        for line in f:
            if ":" in line:
                k, v = line.split(":", 1)
                st[k.strip()] = v.strip()
    return st


def find_gt(seq):
    """Returns (dataset, GT file) or (dataset or None, None)."""
    base = re.sub(r"_start\d+s$", "", seq)
    for name, root in GT_DIRS.items():
        p = os.path.join(root, base, f"GT_{base}.txt")
        if os.path.isfile(p):
            return name, p
        if os.path.isdir(os.path.join(root, base)):
            return name, None
    return None, None


def rotate(q, v):
    """Rotates vector v by unit quaternions q (N x 4, order qx qy qz qw)."""
    u, w = q[:, :3], q[:, 3:4]
    q_norm = np.linalg.norm(q, axis=1, keepdims=True)
    u, w = u / q_norm, w / q_norm
    c = np.cross(u, v)
    return v + 2 * w * c + 2 * np.cross(u, c)


def path_length(gt_file, t0=None, t1=None):
    """Length (m) of the ground-truth path between t0 and t1 (whole file if None), and its duration (s).
    Samples closer than 0.1 s are skipped so that sensor jitter (mocap at 300 Hz) does not add length."""
    g = np.loadtxt(gt_file, ndmin=2)
    g = g[np.argsort(g[:, 0])]
    if t0 is not None:
        g = g[(g[:, 0] >= t0) & (g[:, 0] <= t1)]
    if len(g) < 2:
        return 0.0, 0.0
    keep, last = [0], g[0, 0]
    for i in range(1, len(g)):
        if g[i, 0] - last >= 0.1:
            keep.append(i)
            last = g[i, 0]
    p = g[keep, 1:4]
    return float(np.linalg.norm(np.diff(p, axis=0), axis=1).sum()), float(g[-1, 0] - g[0, 0])


def prepare_ntu(gt_file, tum, lever, tmp):
    """Prism-corrected estimate and GT interpolated to its timestamps. Returns (est, est_raw, gt) paths."""
    est = np.loadtxt(tum, ndmin=2)
    gt = np.loadtxt(gt_file, ndmin=2)
    gt = gt[np.argsort(gt[:, 0])]
    t = est[:, 0]
    i = np.searchsorted(gt[:, 0], t)
    ok = (i > 0) & (i < len(gt))
    i = np.clip(i, 1, len(gt) - 1)
    t0, t1 = gt[i - 1, 0], gt[i, 0]
    ok &= (t - t0 <= NTU_MAX_GAP) & (t1 - t <= NTU_MAX_GAP)
    a = ((t - t0) / np.maximum(t1 - t0, 1e-9))[:, None]
    gt_xyz = (1 - a) * gt[i - 1, 1:4] + a * gt[i, 1:4]
    est, gt_xyz = est[ok], gt_xyz[ok]
    gt_out = np.hstack([est[:, :1], gt_xyz, np.tile([0, 0, 0, 1.0], (len(est), 1))])
    est_raw = est.copy()
    if lever is not None:
        est[:, 1:4] += rotate(est[:, 4:8], lever)
    paths = [os.path.join(tmp, n) for n in ("est.tum", "est_raw.tum", "gt.tum")]
    for path, arr in zip(paths, (est, est_raw, gt_out)):
        np.savetxt(path, arr, fmt="%.9f")
    return paths, int(ok.sum())


def failure_reason(log_path, default="no poses published (see log)"):
    if not os.path.isfile(log_path):
        return "no log" if default else None
    with open(log_path, errors="ignore") as f:
        text = f.read()
    for pattern, reason in REASONS:
        if re.search(pattern, text):
            return reason
    return default


def to_tum(bag, topic, tum):
    # an existing TUM file is used when the bag is absent (published repository) or not newer than it
    if os.path.isfile(tum) and (not os.path.isfile(bag) or os.path.getmtime(tum) >= os.path.getmtime(bag)):
        return True
    if not os.path.isfile(bag):
        return False
    tmp = tempfile.mkdtemp()
    p = subprocess.run(["evo_traj", "bag", bag, topic, "--save_as_tum"], cwd=tmp,
                       capture_output=True, text=True)
    code = p.returncode
    made = glob.glob(os.path.join(tmp, "*.tum"))
    ok = code == 0 and len(made) == 1
    if ok:
        shutil.move(made[0], tum)
    shutil.rmtree(tmp, ignore_errors=True)
    return ok


def main():
    if not shutil.which("evo_ape"):
        sys.exit("evo not found. Run: source ~/evo_env/bin/activate")
    rows = []
    for status_path in sorted(glob.glob(os.path.join(RESULTS, "*", "*", "run*_status.txt"))):
        folder = os.path.dirname(status_path)
        alg = os.path.basename(os.path.dirname(folder))
        seq = os.path.basename(folder)
        n = re.search(r"run(\d+)_status", status_path).group(1)
        st = read_status(status_path)
        dataset, gt = find_gt(seq)
        row = {"dataset": dataset or "?", "algorithm": alg, "sequence": seq, "run": int(n),
               "status": st.get("result", "?"),
               "start_offset_s": st.get("start_offset_s", "0"), "poses": st.get("trajectory_messages", ""),
               "ate_rmse": "", "ate_mean": "", "ate_max": "", "ate_std": "", "rpe_rmse_1m": "",
               "ate_rmse_no_lever": "", "lever_arm": "", "gt_length_m": "", "duration_s": "", "reason": ""}
        if row["status"] != "SUCCESS":
            row["reason"] = failure_reason(os.path.join(folder, f"run{n}_log.txt"))
        elif gt is None:
            row["status"], row["reason"] = "NO_GT", "ground truth not found"
        else:
            bag = os.path.join(folder, f"run{n}_traj.bag")
            tum = os.path.join(folder, f"run{n}_traj.tum")
            if not to_tum(bag, st.get("topic", ""), tum):
                row["status"], row["reason"] = "EVAL_ERROR", "could not convert trajectory"
            else:
                tmp = tempfile.mkdtemp()
                ref, est, ate_raw = gt, tum, {}
                if dataset in PRISM_DATASETS:
                    base_alg = re.sub(r"^smoke_", "", alg).replace("_tuned", "")  # tuned / smoke test: same frame
                    lever = LEVER_ARM.get((dataset, base_alg))
                    (est, est_raw, ref), n_ok = prepare_ntu(gt, tum, lever, tmp)
                    row["lever_arm"] = " ".join(f"{v:.4f}" for v in lever) if lever is not None else "none"
                    if n_ok > 10:
                        _, out = run(["evo_ape", "tum", ref, est_raw, "-a"])
                        ate_raw = parse_stats(out)
                t_est = np.loadtxt(est, ndmin=2)[:, 0]
                if len(t_est) > 1:
                    seg_len, seg_dur = path_length(gt, t_est.min(), t_est.max())
                    row["gt_length_m"], row["duration_s"] = f"{seg_len:.1f}", f"{seg_dur:.1f}"
                _, out = run(["evo_ape", "tum", ref, est, "-a"])
                ate = parse_stats(out)
                _, out = run(["evo_rpe", "tum", ref, est, "-a", "--delta", "1", "--delta_unit", "m",
                              "--pose_relation", "point_distance"])
                rpe = parse_stats(out)
                shutil.rmtree(tmp, ignore_errors=True)
                if "rmse" in ate_raw:
                    row["ate_rmse_no_lever"] = f"{ate_raw['rmse']:.4f}"
                if "rmse" not in ate:
                    row["status"], row["reason"] = "EVAL_ERROR", "evo_ape failed (no time overlap?)"
                else:
                    row.update(ate_rmse=f"{ate['rmse']:.4f}", ate_mean=f"{ate.get('mean', 0):.4f}",
                               ate_max=f"{ate.get('max', 0):.4f}", ate_std=f"{ate.get('std', 0):.4f}",
                               rpe_rmse_1m=f"{rpe['rmse']:.4f}" if "rmse" in rpe else "")
                    if ate["rmse"] > DIVERGED_M:
                        row["status"], row["reason"] = "DIVERGED", f"ATE RMSE {ate['rmse']:.1f} m"
                        why = failure_reason(os.path.join(folder, f"run{n}_log.txt"), default=None)
                        if why:
                            row["reason"] += f"; {why}"
        if row["status"] != "SUCCESS" and (dataset, alg) in NOT_SUITABLE:
            row["reason"] = NOT_SUITABLE[(dataset, alg)] + (f" ({row['reason']})" if row["reason"] else "")
        rows.append(row)
        print(f"{row['dataset']:9} {alg:10} {seq:16} run{n}  {row['status']:10} ATE {row['ate_rmse'] or '-':>8}  "
              f"RPE {row['rpe_rmse_1m'] or '-':>8}  {row['reason']}")

    if not rows:
        sys.exit("No runs found in " + RESULTS)
    with open(os.path.join(RESULTS, "results_runs.csv"), "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)

    seq_len = {}  # whole ground-truth path per sequence
    for seq in sorted({r["sequence"] for r in rows}):
        _, g = find_gt(seq)
        if g:
            seq_len[seq] = path_length(g)

    summary = []
    for ds, alg, seq in sorted({(r["dataset"], r["algorithm"], r["sequence"]) for r in rows}):
        rs = [r for r in rows if r["algorithm"] == alg and r["sequence"] == seq]
        ok = [r for r in rs if r["status"] == "SUCCESS"]
        ate = [float(r["ate_rmse"]) for r in ok]
        rpe = [float(r["rpe_rmse_1m"]) for r in ok if r["rpe_rmse_1m"]]
        fmt = lambda v: (f"{statistics.mean(v):.3f} +- {statistics.stdev(v):.3f}" if len(v) > 1
                         else (f"{v[0]:.3f}" if v else "FAILED"))
        reasons = sorted({r["reason"] for r in rs if r["status"] != "SUCCESS" and r["reason"]})
        lens = [float(r["gt_length_m"]) for r in ok if r["gt_length_m"]]
        length = statistics.mean(lens) if lens else seq_len.get(seq, (0.0, 0.0))[0]
        pct = f"{100 * statistics.mean(ate) / length:.2f}" if ate and length > 0 else ""
        summary.append({"dataset": ds, "algorithm": alg, "sequence": seq, "successful_runs": f"{len(ok)}/{len(rs)}",
                        "trajectory_length_m": f"{length:.1f}", "ate_rmse_m": fmt(ate), "ate_percent_of_length": pct,
                        "rpe_rmse_1m_m": fmt(rpe), "failure_reasons": "; ".join(reasons)})
    with open(os.path.join(RESULTS, "results_summary.csv"), "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(summary[0].keys()))
        w.writeheader()
        w.writerows(summary)

    print("\nSUMMARY (mean +- std over successful runs)")
    for s in summary:
        print(f"{s['dataset']:9} {s['algorithm']:10} {s['sequence']:17} {s['successful_runs']:>5}  "
              f"len {s['trajectory_length_m']:>6} m  ATE {s['ate_rmse_m']:>16} ({s['ate_percent_of_length'] or '-':>5} %)  "
              f"RPE {s['rpe_rmse_1m_m']:>16}  {s['failure_reasons'][:60]}")
    print("\nSEQUENCE LENGTHS (whole ground-truth path)")
    for seq, (length, dur) in sorted(seq_len.items()):
        print(f"{seq:17} {length:7.1f} m  {dur:6.1f} s")
    print("\nAVERAGE over sequences (successful runs only)")
    for ds, alg in sorted({(r["dataset"], r["algorithm"]) for r in rows}):
        per_seq = [(statistics.mean([float(r["ate_rmse"]) for r in rs]),
                    statistics.mean([float(r["rpe_rmse_1m"]) for r in rs if r["rpe_rmse_1m"]] or [float("nan")]))
                   for seq in sorted({r["sequence"] for r in rows if r["dataset"] == ds and r["algorithm"] == alg})
                   for rs in [[r for r in rows if r["algorithm"] == alg and r["sequence"] == seq
                               and r["status"] == "SUCCESS" and not re.search(r"_start\d+s$", seq)]] if rs]
        n_seq = len({r["sequence"] for r in rows if r["dataset"] == ds and r["algorithm"] == alg
                     and not re.search(r"_start\d+s$", r["sequence"])})
        if per_seq:
            print(f"{ds:9} {alg:10} ATE {statistics.mean(v[0] for v in per_seq):.3f}  "
                  f"RPE {statistics.mean(v[1] for v in per_seq):.3f}  ({len(per_seq)}/{n_seq} sequences succeeded)")
        else:
            print(f"{ds:9} {alg:10} FAILED on all {n_seq} sequences")
    print(f"\nWritten: {RESULTS}/results_runs.csv and results_summary.csv")


if __name__ == "__main__":
    main()
