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

## GrandTour (Livox Mid-360 on an ANYmal legged robot)

No algorithm has a published GrandTour config. GrandTour uses the same LiDAR as M3DGR (Livox Mid-360 with its
built-in IMU), so each algorithm runs its **M3DGR config** with only the sensor-specific values replaced
(groups A–C above). Every value the authors tuned (group D/E) is the M3DGR value. Files: `configs/<alg>/.../grandtour*`,
each changed line is marked `CHANGED (GT)` (FAST-LIVO2: `CHANGED`).

Input conversion (`scripts/grandtour_convert.py`, formats only):

| Data | GrandTour bag | Benchmark bag | Why |
| --- | --- | --- | --- |
| Mid-360 points | `PointCloud2`, absolute point time (ns) | `livox_ros_driver/CustomMsg` on `/boxi/livox/lidar_custom` | the Mid-360 configs of all three algorithms read `CustomMsg` (as M3DGR) |
| Mid-360 IMU | `/boxi/livox/imu`, m/s² | unchanged | M3DGR's Mid-360 reports g; GrandTour is already in m/s², so SR-LIVO needs no conversion node here |
| Camera | front-centre Alphasense, 1440×1080 colour, equidistant (fisheye) model | undistorted to a pinhole camera fx = fy = 700, cx = 719.5, cy = 539.5, same size | SR-LIVO supports only pinhole/radtan; one virtual camera for all missions |
| Ground truth | Leica AP20 prism positions | `GT_<mission>.txt` (TUM, identity orientation) | position-only reference, evaluated like NTU VIRAL |

Calibration (`tf_model.bag`) is identical in all 7 missions:

| Transform | Translation (m) | Used as |
| --- | --- | --- |
| `T_livox_imu_livox_lidar` | (−0.0069, −0.0243, 0.0417), rotation 0.61° | LiDAR–IMU extrinsic of all three (M3DGR: (−0.011, −0.023, 0.044), identity) |
| `T_livox_imu_alphasense_front_center` | (0.0591, −0.0216, 0.2193) | camera–IMU extrinsic (SR-LIVO, Ground-Fusion++ VIO); FAST-LIVO2 uses its inverse relative to the LiDAR (`Rcl`, `Pcl`) |
| `T_livox_imu_prism` | (−0.0011, −0.0179, −0.0838) | prism lever arm in the evaluation (all three estimate the IMU frame) |

The Mid-360 IMU reads −9.8 m/s² on z at rest: the sensor is mounted upside down on the payload. The algorithms
take gravity from the IMU at start-up, so no setting changes.

| Algorithm | Parameter | M3DGR | GrandTour | Group | Reason |
| --- | --- | --- | --- | --- | --- |
| all | topics | M3DGR topics | `/boxi/livox/lidar_custom`, `/boxi/livox/imu`, `/boxi/alphasense/front_center/image_rect` | A | dataset |
| all | LiDAR–IMU and camera extrinsics, intrinsics, image size | M3DGR calibration | GrandTour calibration (tables above), 1440×1080 | A | dataset |
| FAST-LIVO2 | `img_time_offset` | 0.1 s | 0.0 s | C | GrandTour cameras are hardware-synchronised (PTP) with the LiDAR; the D435i on M3DGR is not (same value as NTU VIRAL) |
| SR-LIVO | `gravity_acc` | 9.794 | 9.81 | A | local gravity (Shanghai) vs standard value, as for NTU VIRAL |
| SR-LIVO | IMU conversion node | on (g → m/s²) | off | A | GrandTour IMU is already in m/s² |
| Ground-Fusion++ | IMU used | RealSense D435i IMU | Mid-360 IMU | A | the D435i is M3DGR's camera; GrandTour's Mid-360 IMU is the Mid-360-only setup of this study |
| Ground-Fusion++ | `depth` (VIO) | 1 (RGB-D) | 0 | A | no depth image aligned to the Alphasense camera |
| Ground-Fusion++ | `g_norm` (VIO) | 9.7944 | 9.81 | A | as above |
| Ground-Fusion++ | depth republisher, `im_mesh` node | started | not started | – | no depth image; `im_mesh` only builds a mesh map (on M3DGR it listens to topics the bags do not have) |
| all | `blind` | 0.8 / 0.1 / 0.1 m | unchanged | B | the Mid-360 is upside down, so it was checked whether it sees the robot (`scripts/grandtour_selfhit_check.py`, all 7 missions): no returns closer than 0.5 m in any mission (at most 0.28 %, ICE-1, a small hall). The only points that stay put in the sensor frame lie in one layer 0.88–0.93 m below the sensor at 1.2–1.9 m range: the ground ring under the steepest beams (constant walking height), not the robot. Nothing to remove |

The tuned variants use the same GrandTour files plus their tuned keys (`init_time: 0.5` for SR-LIVO, `img_skip: 0`
for Ground-Fusion++), exactly as on M3DGR and NTU VIRAL.

## Tuned variants (separate from the default results)

The two combinations that fail with the authors' settings were rerun as separate variants (`srlivo_tuned`,
`gf2_tuned`; background in [tuning/README.md](../tuning/README.md), results in [ANALYSIS.md](ANALYSIS.md) Q6).
Their patches turn fixed values in the code into config keys whose default is the original value, so **only the
values marked "yes" change anything**. The tuned config files are copies of the default ones with only these lines
added (checked with `diff`); every other parameter is identical to the default runs above.

### SR-LIVO tuned (`srlivo_tuned`, M3DGR)

Config: `configs/srlivo_tuned/sr_livo/config/m3dgr_mid360.yaml`, code: `tuning/patch_srlivo.py`.

| Parameter (config key) | Was (in the original code) | Original value | Tuned value | Changed | Why |
| --- | --- | --- | --- | --- | --- |
| `imu_parameter/init_time` | `MIN_INI_TIME`, `include/utility.h` | 3.0 s | **0.5 s** | **yes** | The start-up check must use only the start of the bag, before the robot drives off. `tuning/m3dgr_imu_still_check.py` replays the check on all 8 bags: at 0.5 s every sequence scores at most 0.283 (limit 0.6); the earliest failure is at 1.21 s |
| `imu_parameter/init_max_acc_var` | `MAX_ACC_VAR`, `include/utility.h` | 0.6 | 0.6 | no | now configurable, value unchanged |
| `imu_parameter/init_max_gyr_var` | `MAX_GYR_VAR`, `include/utility.h` | 0.5 | 0.5 | no | now configurable, value unchanged |
| `rat_visual_update` | none (camera update always on) | on | on | no | diagnosis switch; `false` only in the diagnosis run `novis` |
| `MIN_INI_COUNT` | `include/utility.h` | 10 | 10 | no | not touched |

Code fixes without a parameter (they change nothing in runs where the problem does not occur):

| Fix | File | What it does |
| --- | --- | --- |
| Retry bug | `src/eskfEstimator.cpp` | the accelerometer variance was rescaled by (G/\|mean acc\|)² again on every failed start-up attempt (×~98 each time); the check now scales a copy |
| OpenCV crash guard | `src/lioOptimization.cpp` | an OpenCV exception in the visual update of one camera frame terminated the node (Varying-illu01, all 3 runs); that frame's visual update is now skipped and logged |

### Ground-Fusion++ tuned (`gf2_tuned`, NTU VIRAL)

Config: `configs/gf2_tuned/Ground-Fusion++/lio/config/ntu_viral.yaml`, code: `tuning/patch_gf2.py`.

| Parameter (config key) | Was (in the original code) | Original value | Tuned value | Changed | Why |
| --- | --- | --- | --- | --- | --- |
| `img_skip` (top level) | constant in `count > 2`, `src/liw/lio/lidarodom.cpp` (getMeasureMents) | 2 | **0** | **yes** | The original skips the first 2 camera images of every LiDAR scan, which only works with a camera much faster than the LiDAR (M3DGR: 30 Hz vs 10 Hz). NTU VIRAL: both 10 Hz, so almost no scan got an image (eee_03: 232 poses for 1,810 scans). With 0, every image is used (1,801 poses); images older than the scan are still dropped |

### Not tuned

| Variant | Dataset | Values |
| --- | --- | --- |
| SR-LIVO tuned | NTU VIRAL | not run: the default works; the keys are absent, so the original values apply |
| Ground-Fusion++ tuned | M3DGR | not run: the default works (30 Hz camera); `img_skip` absent = 2 |
| FAST-LIVO2 | both | no tuned variant (works with the authors' settings) |

### Diagnosis runs only (not results)

Kept in `results/srlivo_exp_<name>/`, made with `tuning/run_experiment.sh`; all on M3DGR Dynamic02, on top of the
SR-LIVO tuned values above.

| Run | Changed value | Result |
| --- | --- | --- |
| `novis` | `rat_visual_update: false` (camera update off) | identical divergence (ATE 10,329.2 m, same as with camera): the runaway is LiDAR-inertial |
| `init2` | `init_time: 2.0` s | no runaway but late start (check failed 1,146 times first), 45.2 of 62 m, ATE 0.174 m, RPE 1.03 m |
| `start5` | bag started at 5 s (`init_time` 0.5 s) | no runaway, late start, ATE 0.151 m, RPE 0.382 m |

