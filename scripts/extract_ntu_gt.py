#!/usr/bin/env python3
"""Writes the NTU VIRAL ground truth of every sequence as a TUM file.

Run on the LAPTOP with the evo environment active (no ROS needed):
    source ~/evo_env/bin/activate
    python3 "/media/nishwanth/One Touch/RATdata/scripts/extract_ntu_gt.py"

Reads  ntu_viral/<seq>/<seq>.bag, topic /leica/pose/relative (Leica laser tracker, prism position)
Writes ntu_viral/<seq>/GT_<seq>.txt   "time x y z qx qy qz qw"
The Leica measures position only, so the orientation is written as identity. This is fine:
ATE (translation part) and RPE (point_distance) only use positions. Repeated samples
(tracker lost the prism and repeats the last value) are dropped, as in NTU's own viral_eval.
Existing GT files are skipped. Re-running is safe.
"""
import glob
import os
import sys

from rosbags.highlevel import AnyReader
from pathlib import Path

ROOT = os.path.join(os.environ.get("RAT_DATA", "/media/nishwanth/One Touch/RATdata"), "ntu_viral")
TOPIC = "/leica/pose/relative"


def extract(bag, out):
    rows, last = [], None
    with AnyReader([Path(bag)]) as reader:
        conns = [c for c in reader.connections if c.topic == TOPIC]
        if not conns:
            return f"topic {TOPIC} not in bag"
        for conn, t_ns, raw in reader.messages(connections=conns):
            msg = reader.deserialize(raw, conn.msgtype)
            p = msg.pose.position
            st = msg.header.stamp
            t = st.sec + st.nanosec * 1e-9
            xyz = (p.x, p.y, p.z)
            if xyz == last:
                continue
            last = xyz
            rows.append(f"{t:.9f} {p.x:.6f} {p.y:.6f} {p.z:.6f} 0 0 0 1")
    with open(out, "w") as f:
        f.write("\n".join(rows) + "\n")
    dur = float(rows[-1].split()[0]) - float(rows[0].split()[0]) if rows else 0
    return f"{len(rows)} poses, {dur:.0f} s, {len(rows) / max(dur, 1):.1f} Hz"


def main():
    if not os.path.isdir(ROOT):
        sys.exit(f"Folder not found: {ROOT}")
    bags = sorted(glob.glob(os.path.join(ROOT, "*", "*.bag")))
    if not bags:
        sys.exit(f"No bags in {ROOT}/<seq>/")
    for bag in bags:
        seq = os.path.splitext(os.path.basename(bag))[0]
        out = os.path.join(os.path.dirname(bag), f"GT_{seq}.txt")
        if os.path.isfile(out) and os.path.getsize(out) > 0:
            print(f"{seq:8} already done: {out}")
            continue
        print(f"{seq:8} reading ... ", end="", flush=True)
        print(extract(bag, out))


if __name__ == "__main__":
    main()
