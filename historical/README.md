# Reproducing the historical studies

## Quick check

From the repository root, run the following with Python 3.10 or later.

```sh
python historical/verify_cv.py
python -m unittest -v test_historical
```

The first command reads [three compressed CSV files](ledgers/README.md) and computes the reported figures before checking their rounding. It needs no market data account, network access or external Python packages. The monthly rows hold portfolio returns, turnover and hit counts. The hedge rows contain signed errors and positions. The checks fail on a missing month, a duplicate hedge, a wrong sample size or a discrepancy in a reported number.

## Full refit

The full run starts from 15 historical input files. Use the original research ZIP or a directory containing the paths in [inputs.sha256](inputs.sha256). The original data are held outside the public repository. [Sources and extraction instructions](SOURCES.md) describe the upstream files and the limits of recreating a specific data vintage.

On Linux with CPython 3.12.16, from the repository root, run

```sh
python3.12 -m venv ../historical-venv
. ../historical-venv/bin/activate
python -m pip install -r historical/requirements.txt
python historical/reproduce.py /path/to/QuantStrategyResearch.zip
```

Use `--inputs-only` to check the snapshot without training. To keep the private intermediate tables, pass `--workdir ../research-run` with a directory that does not yet exist. By default the program removes its temporary files on exit.

1. [reproduce.py](reproduce.py) checks every input against its SHA256 digest. It reads only the named market data members. It ignores scripts, predictions and results in the ZIP.
2. The two studies run in a clean working directory using the Python code in [engine](engine). The program refits the forests, repeats the trading decisions and accounts for trading costs. Training labels must be complete before each annual cutoff.
3. The run checks [18 original output hashes](reference.sha256), including the fitted predictions, order records and hedge paths. This strict comparison can flag platform differences that leave the rounded results unchanged.
4. [build_ledgers.py](build_ledgers.py) checks holdings against realised rankings, reconciles cash flows and reconstructs hedge targets. [verify_cv.py](verify_cv.py) compares every regenerated ledger row with the public record.

The full run stops on a mismatch. For diagnostics after a failed hash check, retain the working directory and run `python historical/verify_cv.py --rebuild ../research-run` to compare derived records separately. A successful ledger comparison alone does not establish a byte match for the original files.

## Industry rotation

**Multi Asset Momentum and Portfolio Construction**

Each January, fit random forests to the last 120 fully observed monthly labels. The inputs include cross-sectional ranks of momentum, volatility and drawdown. Use month-end information to select ten of the 49 US industries and trade equal weights at the next close. The last December 2025 entry exits in January 2026.

One forest predicts relative return rank. A second estimates the probability of finishing in the top group. A third estimates the probability of finishing in the bottom group. The revised score subtracts the third estimate from the second.

| Mean number of selections in each tail | Top probability | Rank forecast |
| --- | ---: | ---: |
| Top ten of 49, 492 months from 1985 through 2025 | 3.04 | 2.26 |
| Bottom ten of 49 | 2.89 | 2.08 |
| Top six of 30, 384 months from 1940 through 1971 | 1.59 | 1.48 |
| Bottom six of 30 | 1.33 | 1.09 |

The top probability model selected more names at both extremes. The earlier period tests the direction of that finding using a different industry classification and six holdings. All results below include five basis points per side.

| Portfolio measure | Top probability | Top less bottom |
| --- | ---: | ---: |
| Annualised volatility, 49 industries | 22.63% | 18.84% |
| Annual purchases plus sales divided by wealth | 6.90× | 12.58× |

Turnover rose 82.22%. Lower volatility came at the cost of more trading. On a separate ETF universe the same industry models ranked 23 candidates across 192 months from 2010 through 2025. Each of five slots required a higher trailing 126-session return than SHY. Unfilled slots stayed in SHY. The revised strategy compounded at **7.55%** a year after costs, behind **9.27%** for equal weights across the 23 candidates.

The ETF universe is fixed retrospectively and the adjusted price series can be revised. The industry portfolios are research series. The simulated trades do not establish that the portfolios could have been bought at those prices.

Code for the [annual fits](engine/models.py), [tail comparison](engine/tails.py) and [portfolio accounting](engine/rotation.py) is included.

## Put hedging

**Machine Learning for Option Hedging and Risk Management**

The baseline uses 4,414 eligible put paths from 2020 through 2025 across SPY (1,482), QQQ (1,470) and IWM (1,462). Select a near-the-money put, buy one contract at the following closing ask and exit five trading sessions later at the bid. The simulation charges one basis point per stock trade and $0.65 per option transaction. Cash accrues funding and stock positions earn dividends.

The afternoon study contains **987 QQQ and 326 SPY** paths. The decision uses the previous close's delta and gamma. Add gamma times the change in the ETF price, including any ex-dividend amount, using the 15:29 Eastern minute bar that ends at 15:30. Clip the hedge to 0 through 100 shares and round to a whole share. Execute at the closing price proxy. For 35 of 4,935 QQQ decisions and 10 of 1,630 SPY decisions, the update was unavailable and the previous delta was used. IWM has no afternoon test.

The comparison forest was fitted to 5,855 decisions from 1,171 SPY paths that ended before 2020. Each strategy uses the same eligible paths. Hedge error is the root mean square of net terminal P&L in basis points of the value of 100 underlying shares at entry.

| QQQ policy | RMSE in bps |
| --- | ---: |
| Previous delta | 51.19 |
| Gamma update | 39.90 |
| Forest fitted on SPY | 41.30 |
| Gamma update with a five share threshold | 39.96 |

The threshold reduced intermediate shares traded from 23,284 to 19,980, a 14.19% reduction. Opening trades and liquidation are excluded. RMSE rose by 0.0604 bps. The gamma update reduced RMSE in five out of five QQQ start schedules and three out of five SPY schedules. Different schedules share market dates. The five comparisons are dependent.

Eligible paths require complete quotes and the analysis uses simulated closing fills. Lower hedge error does not imply a trading profit. The average QQQ hedge with the gamma update lost $24.29 after costs.

See [option selection and cash flows](engine/base/hedges.py), [share updates](engine/hedge_update.py) and [the afternoon study](engine/availability.py). The interactive examples elsewhere in this repository run independently on synthetic inputs.
