#!/usr/bin/env bash
# Prints the M3DGR (Livox Mid-360) launch and config files of all three algorithms, as built in the container.
# They are the starting point of the GrandTour configs: same LiDAR, so only calibration, topics and the
# robot-specific values change.
#
# Usage (inside the container):
#   bash /root/data/scripts/dump_m3dgr_configs.sh | tee /root/results/m3dgr_configs_dump.txt

set -u
source /opt/ros/noetic/setup.bash

dump() {  # $1 = workspace, $2 = file pattern (find -path)
  local ws="$1" pat="$2"
  find "$ws/src" -path "$pat" -type f 2>/dev/null | sort | while read -r f; do
    echo
    echo "################################################################################"
    echo "# $f"
    echo "################################################################################"
    cat "$f"
  done
}

echo "=== FAST-LIVO2 (ws_fastlivo2) ==="
dump /root/ws_fastlivo2 "*launch/mapping_m3dgr_mid360.launch"
for y in $(grep -oE '[A-Za-z0-9_./-]*m3dgr[A-Za-z0-9_./-]*\.yaml|[A-Za-z0-9_./-]*mid360[A-Za-z0-9_./-]*\.yaml' \
           $(find /root/ws_fastlivo2/src -name mapping_m3dgr_mid360.launch) 2>/dev/null | xargs -n1 basename | sort -u); do
  dump /root/ws_fastlivo2 "*/$y"
done
dump /root/ws_fastlivo2 "*config/*m3dgr*"
dump /root/ws_fastlivo2 "*config/*camera*m3dgr*"

echo
echo "=== SR-LIVO (ws_srlivo) ==="
dump /root/ws_srlivo "*launch/livo_m3dgr_mid360.launch"
dump /root/ws_srlivo "*config/m3dgr_mid360.yaml"
dump /root/ws_srlivo "*launch/mid360_repub.launch"
find /root/ws_srlivo/src -iname "*repub*" -name "*.cpp" | head -3 | while read -r f; do echo; echo "# $f"; cat "$f"; done

echo
echo "=== Ground-Fusion++ (ws_gf2) ==="
dump /root/ws_gf2 "*launch/run_m3dgr.launch"
for y in $(grep -oE '[A-Za-z0-9_./-]+\.yaml' $(find /root/ws_gf2/src -name run_m3dgr.launch) 2>/dev/null | xargs -n1 basename | sort -u); do
  dump /root/ws_gf2 "*/$y"
done
dump /root/ws_gf2 "*config/*/*m3dgr*"
dump /root/ws_gf2 "*config/*m3dgr*"

echo
echo "=== Message definitions available in the container ==="
for ws in /root/ws_fastlivo2 /root/ws_srlivo /root/ws_gf2; do
  echo "$ws: $(find "$ws/src" -name CustomMsg.msg | head -3 | tr '\n' ' ')"
done
