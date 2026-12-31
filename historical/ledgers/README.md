# Historical ledgers

From the repository root run `python historical/verify_cv.py`. It reads these three gzip CSV files with Python's standard library and calculates each reported comparison before rounding. The records describe simulated portfolios and trades on historical data. They contain no individual security returns or market quotes.

## Monthly portfolios

`industries.csv.gz` has 492 monthly entries across 49 industries in 1985 through 2025 and 384 earlier entries across 30 in 1940 through 1971. The earlier panel holds six positions and measures each tail over six industries. The main panel uses ten for both. The dates refer to entries. The December 2025 return runs into January 2026.

* `rank` scores the next month's relative return rank. `classifier` estimates the chance of finishing in the top group. Both use random forests.
* The `top` and `bottom` columns count holdings in each realised tail. The full rebuild intersects equal weight portfolio holdings with the realised rankings each month.
* `difference` subtracts the estimated probability of a bottom finish from the estimated probability of a top finish.
* `gross` is the monthly portfolio return before costs, in decimal units. `turn` is purchases plus sales divided by starting wealth. Net growth is `(1 + gross) * (1 - 0.0005 * turn)`. Annualised volatility uses the sample standard deviation of net returns times the square root of 12. Annualised turnover is 12 times mean monthly turnover.

`etfs.csv.gz` has 192 monthly entries in 2010 through 2025. The 23 candidates exclude SHY, which takes any unused portion of the five slots. The `equal` comparator holds the 23 candidates in equal weights. Annual growth compounds all monthly net growth factors and raises the product to the power of 12 divided by the number of months.

## Put hedges

`hedges.csv.gz` has one row per ticker and signal date. Each of the 4,414 cases has a lagged delta outcome. The extra columns are populated for the 987 QQQ and 326 SPY cases in the afternoon study. The five staggered schedules share market dates across schedules. Their results are descriptive.

* `*_bp` contains signed net profit or loss in basis points of 100 underlying shares at entry. RMSE squares these values before averaging and taking the square root. Lower RMSE need not mean positive profit.
* `positions` contains five consecutive stock targets for the gamma update. The volume calculation totals the four intermediate absolute changes. For the five share rule, keep the last position whenever the new target differs by fewer than five shares. Both opening and final closing trades are excluded from this measure.
* `fallbacks` counts decisions that used lagged delta when an afternoon observation was unavailable. The input extract uses the closing price of the regular session's 15:29 Eastern minute bar, available at 15:30, 30 minutes before the close. The rebuild checks the adjusted price against this extracted field. The ledgers contain no minute bars.

The standalone check recalculates the reported statistics. To audit the underlying trades and model outputs, use the full historical run described in the [parent directory](../). It checks the frozen input and output files and runs `verify_cv.py --rebuild` to compare every derived observation with the checked in ledgers.
