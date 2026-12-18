**Tuned variants of the two failed combinations** (tuning/README.md)

*SR-LIVO on M3DGR (init_time 0.5 s, retry fix, crash guard): 4 of 8 sequences*

| Sequence | Length (m) | Default ATE (m) | Tuned runs | Tuned ATE (m) | Tuned ATE % | Tuned RPE (m) | Note |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Dark03 | 65.8 | failed | 3/3 | 0.213 | 0.32 | 0.187 |  |
| Dark04 | 62.4 | failed | 3/3 | 0.177 | 0.28 | 0.060 |  |
| Dynamic01 | 71.3 | failed | 3/3 | 0.146 | 0.20 | 0.040 |  |
| Dynamic02 | 62.0 | failed | 0/3 | failed | - | - | diverged (10.3 km) |
| Occlusion01 | 64.3 | failed | 0/3 | failed | - | - | diverged (10.1 km) |
| Occlusion02 | 65.8 | failed | 3/3 | 0.155 | 0.24 | 0.449 |  |
| Varying-illu01 | 72.2 | failed | 0/3 | failed | - | - | diverged (2.7 km) |
| Varying-illu02 | 68.3 | failed | 0/3 | failed | - | - | diverged (13.0 km) |
| **Mean (succeeded)** | | | | **0.173** | **0.26** | **0.184** | |

*Ground-Fusion++ on NTU VIRAL (img_skip 0): 9 of 9 sequences*

| Sequence | Length (m) | Default ATE (m) | Tuned runs | Tuned ATE (m) | Tuned ATE % | Tuned RPE (m) | Note |
| --- | --- | --- | --- | --- | --- | --- | --- |
| eee_01 | 232.5 | failed | 3/3 | 0.320 | 0.14 | 0.119 |  |
| eee_02 | 170.9 | failed | 3/3 | 0.891 | 0.52 | 0.035 |  |
| eee_03 | 127.8 | failed | 3/3 | 0.132 | 0.10 | 0.070 |  |
| nya_01 | 160.0 | failed | 3/3 | 0.088 | 0.05 | 0.049 |  |
| nya_02 | 248.8 | failed | 3/3 | 0.143 | 0.06 | 0.074 |  |
| nya_03 | 315.2 | failed | 3/3 | 0.114 | 0.04 | 0.052 |  |
| sbs_01 | 202.1 | failed | 3/3 | 0.274 | 0.14 | 0.186 |  |
| sbs_02 | 183.3 | failed | 3/3 | 0.258 | 0.14 | 0.136 |  |
| sbs_03 | 198.3 | failed | 3/3 | 0.106 | 0.05 | 0.046 |  |
| **Mean (succeeded)** | | | | **0.258** | **0.14** | **0.085** | |
