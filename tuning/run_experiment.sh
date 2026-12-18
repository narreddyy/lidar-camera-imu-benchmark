#!/usr/bin/env bash
# One diagnosis run of SR-LIVO tuned with changed config values, kept apart from the results.
# Run INSIDE the container:
#   bash /root/data/repo/lidar-camera-imu-benchmark/tuning/run_experiment.sh <name> <M3DGR sequence> key=value [key=value ...]
# Keys: init_time=<s> (imu_parameter/init_time), visual=on|off (rat_visual_update)
# Example: ... run_experiment.sh novis Dynamic02 visual=off
# Results: /root/results/srlivo_exp_<name>/<sequence>/run1_*   (never mixed into srlivo_tuned)
set -euo pipefail
[ $# -ge 3 ] || { sed -n '2,8p' "$0"; exit 1; }
NAME="$1"; SEQ="$2"; shift 2
BASECFG=/root/configs/srlivo_tuned/sr_livo/config/m3dgr_mid360.yaml
BAG=/root/data/m3dgr/$SEQ/$SEQ.bag
[ -f "$BASECFG" ] || { echo "Missing $BASECFG"; exit 1; }
[ -f "$BAG" ] || { echo "Missing $BAG"; exit 1; }
EXP=/root/data/tuning_experiments/$NAME
mkdir -p "$EXP/sr_livo/config"
python3 - "$BASECFG" "$EXP/sr_livo/config/m3dgr_mid360.yaml" "$@" <<'PY'
import re, sys
src, dst, *kv = sys.argv[1:]
s = open(src).read()
for item in kv:
    k, v = item.split("=", 1)
    if k == "init_time":
        s, n = re.subn(r"(?m)^(\s+init_time:\s*)\S+", r"\g<1>" + v, s)
        assert n == 1, "init_time not found in the tuned config"
    elif k == "visual":
        s = re.sub(r"(?m)^rat_visual_update:.*\n", "", s)
        s += "\nrat_visual_update: " + ("true" if v == "on" else "false") + "\n"
    else:
        sys.exit(f"unknown key {k} (use init_time=..., visual=on|off)")
open(dst, "w").write(s)
print("experiment config:", dst, "|", " ".join(kv))
PY
RAT_EXTRA_CONFIG="$EXP" RAT_RESULT_NAME="srlivo_exp_$NAME" bash /root/data/scripts/run_sequence.sh srlivo_tuned "$BAG" 1
