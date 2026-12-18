# Trajectories of the tuned variants

Top view of run 1 of every sequence on which the tuned variant succeeded, next to the algorithms that work with their default settings; coloured by position error after SE(3) alignment, ground truth dashed (same as [TRAJECTORIES.md](TRAJECTORIES.md)). What was tuned and why: [tuning/README.md](../tuning/README.md); per sequence: `results/tables/table_tuned.md`. Made by `scripts/make_figures.py --only tuned`; PDF versions in `results/figures/`.

Above each figure: path length and mean ATE RMSE over all runs; the panel titles show run 1.

## M3DGR (ground robot): SR-LIVO tuned

No figure for Dynamic02, Occlusion01, Varying-illu01, Varying-illu02: SR-LIVO (tuned) diverges there (see [ANALYSIS.md](ANALYSIS.md), Q6).

### Dark03

65.9 m of path. ATE: FAST-LIVO2 0.166 m; Ground-Fusion++ 0.096 m; SR-LIVO (tuned) 0.213 m.

![Dark03](../results/figures/traj_tuned_m3dgr_Dark03.png)

### Dark04

62.5 m of path. ATE: FAST-LIVO2 0.168 m; Ground-Fusion++ 0.095 m; SR-LIVO (tuned) 0.177 m.

![Dark04](../results/figures/traj_tuned_m3dgr_Dark04.png)

### Dynamic01

71.3 m of path. ATE: FAST-LIVO2 0.133 m; Ground-Fusion++ 0.092 m; SR-LIVO (tuned) 0.146 m.

![Dynamic01](../results/figures/traj_tuned_m3dgr_Dynamic01.png)

### Occlusion02

65.8 m of path. ATE: FAST-LIVO2 0.131 m; Ground-Fusion++ 0.092 m; SR-LIVO (tuned) 0.155 m.

![Occlusion02](../results/figures/traj_tuned_m3dgr_Occlusion02.png)

## NTU VIRAL (drone): Ground-Fusion++ tuned

### eee_01

236.9 m of path. ATE: FAST-LIVO2 0.055 m; SR-LIVO 0.071 m; Ground-Fusion++ (tuned) 0.320 m.

![eee_01](../results/figures/traj_tuned_ntu_viral_eee_01.png)

### eee_02

170.9 m of path. ATE: FAST-LIVO2 0.058 m; SR-LIVO 0.072 m; Ground-Fusion++ (tuned) 0.891 m.

![eee_02](../results/figures/traj_tuned_ntu_viral_eee_02.png)

### eee_03

127.8 m of path. ATE: FAST-LIVO2 0.071 m; SR-LIVO 0.110 m; Ground-Fusion++ (tuned) 0.132 m.

![eee_03](../results/figures/traj_tuned_ntu_viral_eee_03.png)

### nya_01

160.0 m of path. ATE: FAST-LIVO2 0.053 m; SR-LIVO 0.064 m; Ground-Fusion++ (tuned) 0.088 m.

![nya_01](../results/figures/traj_tuned_ntu_viral_nya_01.png)

### nya_02

248.8 m of path. ATE: FAST-LIVO2 0.092 m; SR-LIVO 0.093 m; Ground-Fusion++ (tuned) 0.143 m.

![nya_02](../results/figures/traj_tuned_ntu_viral_nya_02.png)

### nya_03

315.2 m of path. ATE: FAST-LIVO2 0.083 m; SR-LIVO 0.103 m; Ground-Fusion++ (tuned) 0.114 m.

![nya_03](../results/figures/traj_tuned_ntu_viral_nya_03.png)

### sbs_01

202.1 m of path. ATE: FAST-LIVO2 0.065 m; SR-LIVO 0.087 m; Ground-Fusion++ (tuned) 0.274 m.

![sbs_01](../results/figures/traj_tuned_ntu_viral_sbs_01.png)

### sbs_02

183.3 m of path. ATE: FAST-LIVO2 0.060 m; SR-LIVO 0.074 m; Ground-Fusion++ (tuned) 0.258 m.

![sbs_02](../results/figures/traj_tuned_ntu_viral_sbs_02.png)

### sbs_03

198.3 m of path. ATE: FAST-LIVO2 0.058 m; SR-LIVO 0.075 m; Ground-Fusion++ (tuned) 0.106 m.

![sbs_03](../results/figures/traj_tuned_ntu_viral_sbs_03.png)
