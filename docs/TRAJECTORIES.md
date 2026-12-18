# Trajectories of every sequence

Top view of run 1 of each working algorithm, coloured by position error after SE(3) alignment (evo, same as the ATE); ground truth dashed. NTU VIRAL estimates are corrected to the prism position. Made by `scripts/make_figures.py --only traj`; PDF versions are in `results/figures/`.

The tuned variants of the two failed combinations have their own page: [TRAJECTORIES_TUNED.md](TRAJECTORIES_TUNED.md).

Above each figure: path length and mean ATE RMSE over all runs (from `results/results_summary.csv`). An algorithm that failed on a sequence has no panel.

## M3DGR (ground robot)

### Dynamic01

71.3 m of path. ATE: FAST-LIVO2 0.133 m; Ground-Fusion++ 0.092 m; SR-LIVO failed.

![Dynamic01](../results/figures/traj_m3dgr_Dynamic01.png)

### Dynamic02

62.0 m of path. ATE: FAST-LIVO2 0.136 m; Ground-Fusion++ 0.091 m; SR-LIVO failed.

![Dynamic02](../results/figures/traj_m3dgr_Dynamic02.png)

### Occlusion01

64.2 m of path. ATE: FAST-LIVO2 0.149 m; Ground-Fusion++ 0.093 m; SR-LIVO failed.

![Occlusion01](../results/figures/traj_m3dgr_Occlusion01.png)

### Occlusion02

65.8 m of path. ATE: FAST-LIVO2 0.131 m; Ground-Fusion++ 0.092 m; SR-LIVO failed.

![Occlusion02](../results/figures/traj_m3dgr_Occlusion02.png)

### Varying-illu01

72.2 m of path. ATE: FAST-LIVO2 0.127 m; Ground-Fusion++ 0.091 m; SR-LIVO failed.

![Varying-illu01](../results/figures/traj_m3dgr_Varying-illu01.png)

### Varying-illu02

68.3 m of path. ATE: FAST-LIVO2 0.131 m; Ground-Fusion++ 0.092 m; SR-LIVO failed.

![Varying-illu02](../results/figures/traj_m3dgr_Varying-illu02.png)

### Dark03

65.9 m of path. ATE: FAST-LIVO2 0.166 m; Ground-Fusion++ 0.096 m; SR-LIVO failed.

![Dark03](../results/figures/traj_m3dgr_Dark03.png)

### Dark04

62.5 m of path. ATE: FAST-LIVO2 0.168 m; Ground-Fusion++ 0.095 m; SR-LIVO failed.

![Dark04](../results/figures/traj_m3dgr_Dark04.png)

## NTU VIRAL (drone)

### eee_01

236.9 m of path. ATE: FAST-LIVO2 0.055 m; Ground-Fusion++ failed; SR-LIVO 0.071 m.

![eee_01](../results/figures/traj_ntu_viral_eee_01.png)

### eee_02

170.9 m of path. ATE: FAST-LIVO2 0.058 m; Ground-Fusion++ failed; SR-LIVO 0.072 m.

![eee_02](../results/figures/traj_ntu_viral_eee_02.png)

### eee_03

127.8 m of path. ATE: FAST-LIVO2 0.071 m; Ground-Fusion++ failed; SR-LIVO 0.110 m.

![eee_03](../results/figures/traj_ntu_viral_eee_03.png)

### nya_01

160.0 m of path. ATE: FAST-LIVO2 0.053 m; Ground-Fusion++ failed; SR-LIVO 0.064 m.

![nya_01](../results/figures/traj_ntu_viral_nya_01.png)

### nya_02

248.8 m of path. ATE: FAST-LIVO2 0.092 m; Ground-Fusion++ failed; SR-LIVO 0.093 m.

![nya_02](../results/figures/traj_ntu_viral_nya_02.png)

### nya_03

315.2 m of path. ATE: FAST-LIVO2 0.083 m; Ground-Fusion++ failed; SR-LIVO 0.103 m.

![nya_03](../results/figures/traj_ntu_viral_nya_03.png)

### sbs_01

202.1 m of path. ATE: FAST-LIVO2 0.065 m; Ground-Fusion++ failed; SR-LIVO 0.087 m.

![sbs_01](../results/figures/traj_ntu_viral_sbs_01.png)

### sbs_02

183.3 m of path. ATE: FAST-LIVO2 0.060 m; Ground-Fusion++ failed; SR-LIVO 0.074 m.

![sbs_02](../results/figures/traj_ntu_viral_sbs_02.png)

### sbs_03

198.3 m of path. ATE: FAST-LIVO2 0.058 m; Ground-Fusion++ failed; SR-LIVO 0.075 m.

![sbs_03](../results/figures/traj_ntu_viral_sbs_03.png)

## Supplementary: SR-LIVO started 5 s into M3DGR Dynamic01

SR-LIVO fails on every M3DGR sequence from 0 s because the robot moves during its 3 s IMU start-up check (see [ANALYSIS.md](ANALYSIS.md), Q4). Started 5 s into Dynamic01, where the robot is still, it runs: ATE 0.142 m over 68.3 m (0.21 % of path), RPE 0.077 m (1 run). FAST-LIVO2 and Ground-Fusion++ are shown on the same sequence from 0 s for comparison. This run is not part of the main results, which start every run at 0 s.

![Dynamic01, SR-LIVO from 5 s](../results/figures/traj_m3dgr_Dynamic01_start5s.png)

