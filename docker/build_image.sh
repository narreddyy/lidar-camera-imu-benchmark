#!/usr/bin/env bash
# Builds the Docker image "rat_bench:noetic" with FAST-LIVO2, SR-LIVO and Ground-Fusion++.
#
# Usage (from the folder that holds this script and the Dockerfile):
#     bash build_image.sh
#
# First build takes about 30-60 minutes and needs ~12 GB free on the laptop disk.
# Re-running it is safe: downloaded code is reused and Docker reuses finished steps.

set -euo pipefail

HERE="$(cd "$(dirname "$0")" && pwd)"
CTX="$HERE/build_ctx"                         # build folder (source code + libraries)
IMAGE="rat_bench:noetic"
JOBS="${JOBS:-6}"                             # parallel compile jobs (6 is safe for 16 GB RAM)
GF2_REPO="https://github.com/sjtuyinjie/Ground-Fusion2.git"
M3DGR_REPO="https://github.com/sjtuyinjie/M3DGR.git"
THIRDPARTY_ID="1umjPqhYcBjMMFPogh5NlPa7JLTkwftNW"
THIRDPARTY_URL="https://drive.google.com/file/d/${THIRDPARTY_ID}/view"

step() { echo; echo "==> $*"; }
fail() { echo; echo "ERROR: $*"; exit 1; }

# ---------------------------------------------------------------- 0. checks
step "0/5 Checking Docker and disk space"
[ -f "$HERE/Dockerfile" ] || fail "Dockerfile not found next to this script ($HERE)."
command -v docker >/dev/null || fail "Docker is not installed."
docker info >/dev/null 2>&1 || fail "Docker does not run without sudo. Run: sudo usermod -aG docker \$USER, then reboot."
command -v git >/dev/null || fail "git is not installed (sudo apt install git)."
FREE_GB=$(df -BG --output=avail / | tail -1 | tr -dc '0-9')
echo "Free space on the laptop disk: ${FREE_GB} GB"
if [ "$FREE_GB" -lt 12 ]; then
  fail "Less than 12 GB free. Free some space first (sudo apt clean; sudo journalctl --vacuum-size=200M)."
fi

mkdir -p "$CTX/repos"

# ---------------------------------------------------------------- 1. source code
step "1/5 Downloading source code"
if [ -d "$CTX/repos/Ground-Fusion2/.git" ]; then
  echo "Ground-Fusion2: already downloaded"
else
  git clone --depth 1 "$GF2_REPO" "$CTX/repos/Ground-Fusion2"
fi

if [ -d "$CTX/repos/M3DGR/.git" ]; then
  echo "M3DGR (adapted FAST-LIVO2 / SR-LIVO): already downloaded"
else
  git clone --depth 1 --filter=blob:none --sparse "$M3DGR_REPO" "$CTX/repos/M3DGR"
  git -C "$CTX/repos/M3DGR" sparse-checkout set --no-cone \
      /baseline_systems/Fast_LIVO2_M3DGR/ /baseline_systems/SR_LIVO_M3DGR/
fi

GF2="$CTX/repos/Ground-Fusion2"
FL2="$CTX/repos/M3DGR/baseline_systems/Fast_LIVO2_M3DGR/src"
SRL="$CTX/repos/M3DGR/baseline_systems/SR_LIVO_M3DGR/src"
for d in "$GF2/livox_ros_driver" "$GF2/gnss_comm" "$GF2/Ground-Fusion++" "$FL2" "$SRL"; do
  [ -d "$d" ] || fail "Expected folder missing after download: $d"
done

rm -rf "$CTX/src_gf2" "$CTX/src_fastlivo2" "$CTX/src_srlivo"
mkdir -p "$CTX/src_gf2"
cp -a "$GF2/livox_ros_driver" "$GF2/gnss_comm" "$GF2/Ground-Fusion++" "$CTX/src_gf2/"
cp -a "$FL2" "$CTX/src_fastlivo2"
cp -a "$SRL" "$CTX/src_srlivo"
cp "$GF2/Ground-Fusion++/docker/ros.asc" "$CTX/ros.asc"
cp "$HERE/Dockerfile" "$CTX/Dockerfile"
echo "Source code ready."

# ---------------------------------------------------------------- 2. third-party libraries
step "2/5 Third-party libraries for Ground-Fusion++ (thirdparty.zip)"
if [ -f "$CTX/thirdparty/install.sh" ]; then
  echo "Already unpacked."
else
  ZIP=""
  for z in "$HERE/thirdparty.zip" "$HOME/Downloads/thirdparty.zip" "$CTX/thirdparty.zip"; do
    if [ -f "$z" ]; then ZIP="$z"; break; fi
  done
  if [ -z "$ZIP" ]; then
    echo "Downloading from Google Drive with gdown..."
    if [ ! -x "$CTX/.gdown_env/bin/gdown" ]; then
      python3 -m venv "$CTX/.gdown_env" && "$CTX/.gdown_env/bin/pip" install -q gdown || true
    fi
    if [ -x "$CTX/.gdown_env/bin/gdown" ] && \
       "$CTX/.gdown_env/bin/gdown" "https://drive.google.com/uc?id=${THIRDPARTY_ID}" -O "$CTX/thirdparty.zip"; then
      ZIP="$CTX/thirdparty.zip"
    fi
  fi
  if [ -z "$ZIP" ] || [ ! -s "$ZIP" ]; then
    echo
    echo "Automatic download failed. Download it by hand:"
    echo "  1. Open $THIRDPARTY_URL in your browser and click Download."
    echo "  2. Save it as thirdparty.zip in $HERE (or in ~/Downloads)."
    echo "  3. Run this script again."
    exit 1
  fi
  echo "Unpacking $ZIP"
  TMP="$(mktemp -d)"
  if command -v unzip >/dev/null; then unzip -q "$ZIP" -d "$TMP"; else python3 -m zipfile -e "$ZIP" "$TMP"; fi
  INST="$(find "$TMP" -maxdepth 3 -name install.sh | head -1)"
  [ -n "$INST" ] || fail "install.sh not found inside $ZIP - the download may be incomplete. Delete it and retry."
  rm -rf "$CTX/thirdparty"
  mv "$(dirname "$INST")" "$CTX/thirdparty"
  rm -rf "$TMP"
  chmod -R u+rwX "$CTX/thirdparty"
fi

# ---------------------------------------------------------------- 3. build
step "3/5 Building the Docker image $IMAGE (30-60 min the first time)"
echo "Full log: $HERE/build_log.txt"
docker build --build-arg JOBS="$JOBS" -t "$IMAGE" "$CTX" 2>&1 | tee "$HERE/build_log.txt"

# ---------------------------------------------------------------- 4. versions
step "4/5 Recording code versions (for the paper)"
{
  echo "Built: $(date '+%Y-%m-%d %H:%M')"
  echo "Image: $IMAGE  $(docker image inspect --format '{{.Id}}' "$IMAGE")"
  echo "Ground-Fusion2 commit: $(git -C "$GF2" rev-parse HEAD)"
  echo "M3DGR (adapted FAST-LIVO2, SR-LIVO) commit: $(git -C "$CTX/repos/M3DGR" rev-parse HEAD)"
} | tee "$HERE/versions.txt"

# ---------------------------------------------------------------- 5. done
step "5/5 Done"
docker image ls "$IMAGE"
echo
echo "Image built. Start it with:  bash run_container.sh"
echo "To reclaim build cache later: docker builder prune"
