#!/usr/bin/env python3
"""Tuning patch for SR-LIVO (M3DGR-adapted version, M3DGR commit 5fc892c).

Usage: python3 patch_srlivo.py <path to the sr_livo package>     (safe to run twice)

What it changes (behaviour with no new config keys = the original):
1. The IMU start-up limits, compile-time constants in include/utility.h, become config parameters:
     imu_parameter/init_time          (original MIN_INI_TIME 3.0 s)
     imu_parameter/init_max_acc_var   (original MAX_ACC_VAR  0.6)
     imu_parameter/init_max_gyr_var   (original MAX_GYR_VAR  0.5)
2. Retry bug: on every failed start-up attempt the original multiplied the accelerometer variance by
   (G / |mean acc|)^2 again, so one failure made every later attempt fail too. The check now scales a copy.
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
    util = os.path.join(pkg, "include", "utility.h")
    eskf = os.path.join(pkg, "src", "eskfEstimator.cpp")
    lio = os.path.join(pkg, "src", "lioOptimization.cpp")
    for f in (util, eskf, lio):
        if not os.path.isfile(f):
            sys.exit(f"ERROR: {f} not found. Give the path of the sr_livo package folder.")

    steps = [
        (util,
         "#define MIN_INI_TIME 3.0\n#define MAX_GYR_VAR 0.5\n#define MAX_ACC_VAR 0.6\n",
         f"// {MARK}: IMU start-up limits read from the config (defaults = the original constants)\n"
         "extern double MIN_INI_TIME;\nextern double MAX_GYR_VAR;\nextern double MAX_ACC_VAR;\n"),
        (eskf,
         '#include "eskfEstimator.h"\n',
         '#include "eskfEstimator.h"\n\n'
         f"// {MARK}: defaults = the original constants of include/utility.h\n"
         "double MIN_INI_TIME = 3.0;\ndouble MAX_GYR_VAR = 0.5;\ndouble MAX_ACC_VAR = 0.6;\n"),
        (eskf,
         "        acc_cov *= std::pow(G_norm / mean_acc.norm(), 2);\n",
         f"        // {MARK}: scale a copy (the original scaled acc_cov itself again on every failed attempt)\n"
         "        const Eigen::Vector3d acc_cov_scaled = acc_cov * std::pow(G_norm / mean_acc.norm(), 2);\n"),
        (eskf,
         "        if (acc_cov.norm() > MAX_ACC_VAR)\n",
         "        if (acc_cov_scaled.norm() > MAX_ACC_VAR)\n"),
        (eskf,
         '"Too large noise of accelerometer measurements. " << acc_cov.norm()',
         '"Too large noise of accelerometer measurements. " << acc_cov_scaled.norm()'),
        (lio,
         '    nh.param<double>("imu_parameter/acc_cov", para_double, 0.1);  eskf_pro->setAccCov(para_double);\n',
         '    nh.param<double>("imu_parameter/acc_cov", para_double, 0.1);  eskf_pro->setAccCov(para_double);\n'
         f"    // {MARK}: IMU start-up check (defaults = the original constants)\n"
         '    nh.param<double>("imu_parameter/init_time", MIN_INI_TIME, 3.0);\n'
         '    nh.param<double>("imu_parameter/init_max_acc_var", MAX_ACC_VAR, 0.6);\n'
         '    nh.param<double>("imu_parameter/init_max_gyr_var", MAX_GYR_VAR, 0.5);\n'
         '    std::cout << "IMU start-up check: init_time " << MIN_INI_TIME << " s, max_acc_var " << MAX_ACC_VAR\n'
         '              << ", max_gyr_var " << MAX_GYR_VAR << std::endl;\n'),
    ]
    for path, old, new in steps:
        print(f"{os.path.relpath(path, pkg):28} {edit(path, old, new)}")
    print("SR-LIVO tuning patch done.")


if __name__ == "__main__":
    main()
