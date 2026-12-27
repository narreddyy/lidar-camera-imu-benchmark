#!/usr/bin/env bash
# Runs the benchmark: every algorithm on every sequence, several repeats, all from 0 s.
# Runs inside the rat_bench container. Safe to stop (Ctrl+C) and restart: finished runs are skipped.
#
# Usage (inside the container):
#   bash /root/data/scripts/run_batch.sh [repeats] ["algorithms"] ["sequences"]
# Examples:
#   bash /root/data/scripts/run_batch.sh                    # 3 repeats, all algorithms, all 8 sequences
#   bash /root/data/scripts/run_batch.sh 1                  # one quick pass first
#   bash /root/data/scripts/run_batch.sh 3 "srlivo" "Dark03 Dark04"
#   bash /root/data/scripts/run_batch.sh 1 "fastlivo2 gf2 srlivo" ntu     # all NTU VIRAL sequences
#   bash /root/data/scripts/run_batch.sh 1 "gf2" "eee_03"                 # one NTU VIRAL sequence
#   bash /root/data/scripts/run_batch.sh 3 "fastlivo2 gf2 srlivo" grandtour   # all 7 GrandTour missions
# The sequence list can be names, or the words m3dgr / ntu / grandtour for a whole dataset.
#
# Time (0.5x playback): M3DGR about 5-6 min per run. NTU VIRAL 6-15 min per run, about 2 h per algorithm for all 9 sequences.
# GrandTour 7-16 min per run, about 1.2 h per algorithm and repeat for all 7 missions.
# Progress log: /root/results/batch_log.txt

REPEATS="${1:-3}"
ALGS="${2:-fastlivo2 gf2 srlivo}"
M3DGR_SEQS="Dynamic01 Dynamic02 Occlusion01 Occlusion02 Varying-illu01 Varying-illu02 Dark03 Dark04"
NTU_SEQS="eee_01 eee_02 eee_03 nya_01 nya_02 nya_03 sbs_01 sbs_02 sbs_03"
GRANDTOUR_SEQS="SNOW-3 ETH-1 SPX-3 ICE-1 PIL-2 ALB-3 SBB-1"
SEQS="${3:-m3dgr}"
SEQS="${SEQS//grandtour/$GRANDTOUR_SEQS}"; SEQS="${SEQS//m3dgr/$M3DGR_SEQS}"; SEQS="${SEQS//ntu/$NTU_SEQS}"
RATE=0.5
HERE="$(cd "$(dirname "$0")" && pwd)"
LOGB=/root/results/batch_log.txt

stop_ros() {
  pkill -INT -f "roslaunch|rosbag" 2>/dev/null; sleep 3
  pkill -9 -f "rosmaster|roslaunch|rosout|rosbag|fastlivo_mapping|livo_node|livox_repub|groundfusion2|vins_node|ImMesh|imu_g_to_ms2|republish" 2>/dev/null
  sleep 2
}

trap 'echo; echo "Batch stopped. Run the same command again to continue."; stop_ros; exit 130' INT TERM

n_algs=$(wc -w <<<"$ALGS"); n_seqs=$(wc -w <<<"$SEQS")
TOTAL=$(( REPEATS * n_algs * n_seqs )); I=0; DONE_NOW=0; T0=$(date +%s)
echo "$(date '+%F %T') batch start: repeats=$REPEATS algs=[$ALGS] seqs=[$SEQS]" | tee -a "$LOGB"

for RUN in $(seq 1 "$REPEATS"); do
  for SEQ in $SEQS; do
    for ALG in $ALGS; do
      I=$((I+1))
      BAG="/root/data/m3dgr/$SEQ/$SEQ.bag"
      [ -f "$BAG" ] || BAG="/root/data/ntu_viral/$SEQ/$SEQ.bag"
      [ -f "$BAG" ] || BAG="/root/data/datasets/grandtour/$SEQ/$SEQ.bag"
      ST="/root/results/$ALG/$SEQ/run${RUN}_status.txt"
      # skip runs already finished with the current setup (status files from the current script have config_overrides)
      if [ -f "$ST" ] && grep -q "^config_overrides:" "$ST"; then
        echo "[$I/$TOTAL] skip  $ALG $SEQ run$RUN ($(grep '^result:' "$ST" | cut -d' ' -f2))"
        continue
      fi
      if [ ! -f "$BAG" ]; then
        echo "[$I/$TOTAL] MISSING bag $BAG" | tee -a "$LOGB"; continue
      fi
      ETA=""
      if [ "$DONE_NOW" -gt 0 ]; then
        AVG=$(( ($(date +%s) - T0) / DONE_NOW )); LEFT=$(( (TOTAL - I + 1) * AVG ))
        ETA=" | about $((LEFT/3600))h $(((LEFT%3600)/60))m left"
      fi
      echo; echo "=================== [$I/$TOTAL] $ALG  $SEQ  run$RUN$ETA"
      stop_ros
      bash "$HERE/run_sequence.sh" "$ALG" "$BAG" "$RUN" "$RATE" 0
      if [ $? -eq 130 ]; then echo "Batch stopped. Run the same command again to continue."; stop_ros; exit 130; fi
      RES=$(grep '^result:' "$ST" 2>/dev/null | cut -d' ' -f2)
      echo "$(date '+%F %T') [$I/$TOTAL] $ALG $SEQ run$RUN ${RES:-NO_STATUS}" >> "$LOGB"
      DONE_NOW=$((DONE_NOW+1))
    done
  done
done
stop_ros
echo "$(date '+%F %T') batch finished" | tee -a "$LOGB"
echo "Next: evaluate on the laptop with evaluate_all.py"
