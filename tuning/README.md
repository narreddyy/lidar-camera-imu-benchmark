# Tuning the two failed combinations

The default benchmark (main results) runs every algorithm with its authors' code and parameters. Two
combinations fail there, each because of one hard-coded assumption in the code:

| Combination | Default result | Cause in the code |
|---|---|---|
| SR-LIVO on M3DGR | 0/24 runs start | IMU start-up check needs the first **3 s** to be still (`MIN_INI_TIME 3.0`, `MAX_ACC_VAR 0.6` in `include/utility.h`); the M3DGR robot moves after about 0.6 s. A second bug makes every retry fail too. |
| Ground-Fusion++ on NTU VIRAL | 0/9, diverges | `lidarodom.cpp` skips the first **2** camera images of every LiDAR scan (`count > 2`); with a 10 Hz camera and a 10 Hz LiDAR almost no scan gets an image, the points pile up and the filter diverges. |

The tuned variants make these assumptions configurable with small code changes, and set them for the data.
**With no new config key the patched code behaves exactly like the original**, so the change is only the
config value, and the default workspaces in the image stay untouched.

## Code changes

| Script | Algorithm (version) | Change | New config key (original value) |
|---|---|---|---|
| `patch_srlivo.py` | SR-LIVO, M3DGR-adapted (M3DGR commit 5fc892c) | start-up limits read from the config | `imu_parameter/init_time` (3.0 s), `imu_parameter/init_max_acc_var` (0.6), `imu_parameter/init_max_gyr_var` (0.5) |
| | | retry bug: the accelerometer variance was rescaled by (G/\|mean acc\|)² again on every failed attempt; now a copy is scaled | none (bug fix) |
| | | crash guard: an OpenCV exception in the visual update of one camera frame terminated the node (M3DGR Varying-illu01, all 3 runs, after 52.5 s of 154 s, under changing light); that frame's visual update is now skipped and logged (`RAT: camera frame skipped`) | none (only acts when the exception occurs; runs without it are unchanged) |
| | | diagnostic switch `rat_visual_update` (top-level key): `false` skips the camera update (vioEsikf, vioPhotometric), so SR-LIVO runs LiDAR-inertial only; used only by `run_experiment.sh` | `rat_visual_update` (true) |
| `patch_gf2.py` | Ground-Fusion++ (Ground-Fusion2 commit aa1c8dc) | images skipped per scan read from the config | `img_skip` (2) |

Both scripts check that the source is the expected version and stop without changing anything otherwise.

## Tuned values

Full list with original and tuned values, and the diagnosis-only values: [docs/PARAMETERS.md](../docs/PARAMETERS.md#tuned-variants-separate-from-the-default-results).

| Variant | Config file | Value | Why |
|---|---|---|---|
| `srlivo_tuned` on M3DGR | `configs/srlivo_tuned/sr_livo/config/m3dgr_mid360.yaml` | `init_time: 0.5` | the check must use only the start of the bag, before the robot drives off. `m3dgr_imu_still_check.py` (replays SR-LIVO's check; Dynamic01 at 3 s gives 0.739, SR-LIVO's own log 0.734): at 0.5 s every sequence scores at most 0.283 (limit 0.6); the earliest failure is at 1.21 s (Dark04) |
| `gf2_tuned` on NTU VIRAL | `configs/gf2_tuned/Ground-Fusion++/lio/config/ntu_viral.yaml` | `img_skip: 0` | use every camera image of a scan; images older than the scan are still dropped |

SR-LIVO on NTU VIRAL and Ground-Fusion++ on M3DGR already work, so their tuned variants keep the original
values there (the key is not set). Running them anyway checks that the patch changes nothing where the
default works.

## Protocol

1. One value per algorithm and dataset, chosen from a property of the data (still period, camera rate),
   not by trying values against the ground truth.
2. Same run protocol as the main results: 0.5x playback, 3 repeats, full sequences from 0 s, evo `--align`.
3. Results are stored as separate algorithms (`results/srlivo_tuned/`, `results/gf2_tuned/`) and reported
   next to the default results, never instead of them.

## Results

Same protocol as the main results; per sequence in `results/tables/table_tuned.md`, analysis in
[docs/ANALYSIS.md](../docs/ANALYSIS.md) Q6, trajectories in [docs/TRAJECTORIES_TUNED.md](../docs/TRAJECTORIES_TUNED.md).

| Combination | Default | Tuned |
| --- | --- | --- |
| Ground-Fusion++ on NTU VIRAL | 0/9 (diverged 1.9–15.9 km) | 9/9, ATE 0.258 m, RPE 0.085 m |
| SR-LIVO on M3DGR | 0/8 (never starts) | 4/8, ATE 0.173 m, RPE 0.184 m; Dynamic02, Occlusion01, Varying-illu02 run away in the first second (LiDAR-inertial, camera-independent); Varying-illu01 diverges after a visual failure |

## Diagnosis runs

`run_experiment.sh <name> <sequence> init_time=<s> visual=on|off` runs SR-LIVO tuned once with changed values.
The config goes to `RATdata/tuning_experiments/<name>/` and the results to `results/srlivo_exp_<name>/`, so they
never mix into `results/srlivo_tuned/`. `divergence_check.py srlivo_exp_<name>` shows when a run runs away.

## How to run

```bash
# LAPTOP: still period of every M3DGR sequence (decides init_time)
python3 tuning/m3dgr_imu_still_check.py "/media/nishwanth/One Touch/RATdata/m3dgr"
# LAPTOP: build the tuned workspaces (adds a layer to rat_bench:noetic)
bash ~/Documents/RATproject/docker/build_tuned_layer.sh
# CONTAINER: one test run each
bash /root/data/scripts/run_sequence.sh srlivo_tuned /root/data/m3dgr/Dynamic01/Dynamic01.bag 1
bash /root/data/scripts/run_sequence.sh gf2_tuned /root/data/ntu_viral/eee_03/eee_03.bag 1
```
