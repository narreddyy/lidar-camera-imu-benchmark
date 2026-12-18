#!/usr/bin/env python3
"""Tuning patch for Ground-Fusion++ (Ground-Fusion2 commit aa1c8dc).

Usage: python3 patch_gf2.py <path to the lio package (groundfusion2)>     (safe to run twice)

What it changes (behaviour with no new config key = the original):
  lidarodom.cpp getMeasureMents() splits each LiDAR scan at camera image times, but always skips the first
  2 images it finds per scan (`count > 2`). That only works when the camera is much faster than the LiDAR
  (M3DGR: 30 Hz camera, 10 Hz LiDAR). With a 10 Hz camera (NTU VIRAL) almost no scan gets an image, so the
  LiDAR points pile up and the filter diverges. The number of skipped images becomes a config key:
      img_skip   (top level of the LIO yaml; original 2)
  Images older than the scan are still dropped (the `>= begin_time` condition is unchanged).
"""
import os
import sys

MARK = "RAT tuning"


def edit(path, old, new):
    text = open(path).read()
    if new in text:
        return "already patched"
    if text.count(old) != 1:
        sys.exit(f"ERROR: expected text not found exactly once in {path}:\n{old}\n"
                 "This source is not the version the patch was written for; nothing was changed in this file.")
    open(path, "w").write(text.replace(old, new))
    return "patched"


def main():
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    pkg = sys.argv[1].rstrip("/")
    hdr = os.path.join(pkg, "src", "liw", "lio", "lidarodom.h")
    cpp = os.path.join(pkg, "src", "liw", "lio", "lidarodom.cpp")
    for f in (hdr, cpp):
        if not os.path.isfile(f):
            sys.exit(f"ERROR: {f} not found. Give the path of the lio (groundfusion2) package folder.")
    steps = [
        (hdr,
         "          double delay_time_;\n",
         "          double delay_time_;\n"
         f"          int img_skip_ = 2;  // {MARK}: camera images skipped per LiDAR scan (original: 2)\n"),
        (cpp,
         '          delay_time_ = yaml["delay_time"].as<double>();\n',
         '          delay_time_ = yaml["delay_time"].as<double>();\n'
         f"          // {MARK}: images skipped per scan, from the config (original fixed value 2)\n"
         '          img_skip_ = yaml["img_skip"] ? yaml["img_skip"].as<int>() : 2;\n'
         '          std::cout << "img_skip: " << img_skip_ << std::endl;\n'),
        (cpp,
         "                    if (count > 2 && img_time_buffer_.front() >= begin_time)\n",
         "                    if (count > img_skip_ && img_time_buffer_.front() >= begin_time)\n"),
    ]
    for path, old, new in steps:
        print(f"{os.path.relpath(path, pkg):28} {edit(path, old, new)}")
    print("Ground-Fusion++ tuning patch done.")


if __name__ == "__main__":
    main()
