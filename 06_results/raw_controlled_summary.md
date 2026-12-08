# Analysis results

Valid rows: 225   model(s): deepseek-chat

=== Table 1: tokens by structure (D, B) ===
     D        B     n       mean     median        sd    acc   per_step
     1        1    15      74.13      74.00     11.01   1.00      74.13
     1        2    15     112.47     111.00      9.63   1.00      37.49
     1        3    15     163.60     165.00     24.73   1.00      40.90
     2        1    15      94.80      86.00     26.81   1.00      47.40
     2        2    15     193.80     178.00     42.50   1.00      38.76
     2        3    15     240.13     257.00     31.47   1.00      34.30
     3        1    15     107.07     113.00     16.59   1.00      35.69
     3        2    15     211.07     214.00     22.29   1.00      30.15
     3        3    15     299.67     306.00     15.93   1.00      29.97
     4        1    15     124.40     129.00     13.37   1.00      31.10
     4        2    15     263.07     264.00      3.33   1.00      29.23
     4        3    15     332.73     354.00     60.09   1.00      25.59
     5        1    15     148.73     150.00     17.66   1.00      29.75
     5        2    15     297.60     299.00     10.00   1.00      27.05
     5        3    15     433.07     428.00     48.90   1.00      27.07

=== Table 2: cost per step (scale effect) ===
 n_steps       mean     median      n
       1      74.13      74.00     15
       2      47.40      43.00     15
       3      36.59      37.50     30
       4      36.00      34.75     30
       5      34.25      33.00     30
       7      32.23      32.86     30
       9      29.23      29.33     15
      10      29.97      30.60     15
      11      27.05      27.18     15
      13      25.59      27.23     15
      16      27.07      26.75     15

=== Table 3: elasticity model ln(T) = a + b1*ln(D) + b2*ln(B) ===
  a  (intercept) =   4.166  +- 0.047
  b1 (depth)     =   0.526  +- 0.035   t=29.45
  b2 (width)     =   0.886  +- 0.044   t=39.61
  R^2 = 0.916
  meaning: depth x2 -> tokens x1.44 ; width x2 -> tokens x1.85
  test H0: b1=b2 -> diff=-0.360 +- 0.029, t=-12.59  => significantly different (depth and width are not the same thing)
  direction: going wider costs more than going deeper (needs an explanation)

=== Table 4: accuracy by depth ===
       D        acc      n judged
       1      1.000     45     45
       2      1.000     45     45
       3      1.000     45     45
       4      1.000     45     45
       5      1.000     45     45
