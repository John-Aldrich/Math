# Analysis results

Valid rows: 174   model(s): deepseek-chat

=== Table 1: tokens by structure (D, B) ===
     D        B     n       mean     median        sd    acc   per_step
     1        2    31     132.10     117.00     57.17   1.00      66.05
     1        3    21     216.90     202.00     43.70   1.00      72.30
     1        4     6     281.00     263.00     73.85   1.00      70.25
     1        5     9     224.89     211.00     30.02   1.00      44.98
     2        2    23     172.65     178.00     45.48   1.00      43.16
     2        3    33     179.30     175.00     41.38   1.00      29.88
     2        4    18     218.28     218.50     47.55   1.00      27.28
     3        3     3     385.00     378.00     13.00   1.00      42.78
     3        4    12     387.83     228.50    435.88   0.50      32.32
     3        5     3     261.33     265.00      6.35   1.00      17.42
     4        3    15     251.47     239.00     52.83   1.00      20.96

=== Table 2: cost per step (scale effect) ===
 n_steps       mean     median      n
       2      66.05      58.50     31
       3      66.28      67.33     35
       4      48.42      44.50     36
       5      42.87      42.20     36
       6      24.06      24.17      3
       7      36.64      35.21     18
       8      47.90      34.25     15

=== Table 3: elasticity model ln(T) = a + b1*ln(D) + b2*ln(B) ===
  a  (intercept) =   4.458  +- 0.192
  b1 (depth)     =   0.206  +- 0.112   t=3.61
  b2 (width)     =   0.640  +- 0.178   t=7.04
  R^2 = 0.315
  meaning: depth x2 -> tokens x1.15 ; width x2 -> tokens x1.56
  test H0: b1=b2 -> diff=-0.434 +- 0.118, t=-3.68  => significantly different (depth and width are not the same thing)
  direction: going wider costs more than going deeper (needs an explanation)

=== Table 4: accuracy by depth ===
       D        acc      n judged
       1      1.000     67     67
       2      1.000     74     74
       3      0.667     18     18
       4      1.000     15     15
