#!/usr/bin/env bash
# Adds the official FAST-LIVO2 workspace to the rat_bench:noetic image (for NTU VIRAL).
# Run on the LAPTOP (not in the container):
#     bash ~/Documents/RATproject/docker/build_ntu_layer.sh
# Needs about 2 GB free on the laptop disk and 10-15 minutes. Nothing on the Seagate drive is touched.
set -e
HERE="$(cd "$(dirname "$0")" && pwd)"
CTX="$HERE/build_ntu"
COMMIT=0d2c0346107b75b59934975adec9a6eeeb913c64

docker image inspect rat_bench:noetic >/dev/null 2>&1 || { echo "rat_bench:noetic not found. Build the base image first."; exit 1; }
FREE_GB=$(df -BG --output=avail / | tail -1 | tr -dc 0-9)
echo "Free on laptop disk: ${FREE_GB} GB"
[ "$FREE_GB" -ge 3 ] || { echo "Less than 3 GB free. Run: docker builder prune -f   then try again."; exit 1; }

mkdir -p "$CTX"
if [ ! -d "$CTX/FAST-LIVO2/.git" ]; then
  git clone https://github.com/hku-mars/FAST-LIVO2.git "$CTX/FAST-LIVO2"
fi
git -C "$CTX/FAST-LIVO2" fetch -q origin
git -C "$CTX/FAST-LIVO2" checkout -q "$COMMIT"
echo "FAST-LIVO2 official at $(git -C "$CTX/FAST-LIVO2" log -1 --format='%h %cd')"
cp "$HERE/Dockerfile.ntu" "$CTX/Dockerfile"

docker build -t rat_bench:noetic "$CTX"
echo "fast_livo2_official $COMMIT" >> "$HERE/versions.txt"

echo
echo "Check (all three must print a path):"
docker run --rm rat_bench:noetic bash -c 'ls /root/ws_fastlivo2_official/devel/lib/fast_livo/fastlivo_mapping /root/ws_fastlivo2/devel/lib/fast_livo/fastlivo_mapping /root/ws_gf2/devel/lib/vins/vins_node'
docker builder prune -f >/dev/null 2>&1 || true
docker image prune -f >/dev/null 2>&1 || true
df -h / | tail -1 | awk '{print "Free on laptop disk now: " $4}'
echo "Done. Start the container as usual: bash ~/Documents/RATproject/docker/run_container.sh"
