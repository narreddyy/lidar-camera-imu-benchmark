**Summary** (means over sequences that succeeded)

| Dataset | Algorithm | Runs succeeded | Sequences succeeded | Total path (m) | Mean ATE (m) | Mean ATE % | Mean RPE (m) | Note |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| M3DGR | FAST-LIVO2 | 40/40 | 8/8 | 532 | 0.143 | 0.216 | 0.064 |  |
| M3DGR | Ground-Fusion++ | 24/24 | 8/8 | 532 | 0.093 | 0.140 | 0.039 |  |
| M3DGR | SR-LIVO | 0/24 | 0/8 | 532 | failed | - | - | IMU initialisation needs 3 s of standing still; the robot moves after about 0.6 s |
| NTU VIRAL | FAST-LIVO2 | 27/27 | 9/9 | 1844 | 0.066 | 0.034 | 0.041 |  |
| NTU VIRAL | Ground-Fusion++ | 0/9 | 0/9 | 1844 | failed | - | - | its LiDAR odometry needs a camera faster than the LiDAR (both 10 Hz on NTU VIRAL); diverged by 1.9-15.9 km |
| NTU VIRAL | SR-LIVO | 27/27 | 9/9 | 1844 | 0.083 | 0.043 | 0.054 |  |
