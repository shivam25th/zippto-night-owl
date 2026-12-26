## 1. Randomisation checks
Sample ratio: free_delivery 21,098 vs control 20,902 (50.23%); SRM chi2 p = 0.339
City mix chi2 p = 0.492
                       covariate  free_delivery   control  std_mean_diff  p_value
Pre-launch orders / user (8 wks)         3.4076    3.4141        -0.0021   0.8257
           Pre-launch GMV / user      1961.7794 1972.9106        -0.0061   0.5337
         Tenure at launch (days)       253.6172  256.5688        -0.0255   0.0088
              Share in Bengaluru         0.3439    0.3406            NaN      NaN
               Share in Gurugram         0.1767    0.1817            NaN      NaN
              Share in Hyderabad         0.1767    0.1785            NaN      NaN
                 Share in Mumbai         0.3027    0.2992            NaN      NaN

## 2. Effects since launch (ITT, per assigned customer)
                                                      metric  free_delivery  control     diff  diff_ci_low  diff_ci_high  lift_pct  lift_ci_low  lift_ci_high  p_value
                   Night conversion (% with >=1 night order)         0.2153   0.2118   0.0035      -0.0043        0.0114    1.6675      -2.0651        5.4002   0.3773
                              Night orders per assigned user         0.7467   0.6501   0.0966       0.0670        0.1262   14.8550       9.9865       19.7235   0.0000
Night orders per assigned user (CUPED, pre-orders covariate)         0.7467   0.6501   0.0966       0.0670        0.1262   14.8595       9.9910       19.7280   0.0000
    Night orders per night customer (frequency | converted)*         3.4685   3.0703   0.3982       0.3291        0.4674   12.9712      10.5777       15.3646   0.0000
                             Night AOV (GMV per night order)       475.5359 474.5427   0.9932      -4.1983        6.1787    0.2093      -0.8847        1.3020   0.6960
                        Night CM per order before store cost        37.2584  61.9853 -24.7269     -25.8526      -23.5871  -39.8916     -41.7077      -38.0527   0.0005
        Night CM per assigned user (before fixed store cost)        27.8211  40.2984 -12.4774     -14.1554      -10.7993  -30.9625     -34.3630      -27.5619   0.0000
                                 Night GMV per assigned user       355.0855 308.5141  46.5714      32.0307       61.1121   15.0954      10.0536       20.1372   0.0000
                   Day orders per assigned user (spill-over)         3.4539   3.4213   0.0326      -0.0260        0.0912    0.9537      -0.7673        2.6747   0.2752
* only counts customers who ordered at night, so it is descriptive, not randomised

Per 1,000 users: +97 night orders, fee forgone Rs 18,668, net night CM change Rs -12,477

## 3. Lift in night orders/user by city
     city  control  free_delivery  lift_pct  ci_low  ci_high  p_value
Bengaluru    0.665          0.736    10.736   2.742   18.730    0.006
 Gurugram    0.628          0.765    21.879   9.516   34.242    0.000
Hyderabad    0.645          0.712    10.468  -0.774   21.709    0.056
   Mumbai    0.650          0.768    18.118   9.079   27.156    0.000

## 4. Novelty check: weekly lift
 week_num  week_since_launch  control  free_delivery  lift_pct  ci_low  ci_high  p_value
        9                  1    0.079          0.108    36.573  26.611   46.536    0.000
       10                  2    0.079          0.100    27.188  17.883   36.494    0.000
       11                  3    0.085          0.095    12.047   3.847   20.246    0.002
       12                  4    0.079          0.090    14.423   5.927   22.920    0.000
       13                  5    0.080          0.088    10.191   1.927   18.455    0.011
       14                  6    0.081          0.092    12.509   4.209   20.809    0.002
       15                  7    0.082          0.088     7.467  -0.661   15.595    0.062
       16                  8    0.084          0.084    -0.029  -7.496    7.439    0.994
Trend in weekly lift: -4.26 pp per week (p = 0.002)
   period  control  free_delivery  lift_pct  ci_low  ci_high  p_value
weeks 1-4    0.322          0.395    22.372  16.495   28.249    0.000
weeks 5-8    0.328          0.352     7.459   2.261   12.658    0.004