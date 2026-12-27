#!/usr/bin/env bash
# Runs ONE algorithm on ONE rosbag inside the rat_bench container and records its trajectory.
# All algorithm parameters stay at their defaults; RViz is off.
# srlivo_tuned / gf2_tuned run the patched builds (ws_*_tuned, see tuning/README.md) with the tuned configs.
#
# Usage (inside the container):
#   bash /root/data/scripts/run_sequence.sh <fastlivo2|srlivo|gf2|srlivo_tuned|gf2_tuned> <bag file> [run number] [play rate] [start offset s]
# Examples:
#   bash /root/data/scripts/run_sequence.sh fastlivo2 /root/data/m3dgr/Dynamic01/Dynamic01.bag 1
#   bash /root/data/scripts/run_sequence.sh srlivo /root/data/m3dgr/Dynamic01/Dynamic01.bag 1 0.5 5   (start 5 s into the bag)
#   bash /root/data/scripts/run_sequence.sh gf2 /root/data/ntu_viral/eee_03/eee_03.bag 1
#   bash /root/data/scripts/run_sequence.sh fastlivo2 /root/data/datasets/grandtour/SNOW-3/SNOW-3.bag 1
# The dataset (M3DGR, NTU VIRAL or GrandTour) is detected from the bag path.
# GrandTour bags are made by scripts/grandtour_convert.py.
#
# Output in /root/results/<algorithm>/<sequence>/ :
#   run<N>_traj.bag    recorded trajectory topic
#   run<N>_log.txt     algorithm console output
#   run<N>_status.txt  SUCCESS / FAILED / CRASHED and message count

set -u

ALG="${1:-}"; BAG="${2:-}"; RUN="${3:-1}"; RATE="${4:-0.5}"; START="${5:-0}"

usage() { echo "Usage: bash run_sequence.sh <fastlivo2|srlivo|gf2|srlivo_tuned|gf2_tuned> <bag file> [run number] [play rate] [start offset s]"; exit 1; }
[ -n "$ALG" ] && [ -n "$BAG" ] || usage
[ -f "$BAG" ] || { echo "Bag not found: $BAG"; exit 1; }

# Dataset from the bag path: /root/data/m3dgr/..., /root/data/ntu_viral/... or .../grandtour/...
case "$BAG" in
  */m3dgr/*)     DATASET=m3dgr ;;
  */ntu_viral/*) DATASET=ntu_viral ;;
  */grandtour/*) DATASET=grandtour ;;
  *) echo "Unknown dataset (bag must be under /root/data/m3dgr/, /root/data/ntu_viral/ or .../grandtour/): $BAG"; exit 1 ;;
esac

# Each algorithm uses the launch file and config its authors published for the dataset.
# GrandTour has no published configs: each algorithm uses its M3DGR (same Mid-360) config with GrandTour
# calibration and topics (configs/<alg>/.../grandtour*; docs/PARAMETERS.md lists every change).
# PRE: a helper started before the algorithm (a full command).
# IMUCONV=1: republish the Livox IMU in m/s^2 (only SR-LIVO on M3DGR, see imu_g_to_ms2.py).
IMUCONV=0
BASE="${ALG%_tuned}"   # srlivo_tuned -> srlivo; launch and topics are the same, only the build and config differ
case "$DATASET:$BASE" in
  m3dgr:fastlivo2)     WS=/root/ws_fastlivo2;          PKG=fast_livo;     LAUNCH=mapping_m3dgr_mid360.launch; TOPIC=/aft_mapped_to_init; PRE="" ;;
  m3dgr:srlivo)        WS=/root/ws_srlivo;             PKG=sr_livo;       LAUNCH=livo_m3dgr_mid360.launch;    TOPIC=/Odometry_after_opt; PRE="roslaunch livox_repub mid360_repub.launch"; IMUCONV=1 ;;
  m3dgr:gf2)           WS=/root/ws_gf2;                PKG=groundfusion2; LAUNCH=run_m3dgr.launch;            TOPIC=/laser_pose;         PRE="" ;;
  ntu_viral:fastlivo2) WS=/root/ws_fastlivo2_official; PKG=fast_livo;     LAUNCH=mapping_ouster_ntu.launch;   TOPIC=/aft_mapped_to_init; PRE="" ;;
  ntu_viral:srlivo)    WS=/root/ws_srlivo;             PKG=sr_livo;       LAUNCH=livo_ntu.launch;             TOPIC=/Odometry_after_opt; PRE="" ;;
  ntu_viral:gf2)       WS=/root/ws_gf2;                PKG=groundfusion2; LAUNCH=run_ntu_viral.launch;        TOPIC=/laser_pose;         PRE="" ;;
  grandtour:fastlivo2) WS=/root/ws_fastlivo2;          PKG=fast_livo;     LAUNCH=mapping_grandtour_mid360.launch; TOPIC=/aft_mapped_to_init; PRE="" ;;
  grandtour:srlivo)    WS=/root/ws_srlivo;             PKG=sr_livo;       LAUNCH=livo_grandtour_mid360.launch; TOPIC=/Odometry_after_opt; PRE="rosrun livox_repub livox_repub_online_node __name:=livox_repub_online_node _livox_raw_message_name:=/boxi/livox/lidar_custom _livox_points_message_name:=/livox/lidar" ;;
  grandtour:gf2)       WS=/root/ws_gf2;                PKG=groundfusion2; LAUNCH=run_grandtour.launch;        TOPIC=/laser_pose;         PRE="" ;;
  *) usage ;;
esac
if [ "$ALG" != "$BASE" ]; then
  case "$ALG" in srlivo_tuned|gf2_tuned) WS="${WS%_official}_tuned" ;; *) usage ;; esac
fi
[ -d "$WS/devel" ] || { echo "Workspace $WS not found in this image."; [ "$WS" = /root/ws_fastlivo2_official ] && echo "Build it on the laptop: bash ~/Documents/RATproject/docker/build_ntu_layer.sh"; case "$WS" in *_tuned) echo "Build it on the laptop: bash ~/Documents/RATproject/docker/build_tuned_layer.sh";; esac; exit 1; }

SEQ="$(basename "$BAG" .bag)"
# Diagnosis/experiment runs: RAT_RESULT_NAME=<name> stores results under /root/results/<name>/ instead of
# /root/results/<alg>/, and RAT_EXTRA_CONFIG=<folder> is copied over the configs last (see tuning/run_experiment.sh).
RNAME="${RAT_RESULT_NAME:-$ALG}"
if [ "$START" = "0" ]; then OUT="/root/results/$RNAME/$SEQ"; else OUT="/root/results/$RNAME/${SEQ}_start${START}s"; fi
mkdir -p "$OUT"
LOG="$OUT/run${RUN}_log.txt"
TRAJ="$OUT/run${RUN}_traj.bag"
STATUS="$OUT/run${RUN}_status.txt"
rm -f "$TRAJ" "$TRAJ.active" "$LOG" "$STATUS"

# Config overrides: files in /root/configs/<alg>/ (= ~/Documents/RATproject/configs/<alg>/ on the laptop)
# are copied over the defaults, keeping their path relative to the workspace src folder.
# Example: /root/configs/srlivo/sr_livo/config/m3dgr_mid360.yaml -> $WS/src/sr_livo/config/m3dgr_mid360.yaml
# A tuned variant gets the default overrides first, then its own (/root/configs/<alg>_tuned/) on top.
OVERRIDES=""
for D in $(printf '%s\n' "$BASE" "$ALG" | uniq); do
  if [ -d "/root/configs/$D" ] && [ -n "$(find "/root/configs/$D" -type f 2>/dev/null)" ]; then
    cp -r "/root/configs/$D/." "$WS/src/"
    OVERRIDES="$OVERRIDES$(cd "/root/configs/$D" && find . -type f | sed "s|^\./|$D:|" | tr '\n' ' ')"
  fi
done
if [ -n "${RAT_EXTRA_CONFIG:-}" ]; then
  [ -d "$RAT_EXTRA_CONFIG" ] || { echo "RAT_EXTRA_CONFIG folder not found: $RAT_EXTRA_CONFIG"; exit 1; }
  cp -r "$RAT_EXTRA_CONFIG/." "$WS/src/"
  OVERRIDES="$OVERRIDES$(cd "$RAT_EXTRA_CONFIG" && find . -type f | sed "s|^\./|extra:|" | tr '\n' ' ')"
fi
[ -n "$OVERRIDES" ] && echo "Config overrides applied: $OVERRIDES" || OVERRIDES="none"

source /opt/ros/noetic/setup.bash
source "$WS/devel/setup.bash"
export MESA_GL_VERSION_OVERRIDE=3.3

if rostopic list >/dev/null 2>&1; then
  echo "A ROS master is already running in this container. Stop it (or the other run) first."
  exit 1
fi

PIDS=()
cleanup() {
  for p in "${PIDS[@]}"; do kill -INT "$p" 2>/dev/null; done
  sleep 3
  for p in "${PIDS[@]}"; do kill -9 "$p" 2>/dev/null; done
}
trap cleanup EXIT
# Ctrl+C: discard this run completely, so a batch restart runs it again
trap 'echo; echo "Interrupted - this run is discarded."; rm -f "$STATUS" "$TRAJ" "$TRAJ.active"; exit 130' INT TERM

echo "[1/5] Starting roscore"
roscore >/dev/null 2>&1 &
PIDS+=($!)
for i in $(seq 1 20); do rostopic list >/dev/null 2>&1 && break; sleep 1; done
rosparam set use_sim_time true

echo "[2/5] Starting $ALG ($PKG $LAUNCH)"
if [ "$IMUCONV" = "1" ]; then
  # SR-LIVO reads IMU acceleration as m/s^2, but Livox IMUs report g: republish with converted units.
  python3 "$(dirname "$0")/imu_g_to_ms2.py" >>"$LOG" 2>&1 &
  PIDS+=($!)
fi
if [ -n "$PRE" ]; then
  $PRE >>"$LOG" 2>&1 &
  PIDS+=($!)
fi
roslaunch "$PKG" "$LAUNCH" rviz:=false >>"$LOG" 2>&1 &
ALG_PID=$!
PIDS+=($ALG_PID)
sleep 8

echo "[3/5] Recording $TOPIC"
rosbag record -O "$TRAJ" "$TOPIC" __name:=traj_recorder >/dev/null 2>&1 &
PIDS+=($!)
sleep 2

DUR=$(rosbag info -y -k duration "$BAG" 2>/dev/null | cut -d. -f1)
echo "[4/5] Playing $SEQ from ${START} s at ${RATE}x  (bag ${DUR:-?} s, takes about $(awk -v d="${DUR:-0}" -v s="$START" -v r="$RATE" 'BEGIN{printf "%d", (d-s)/r}') s)"
T_BEGIN=$(date +%s)
rosbag play --clock -q -r "$RATE" -s "$START" "$BAG"
sleep 15
ELAPSED=$(( $(date +%s) - T_BEGIN ))

echo "[5/5] Stopping and checking the result"
ALIVE="yes"; kill -0 "$ALG_PID" 2>/dev/null || ALIVE="no"
rosnode kill /traj_recorder >/dev/null 2>&1
for i in $(seq 1 20); do [ -f "$TRAJ.active" ] || break; sleep 1; done

MSGS=0
[ -f "$TRAJ" ] && MSGS=$(rosbag info -y -k messages "$TRAJ" 2>/dev/null || echo 0)
if [ "$ALIVE" = "no" ]; then RESULT="CRASHED"
elif [ "${MSGS:-0}" -gt 10 ]; then RESULT="SUCCESS"
else RESULT="FAILED"; fi

{
  echo "result: $RESULT"
  echo "dataset: $DATASET"
  echo "algorithm: $ALG"
  echo "sequence: $SEQ"
  echo "run: $RUN"
  echo "workspace: $WS"
  echo "launch: $PKG $LAUNCH"
  echo "topic: $TOPIC"
  echo "trajectory_messages: ${MSGS:-0}"
  echo "play_rate: $RATE"
  echo "start_offset_s: $START"
  echo "config_overrides: $OVERRIDES"
  echo "wall_time_s: $ELAPSED"
  echo "date: $(date '+%Y-%m-%d %H:%M:%S')"
} > "$STATUS"

echo
cat "$STATUS"
[ "$RESULT" = "SUCCESS" ] || echo "Check the log: $LOG"
