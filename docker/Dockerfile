# ROS Noetic image for the LiDAR-Camera-IMU benchmark:
#   FAST-LIVO2 and SR-LIVO (M3DGR-adapted versions from github.com/sjtuyinjie/M3DGR)
#   Ground-Fusion++     (github.com/sjtuyinjie/Ground-Fusion2)
# Each algorithm has its own catkin workspace, because each ships its own livox_ros_driver.
#
# Do not run "docker build" by hand: build_image.sh prepares the build folder first.

FROM j3soon/ros-noetic-desktop-full:latest

ENV DEBIAN_FRONTEND=noninteractive
SHELL ["/bin/bash", "-c"]
ARG JOBS=6

# ---------------------------------------------------------------------------
# 1. apt sources. The ROS signing key in older images has expired, so it is
#    replaced with the current key (ros.asc, from the Ground-Fusion++ repo).
#    If the ROS repository cannot be reached, the build continues with Ubuntu
#    packages only (everything ROS needs is already in desktop-full).
# ---------------------------------------------------------------------------
COPY ros.asc /tmp/ros.asc
RUN rm -f /etc/apt/sources.list.d/ros*.list /usr/share/keyrings/ros-archive-keyring.gpg && \
    apt-get update -o Acquire::Retries=5 && \
    apt-get install -y --no-install-recommends gnupg2 ca-certificates lsb-release curl && \
    gpg --dearmor -o /usr/share/keyrings/ros-archive-keyring.gpg /tmp/ros.asc && \
    echo "deb [arch=amd64 signed-by=/usr/share/keyrings/ros-archive-keyring.gpg] http://packages.ros.org/ros/ubuntu focal main" \
        > /etc/apt/sources.list.d/ros-latest.list && \
    ( apt-get update -o Acquire::Retries=5 || \
      ( echo "WARNING: ROS apt repository unavailable - using Ubuntu packages only" && \
        rm -f /etc/apt/sources.list.d/ros-latest.list && apt-get update -o Acquire::Retries=5 ) )

# ---------------------------------------------------------------------------
# 2. Build tools and system libraries used by the three algorithms
# ---------------------------------------------------------------------------
RUN apt-get install -y --no-install-recommends \
        git wget unzip build-essential cmake pkg-config \
        libeigen3-dev libpcl-dev libopencv-dev \
        libgoogle-glog-dev libgflags-dev libatlas-base-dev libsuitesparse-dev \
        libboost-all-dev libyaml-cpp-dev libcgal-dev liboctomap-dev libx11-dev && \
    ( apt-get install -y --no-install-recommends ros-noetic-image-transport-plugins || \
      echo "NOTE: image-transport-plugins not installed from apt (desktop-full normally includes it)" )

# ---------------------------------------------------------------------------
# 3. Ground-Fusion++ third-party libraries (Eigen 3.3.7, Ceres 1.14, Sophus,
#    Sophus_no_template, fmt, Livox-SDK), installed exactly as its authors do.
#    Ceres also covers SR-LIVO; Sophus also covers FAST-LIVO2.
# ---------------------------------------------------------------------------
WORKDIR /root
COPY thirdparty ./thirdparty
RUN chmod +x /root/thirdparty/install.sh && /root/thirdparty/install.sh && ldconfig

# Safety net for FAST-LIVO2: it needs the non-templated Sophus (commit a621ff,
# libSophus.so) and the templated Sophus::Sophus target. Each is built only if
# the step above did not already install it.
RUN if [ ! -f /usr/local/lib/libSophus.so ]; then \
        echo "Building non-templated Sophus a621ff" && \
        git clone https://github.com/strasdat/Sophus.git /tmp/sophus_a621ff && cd /tmp/sophus_a621ff && \
        git checkout a621ff && \
        sed -i 's/unit_complex_.real() = 1.;/unit_complex_.real(1.);/; s/unit_complex_.imag() = 0.;/unit_complex_.imag(0.);/' sophus/so2.cpp && \
        mkdir build && cd build && cmake .. -DCMAKE_BUILD_TYPE=Release && make -j${JOBS} && make install && \
        rm -rf /tmp/sophus_a621ff; \
    fi && \
    if ! grep -rqs "Sophus::Sophus" /usr/local/lib/cmake /usr/local/share /usr/local/lib64/cmake; then \
        echo "Building templated Sophus 1.22.10" && \
        git clone --depth 1 --branch 1.22.10 https://github.com/strasdat/Sophus.git /tmp/sophus_tpl && \
        cd /tmp/sophus_tpl && mkdir build && cd build && \
        cmake .. -DCMAKE_BUILD_TYPE=Release -DBUILD_SOPHUS_TESTS=OFF -DBUILD_SOPHUS_EXAMPLES=OFF \
                 -DSOPHUS_USE_BASIC_LOGGING=ON && \
        make install && rm -rf /tmp/sophus_tpl; \
    fi && ldconfig

# ---------------------------------------------------------------------------
# 4. Ground-Fusion++ workspace (same build order as the official Dockerfile)
# ---------------------------------------------------------------------------
WORKDIR /root/ws_gf2
COPY src_gf2/livox_ros_driver src/livox_ros_driver
RUN source /opt/ros/noetic/setup.bash && catkin_make -j${JOBS} --pkg livox_ros_driver
COPY src_gf2/gnss_comm src/gnss_comm
COPY src_gf2/Ground-Fusion++ src/Ground-Fusion++
RUN source /opt/ros/noetic/setup.bash && catkin_make -j${JOBS} -DCMAKE_BUILD_TYPE=Release

# ---------------------------------------------------------------------------
# 5. FAST-LIVO2 workspace (M3DGR-adapted: includes rpg_vikit, livox_ros_driver
#    and m3dgr_mid360.yaml). Stale build folders from the authors are removed.
# ---------------------------------------------------------------------------
WORKDIR /root/ws_fastlivo2
COPY src_fastlivo2 src
RUN find src -mindepth 2 -maxdepth 2 -type d \( -name build -o -name devel \) -prune -exec rm -rf {} + && \
    find src -mindepth 2 -name .catkin_workspace -delete && rm -f src/CMakeLists.txt && \
    source /opt/ros/noetic/setup.bash && \
    catkin_make -j${JOBS} -DCATKIN_WHITELIST_PACKAGES="livox_ros_driver" && \
    catkin_make -j${JOBS} -DCATKIN_WHITELIST_PACKAGES="" -DCMAKE_BUILD_TYPE=Release

# ---------------------------------------------------------------------------
# 6. SR-LIVO workspace (M3DGR-adapted: includes livox_repub, livox_ros_driver
#    and m3dgr_mid360.yaml). SR-LIVO writes pose.txt into sr_livo/output.
# ---------------------------------------------------------------------------
WORKDIR /root/ws_srlivo
COPY src_srlivo src
RUN find src -mindepth 2 -maxdepth 2 -type d \( -name build -o -name devel \) -prune -exec rm -rf {} + && \
    find src -mindepth 2 -name .catkin_workspace -delete && rm -f src/CMakeLists.txt && \
    source /opt/ros/noetic/setup.bash && \
    catkin_make -j${JOBS} -DCATKIN_WHITELIST_PACKAGES="livox_ros_driver" && \
    catkin_make -j${JOBS} -DCATKIN_WHITELIST_PACKAGES="" -DCMAKE_BUILD_TYPE=Release && \
    mkdir -p src/sr_livo/output

# ---------------------------------------------------------------------------
# 7. Shell setup: one command per algorithm. Use ONE algorithm per terminal,
#    because the three workspaces each contain their own livox_ros_driver.
# ---------------------------------------------------------------------------
RUN { \
      echo 'source /opt/ros/noetic/setup.bash'; \
      echo 'export MESA_GL_VERSION_OVERRIDE=3.3'; \
      echo 'alias use_fastlivo2="source /root/ws_fastlivo2/devel/setup.bash && echo \"FAST-LIVO2 workspace active\""'; \
      echo 'alias use_srlivo="source /root/ws_srlivo/devel/setup.bash && echo \"SR-LIVO workspace active\""'; \
      echo 'alias use_gf2="source /root/ws_gf2/devel/setup.bash && echo \"Ground-Fusion++ workspace active\""'; \
      echo 'echo "Workspaces: use_fastlivo2 | use_srlivo | use_gf2   (one per terminal)"'; \
      echo 'echo "Data: /root/data   Results: /root/results"'; \
    } >> /root/.bashrc

# ---------------------------------------------------------------------------
# 8. Build check: the image build fails here if any executable is missing.
# ---------------------------------------------------------------------------
RUN set -e; for f in \
        /root/ws_fastlivo2/devel/lib/fast_livo/fastlivo_mapping \
        /root/ws_srlivo/devel/lib/sr_livo/livo_node \
        /root/ws_srlivo/devel/lib/livox_repub/livox_repub_online_node \
        /root/ws_gf2/devel/lib/groundfusion2/groundfusion2_eskf \
        /root/ws_gf2/devel/lib/vins/vins_node \
        /root/ws_gf2/devel/lib/im_mesh/ImMesh_mapping ; do \
      if [ -x "$f" ]; then echo "OK      $f"; else echo "MISSING $f"; exit 1; fi; \
    done && \
    source /opt/ros/noetic/setup.bash && \
    ( rospack find compressed_image_transport >/dev/null && echo "OK      compressed_image_transport" ) && \
    apt-get clean && rm -rf /var/lib/apt/lists/*

WORKDIR /root
ENTRYPOINT ["/ros_entrypoint.sh"]
CMD ["bash"]
