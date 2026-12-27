#!/usr/bin/env python3
"""Finds the LiDAR points that hit the robot itself in GrandTour missions, to set `blind`.

On GrandTour the Mid-360 is mounted upside down on the Boxi payload of an ANYmal (its IMU reads -9.8 m/s^2 on z
at rest), so its field of view (+52 deg .. -7 deg, now pointing downwards) can include the robot's body and legs.
Such returns move with the sensor; left in the scan, they act like static landmarks and pull the estimate
towards zero motion. `blind` (minimum range) removes them.

Method: sample every 10th scan over the whole mission, put every point closer than 3 m into 5 cm voxels in the
LiDAR frame, and count in how many sampled scans each voxel is hit. Scenery changes as the robot walks;
the robot itself does not, so voxels hit in more than half of the scans are self-hits.
Caution: the ground next to the robot also stays put in the sensor frame (constant walking height), so
persistent voxels that all lie in one horizontal layer far below the sensor are ground, not robot.
The robot body would show as returns closer than about 0.8 m; check the "closer than" lines first.
Result on the 7 missions (2026-12-27): no returns closer than 0.5 m (at most 0.28 %, ICE-1, a small hall);
every persistent voxel is the ground ring at z = +0.88..0.93 m (sensor upside down), so blind is unchanged.

Usage (inside the container):
  python3 grandtour_selfhit_check.py /root/data/datasets/grandtour/SNOW-3 /root/data/datasets/grandtour/ICE-1 ...
"""
import glob
import os
import sys

import numpy as np
import rosbag

CLOUD_DTYPE = np.dtype({"names": ["x", "y", "z", "intensity", "tag", "line", "timestamp"],
                        "formats": ["<f4", "<f4", "<f4", "<f4", "u1", "u1", "<f8"],
                        "offsets": [0, 4, 8, 12, 16, 17, 18], "itemsize": 26})
VOXEL = 0.05
MAX_R = 3.0
EVERY = 10
PERSIST = 0.5


def check(folder):
    bag = sorted(glob.glob(os.path.join(folder, "*_livox.bag")))[0]
    counts, n_scans = {}, 0
    ranges = []
    with rosbag.Bag(bag) as b:
        for i, (_, msg, _) in enumerate(b.read_messages(topics=["/boxi/livox/points"])):
            if i % EVERY:
                continue
            c = np.frombuffer(msg.data, dtype=CLOUD_DTYPE, count=msg.width * msg.height)
            p = np.stack([c["x"], c["y"], c["z"]], axis=1).astype(np.float64)
            p = p[np.isfinite(p).all(axis=1)]
            r = np.linalg.norm(p, axis=1)
            ranges.append(r)
            near = p[(r < MAX_R) & (r > 0.0)]
            keys = np.unique(np.floor(near / VOXEL).astype(np.int32), axis=0)
            for k in map(tuple, keys):
                counts[k] = counts.get(k, 0) + 1
            n_scans += 1
    r_all = np.concatenate(ranges)
    name = os.path.basename(folder.rstrip("/"))
    print("\n=== %s: %d sampled scans, %d points" % (name, n_scans, len(r_all)))
    for lim in (0.1, 0.3, 0.5, 0.8, 1.0, 1.5):
        print("  points closer than %.1f m: %6.2f %%" % (lim, 100.0 * np.mean(r_all < lim)))
    self_vox = np.array([k for k, v in counts.items() if v >= PERSIST * n_scans], dtype=np.float64)
    if len(self_vox) == 0:
        print("  self-hit voxels (hit in >= %d %% of scans): none" % (PERSIST * 100))
        return name, 0.0
    centres = (self_vox + 0.5) * VOXEL
    rv = np.linalg.norm(centres, axis=1)
    print("  self-hit voxels (hit in >= %d %% of scans): %d" % (PERSIST * 100, len(self_vox)))
    print("  their range: min %.2f m, median %.2f m, max %.2f m" % (rv.min(), np.median(rv), rv.max()))
    hist, edges = np.histogram(rv, bins=np.arange(0, MAX_R + 0.25, 0.25))
    print("  range histogram of self-hit voxels: " + ", ".join("%.2f-%.2f: %d" % (edges[i], edges[i + 1], h)
                                                             for i, h in enumerate(hist) if h))
    zs = centres[:, 2]
    if zs.max() - zs.min() <= 0.15:
        print("  all self-hit voxels lie in one horizontal layer (z %.2f .. %.2f m): this is the ground ring under the"
              " steepest beams, which stays at the same place because the robot walks at a constant height;"
              " it is not the robot" % (zs.min(), zs.max()))
    far = centres[np.argsort(rv)[-5:]]
    print("  farthest self-hit voxels (x, y, z in livox_lidar): " + "; ".join("(%.2f, %.2f, %.2f)" % tuple(c) for c in far))
    return name, float(rv.max())


def main():
    folders = [f for f in sys.argv[1:] if os.path.isdir(f)]
    if not folders:
        print(__doc__)
        sys.exit(1)
    worst = [check(f) for f in folders]
    print("\nLargest self-hit range per mission: " + ", ".join("%s %.2f m" % w for w in worst))
    print("Suggested blind (max + 0.1 m, rounded up to 0.1 m): %.1f m" % (np.ceil((max(w[1] for w in worst) + 0.1) * 10) / 10))


if __name__ == "__main__":
    main()
