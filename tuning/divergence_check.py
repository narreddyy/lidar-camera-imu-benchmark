#!/usr/bin/env python3
"""When does a run diverge, and what did the algorithm log? (LAPTOP, numpy only; no ground truth needed)

For every run of one algorithm it prints, from the recorded trajectory (run<N>_traj.tum):
  - poses, tracked time, path length, final distance from the start point
  - the first moment the speed over a 1 s window exceeds MAX_SPEED (a ground robot drives < 2 m/s),
    i.e. when the estimate starts to run away, with the distance from the start point at that moment
and from the console log (run<N>_log.txt) how often typical warning lines appear.

Usage:  python3 divergence_check.py srlivo_tuned ["/media/nishwanth/One Touch/RATdata/results"] [run]
"""
import glob
import os
import re
import sys

import numpy as np

MAX_SPEED = 3.0  # m/s, over WINDOW
WINDOW = 1.0     # s
PATTERNS = {   # label: regular expression (case-insensitive) on the console log
    "pnp<10pts": r"三维点小于10个|points_3d.size",
    "cv-exception": r"cv exception|cv::Exception|camera frame skipped",
    "empty-input": r"Input points matrices are empty",
    "imu-noise": r"Too large noise",
    "degenerate": r"degenera",
    "warn/error": r"\[ WARN\]|\[ERROR\]|\bE\d{4} ",
}


def check(tum):
    d = np.loadtxt(tum, ndmin=2)
    t, p = d[:, 0] - d[0, 0], d[:, 1:4]
    step = np.linalg.norm(np.diff(p, axis=0), axis=1)
    j = np.searchsorted(t, t + WINDOW)                      # pose about 1 s later
    ok = j < len(t)
    i = np.nonzero(ok)[0]
    speed = np.linalg.norm(p[j[ok]] - p[i], axis=1) / (t[j[ok]] - t[i])
    bad = i[speed > MAX_SPEED]
    out = {"poses": len(t), "tracked_s": t[-1], "path_m": step.sum(), "end_dist_m": np.linalg.norm(p[-1] - p[0])}
    if len(bad):
        k = bad[0]
        out["jump_at_s"] = t[k]
        out["jump_speed"] = speed[np.searchsorted(i, k)]
        out["dist_at_jump"] = np.linalg.norm(p[k] - p[0])
    return out


def main():
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    alg = sys.argv[1]
    root = sys.argv[2] if len(sys.argv) > 2 else "/media/nishwanth/One Touch/RATdata/results"
    run = sys.argv[3] if len(sys.argv) > 3 else "1"
    seqs = sorted(d for d in glob.glob(os.path.join(root, alg, "*")) if os.path.isdir(d))
    if not seqs:
        sys.exit(f"No results under {os.path.join(root, alg)}")
    print(f"{alg}, run {run}; runaway = first {WINDOW:g} s window with speed above {MAX_SPEED:g} m/s")
    print(f"{'sequence':16}{'poses':>6}{'tracked':>9}{'path':>10}{'end dist':>11}   {'runaway':<38}log counts")
    for d in seqs:
        seq = os.path.basename(d)
        tum, log = os.path.join(d, f"run{run}_traj.tum"), os.path.join(d, f"run{run}_log.txt")
        if not os.path.isfile(tum) or os.path.getsize(tum) == 0:
            print(f"{seq:16} no trajectory (run evaluate_all.py first, or the run produced no poses)")
            continue
        r = check(tum)
        jump = (f"at {r['jump_at_s']:6.1f} s, {r['jump_speed']:6.1f} m/s, {r['dist_at_jump']:5.1f} m from start "
                if "jump_at_s" in r else "none")
        counts = ""
        if os.path.isfile(log):
            text = open(log, errors="replace").read()
            counts = "  ".join(f"{k} {len(re.findall(v, text, re.I))}" for k, v in PATTERNS.items()
                               if re.search(v, text, re.I))
        print(f"{seq:16}{r['poses']:6d}{r['tracked_s']:8.1f}s{r['path_m']:9.1f}m{r['end_dist_m']:10.1f}m   "
              f"{jump:<38}{counts or '-'}")


if __name__ == "__main__":
    main()
