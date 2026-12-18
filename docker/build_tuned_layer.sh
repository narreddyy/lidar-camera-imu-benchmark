#!/usr/bin/env bash
# Adds the tuned SR-LIVO and Ground-Fusion++ workspaces to the rat_bench:noetic image.
# Run on the LAPTOP (not in the container):
#     bash ~/Documents/RATproject/docker/build_tuned_layer.sh
# Needs the two patch scripts in ~/Documents/RATproject/tuning/, about 1.5 GB free on the laptop disk
# and 10-20 minutes. The default workspaces and everything on the Seagate drive stay untouched.
set -e
HERE="$(cd "$(dirname "$0")" && pwd)"
TUNING="${TUNING:-$HERE/../tuning}"
CTX="$HERE/build_tuned"

docker image inspect rat_bench:noetic >/dev/null 2>&1 || { echo "rat_bench:noetic not found."; exit 1; }
for f in patch_srlivo.py patch_gf2.py; do
  [ -f "$TUNING/$f" ] || { echo "Missing $TUNING/$f (copy the repo's tuning/ folder to ~/Documents/RATproject/tuning)"; exit 1; }
done
FREE_GB=$(df -BG --output=avail / | tail -1 | tr -dc 0-9)
echo "Free on laptop disk: ${FREE_GB} GB"
[ "$FREE_GB" -ge 2 ] || { echo "Less than 2 GB free. Run: docker builder prune -f   then try again."; exit 1; }

rm -rf "$CTX" && mkdir -p "$CTX"
cp "$TUNING/patch_srlivo.py" "$TUNING/patch_gf2.py" "$CTX/"
cp "$HERE/Dockerfile.tuned" "$CTX/Dockerfile"

docker build -t rat_bench:noetic "$CTX"
echo "tuned layer $(date '+%F %T'): ws_srlivo_tuned, ws_gf2_tuned" >> "$HERE/versions.txt"

echo
echo "Check (all four must print a path):"
docker run --rm rat_bench:noetic bash -c 'ls /root/ws_srlivo_tuned/devel/lib/sr_livo/livo_node /root/ws_gf2_tuned/devel/lib/groundfusion2/groundfusion2_eskf /root/ws_srlivo/devel/lib/sr_livo/livo_node /root/ws_gf2/devel/lib/groundfusion2/groundfusion2_eskf'
docker builder prune -f >/dev/null 2>&1 || true
docker image prune -f >/dev/null 2>&1 || true
df -h / | tail -1 | awk '{print "Free on laptop disk now: " $4}'
echo "Done. Start the container as usual: bash ~/Documents/RATproject/docker/run_container.sh"
