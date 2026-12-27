#!/usr/bin/env python3
"""SR-LIVO's IMU start-up check, replayed on every M3DGR bag (runs on the LAPTOP, no Docker needed).

SR-LIVO starts only when, from the first IMU sample on, at least `init_time` seconds of data have
a small spread (src/eskfEstimator.cpp, initialization() + tryInit()):
    acc score = || per-axis variance of the accelerometer || * (G / |mean acc|)^2   must be <= 0.6
    gyr score = || per-axis variance of the gyroscope ||                              must be <= 0.5
The variance is cumulative from the first sample (not a sliding window), with SR-LIVO's exact update.
For each sequence this prints the accelerometer score over the first seconds and when the check starts
to fail; then whether a chosen init_time passes on every sequence. (Vibration of the standing robot
already gives scores of about 0.1-0.3, so a low score does not mean the platform is perfectly still.)

Usage:  python3 m3dgr_imu_still_check.py ["/media/nishwanth/One Touch/RATdata/m3dgr"] [init_time, default 0.5]
GrandTour (IMU already in m/s^2, bags from scripts/grandtour_convert.py):
        RAT_IMU_TOPIC=/boxi/livox/imu RAT_IMU_SCALE=1 python3 m3dgr_imu_still_check.py ".../RATdata/datasets/grandtour" 0.5
It also prints the quietest init_time window in the first 60 s: if even that fails, the platform is never
still enough for the check, whenever it is retried.
Needs:  pip install rosbags   (in requirements.txt)
"""
import glob
import os
import sys
from pathlib import Path

import numpy as np
from rosbags.highlevel import AnyReader

TOPIC = os.environ.get("RAT_IMU_TOPIC", "/livox/mid360/imu")   # Livox Mid-360 IMU in M3DGR; acceleration in g
G = 9.81
SCALE = float(os.environ.get("RAT_IMU_SCALE", G))               # multiply acceleration by this to get m/s^2
SCAN_S = 60.0                                                   # seconds searched for the quietest window
MAX_ACC_VAR, MAX_GYR_VAR, MIN_INI_COUNT = 0.6, 0.5, 10
REPORT_AT = [0.25, 0.5, 0.75, 1.0, 1.5, 2.0, 3.0]


def scores(bag):
    t0 = None
    n = 1
    mean_a = mean_g = None
    cov_a = np.zeros(3)
    cov_g = np.zeros(3)
    out = []  # (t, n, acc score, gyr score)
    samples = []  # (t, ax, ay, az, gx, gy, gz) for the window search
    with AnyReader([Path(bag)]) as reader:
        conns = [c for c in reader.connections if c.topic == TOPIC]
        if not conns:
            return None
        for conn, _, raw in reader.messages(connections=conns):
            m = reader.deserialize(raw, conn.msgtype)
            t = m.header.stamp.sec + m.header.stamp.nanosec * 1e-9
            a = np.array([m.linear_acceleration.x, m.linear_acceleration.y, m.linear_acceleration.z]) * SCALE
            w = np.array([m.angular_velocity.x, m.angular_velocity.y, m.angular_velocity.z])
            if t0 is None:                       # first sample: mean = sample, n = 1 (as SR-LIVO)
                t0, mean_a, mean_g = t, a.copy(), w.copy()
            mean_g = mean_g + (w - mean_g) / n
            mean_a = mean_a + (a - mean_a) / n
            cov_g = cov_g * (n - 1.0) / n + (w - mean_g) ** 2 * (n - 1.0) / (n * n)
            cov_a = cov_a * (n - 1.0) / n + (a - mean_a) ** 2 * (n - 1.0) / (n * n)
            n += 1
            acc_score = np.linalg.norm(cov_a * (G / np.linalg.norm(mean_a)) ** 2)
            if t - t0 <= max(REPORT_AT) + 0.5:
                out.append((t - t0, n, acc_score, np.linalg.norm(cov_g)))
            samples.append((t - t0, *a, *w))
            if t - t0 > SCAN_S:
                break
    scores.samples = np.array(samples)
    return out


def quietest_window(samples, length):
    """Lowest acc score of any window of `length` s starting every 0.1 s (population variance, as the check)."""
    best = (np.inf, None, None)
    t = samples[:, 0]
    for start in np.arange(0.0, max(t[-1] - length, 0.0) + 1e-9, 0.1):
        w = samples[(t >= start) & (t < start + length)]
        if len(w) <= MIN_INI_COUNT:
            continue
        acc = np.linalg.norm(w[:, 1:4].var(axis=0) * (G / np.linalg.norm(w[:, 1:4].mean(axis=0))) ** 2)
        gyr = np.linalg.norm(w[:, 4:7].var(axis=0))
        if acc < best[0]:
            best = (acc, gyr, start)
    return best


def main():
    root = sys.argv[1] if len(sys.argv) > 1 else "/media/nishwanth/One Touch/RATdata/m3dgr"
    init_time = float(sys.argv[2]) if len(sys.argv) > 2 else 0.5
    # only <sequence>/<sequence>.bag (GrandTour mission folders also hold the downloaded source bags)
    bags = sorted(b for b in glob.glob(os.path.join(root, "*", "*.bag"))
                  if os.path.basename(b)[:-4] == os.path.basename(os.path.dirname(b)))
    if not bags:
        sys.exit(f"No bags found under {root}/<sequence>/<sequence>.bag")
    head = ("sequence         " + "".join(f"{f'{t:g} s':>9}" for t in REPORT_AT)
            + f"   at init_time {init_time:g} s   check fails   quietest {init_time:g} s window in {SCAN_S:g} s")
    print("Accelerometer score (limit 0.6) at each time; * = check fails\n" + head)
    longest = {}
    for bag in bags:
        seq = os.path.basename(bag)[:-4]
        s = scores(bag)
        if not s:
            print(f"{seq:16} no {TOPIC}")
            continue
        row = ""
        for t in REPORT_AT:
            _, _, a, _ = min(s, key=lambda x: abs(x[0] - t))
            row += f"{a:8.3f}{'*' if a > MAX_ACC_VAR else ' '}"
        fail = next((x[0] for x in s if x[1] > MIN_INI_COUNT and (x[2] > MAX_ACC_VAR or x[3] > MAX_GYR_VAR)), None)
        at = min(s, key=lambda x: abs(x[0] - init_time))
        longest[seq] = (fail if fail is not None else s[-1][0], at[2], at[3])
        fmt = lambda v: f"{v:.2f} s" if v is not None else "never "
        qa, qg, qs = quietest_window(scores.samples, init_time)
        quiet = f"{qa:.3f}{'*' if qa > MAX_ACC_VAR else ' '} at {qs:.1f} s" if qs is not None else "-"
        print(f"{seq:16}{row}   {at[2]:10.3f}{'*' if at[2] > MAX_ACC_VAR else ' '}         {fmt(fail):>10}   {quiet:>18}")
    if longest:
        first = min(longest, key=lambda k: longest[k][0])
        worst_acc = max(v[1] for v in longest.values())
        worst_gyr = max(v[2] for v in longest.values())
        ok = all(v[1] <= MAX_ACC_VAR and v[2] <= MAX_GYR_VAR for v in longest.values())
        print(f"\nEarliest failure of the check: {longest[first][0]:.2f} s ({first}).")
        print(f"init_time {init_time:g} s: highest accelerometer score {worst_acc:.3f} (limit {MAX_ACC_VAR}), "
              f"highest gyroscope score {worst_gyr:.4f} (limit {MAX_GYR_VAR}) -> "
              + ("passes on every sequence." if ok else "FAILS on at least one sequence."))


if __name__ == "__main__":
    main()
