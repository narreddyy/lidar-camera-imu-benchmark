# LiDAR–Camera–IMU Odometry Benchmark: M3DGR and NTU VIRAL

Offline benchmark of three LiDAR–visual–inertial odometry (LIVO) algorithms on a ground robot (M3DGR) and a drone (NTU VIRAL), with every algorithm run on its authors' parameters, evaluated with evo against ground truth, and every failure explained.

| Dataset | Platform | Best | ATE (m) | ATE % of path | Also works | Fails |
| --- | --- | --- | --- | --- | --- | --- |
| M3DGR (8 sequences, 532 m) | Ground robot | Ground-Fusion++ | 0.093 | 0.140 | FAST-LIVO2 (0.143 m) | SR-LIVO: needs a 3 s static start |
| NTU VIRAL (9 sequences, 1,844 m) | Drone | FAST-LIVO2 | 0.066 | 0.034 | SR-LIVO (0.083 m) | Ground-Fusion++: needs a camera faster than the LiDAR |

Only FAST-LIVO2 works on both platforms. Each failure comes from a design assumption of the algorithm, not from scene difficulty.

## Contents

| Folder | What is in it |
| --- | --- |
| `docker/` | Dockerfiles and scripts that build the ROS Noetic image with all algorithms (`versions.txt` lists the exact commits) |
| `configs/` | Config files that differ from the authors' defaults (copied over them before each run) |
| `scripts/` | Run, batch, ground-truth, evaluation, figure and table scripts |
| `setup/` | Host check script |
| `tuning/` | Code patches, tuned configs and checks for the two failed combinations (see tuning/README.md) |
| `requirements.txt` | Host Python packages for evaluation, figures and tables |
| `results/` | Result CSVs, paper tables (`tables/`), figures (`figures/`), and for every run its status file and trajectory (`<algorithm>/<sequence>/run<N>_status.txt`, `run<N>_traj.tum`) |
| `docs/` | [PARAMETERS.md](docs/PARAMETERS.md): every parameter difference between the datasets and why; [ANALYSIS.md](docs/ANALYSIS.md): failure analysis and detailed results; [TRAJECTORIES.md](docs/TRAJECTORIES.md): trajectory figure of every sequence; [TRAJECTORIES_TUNED.md](docs/TRAJECTORIES_TUNED.md): with the tuned variants |

Datasets, recorded rosbags and run logs are not included.

## Algorithms

| Algorithm | Code used | M3DGR config | NTU VIRAL config |
| --- | --- | --- | --- |
| [FAST-LIVO2](https://github.com/hku-mars/FAST-LIVO2) | M3DGR-adapted build (M3DGR); official release, commit 0d2c034 (NTU VIRAL) | `mapping_m3dgr_mid360.launch` (M3DGR authors) | `mapping_ouster_ntu.launch` + `NTU_VIRAL.yaml` (official) |
| [SR-LIVO](https://github.com/ZikangYuan/sr_livo) | M3DGR-adapted build | `livo_m3dgr_mid360.launch` + 2 unit corrections (below) | `livo_ntu.launch` + `ntu.yaml` (official) |
| [Ground-Fusion++](https://github.com/sjtuyinjie/Ground-Fusion2) | Official repository | `run_m3dgr.launch` (authors) | Written from its HILTI22 handheld template with NTU VIRAL calibration values (`configs/gf2/`) |

The M3DGR-adapted builds come from the [M3DGR repository](https://github.com/sjtuyinjie/M3DGR) (`baseline_systems/`).

Changes to the authors' configs, all from dataset-published values:

- **SR-LIVO on M3DGR:** point time unit set to seconds (`livox_repub` writes seconds), and IMU acceleration converted from g to m/s² by `scripts/imu_g_to_ms2.py`.
- **Ground-Fusion++ on NTU VIRAL:** topics, LiDAR type, image size, intrinsics, LiDAR–IMU and camera–IMU extrinsics, camera time offset (`td` = −0.020 s) and `blind` = 1.0 m (same as FAST-LIVO2's official NTU config). All other parameters are the template's.

Every remaining difference between an algorithm's M3DGR and NTU VIRAL configs is listed and explained in [docs/PARAMETERS.md](docs/PARAMETERS.md).

## Datasets

| Dataset | Sensors used | Ground truth | Sequences |
| --- | --- | --- | --- |
| [M3DGR](https://github.com/sjtuyinjie/M3DGR) | Livox Mid-360 (10 Hz), RealSense D435i colour (30 Hz), IMUs | Motion capture, about 300 Hz | Dynamic01–02, Occlusion01–02, Varying-illu01–02, Dark03–04 |
| [NTU VIRAL](https://ntu-aris.github.io/ntu_viral_dataset/) | Ouster OS1-16 (10 Hz), left grey camera (10 Hz), VN100 IMU | Leica laser tracker (prism position), about 20 Hz | eee_01–03, nya_01–03, sbs_01–03 |

## Protocol and metrics

- Every run plays the bag from 0 s with `rosbag play --clock -r 0.5`, RViz off, authors' parameters.
- 3 runs per sequence (5 for FAST-LIVO2 on M3DGR); an algorithm that fails on a whole dataset gets 1 documented run per sequence. 153 runs in total.
- A run with 5 or more poses fewer than the median of its repeats dropped frames and is repeated.
- **ATE:** `evo_ape -a` (SE(3) Umeyama alignment, no scale), translation RMSE.
- **RPE:** `evo_rpe -a --delta 1 --delta_unit m --pose_relation point_distance` (length error of every 1 m segment; orientation-independent).
- **NTU VIRAL:** each estimate is moved to the Leica prism with the dataset's prism offset, and ground truth is interpolated to the estimate timestamps, as in NTU's [viral_eval](https://github.com/ntu-aris/viral_eval).
- **ATE %** = ATE / ground-truth path length × 100.

## Results

Full tables: `results/tables/` (CSV, LaTeX, Markdown). Per-run values: `results/results_runs.csv`.

| Dataset | Algorithm | Runs succeeded | Mean ATE (m) | Mean ATE % | Mean RPE (m) |
| --- | --- | --- | --- | --- | --- |
| M3DGR | FAST-LIVO2 | 40/40 | 0.143 | 0.216 | 0.064 |
| M3DGR | Ground-Fusion++ | 24/24 | **0.093** | **0.140** | **0.039** |
| M3DGR | SR-LIVO | 0/24 | failed | – | – |
| NTU VIRAL | FAST-LIVO2 | 27/27 | **0.066** | **0.034** | **0.041** |
| NTU VIRAL | Ground-Fusion++ | 0/9 | failed | – | – |
| NTU VIRAL | SR-LIVO | 27/27 | 0.083 | 0.043 | 0.054 |

Findings:

- **Darkness** is the only M3DGR condition that clearly hurts: FAST-LIVO2's ATE rises to 0.167 m (vs 0.129–0.140 m), Ground-Fusion++ stays at 0.091–0.096 m.
- **SR-LIVO fails on M3DGR** because its IMU initialisation needs 3 s of standing still and the robot moves after about 0.6 s. On NTU VIRAL it starts, but jumps about 5 m in its first 0.35 s on nya_01 (RPE 0.164 m; 0.039 m without the first second).
- **Ground-Fusion++ fails on NTU VIRAL** because its LiDAR odometry cuts frames at camera images and drops the first two images per scan (`lidarodom.cpp`, `count > 2`); with a 10 Hz camera and a 10 Hz LiDAR most scans are never processed and it diverges (ATE RMSE 1.9–15.9 km against ground truth).
- Repeats differ by at most 0.004 m in ATE; Ground-Fusion++ and SR-LIVO are deterministic.

Detailed answers, with the evidence for every failure: [docs/ANALYSIS.md](docs/ANALYSIS.md).

### Tuned variants of the two failed combinations

Each failure comes from one hard-coded assumption, so each was rerun with a small code change and one config value
(details: [tuning/README.md](tuning/README.md); every changed parameter with its original and tuned value: [docs/PARAMETERS.md](docs/PARAMETERS.md#tuned-variants-separate-from-the-default-results)), under the same protocol as above. These results are reported
**next to** the main results, not instead of them. Per sequence: `results/tables/table_tuned.md`.

| Dataset | Algorithm | Change | Runs succeeded | Sequences | Mean ATE (m) | Mean ATE % | Mean RPE (m) |
| --- | --- | --- | --- | --- | --- | --- | --- |
| NTU VIRAL | Ground-Fusion++ (tuned) | `img_skip: 0` (use every camera image) | 27/27 | 9/9 | 0.258 | 0.14 | 0.085 |
| M3DGR | SR-LIVO (tuned) | `init_time: 0.5` s, retry fix, crash guard | 12/24 | 4/8 | 0.173 | 0.26 | 0.184 |

- **Ground-Fusion++ on NTU VIRAL:** one config value turns 0/9 into 9/9 (ATE 1.9–15.9 km → 0.09–0.89 m). It is still the least accurate of the three on the drone (FAST-LIVO2 0.066 m, SR-LIVO 0.083 m); its worst sequence, eee_02 (0.891 m), has a low RPE (0.035 m), i.e. one slow drift.
- **SR-LIVO on M3DGR:** with the start-up check on the first 0.5 s it now starts on all 8 sequences and tracks 4 (ATE 0.146–0.213 m), behind FAST-LIVO2 and Ground-Fusion++ on each. On Dynamic02, Occlusion01 and Varying-illu02 its LiDAR-inertial filter runs away within the first second (diverged by 10–13 km); the same run with the camera update switched off ends identically, and starting later avoids the runaway, so the cause is initialising at the very start of these recordings, not the camera. On Varying-illu01 it diverges after its visual update fails under changing light (an OpenCV exception after 52.5 s, now caught instead of crashing). Evidence: [docs/ANALYSIS.md](docs/ANALYSIS.md), Q6.
- Trajectories of every sequence a tuned variant completes: [docs/TRAJECTORIES_TUNED.md](docs/TRAJECTORIES_TUNED.md).

## Figures

All figures are in `results/figures/` as PNG and PDF, made by `scripts/make_figures.py`. Colours are the same in every figure: FAST-LIVO2 blue, Ground-Fusion++ orange, SR-LIVO green.

### ATE of every run

Repeats differ by at most 0.004 m; the gap between algorithms is much larger than the run-to-run spread (y-axes zoomed).

![M3DGR: ATE of every run](results/figures/box_ate_m3dgr.png)

![NTU VIRAL: ATE of every run](results/figures/box_ate_ntu_viral.png)

### ATE of every run, with the tuned variants

Same plots with the tuned variant in place of the failed default (SR-LIVO on M3DGR, Ground-Fusion++ on NTU VIRAL).

![M3DGR: ATE of every run, with SR-LIVO tuned](results/figures/box_ate_m3dgr_tuned.png)

![NTU VIRAL: ATE of every run, with Ground-Fusion++ tuned](results/figures/box_ate_ntu_viral_tuned.png)

### M3DGR: ATE per condition

FAST-LIVO2's error rises in darkness; Ground-Fusion++ is almost unaffected.

![M3DGR: ATE per condition](results/figures/m3dgr_conditions.png)

### Trajectories coloured by position error

Top view of the easiest and hardest sequence of each dataset (run 1); ground truth dashed. All 17 sequences: [docs/TRAJECTORIES.md](docs/TRAJECTORIES.md).

| M3DGR, easiest: Varying-illu01 | M3DGR, hardest: Dark04 |
| --- | --- |
| ![Varying-illu01](results/figures/traj_m3dgr_Varying-illu01.png) | ![Dark04](results/figures/traj_m3dgr_Dark04.png) |

| NTU VIRAL, easiest: eee_01 | NTU VIRAL, hardest: eee_03 |
| --- | --- |
| ![eee_01](results/figures/traj_ntu_viral_eee_01.png) | ![eee_03](results/figures/traj_ntu_viral_eee_03.png) |

### SR-LIVO start-up jump on nya_01

SR-LIVO's RPE of 0.164 m on nya_01 comes from a 5 m jump in its first 0.35 s after initialisation; without the first second it is 0.039 m.

![nya_01: RPE of every 1 m segment](results/figures/rpe_nya_01.png)

### Why two algorithms fail

**Ground-Fusion++ on NTU VIRAL.** It outputs a pose for only 13–17% of the LiDAR scans and ends 5.7–54 km from its start point on all 9 flights (ATE RMSE 1.9–15.9 km), while FAST-LIVO2 stays within 25 m. Distance is measured in each algorithm's own odometry frame, so no ground truth is needed. Cause: its LiDAR-camera sync drops the first 2 camera images per scan, which only works with a camera much faster than the LiDAR (NTU VIRAL: both 10 Hz).

![Ground-Fusion++ on NTU VIRAL: distance from the start point and share of scans with a pose](results/figures/fail_gf2_ntu_viral.png)

**SR-LIVO on M3DGR.** SR-LIVO starts only if the first 3 s of IMU data are still (accelerometer noise score at or below 0.6). In Dynamic01 the robot moves after 0.63 s and the first window scores 0.743, so it never starts (0 of 24 runs). A window from 5 s scores 0.139; a run started there works (ATE 0.142 m, supplementary only; trajectory in [docs/TRAJECTORIES.md](docs/TRAJECTORIES.md)).

![SR-LIVO on M3DGR: IMU start-up check over Dynamic01](results/figures/fail_srlivo_m3dgr.png)

## Reproduce

Tested on Ubuntu 24.04 with Docker; algorithms run in an Ubuntu 20.04 + ROS Noetic container.

1. **Build the image** (about 1 hour, then about 15 minutes for the official FAST-LIVO2 layer):

   ```
   bash docker/build_image.sh
   bash docker/build_ntu_layer.sh
   ```

   `build_image.sh` downloads Ground-Fusion++'s third-party libraries (`thirdparty.zip`) from a Google Drive link published by the Ground-Fusion++ authors. If that link stops working, the image cannot be rebuilt from scratch; keep a copy of a built image with `docker save rat_bench:noetic | gzip > rat_bench_noetic.tar.gz` and restore it with `gunzip -c rat_bench_noetic.tar.gz | docker load`.

2. **Get the data** into one folder (`RAT_DATA`) laid out as `m3dgr/<Seq>/<Seq>.bag` + `GT_<Seq>.txt` and `ntu_viral/<seq>/<seq>.bag`. `scripts/organize_m3dgr.sh` sorts and checksums M3DGR downloads; `scripts/extract_ntu_gt.py` writes the NTU VIRAL ground truth (needs `rosbags`, installed by `pip install -r requirements.txt`).

3. **Run** inside the container. Copy `scripts/` into the data folder first; `docker/run_container.sh` mounts the folder in `DATA_DIR` at `/root/data` and the folder in `CONFIG_DIR` (this repository's `configs/`) at `/root/configs`:

   ```
   cp -r scripts "$RAT_DATA/"
   DATA_DIR="$RAT_DATA" CONFIG_DIR="$(pwd)/configs" bash docker/run_container.sh
   ```

   Then, in the container:

   ```
   bash /root/data/scripts/run_batch.sh 3 "fastlivo2 gf2 srlivo" m3dgr
   bash /root/data/scripts/run_batch.sh 3 "fastlivo2 srlivo gf2" ntu
   ```

4. **Evaluate, then make figures and tables** on the host, after `pip install -r requirements.txt` (evo 1.38.1, numpy, matplotlib, rosbags):

   ```
   export RAT_DATA=/path/to/data
   python3 scripts/evaluate_all.py
   python3 scripts/make_figures.py
   python3 scripts/make_tables.py
   ```

To re-evaluate the published trajectories without re-running anything, copy this repository's `results/` folder into `RAT_DATA`, add the datasets' ground-truth files, and run step 4.

## Limitations

- Offline replay at 0.5× only; no real-time or onboard tests.
- FAST-LIVO2 uses two code builds (M3DGR-adapted and official), each with the config its authors published for that dataset.
- The Ground-Fusion++ NTU VIRAL config is written from a template, not by its authors.
- M3DGR's marker-to-IMU offset is not published, so a small fixed offset remains in its ATE.

## Acknowledgements

The algorithms belong to their authors: FAST-LIVO2 (HKU MARS Lab), SR-LIVO (Z. Yuan et al.), Ground-Fusion++ and M3DGR (Yin et al.), and NTU VIRAL (Nguyen et al.). This repository contains only the scripts, configs and results of the benchmark.

**License.** The scripts, Dockerfiles and documentation written for this benchmark are under the MIT License (`LICENSE`). The configuration files in `configs/` are derived from the configurations of SR-LIVO and Ground-Fusion++ and remain under the licenses of those projects. The algorithms themselves are not included; the Dockerfiles download them from their original repositories.
