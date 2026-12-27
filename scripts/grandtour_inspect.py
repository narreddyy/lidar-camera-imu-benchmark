#!/usr/bin/env python3
"""Inspect one downloaded GrandTour mission before converting it for the benchmark.

Prints everything the GrandTour configs and converters need:
  - Livox Mid-360 point cloud: PointCloud2 fields, per-point time field and its unit
  - Livox IMU: frame, rate, acceleration unit (g or m/s^2)
  - Alphasense cameras: image format, size, intrinsics, distortion model
  - TF calibration: livox_lidar <-> livox_imu <-> camera <-> prism (lever arm for the ground truth)
  - Ground truth: Leica AP20 prism rate, gaps and coverage; CPT7 odometry frames

Usage (inside the container):
  python3 /root/data/scripts/grandtour_inspect.py /root/data/datasets/grandtour/SNOW-3 \
      | tee /root/results/grandtour_snow3_inspect.txt
"""
import glob
import math
import os
import sys

import numpy as np
import rosbag
from sensor_msgs import point_cloud2

DTYPES = {1: "int8", 2: "uint8", 3: "int16", 4: "uint16", 5: "int32", 6: "uint32", 7: "float32", 8: "float64"}


def find_bag(folder, suffix):
    hits = sorted(glob.glob(os.path.join(folder, "*_" + suffix + ".bag")))
    if not hits:
        print("  (no *_%s.bag in %s)" % (suffix, folder))
        return None
    return hits[0]


def stamp(msg):
    return msg.header.stamp.to_sec()


def quat_to_rot(q):
    x, y, z, w = q
    return np.array([
        [1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
        [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
        [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]])


def tf_matrix(tr):
    T = np.eye(4)
    r = tr.transform.rotation
    t = tr.transform.translation
    T[:3, :3] = quat_to_rot((r.x, r.y, r.z, r.w))
    T[:3, 3] = (t.x, t.y, t.z)
    return T


def fmt_T(T):
    lines = ["    t = [%.6f, %.6f, %.6f]" % tuple(T[:3, 3])]
    lines.append("    R = [" + ",\n         ".join("%.9f, %.9f, %.9f" % tuple(row) for row in T[:3, :3]) + "]")
    return "\n".join(lines)


def section(title):
    print("\n" + "=" * 78 + "\n" + title + "\n" + "=" * 78)


def inspect_livox(folder):
    section("LIVOX MID-360 POINT CLOUD")
    bag = find_bag(folder, "livox")
    if not bag:
        return
    with rosbag.Bag(bag) as b:
        info = b.get_type_and_topic_info().topics
        for t, v in info.items():
            print("  topic %s  type %s  msgs %d  rate %.2f Hz" % (t, v.msg_type, v.message_count, v.frequency or 0))
        n = 0
        spans, offsets_start, counts = [], [], []
        for topic, msg, t in b.read_messages():
            if n == 0:
                print("  frame_id: %s   point_step %d   width %d   height %d" % (msg.header.frame_id, msg.point_step, msg.width, msg.height))
                print("  fields:")
                for f in msg.fields:
                    print("    %-12s offset %2d  %-8s count %d" % (f.name, f.offset, DTYPES.get(f.datatype, f.datatype), f.count))
                names = [f.name for f in msg.fields]
                tfield = next((c for c in ("timestamp", "time", "t", "offset_time") if c in names), None)
                print("  per-point time field: %s" % tfield)
                pts = list(point_cloud2.read_points(msg, field_names=names, skip_nans=False))
                print("  first 3 points: ")
                for p in pts[:3]:
                    print("    " + ", ".join("%s=%r" % (k, v) for k, v in zip(names, p)))
            if tfield is not None and n < 50:
                tv = np.array([p[0] for p in point_cloud2.read_points(msg, field_names=[tfield], skip_nans=False)], dtype=np.float64)
                hs = stamp(msg)
                spans.append(tv.max() - tv.min())
                offsets_start.append((tv.min(), tv.max(), hs))
                counts.append(len(tv))
            n += 1
            if n >= 50:
                break
        if spans:
            tmin, tmax, hs = offsets_start[0]
            print("  first scan: header stamp %.6f   time field min %.6f  max %.6f" % (hs, tmin, tmax))
            span = float(np.median(spans))
            # guess the unit from the scan span (a Mid-360 scan lasts ~0.1 s)
            for unit, scale in (("s", 1.0), ("ms", 1e-3), ("us", 1e-6), ("ns", 1e-9)):
                if 0.05 <= span * scale <= 0.2:
                    print("  median scan span %.6g -> time unit looks like %s (span %.4f s)" % (span, unit, span * scale))
                    break
            else:
                print("  median scan span %.6g (unit unclear)" % span)
            absolute = tmin > 1e8
            print("  time field is %s" % ("ABSOLUTE (epoch)" if absolute else "RELATIVE (offset in scan)"))
            if absolute:
                for unit, scale in (("s", 1.0), ("ns", 1e-9)):
                    if abs(tmin * scale - hs) < 5:
                        print("  scan start - header stamp = %.6f s (unit %s)" % (tmin * scale - hs, unit))
                        print("  scan end   - header stamp = %.6f s" % (tmax * scale - hs))
            print("  points per scan: median %d  min %d  max %d" % (np.median(counts), min(counts), max(counts)))


def inspect_imu(folder):
    section("LIVOX IMU")
    bag = find_bag(folder, "livox_imu")
    if not bag:
        return
    with rosbag.Bag(bag) as b:
        acc, gyr, ts = [], [], []
        for _, msg, _ in b.read_messages():
            if not ts:
                print("  topic frame_id: %s" % msg.header.frame_id)
            a, g = msg.linear_acceleration, msg.angular_velocity
            acc.append((a.x, a.y, a.z))
            gyr.append((g.x, g.y, g.z))
            ts.append(stamp(msg))
            if len(ts) >= 400:
                break
        acc, gyr, ts = np.array(acc), np.array(gyr), np.array(ts)
        norm = np.linalg.norm(acc, axis=1).mean()
        print("  rate %.1f Hz (first 400 msgs)" % (1.0 / np.median(np.diff(ts))))
        print("  mean acceleration (first 2 s): [%.4f, %.4f, %.4f]  |a| = %.4f" % (tuple(acc.mean(0)) + (norm,)))
        print("  -> unit is %s" % ("g (multiply by 9.80665 for m/s^2)" if norm < 2 else "m/s^2"))
        print("  mean gyro: [%.5f, %.5f, %.5f] rad/s   std |gyro| %.5f" % (tuple(gyr.mean(0)) + (np.linalg.norm(gyr, axis=1).std(),)))
        print("  acc std per axis: [%.4f, %.4f, %.4f]  (robot still at start if small)" % tuple(acc.std(0)))


def inspect_cameras(folder):
    section("ALPHASENSE CAMERAS")
    bag = find_bag(folder, "alphasense")
    if not bag:
        return
    try:
        import cv2
    except ImportError:
        cv2 = None
    seen_info, seen_img = set(), set()
    with rosbag.Bag(bag) as b:
        topics = list(b.get_type_and_topic_info().topics.keys())
        for topic, msg, _ in b.read_messages():
            if topic.endswith("camera_info") and topic not in seen_info:
                seen_info.add(topic)
                print("  %s" % topic)
                print("    frame_id %s  size %dx%d  model %s" % (msg.header.frame_id, msg.width, msg.height, msg.distortion_model))
                print("    K = %s" % (list(msg.K),))
                print("    D = %s" % (list(msg.D),))
            elif topic.endswith("compressed") and topic not in seen_img:
                seen_img.add(topic)
                shape = "?"
                if cv2 is not None:
                    img = cv2.imdecode(np.frombuffer(msg.data, np.uint8), cv2.IMREAD_UNCHANGED)
                    shape = str(None if img is None else img.shape)
                print("  %s  format '%s'  frame_id %s  decoded shape %s" % (topic, msg.format, msg.header.frame_id, shape))
            if len(seen_info) + len(seen_img) >= len(topics):
                break


def inspect_tf(folder):
    section("TF CALIBRATION (tf_model.bag, /tf_static)")
    bag = find_bag(folder, "tf_model")
    if not bag:
        return
    edges = {}
    dynamic = set()
    with rosbag.Bag(bag) as b:
        for topic, msg, _ in b.read_messages(topics=["/tf_static"]):
            for tr in msg.transforms:
                edges[tr.child_frame_id] = (tr.header.frame_id, tf_matrix(tr))
        for i, (topic, msg, _) in enumerate(b.read_messages(topics=["/tf"])):
            for tr in msg.transforms:
                dynamic.add("%s -> %s" % (tr.header.frame_id, tr.child_frame_id))
            if i > 2000:
                break
    frames = set(edges) | {p for p, _ in edges.values()}
    print("  %d static frames" % len(frames))
    print("  dynamic /tf edges: %s" % ", ".join(sorted(dynamic)))

    def to_root(f):
        T, chain = np.eye(4), [f]
        while f in edges:
            p, Tpc = edges[f]
            T = Tpc @ T
            f = p
            chain.append(f)
        return f, T, chain

    def rel(a, b):  # T_a_b: pose of frame b expressed in frame a
        ra, Ta, _ = to_root(a)
        rb, Tb, _ = to_root(b)
        if ra != rb:
            return None
        return np.linalg.inv(Ta) @ Tb

    interesting = [f for f in sorted(frames) if any(k in f.lower() for k in ("livox", "prism", "alphasense", "front_center", "base", "imu", "cpt7", "hesai"))]
    print("  frames of interest: %s" % ", ".join(interesting))
    for f in ("livox_lidar", "livox_imu", "prism"):
        if f in frames:
            root, _, chain = to_root(f)
            print("  chain %s: %s" % (f, " -> ".join(chain)))
    cams = [f for f in frames if "front_center" in f]
    pairs = [("livox_imu", "livox_lidar"), ("livox_lidar", "prism"), ("livox_imu", "prism"), ("base", "prism")]
    for c in cams:
        pairs += [("livox_imu", c), ("livox_lidar", c)]
    for a, b in pairs:
        if a in frames and b in frames:
            T = rel(a, b)
            if T is None:
                print("  T_%s_%s: frames not connected in /tf_static" % (a, b))
            else:
                print("  T_%s_%s (pose of %s in %s):" % (a, b, b, a))
                print(fmt_T(T))
        else:
            missing = [x for x in (a, b) if x not in frames]
            print("  T_%s_%s: missing frame(s) %s" % (a, b, missing))


def inspect_gt(folder):
    section("GROUND TRUTH")
    bag = find_bag(folder, "ap20_prism_position")
    lidar_bag = find_bag(folder, "livox")
    if bag:
        with rosbag.Bag(bag) as b:
            ts, xyz = [], []
            frame = None
            for _, msg, _ in b.read_messages():
                frame = msg.header.frame_id
                ts.append(stamp(msg))
                xyz.append((msg.point.x, msg.point.y, msg.point.z))
        ts, xyz = np.array(ts), np.array(xyz)
        dt = np.diff(ts)
        gaps = dt[dt > 0.5]
        path = np.linalg.norm(np.diff(xyz, axis=0), axis=1).sum()
        print("  AP20 prism: frame %s  %d points  median rate %.1f Hz" % (frame, len(ts), 1.0 / np.median(dt)))
        print("  time %.3f .. %.3f (%.1f s)   path length %.1f m" % (ts[0], ts[-1], ts[-1] - ts[0], path))
        print("  gaps > 0.5 s: %d, total %.1f s, longest %.1f s" % (len(gaps), gaps.sum(), gaps.max() if len(gaps) else 0))
        if lidar_bag:
            with rosbag.Bag(lidar_bag) as lb:
                t0, t1 = lb.get_start_time(), lb.get_end_time()
            covered = np.clip(np.minimum(ts[-1], t1) - np.maximum(ts[0], t0), 0, None) - gaps.sum()
            print("  coverage of the LiDAR recording (%.1f s): %.1f %%" % (t1 - t0, 100.0 * covered / (t1 - t0)))
    bag = find_bag(folder, "cpt7_ie_tc")
    if bag:
        with rosbag.Bag(bag) as b:
            for _, msg, _ in b.read_messages(topics=["/boxi/inertial_explorer/tc/odometry"]):
                p = msg.pose.pose.position
                print("  CPT7 IE tc odometry: frame %s  child %s  first position (%.3f, %.3f, %.3f)" % (msg.header.frame_id, msg.child_frame_id, p.x, p.y, p.z))
                break
            for _, msg, _ in b.read_messages(topics=["/tf"]):
                print("  CPT7 IE tc /tf: " + ", ".join("%s -> %s" % (tr.header.frame_id, tr.child_frame_id) for tr in msg.transforms))
                break


def main():
    if len(sys.argv) != 2 or not os.path.isdir(sys.argv[1]):
        print(__doc__)
        sys.exit(1)
    folder = sys.argv[1]
    print("GrandTour mission folder: %s" % folder)
    for fn in (inspect_livox, inspect_imu, inspect_cameras, inspect_tf, inspect_gt):
        try:
            fn(folder)
        except Exception as e:  # keep going: one broken part should not hide the others
            print("  ERROR in %s: %r" % (fn.__name__, e))


if __name__ == "__main__":
    main()
