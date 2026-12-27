#!/usr/bin/env python3
"""Converts one downloaded GrandTour mission into the benchmark's input files.

Only formats change; no measurement is altered except where stated.

Writes into the mission folder (e.g. /root/data/datasets/grandtour/SNOW-3/):
  SNOW-3.bag        the bag the algorithms play:
      /boxi/livox/lidar_custom   Mid-360 scans as livox_ros_driver/CustomMsg (the format the Mid-360 configs of
                                 all three algorithms read). Converted from the dataset's PointCloud2:
                                 timebase = time of the first point, offset_time = point time - timebase (ns),
                                 reflectivity = intensity (clipped to 0..255), tag and line unchanged.
                                 Points with NaN coordinates are dropped.
      /boxi/livox/imu            Mid-360 built-in IMU, copied unchanged (already in m/s^2 and rad/s)
      /boxi/alphasense/front_center/image_rect/compressed
                                 front-centre Alphasense camera, colour, undistorted from the dataset's
                                 equidistant (fisheye) model to a pinhole camera with the fixed matrix
                                 PINHOLE_K below, so every mission shares one camera config (SR-LIVO supports
                                 only pinhole/radtan). JPEG quality 95.
  GT_SNOW-3.txt     ground truth in TUM format: Leica AP20 prism positions (frame leica_total_station),
                    orientation set to identity (position-only reference, as for NTU VIRAL)
  calib_SNOW-3.yaml this mission's calibration from tf_model.bag and camera_info: extrinsics between
                    livox_imu, livox_lidar, the camera and the prism, the original camera intrinsics,
                    and conversion statistics

Usage (inside the container, after sourcing a workspace that has livox_ros_driver):
  source /root/ws_srlivo/devel/setup.bash
  python3 /root/data/repo/lidar-camera-imu-benchmark/scripts/grandtour_convert.py /root/data/datasets/grandtour/SNOW-3
  (all missions: add more folders, e.g. /root/data/datasets/grandtour/*/)
"""
import argparse
import glob
import os
import struct
import sys
import time

import cv2
import numpy as np
import rosbag
import rospy
import yaml
from sensor_msgs.msg import CompressedImage

LIDAR_IN = "/boxi/livox/points"
IMU_IN = "/boxi/livox/imu"
LIDAR_OUT = "/boxi/livox/lidar_custom"
IMU_OUT = "/boxi/livox/imu"
CAMERA = "front_center"
CAM_IN = "/boxi/alphasense/%s/image_raw/compressed" % CAMERA
CAMINFO_IN = "/boxi/alphasense/%s/camera_info" % CAMERA
CAM_OUT = "/boxi/alphasense/%s/image_rect/compressed" % CAMERA
CAM_FRAME = "alphasense_%s" % CAMERA
# Virtual pinhole camera all missions are undistorted to (1440 x 1080, principal point at the image centre,
# focal length close to the calibrated ~700 px of the Alphasense cameras).
WIDTH, HEIGHT = 1440, 1080
PINHOLE_K = np.array([[700.0, 0.0, 719.5], [0.0, 700.0, 539.5], [0.0, 0.0, 1.0]])
JPEG_QUALITY = 95

try:
    from livox_ros_driver.msg import CustomMsg
except ImportError:
    sys.exit("livox_ros_driver not found: source a workspace first, e.g.  source /root/ws_srlivo/devel/setup.bash")

POINT_DTYPE = np.dtype([("offset_time", "<u4"), ("x", "<f4"), ("y", "<f4"), ("z", "<f4"),
                        ("reflectivity", "u1"), ("tag", "u1"), ("line", "u1")])  # 19 bytes, CustomPoint
CLOUD_DTYPE = np.dtype({"names": ["x", "y", "z", "intensity", "tag", "line", "timestamp"],
                        "formats": ["<f4", "<f4", "<f4", "<f4", "u1", "u1", "<f8"],
                        "offsets": [0, 4, 8, 12, 16, 17, 18], "itemsize": 26})


def bag_of(folder, suffix):
    hits = sorted(glob.glob(os.path.join(folder, "*_%s.bag" % suffix)))
    if not hits:
        raise FileNotFoundError("no *_%s.bag in %s" % (suffix, folder))
    return hits[0]


def check_cloud_fields(msg):
    got = [(f.name, f.offset, f.datatype) for f in msg.fields]
    want = [("x", 0, 7), ("y", 4, 7), ("z", 8, 7), ("intensity", 12, 7), ("tag", 16, 2), ("line", 17, 2), ("timestamp", 18, 8)]
    if got != want or msg.point_step != 26 or msg.is_bigendian:
        raise ValueError("unexpected PointCloud2 layout %s (point_step %d)" % (got, msg.point_step))


def custom_msg_bytes(seq, frame_id, timebase_ns, pts):
    """Serialised livox_ros_driver/CustomMsg (ROS1 wire format)."""
    fid = frame_id.encode()
    head = struct.pack("<III", seq & 0xFFFFFFFF, timebase_ns // 1000000000, timebase_ns % 1000000000)
    head += struct.pack("<I", len(fid)) + fid
    body = struct.pack("<QIB3sI", timebase_ns, len(pts), 0, b"\x00\x00\x00", len(pts))
    return head + body + pts.tobytes()


def convert_cloud(msg):
    check_cloud_fields(msg)
    c = np.frombuffer(msg.data, dtype=CLOUD_DTYPE, count=msg.width * msg.height)
    ok = np.isfinite(c["x"]) & np.isfinite(c["y"]) & np.isfinite(c["z"]) & np.isfinite(c["timestamp"])
    c = c[ok]
    t = c["timestamp"].astype(np.float64)  # absolute time in ns (float64: about 0.25 us resolution at epoch 1.7e18)
    timebase = int(t.min())
    off = np.round(t - timebase)
    pts = np.empty(len(c), dtype=POINT_DTYPE)
    pts["offset_time"] = off.astype(np.uint32)
    pts["x"], pts["y"], pts["z"] = c["x"], c["y"], c["z"]
    pts["reflectivity"] = np.clip(np.round(c["intensity"]), 0, 255).astype(np.uint8)
    pts["tag"], pts["line"] = c["tag"], c["line"]
    span = float(off.max()) * 1e-9 if len(off) else 0.0
    return timebase, pts, int((~ok).sum()), span


def tf_static(folder):
    edges = {}
    with rosbag.Bag(bag_of(folder, "tf_model")) as b:
        for _, msg, _ in b.read_messages(topics=["/tf_static"]):
            for tr in msg.transforms:
                q, p = tr.transform.rotation, tr.transform.translation
                x, y, z, w = q.x, q.y, q.z, q.w
                T = np.eye(4)
                T[:3, :3] = [[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
                             [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
                             [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]]
                T[:3, 3] = (p.x, p.y, p.z)
                edges[tr.child_frame_id] = (tr.header.frame_id, T)

    def to_root(f):
        T = np.eye(4)
        while f in edges:
            p, Tpc = edges[f]
            T = Tpc @ T
            f = p
        return f, T

    def rel(a, b):  # pose of frame b in frame a
        ra, Ta = to_root(a)
        rb, Tb = to_root(b)
        if ra != rb:
            raise ValueError("frames %s and %s are not connected in /tf_static" % (a, b))
        return np.linalg.inv(Ta) @ Tb
    return rel


def T_dict(T):
    return {"t": [round(float(v), 9) for v in T[:3, 3]],
            "R": [[round(float(v), 9) for v in row] for row in T[:3, :3]]}


def convert(folder, overwrite):
    folder = folder.rstrip("/")
    name = os.path.basename(folder)
    out_bag = os.path.join(folder, name + ".bag")
    out_gt = os.path.join(folder, "GT_%s.txt" % name)
    out_cal = os.path.join(folder, "calib_%s.yaml" % name)
    if os.path.exists(out_bag) and not overwrite:
        print("[%s] %s exists, skipped (use --overwrite to redo)" % (name, out_bag))
        return
    t_start = time.time()
    print("[%s] converting" % name)
    stats = {}

    # calibration
    rel = tf_static(folder)
    calib = {"mission": name, "frames": {}}
    for a, b in (("livox_imu", "livox_lidar"), ("livox_imu", CAM_FRAME), ("livox_lidar", CAM_FRAME),
                 ("livox_imu", "prism"), ("livox_lidar", "prism"), ("base", "prism")):
        calib["frames"]["T_%s_%s" % (a, b)] = T_dict(rel(a, b))

    # camera: original intrinsics and the undistortion map
    with rosbag.Bag(bag_of(folder, "alphasense")) as b:
        info = next(m for _, m, _ in b.read_messages(topics=[CAMINFO_IN]))
    if info.distortion_model != "equidistant" or (info.width, info.height) != (WIDTH, HEIGHT):
        raise ValueError("unexpected camera_info: %s %dx%d" % (info.distortion_model, info.width, info.height))
    K = np.array(info.K).reshape(3, 3)
    D = np.array(info.D[:4])
    map1, map2 = cv2.fisheye.initUndistortRectifyMap(K, D, np.eye(3), PINHOLE_K, (WIDTH, HEIGHT), cv2.CV_16SC2)
    calib["camera_original"] = {"topic": CAM_IN, "model": "equidistant", "K": K.round(9).tolist(), "D": D.round(12).tolist()}
    calib["camera_rectified"] = {"topic": CAM_OUT, "model": "pinhole", "width": WIDTH, "height": HEIGHT,
                                 "K": PINHOLE_K.tolist(), "D": [0.0, 0.0, 0.0, 0.0]}

    tmp_bag = out_bag + ".partial"
    with rosbag.Bag(tmp_bag, "w") as out:
        # LiDAR
        n, dropped, spans, npts = 0, 0, [], []
        md5 = CustomMsg._md5sum
        with rosbag.Bag(bag_of(folder, "livox")) as b:
            for _, msg, _ in b.read_messages(topics=[LIDAR_IN]):
                timebase, pts, nd, span = convert_cloud(msg)
                data = custom_msg_bytes(msg.header.seq, msg.header.frame_id, timebase, pts)
                if n == 0:  # check the hand-made serialisation against the real message class once
                    m = CustomMsg()
                    m.deserialize(data)
                    assert m.point_num == len(pts) == len(m.points) and m.timebase == timebase
                    p0 = m.points[0]
                    assert abs(p0.x - float(pts["x"][0])) < 1e-6 and p0.line == int(pts["line"][0])
                out.write(LIDAR_OUT, ("livox_ros_driver/CustomMsg", data, md5, CustomMsg),
                          rospy.Time(timebase // 1000000000, timebase % 1000000000), raw=True)
                n += 1
                dropped += nd
                spans.append(span)
                npts.append(len(pts))
        stats["lidar_scans"] = n
        stats["lidar_points_per_scan_median"] = int(np.median(npts))
        stats["lidar_nan_points_dropped"] = int(dropped)
        stats["lidar_scan_span_s_median"] = round(float(np.median(spans)), 6)
        print("[%s] lidar: %d scans, median %d points, span %.4f s, %d NaN points dropped"
              % (name, n, np.median(npts), np.median(spans), dropped))

        # IMU (unchanged)
        n = 0
        with rosbag.Bag(bag_of(folder, "livox_imu")) as b:
            for _, raw, t in b.read_messages(topics=[IMU_IN], raw=True):
                out.write(IMU_OUT, raw, t, raw=True)
                n += 1
        stats["imu_msgs"] = n
        print("[%s] imu: %d messages copied" % (name, n))

        # camera
        n = 0
        with rosbag.Bag(bag_of(folder, "alphasense")) as b:
            for _, msg, _ in b.read_messages(topics=[CAM_IN]):
                img = cv2.imdecode(np.frombuffer(msg.data, np.uint8), cv2.IMREAD_COLOR)
                if img is None:
                    continue
                rect = cv2.remap(img, map1, map2, interpolation=cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT)
                ok, enc = cv2.imencode(".jpg", rect, [cv2.IMWRITE_JPEG_QUALITY, JPEG_QUALITY])
                o = CompressedImage()
                o.header = msg.header
                o.format = "bgr8; jpeg compressed bgr8"
                o.data = enc.tobytes()
                out.write(CAM_OUT, o, msg.header.stamp)
                n += 1
        stats["camera_frames"] = n
        print("[%s] camera: %d frames undistorted" % (name, n))
    os.replace(tmp_bag, out_bag)

    # ground truth (TUM: t x y z qx qy qz qw)
    rows = []
    with rosbag.Bag(bag_of(folder, "ap20_prism_position")) as b:
        for _, msg, _ in b.read_messages():
            p = msg.point
            rows.append((msg.header.stamp.to_sec(), p.x, p.y, p.z))
    rows.sort()
    with open(out_gt, "w") as f:
        f.write("# GrandTour %s: Leica AP20 prism position in frame leica_total_station, orientation unknown (identity)\n" % name)
        for t, x, y, z in rows:
            f.write("%.9f %.6f %.6f %.6f 0 0 0 1\n" % (t, x, y, z))
    g = np.array(rows)
    dt = np.diff(g[:, 0])
    stats["gt_points"] = len(rows)
    stats["gt_duration_s"] = round(float(g[-1, 0] - g[0, 0]), 3)
    stats["gt_path_m"] = round(float(np.linalg.norm(np.diff(g[:, 1:], axis=0), axis=1).sum()), 3)
    stats["gt_gaps_over_0.5s"] = int((dt > 0.5).sum())
    stats["gt_gap_total_s"] = round(float(dt[dt > 0.5].sum()), 3)
    print("[%s] ground truth: %d points, %.1f s, %.1f m, %d gaps > 0.5 s (%.1f s)"
          % (name, len(rows), stats["gt_duration_s"], stats["gt_path_m"], stats["gt_gaps_over_0.5s"], stats["gt_gap_total_s"]))

    calib["conversion"] = stats
    with open(out_cal, "w") as f:
        yaml.safe_dump(calib, f, sort_keys=False, default_flow_style=None)
    print("[%s] done in %.0f s: %s, %s, %s" % (name, time.time() - t_start, out_bag, out_gt, out_cal))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("folders", nargs="+", help="mission folders, e.g. /root/data/datasets/grandtour/SNOW-3")
    ap.add_argument("--overwrite", action="store_true", help="redo missions that are already converted")
    args = ap.parse_args()
    for f in args.folders:
        if os.path.isdir(f):
            convert(f, args.overwrite)


if __name__ == "__main__":
    main()
