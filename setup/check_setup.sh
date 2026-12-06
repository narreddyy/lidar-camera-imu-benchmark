#!/usr/bin/env bash
# Checks this Linux machine against the requirements of the LiDAR-Camera-IMU benchmark
# (FAST-LIVO2, SR-LIVO, Ground-Fusion++ on M3DGR and M3DSS UAV, offline, ROS Noetic).
#
# Usage:  bash check_setup.sh [data_dir] | tee setup_report.txt
#         data_dir = the folder where the rosbags will be stored (default: your home folder)
#
# The script only reads information; it installs or changes nothing.

DATA_DIR="${1:-$HOME}"
PASS=0; FAIL=0; WARN=0

ok()   { printf "  [MATCHED]    %-30s %s\n" "$1" "$2"; PASS=$((PASS+1)); }
bad()  { printf "  [UNMATCHED]  %-30s %s\n" "$1" "$2"; FAIL=$((FAIL+1)); }
warn() { printf "  [WARNING]    %-30s %s\n" "$1" "$2"; WARN=$((WARN+1)); }
info() { printf "  [INFO]       %-30s %s\n" "$1" "$2"; }
have() { command -v "$1" >/dev/null 2>&1; }
pkgver() { dpkg-query -W -f='${Version}' "$1" 2>/dev/null; }
vge()  { dpkg --compare-versions "$1" ge "$2" 2>/dev/null; }   # version $1 >= $2 ?

echo "=============================================================="
echo " LiDAR-Camera-IMU benchmark - system check"
echo " Date: $(date '+%Y-%m-%d %H:%M')   Data folder: $DATA_DIR"
echo "=============================================================="

# ---------------------------------------------------------------- 1. System
echo; echo "1. SYSTEM"
MODE="unknown"
if [ -r /etc/os-release ]; then
  . /etc/os-release
  case "$ID:$VERSION_ID" in
    ubuntu:20.04) ok "Operating system" "Ubuntu 20.04 - ROS Noetic can run natively"; MODE="native" ;;
    ubuntu:22.04|ubuntu:24.04) ok "Operating system" "Ubuntu $VERSION_ID - run ROS Noetic inside Docker"; MODE="docker" ;;
    ubuntu:*) warn "Operating system" "Ubuntu $VERSION_ID - not tested; 20.04 (native) or 22.04 (Docker) recommended"; MODE="docker" ;;
    *) warn "Operating system" "$PRETTY_NAME - Ubuntu 20.04/22.04 recommended; Docker needed"; MODE="docker" ;;
  esac
else
  bad "Operating system" "cannot read /etc/os-release"
fi

ARCH=$(uname -m)
if [ "$ARCH" = "x86_64" ]; then ok "CPU architecture" "x86_64"
else warn "CPU architecture" "$ARCH - the algorithms and Docker images are built for x86_64"; fi

CORES=$(nproc 2>/dev/null || echo 0)
if   [ "$CORES" -ge 8 ]; then ok "CPU cores" "$CORES"
elif [ "$CORES" -ge 4 ]; then warn "CPU cores" "$CORES - works, but play bags slowly (-r 0.5) and expect long build times"
else bad "CPU cores" "$CORES - at least 4 needed, 8 recommended"; fi

RAM=$(awk '/MemTotal/ {printf "%d", $2/1024/1024 + 0.5}' /proc/meminfo)
if   [ "$RAM" -ge 30 ]; then ok "RAM" "${RAM} GB"
elif [ "$RAM" -ge 15 ]; then ok "RAM" "${RAM} GB (32 GB is more comfortable)"
elif [ "$RAM" -ge 8 ];  then warn "RAM" "${RAM} GB - builds and long sequences may run out of memory; add swap"
else bad "RAM" "${RAM} GB - at least 16 GB needed"; fi

if [ -d "$DATA_DIR" ]; then
  read -r AVAIL FSTYPE < <(df -BG --output=avail,fstype "$DATA_DIR" | tail -1 | tr -d 'G')
  if   [ "$AVAIL" -ge 300 ]; then ok "Free disk space" "${AVAIL} GB in $DATA_DIR"
  elif [ "$AVAIL" -ge 150 ]; then warn "Free disk space" "${AVAIL} GB - enough for part of the data; 300-500 GB recommended"
  else bad "Free disk space" "${AVAIL} GB - 300-500 GB needed for bags + results"; fi
  case "$FSTYPE" in
    ext4|xfs|btrfs) ok "Data filesystem" "$FSTYPE" ;;
    ntfs|ntfs3|fuseblk|vfat|exfat) bad "Data filesystem" "$FSTYPE - Windows filesystem; store bags on an ext4 Linux partition" ;;
    *) warn "Data filesystem" "$FSTYPE - ext4 recommended" ;;
  esac
else
  bad "Data folder" "$DATA_DIR does not exist"
fi

if [ -n "$DISPLAY" ] || [ -n "$WAYLAND_DISPLAY" ]; then ok "Desktop display" "available (needed for RViz)"
else warn "Desktop display" "none found - RViz needs a desktop session (runs still work headless)"; fi

if have nvidia-smi; then
  info "GPU" "$(nvidia-smi --query-gpu=name --format=csv,noheader 2>/dev/null | head -1) - not required by these 3 algorithms"
else
  info "GPU" "no NVIDIA GPU detected - not required by these 3 algorithms"
fi

# ---------------------------------------------------------------- 2. Tools
echo; echo "2. BASIC TOOLS"
if have git; then ok "git" "$(git --version | awk '{print $3}')"; else bad "git" "not installed (sudo apt install git)"; fi

if have cmake; then
  CMV=$(cmake --version | head -1 | awk '{print $3}')
  if vge "$CMV" 3.16; then ok "cmake" "$CMV"; else bad "cmake" "$CMV - 3.16 or newer needed"; fi
else
  if [ "$MODE" = "native" ]; then bad "cmake" "not installed (sudo apt install cmake)"; else info "cmake" "not on host - provided inside Docker"; fi
fi

if have python3; then ok "python3" "$(python3 --version 2>&1 | awk '{print $2}')"; else bad "python3" "not installed"; fi
if have pip3; then ok "pip3" "installed"; else bad "pip3" "not installed (sudo apt install python3-pip)"; fi
if have wget || have curl; then ok "wget / curl" "installed (for dataset download)"; else bad "wget / curl" "neither installed"; fi

if have docker; then
  if docker info >/dev/null 2>&1; then
    ok "Docker" "$(docker --version | awk '{print $3}' | tr -d ,) - runs without sudo"
  else
    if [ "$MODE" = "docker" ]; then
      bad "Docker" "installed but not usable: start the daemon and run 'sudo usermod -aG docker \$USER', then log out/in"
    else
      warn "Docker" "installed but not usable without sudo (sudo usermod -aG docker \$USER)"
    fi
  fi
else
  if [ "$MODE" = "docker" ]; then bad "Docker" "not installed - required on Ubuntu $VERSION_ID to run ROS Noetic"
  else warn "Docker" "not installed - optional on 20.04, but recommended (one container for all 3 algorithms)"; fi
fi

# ---------------------------------------------------------------- 3. ROS Noetic (host)
echo; echo "3. ROS NOETIC ON THE HOST"
if [ -f /opt/ros/noetic/setup.bash ]; then
  ok "ROS Noetic" "installed in /opt/ros/noetic"
  ROSBIN=$(bash -c 'source /opt/ros/noetic/setup.bash >/dev/null 2>&1; for t in rosbag roscore rviz catkin_make; do command -v $t >/dev/null && echo $t; done')
  for t in rosbag roscore rviz catkin_make; do
    if echo "$ROSBIN" | grep -qx "$t"; then ok "  $t" "available"; else bad "  $t" "missing"; fi
  done
  if have catkin; then ok "  catkin tools" "installed"; else warn "  catkin tools" "missing (sudo apt install python3-catkin-tools) - catkin_make also works"; fi
  for p in cv-bridge pcl-ros image-transport tf eigen-conversions; do
    if pkgver "ros-noetic-$p" >/dev/null && [ -n "$(pkgver ros-noetic-$p)" ]; then ok "  ros-noetic-$p" "installed"
    else bad "  ros-noetic-$p" "missing (sudo apt install ros-noetic-$p)"; fi
  done
  LIVOX=$(grep -rls --include=package.xml '<name>livox_ros_driver</name>' "$HOME" 2>/dev/null | head -1)
  if [ -n "$LIVOX" ]; then ok "  livox_ros_driver (ROS 1)" "found: $(dirname "$LIVOX")"
  else bad "  livox_ros_driver (ROS 1)" "not found in your home folder - clone and build it in your catkin workspace"; fi
else
  if [ "$MODE" = "native" ]; then bad "ROS Noetic" "not installed (see wiki.ros.org/noetic/Installation/Ubuntu)"
  else info "ROS Noetic" "not on host - will run inside the Docker container (expected on Ubuntu $VERSION_ID)"; fi
fi

# ---------------------------------------------------------------- 4. Libraries (needed for a native build)
echo; echo "4. BUILD LIBRARIES (needed for a native build; Docker provides them otherwise)"
if [ "$MODE" = "native" ]; then
  EV=$(pkg-config --modversion eigen3 2>/dev/null)
  if [ -n "$EV" ] && vge "$EV" 3.3.4; then ok "Eigen >= 3.3.4" "$EV"; else bad "Eigen >= 3.3.4" "${EV:-not found} (sudo apt install libeigen3-dev)"; fi

  CV=$(pkg-config --modversion opencv4 2>/dev/null)
  if [ -n "$CV" ] && vge "$CV" 4.2; then ok "OpenCV >= 4.2" "$CV"; else bad "OpenCV >= 4.2" "${CV:-not found} (sudo apt install libopencv-dev)"; fi

  PV=$(pkgver libpcl-dev)
  if [ -n "$PV" ] && vge "$PV" 1.8; then ok "PCL >= 1.8" "$PV"; else bad "PCL >= 1.8" "${PV:-not found} (sudo apt install libpcl-dev)"; fi

  CE=$(pkgver libceres-dev)
  if [ -n "$CE" ]; then ok "Ceres Solver" "$CE"
  elif [ -d /usr/local/include/ceres ]; then ok "Ceres Solver" "built from source (/usr/local)"
  else bad "Ceres Solver" "not found (sudo apt install libceres-dev)"; fi

  if [ -f /usr/local/include/sophus/so3.hpp ] || [ -f /usr/local/include/sophus/so3.h ] || [ -n "$(pkgver ros-noetic-sophus)" ]; then ok "Sophus" "found"
  else bad "Sophus" "not found - build it at the commit given in the FAST-LIVO2 README"; fi

  for p in libgoogle-glog-dev libyaml-cpp-dev libboost-dev libsuitesparse-dev; do
    if [ -n "$(pkgver $p)" ]; then ok "$p" "$(pkgver $p)"; else bad "$p" "missing (sudo apt install $p)"; fi
  done
else
  info "Build libraries" "skipped - Docker mode, the container provides them"
fi

# ---------------------------------------------------------------- 5. Evaluation tools
echo; echo "5. EVALUATION TOOLS"
EVO=$(pip3 show evo 2>/dev/null | awk '/^Version/ {print $2}')
if [ -n "$EVO" ] || have evo_ape; then ok "evo (ATE / RPE)" "${EVO:-installed}"; else bad "evo (ATE / RPE)" "not installed (pip3 install evo)"; fi
for m in numpy matplotlib pandas; do
  if python3 -c "import $m" >/dev/null 2>&1; then ok "python: $m" "installed"; else bad "python: $m" "missing (pip3 install $m)"; fi
done

# ---------------------------------------------------------------- Summary
echo; echo "=============================================================="
echo " SUMMARY: $PASS matched, $FAIL unmatched, $WARN warnings   (mode: $MODE)"
if [ "$FAIL" -eq 0 ]; then
  echo " Result: READY - all requirements met."
else
  echo " Result: NOT READY - fix the [UNMATCHED] items above."
fi
echo "=============================================================="
echo " Paste this whole output back into the chat for a review."
