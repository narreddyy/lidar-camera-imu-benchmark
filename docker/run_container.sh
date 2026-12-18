#!/usr/bin/env bash
# Opens a terminal inside the benchmark container.
#
# Usage:
#     bash run_container.sh      first time: starts the container
#     bash run_container.sh      again, in another terminal: opens a second shell in the same container
#
# Inside the container:
#     /root/data     = your Seagate RATdata folder (rosbags)
#     /root/results  = RATdata/results (save trajectories here; everything else is lost on exit)
#     /root/configs  = ~/Documents/RATproject/configs (config overrides, read-only)
#     use_fastlivo2 | use_srlivo | use_gf2   = pick the algorithm for this terminal

set -euo pipefail

NAME="rat_bench"
IMAGE="rat_bench:noetic"
DATA_DIR="${DATA_DIR:-/media/$USER/One Touch/RATdata}"
CONFIG_DIR="${CONFIG_DIR:-$HOME/Documents/RATproject/configs}"

# Already running? Open another shell in it (needed for roscore / algorithm / rosbag play).
if docker ps --format '{{.Names}}' | grep -qx "$NAME"; then
  # A container started before the image was rebuilt keeps the OLD image (e.g. no tuned workspaces).
  if [ "$(docker inspect -f '{{.Image}}' "$NAME")" != "$(docker image inspect -f '{{.Id}}' "$IMAGE" 2>/dev/null)" ]; then
    echo "WARNING: the running container '$NAME' uses an older version of $IMAGE (rebuilt since it started)."
    echo "         Exit all its terminals, run   docker stop $NAME   and start this script again."
  fi
  exec docker exec -it "$NAME" bash
fi

docker image inspect "$IMAGE" >/dev/null 2>&1 || { echo "Image $IMAGE not found. Run: bash build_image.sh"; exit 1; }
[ -d "$DATA_DIR" ] || { echo "Data folder not found: $DATA_DIR"; echo "Is the Seagate drive plugged in and mounted?"; exit 1; }
mkdir -p "$DATA_DIR/results" "$CONFIG_DIR"

# Allow the container to open windows (RViz) on your desktop.
if command -v xhost >/dev/null; then
  xhost +local:docker >/dev/null
else
  echo "Note: xhost not found, RViz may not open (fix: sudo apt install x11-xserver-utils)"
fi

GPU_ARGS=()
[ -e /dev/dri ] && GPU_ARGS=(--device=/dev/dri)

exec docker run -it --rm --name "$NAME" \
  --net=host --ipc=host \
  -e DISPLAY="${DISPLAY:-:0}" \
  -e QT_X11_NO_MITSHM=1 \
  -e MESA_GL_VERSION_OVERRIDE=3.3 \
  -v /tmp/.X11-unix:/tmp/.X11-unix:rw \
  "${GPU_ARGS[@]}" \
  -v "$DATA_DIR":/root/data \
  -v "$DATA_DIR/results":/root/results \
  -v "$CONFIG_DIR":/root/configs:ro \
  "$IMAGE" bash
