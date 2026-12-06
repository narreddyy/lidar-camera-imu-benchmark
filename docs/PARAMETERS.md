# Why parameters differ between datasets

Every algorithm runs with the configuration its authors published for each dataset, so the same algorithm uses different values on M3DGR and NTU VIRAL. This page lists every difference and why it exists.

Each difference falls into one of five groups:

| Group | Why it differs |
| --- | --- |
| A. Sensor and calibration | Different LiDAR, camera and IMU: topics, LiDAR type, scan lines, intrinsics, extrinsics |
| B. Platform | Parts of the robot or drone inside the LiDAR's view must be cut out (`blind`, field of view) |
| C. Timing | How each dataset stamps its sensors (end-of-scan LiDAR stamps, unsynchronised camera) |
| D. Point density and noise | Livox Mid-360 (4 lines, non-repeating pattern) vs Ouster OS1-16 (16 rings × 1024 points): how many points to keep and how noisy they are assumed |
| E. Authors' tuning | Values the config authors chose for the scene; the reason is not documented |

## FAST-LIVO2

M3DGR-adapted config (`mapping_m3dgr_mid360.launch`) vs official NTU VIRAL config (`NTU_VIRAL.yaml`).

| Parameter | M3DGR | NTU VIRAL | Group | Reason |
| --- | --- | --- | --- | --- |
| `lidar_type`, `scan_line` | 1 (Livox), 4 | 3 (Ouster), 16 | A | Different LiDAR |
| topics, `extrinsic_T`, `Rcl`, `Pcl` | Mid-360, D435i | Ouster, left camera, VN100 | A | Dataset calibration |
| `blind` | 0.8 m | 1.0 m | B | Removes returns from the robot body / drone frame and propellers |
| `img_time_offset` | 0.1 s | 0.0 s | C | The D435i is not hardware-synchronised with the Mid-360; its images arrive late |
| `lidar_time_offset` | – | −0.1 s | C | The Ouster stamps the end of each 0.1 s scan; this moves it to the start |
| `point_filter_num` | 1 (keep all) | 3 (every 3rd) | D | The Mid-360 scan is sparse, so every point is kept; the denser Ouster rings are thinned for speed |
| `beam_err` | 0.05 m | 0.01 m | D | Assumed LiDAR range noise in the voxel-map uncertainty; set per sensor |
| `patch_pyrimid_level` | 4 | 3 | E | Image-pyramid levels for photometric alignment; more levels tolerate larger image motion |
| `pose_output_en`, `seq_name` | off | on | – | Output only, no effect on the estimate |

The M3DGR-adapted build lacks `lidar_time_offset` and the sorting of Ouster points by time, so NTU VIRAL uses the official release (commit `0d2c034`) in its own Docker workspace.

## SR-LIVO

M3DGR-adapted config (`m3dgr_mid360.yaml`) vs official NTU VIRAL config (`ntu.yaml`).

| Parameter | M3DGR | NTU VIRAL | Group | Reason |
| --- | --- | --- | --- | --- |
| `lidar_type`, `N_SCANS` | 2 (point cloud from `livox_repub`), 4 | 3 (Ouster), 16 | A | Different LiDAR |
| IMU topic, `extrinsic_t_imu_lidar` | Mid-360 IMU, (−0.011, −0.023, 0.044) | Ouster internal IMU, (0, 0, 0) | A | The NTU config uses the IMU inside the Ouster, so there is no offset to the LiDAR |
| camera intrinsics, distortion, image type | D435i colour 640×480, compressed | grey 752×480, raw | A | Dataset calibration |
| `gravity_acc` | 9.794 | 9.81 | A | Local gravity (Shanghai) vs standard value |
| `blind` | 0.1 m | 4 m | B | Removes the drone frame and near-field returns |
| `fov_degree` | 360 | 180 | B / E | Limits the Ouster's field of view; likely to drop returns blocked by the drone (not documented) |
| `det_range` | 200 m | 100 m | E | Maximum range used |
| `motion_compensation` | IMU | CONSTANT_VELOCITY | D / E | Scan undistortion with a constant-velocity model instead of the 100 Hz Ouster IMU |
| `min_number_neighbors`, `min_distance_points` | 5, 0.01 m | 20, 0.15 m | D | Denser Ouster cloud: more neighbours per plane, larger point spacing |
| `max_num_points_in_voxel`, `pub_point_minimum_views` | 100, 3 | 50, 1 | – | Map visualisation only |
| `SCAN_RATE` | 10 | 20 | – | Used only for Velodyne input; ignored for Ouster |

Unit corrections made on M3DGR (allowed as unit conversions, not parameter tuning):

| Problem | Effect | Fix |
| --- | --- | --- |
| Point time unit: `livox_repub` writes seconds (offset_time / 1e9); the config said nanoseconds (`time_unit: 3`) | Every scan looked 0 s long | `lidar_parameter/time_unit: 0` |
| IMU acceleration: the Mid-360 reports g; SR-LIVO expects m/s² | About 8.8 m/s² of gravity never cancelled; the estimate ran away at about 1 g | `scripts/imu_g_to_ms2.py` republishes the IMU × 9.80665; `common/imu_topic` points to it |

## Ground-Fusion++

Authors' M3DGR config (`run_m3dgr.launch`) vs the NTU VIRAL config written from its HILTI22 handheld template (`configs/gf2/`).

| Parameter | M3DGR | NTU VIRAL | Group | Reason |
| --- | --- | --- | --- | --- |
| `lidar_type`, topics, LiDAR and camera extrinsics, intrinsics | Mid-360, D435i | Ouster, left camera, VN100 | A | Dataset calibration (`lidar_horz.yaml`, `camera_left.yaml`) |
| `td` (camera–IMU time offset) | authors' M3DGR value | −0.0199575 s | C | Kalibr `t_shift` from `camera_left.yaml` |
| `blind` | 0.1 m | 1.0 m | B | Removes the drone frame (same value as FAST-LIVO2's official NTU config) |
| IMU noise (`acc_n`, `gyr_n`, `acc_w`, `gyr_w`) | D435i values | HILTI22 template values | E | Kept from the template; NTU VIRAL publishes no VN100 noise values |
| `depth`, `equalize`, wheel and GNSS options | on | off | A | NTU VIRAL has no depth camera, wheels or GNSS input |

Ground-Fusion++ fails on NTU VIRAL for a code reason (see [ANALYSIS.md](ANALYSIS.md)), not because of these values.
