# Results analysis

No algorithm wins on both platforms: each dataset breaks one algorithm's design assumption, and only FAST-LIVO2 works on both. All numbers come from `results/tables/` and `results/results_runs.csv`; ATE and RPE are in metres.

Key findings:

1. **M3DGR (ground robot):** Ground-Fusion++ is most accurate (ATE 0.093 m) on all 8 sequences; FAST-LIVO2 0.143 m; SR-LIVO 0/24 runs.
2. **NTU VIRAL (drone):** FAST-LIVO2 is most accurate (ATE 0.066 m) on all 9 sequences; SR-LIVO 0.083 m; Ground-Fusion++ 0/9 runs.
3. **Only FAST-LIVO2 works on both platforms** (67/67 runs).
4. **Failures come from sensor and start-up assumptions,** not from scene difficulty: SR-LIVO needs a static start, Ground-Fusion++ needs a camera faster than the LiDAR.
5. **Darkness is the only condition that clearly hurts** (FAST-LIVO2 +24%); Ground-Fusion++ changes by at most 0.005 m across conditions.

## Q1. Accuracy: which algorithm is most accurate on each platform, and by how much?

| Dataset | Best | Runner-up | ATE difference | RPE difference | Sequences where the best has lower ATE |
| --- | --- | --- | --- | --- | --- |
| M3DGR | Ground-Fusion++ 0.093 m | FAST-LIVO2 0.143 m | 35% lower | 39% lower (0.039 vs 0.064 m) | 8/8 |
| NTU VIRAL | FAST-LIVO2 0.066 m | SR-LIVO 0.083 m | 20% lower | 24% lower (0.041 vs 0.054 m) | 9/9 (nya_02 nearly equal: 0.092 vs 0.093 m) |

- On NTU VIRAL the RPE gap is mostly nya_01: without it, SR-LIVO's mean RPE is 0.040 m and FAST-LIVO2's 0.042 m. SR-LIVO is as smooth locally (1 m segments) but drifts more globally (higher ATE on every sequence).
- Repeatability: Ground-Fusion++ and SR-LIVO give identical results in every run (std ≤ 0.001 m); FAST-LIVO2 varies by up to 0.004 m in ATE. The gaps between the algorithms' means (0.050 m on M3DGR, 0.017 m on NTU VIRAL) are far larger than this spread, so 3 runs are enough.

![M3DGR: ATE of every run](../results/figures/box_ate_m3dgr.png)

![NTU VIRAL: ATE of every run](../results/figures/box_ate_ntu_viral.png)

## Q2. Degradation (M3DGR): which conditions hurt which algorithm, and why?

| Condition | FAST-LIVO2 ATE (m) | Ground-Fusion++ ATE (m) |
| --- | --- | --- |
| Changing light | 0.129 | 0.091 |
| Dynamic objects | 0.135 | 0.091 |
| Occlusion | 0.140 (0.131–0.149) | 0.092 |
| Darkness | **0.167** | 0.096 |

![M3DGR: ATE per condition](../results/figures/m3dgr_conditions.png)

- **FAST-LIVO2 is 24% worse in darkness** than its mean over the other three conditions (0.135 m). It aligns raw image patches photometrically, so dark, low-texture images feed weaker or wrong visual updates into its filter.
- **Changing light does not hurt FAST-LIVO2** (its best condition). It estimates camera exposure online, which likely absorbs gradual brightness changes (not tested separately).
- **Ground-Fusion++ barely changes (0.091–0.096 m).** It relies on LiDAR first and switches to its visual subsystem only when LiDAR degrades; light does not affect LiDAR.
- Dynamic objects and occlusion have a small effect on both; Occlusion01 is harder than Occlusion02 for FAST-LIVO2 (0.149 vs 0.131 m).

| Easiest: Varying-illu01 | Hardest: Dark04 |
| --- | --- |
| ![Varying-illu01](../results/figures/traj_m3dgr_Varying-illu01.png) | ![Dark04](../results/figures/traj_m3dgr_Dark04.png) |

## Q3. Platform: does the ranking change between ground robot and drone, and why?

- **Yes, because the set of working algorithms changes:** Ground-Fusion++ wins on the ground robot but fails on the drone; SR-LIVO fails on the ground robot but works on the drone. Only FAST-LIVO2 can be compared on both.
- **FAST-LIVO2's ATE is lower on NTU VIRAL** (0.066 vs 0.143 m; 0.034% vs 0.216% of path length) although NTU paths are 3× longer. This should not be read as "drones are easier": NTU VIRAL's prism offset is corrected (it would otherwise make ATE 2–3× higher), while M3DGR's marker-to-IMU offset is not published and stays in its ATE. M3DGR's paths are also short and turn often inside a small room (about 6 × 3 m), where a fixed offset weighs more.

## Q4. Robustness: which design assumptions make an algorithm fail?

| Algorithm | Assumption | Where it breaks | Evidence |
| --- | --- | --- | --- |
| SR-LIVO | Platform stands still for the first 3 s (IMU noise score ≤ 0.6) | M3DGR: robot moves after 0.63 s | 0/24 runs; log: "Too large noise of accelerometer". A retry bug multiplies the noise value about 98× per attempt, so it never recovers. On NTU VIRAL (the drone waits before take-off) it works, but jumps about 5 m in its first 0.35 s on nya_01 |
| Ground-Fusion++ | Camera much faster than the LiDAR: LiDAR frames are cut at camera images and the first 2 images per scan are dropped (`lidarodom.cpp`, `getMeasureMents`, `count > 2`) | NTU VIRAL: camera 10 Hz = LiDAR 10 Hz | 0/9 runs; 237 of about 1,810 scans processed on eee_03; unprocessed points pile up; diverged (ATE RMSE 1.9–15.9 km against ground truth; 5.7–54 km from its start point at the end). Works on M3DGR (30 Hz camera) |
| FAST-LIVO2 | Dataset-specific timing (LiDAR time offset, Ouster point order) | The M3DGR-adapted build lacks the NTU VIRAL settings | Official release with its NTU config used; 67/67 runs succeeded |

Robustness is decided more by these implicit sensor and start-up assumptions than by scene difficulty. A benchmark on one platform alone would have hidden both failures.

### The two failures in figures

**Ground-Fusion++ on NTU VIRAL** (left: distance from the start point, log scale; right: share of LiDAR scans that gave a pose). Ground-Fusion++ writes a pose for 13–17% of the scans (232 poses for 1,810 scans on eee_03) and ends 5.7–54 km from its start on every flight; FAST-LIVO2 stays within 25 m. Against ground truth its ATE RMSE is 1.9 km (eee_03) to 15.9 km (sbs_01); the two numbers measure different things (error after alignment vs. distance from the start). The scan counts come from different places: 237 scans processed (Ground-Fusion++ log) and 232 poses written (recorded trajectory). Distance is the norm of the position in each algorithm's own odometry frame (run 1), so the figure needs no ground truth; the number of scans is FAST-LIVO2's pose count (one pose per 10 Hz scan). Poses closer than 0.1 m to the start (mostly before take-off) cannot be drawn on the log axis.

![Ground-Fusion++ on NTU VIRAL](../results/figures/fail_gf2_ntu_viral.png)

**SR-LIVO on M3DGR** (accelerometer noise score of 3 s windows in Dynamic01). Only the first window decides whether SR-LIVO starts: it scores 0.743 (limit 0.6) because the robot moves after 0.63 s. Later still periods score lower (0.139 from 5 s), and a run started 5 s into the bag works (ATE 0.142 m over 68.3 m, supplementary). The scores were computed from Dynamic01's IMU messages (Task 1, section 1.4.2) and are stored in `make_figures.py`.

![SR-LIVO on M3DGR](../results/figures/fail_srlivo_m3dgr.png)

### SR-LIVO start-up jump on nya_01

| | First moments of nya_01 |
| --- | --- |
| Ground truth | Standing still: every step 0.000 m |
| FAST-LIVO2 | Steps of 0.002 m |
| SR-LIVO | Steps of 1.52, 1.42, 0.84 and 0.56 m every 0.05 s right after initialisation, then normal |

SR-LIVO's nya_01 RPE is 0.164 m with the jump and 0.039 m without the first second. The jump repeats in all 3 runs. It is kept in the main table (runs are never trimmed); its ATE stays normal (0.064 m) because only a few of its 7,834 poses are affected.

![nya_01: RPE of every 1 m segment](../results/figures/rpe_nya_01.png)

## Q5. Evaluation method: how much do the choices change the numbers?

| Choice | Effect |
| --- | --- |
| NTU VIRAL prism correction (dataset lever arm) | ATE 2–3× lower: eee_03 FAST-LIVO2 0.258 → 0.073 m, SR-LIVO 0.220 → 0.110 m. Without it, the lever arm dominates the error |
| RPE as `point_distance` instead of evo's default `trans_part` | The default gave over 1 m because the ground-truth and IMU frames are rotated differently; `point_distance` compares segment lengths and is orientation-independent |
| ATE as % of path length | Makes sequences of different length comparable: SR-LIVO started 5 s into Dynamic01 (0.142 m over 68.3 m = 0.21%) matches FAST-LIVO2 on the same sequence (0.19%) |
| Single events in RPE | SR-LIVO nya_01: 0.164 m with its start-up jump, 0.039 m without the first second; both are reported |
| Repeats | Std ≤ 0.004 m; the gap between the algorithms' mean ATE is at least 4× larger (0.017 m on NTU VIRAL) |

Two explanations above are reasoned, not measured: the exposure estimation in Q2 and the effect of M3DGR's unpublished marker offset in Q3.

## Q6. Tuning: can small code changes recover the two failed combinations?

Both failures come from one hard-coded assumption (Q4). Each was made a config value with a small patch whose
default is the original behaviour, set for the data, and rerun with the main protocol (0.5× playback, 3 repeats,
full sequences from 0 s). Code, values and reasons: [tuning/README.md](../tuning/README.md); per sequence:
`results/tables/table_tuned.md`.

| Combination | Change | Default | Tuned |
| --- | --- | --- | --- |
| Ground-Fusion++ on NTU VIRAL | `img_skip: 0`: use every camera image of a scan (original skips 2) | 0/9, diverged 1.9–15.9 km | **9/9**, ATE 0.258 m (0.14 %), RPE 0.085 m |
| SR-LIVO on M3DGR | start-up check on the first 0.5 s instead of 3 s; retry bug fixed; OpenCV crash guard | 0/8, never starts | **4/8**, ATE 0.173 m (0.26 %), RPE 0.184 m |

**Ground-Fusion++.** With every image used, it processes a pose per LiDAR scan (eee_03: 1,801 poses instead of 232)
and tracks all 9 flights: 0.088 m (nya_01) to 0.891 m (eee_02). It remains the least accurate algorithm on the
drone (FAST-LIVO2 0.066 m, SR-LIVO 0.083 m): it was designed and tuned for ground vehicles.

**SR-LIVO.** `init_time: 0.5` was chosen from the data, not from the results: `tuning/m3dgr_imu_still_check.py`
replays SR-LIVO's own check on every bag (Dynamic01 at 3 s: 0.739, SR-LIVO's log 0.734); at 0.5 s every sequence
scores at most 0.283 (limit 0.6), and the earliest failure of the check is at 1.21 s. It then starts on all 8
sequences. Four track: Dynamic01 0.146 m, Occlusion02 0.155 m, Dark04 0.177 m, Dark03 0.213 m. Four do not:

| Sequence | What happens | Evidence (`tuning/divergence_check.py`, diagnosis runs kept in `results/srlivo_exp_*`) |
| --- | --- | --- |
| Dynamic02, Occlusion01, Varying-illu02 | the LiDAR-inertial filter runs away within the first second (diverged by 10–13 km), identically in all 3 runs | initial gravity and gyro bias are the same as on the working sequences; **camera update off: identical result** (Dynamic02, ATE 10,329.2 m both); initialised later (start-up window 2.0 s, or started 5 s into the bag) there is **no runaway** (ATE 0.174 m and 0.151 m, but late start and rough tracking, RPE 1.03 / 0.38 m). On these sequences the robot still stands at 1–1.5 s, on the working ones it already drives |
| Varying-illu01 | the visual update throws an OpenCV exception after 52.5 s under changing light; first the node crashed (all 3 runs), with the crash guard it runs the whole sequence but diverges afterwards (2.7–3.1 km) | `cv::Exception` at the same frame in all runs; tracking was fine before it |

So tuning the start-up exposes a second, independent weakness of SR-LIVO on this data: initialising in the first
second of these recordings sends its LiDAR-inertial filter off, and it does not recover from a failed visual
update. Fixing those would mean changing its estimator, not tuning it; under the protocol (runs start at 0 s and are
never trimmed) these four sequences stay failed, with these reasons.

