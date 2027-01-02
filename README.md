# Industry rotation and ETF put hedging

Two historical backtests examine what happens when a forecast changes a trade. All fills are simulated.

| Study | Historical sample | Finding |
| --- | --- | --- |
| [Multi Asset Momentum and Portfolio Construction](historical/README.md#industry-rotation) | 492 months across 49 industries, 384 earlier months across 30 industries and 192 months across 23 ETFs | The forest picked more winners and more losers. Penalising downside risk reduced annual volatility from 22.6% to 18.8% and increased turnover by 82%. On ETFs the revised strategy earned 7.55% a year after costs versus 9.27% for equal weights. |
| [Machine Learning for Option Hedging and Risk Management](historical/README.md#put-hedging) | 4,414 SPY, QQQ and IWM put hedges, including 987 QQQ cases with afternoon coverage | On those 987 cases, updating delta with gamma reduced hedge RMSE from 51.19 to 39.90 bps. A forest trained on SPY recorded 41.30 bps. |

## Verify the historical results

Run this from the checkout with Python 3.10 or later. It works offline with the standard library.

```sh
python historical/verify_cv.py
```

This recalculates the comparisons from [monthly and per-hedge records](historical/ledgers/README.md). For a full refit from the original historical inputs see the [reproduction guide](historical/README.md) and [data sources](historical/SOURCES.md). The public checkout includes the research code and derived records. The full refit also needs the source data.

## Historical dashboard

[Download the historical dashboard](historical/dashboard.html) with **Download raw file** and open it locally in a browser with JavaScript enabled. Switch between the two industry samples and the ETF universe. Move the chart slider to read both portfolios at the same entry. The file uses the public derived ledgers and needs no network connection.

Run `python -m historical.dashboard` from the repository root to verify the published comparisons and rebuild the page. Run `node test_dashboard.cjs` for the interactive checks. This does not refit the forests.

## Interactive examples

The HTML reports and CSV files in `examples/` use synthetic inputs to illustrate how individual trades work. They run separately from the historical calculations above.

Download either HTML file using **Download raw file** on GitHub. Open the saved file in a browser with JavaScript enabled. Everything runs locally on synthetic inputs.

| Report | First thing to try |
| --- | --- |
| [Compare rotation and hedging](examples/compare.html) | Enter 12.5 bps in the cost preview, then move the hedge band to see how often shares trade. Open **Trades by industry** for the original weights. |
| [Explore selections](examples/picks.html) | Switch entry dates and reduce the portfolio from five names to three. Check which industries remain common to every rule. |

To regenerate these examples after changing the code, run the following from the repository root.

```sh
python report.py --trades --output examples/compare.html
python report.py --study picks --slots 5 --output examples/picks.html
```

## Compare the strategies offline

Run `python report.py` and open `report.html` in a browser. The charts compare cumulative net returns and terminal hedge P&L on separate scales. Expand a rule to audit holdings, trades or cash. No server or extra packages are needed.

To share a single study without embedding the other dataset or its downloads, run either command.

```sh
python report.py --study rotation --industries examples/industries.csv --output rotation.html
python report.py --study hedging --put examples/put.csv --output hedge.html
```

The growth chart starts at 100 before the first trade and compounds net returns in entry order. The holdings tables show end-of-period wealth and the percentage below the running peak, including the starting 100. Maximum drawdown uses only these period ends and can miss intramonth losses.

Expand **Which industries do the rules share?** for monthly pairwise overlaps and the names held by all three strategies. For example, three identical ten-position portfolios give ten distinct assets and ten shared positions. This measures selection agreement only.

Expand **Trading cost sensitivity** to compare each selection rule against the benchmark at 0, 5, 10, 25 and 50 bps per side plus the selected rate. Both sides of the comparison pay that rate. The replay charges costs before applying each holding return. Costs scale the whole portfolio, so the same drifted weights and turnover apply across scenarios.

To also change the ETF stock fee, generate a second report.

```sh
python report.py --rotation-bps 20 --stock-bps 5 --output higher-costs.html
```

Use the **Download** links for monthly gaps, portfolio summaries, fee scenarios, hedge attribution and band comparisons. The CSVs preserve unrounded values. Return and drawdown fields are decimals, monetary values are USD and `selected=1` marks the requested fee or threshold. The files are embedded locally and exclude individual asset names.

Use `--industries scores.csv` or `--put quotes.csv` to replace either built-in example using the formats below. Omitted inputs remain synthetic. The report contains the input filenames, selected assets and trade details. Keep reports from private inputs local. Reusing an output name replaces that HTML file.

## Run both examples

From the repository root, run either script independently. Each writes CSV to standard output.

```sh
python rotation.py --csv examples/industries.csv --slots 10 --bps 5 > portfolios.csv
python hedge.py --csv examples/put.csv --threshold 5 --bps 1 --fee 0.65 > ledger.csv
python -m unittest -v
```

Keep `replay_csv.py` alongside the scripts. Use the example headers once each, in any order. Extra named columns are allowed. Keep placeholders for blank fields so each record has the same width as the header.

Omit `--csv` to use the same built-in examples. The Python functions also accept iterables of dictionaries.

## 1. Industry rotation from model scores

[rotation.py](rotation.py) takes [one row per industry and entry date](examples/industries.csv). The example compares ten equal-weight positions across 49 industries for three consecutive months. Each portfolio sorts by one score.

| Rule | Sort from highest to lowest |
| --- | --- |
| rank | Predicted cross-sectional rank |
| top | Probability of finishing in the top group |
| top_minus_bottom | Top-group probability less bottom-group probability |

The report compares each rule with a monthly equal-weight benchmark across all supplied industries. Add `--benchmark` to `python rotation.py` to include its holdings and returns in the CSV. It pays the same per-side costs, including for additions and removals. The net gap is the difference in cumulative returns in percentage points. Supply a point-in-time universe to avoid survivorship bias.

Use ISO entry dates in increasing order with one cross-section per month. Supply `asset`, `rank_score`, `p_top` and `p_bottom` known before entry. The replay accepts saved predictions, including random forest outputs. The caller is responsible for training cutoffs and aligning scores with the entry date. Equal scores break ties alphabetically.

`next_return` is a decimal holding-period return. Only after selection does it enter the return and drift calculations. Turnover sums absolute changes from the previous portfolio's drifted weights, including sales of industries leaving the selection. Initial deployment is 1. A complete switch is 2. A per-side charge of 5 basis points gives a cost multiplier of `1 - 0.0005 * turnover` before each period's gross return. The final portfolio remains invested.

In the first synthetic month the top-minus-bottom rule earns 2.5% gross and 2.44875% net. Try `--slots 5` or `--bps 20` to see how concentration and fees change the outcome.

## 2. Delta hedging with lagged Greeks

[hedge.py](hedge.py) reads [six successive closes for a single put](examples/put.csv). The first row buys one 100-share contract at the ask. The sixth sells at the bid and closes all shares. Use consistent dollar prices per share and an ISO date for each row.

* **lag** holds the rounded negative prior put delta times 100.
* **gamma** updates prior delta with prior gamma times the change from the prior close to the price observed 30 minutes before the close, including that day's cash dividend. Leave `late` blank for a missing observation and the rule uses lagged delta.
* **band** skips intermediate changes smaller than the share threshold. Opening and liquidation always trade.

In the ledger, `signal_shares` is the rounded and clipped target before the band decision. `share_gap` is actual shares minus that target. A positive gap means extra shares held. Both cells are blank at liquidation. The report compares the largest absolute gap over decision days across thresholds. This measures divergence from a trading rule, not exposure to a known current option delta.

Positions are clipped to 0–100 shares. Shares trade at the close. Dividends accrue on the previous position. Funding is zero. The example charges 1 basis point on stock turnover and $0.65 each way for the option. Intermediate cash excludes open positions. Only the final row reports net P&L.

| Synthetic policy | Initial shares | Final net P&L per contract |
| --- | ---: | ---: |
| Lagged delta | 50 | −$8.89 |
| Gamma adjustment | 45 | $14.08 |
| Five-share band | 45 | $1.12 |

Run `python report.py --threshold 7` to compare a seven-share band with 0, 2, 5, 10 and 20 shares on the same path. The zero band matches gamma. Fees saved and net P&L change use that baseline, so a positive saving can accompany a negative change in P&L. Intermediate rebalances count actual stock trades only.

The caller supplies the contract, ordered sessions, contemporaneous Greeks and correctly timed quotes. The simulator cannot validate exchange calendars or quote timestamps from daily rows. One path cannot establish which policy has lower hedging risk.

## Verification

The tests perturb forward returns and fill prices, check turnover after portfolio drift, exercise missing prices and threshold boundaries, and independently reconcile terminal cash against stock gains, dividends, option proceeds and fees.

## Reading the diagnostics

Expand **What changed P&L against gamma?** to trace a band’s impact by day. The stock term uses yesterday’s position difference times today’s price change. Dividends and fee savings are separate. The total reconciles to the selected band’s P&L change before display rounding.

**Stock execution costs** compares the three hedge policies at the selected stock rate and five reference rates. Every scenario charges the same option fee on both entry and exit. Try `python report.py --stock-bps 3.5 --fee 0.95`.

**Shares after each decision** puts all three stock positions on one scale. The coverage count excludes liquidation because that close needs no signal. A lag fallback means the intraday observation was missing, even if the band then prevented a trade.

**Signal timing** checks the optional industry CSV column `score_date`. Supply an ISO date on every row when included. For entry on 2025-01-02, a score dated 2025-01-01 passes, while a same-day, future or blank date fails. Without this column the report marks timing as unverified. Dates alone cannot establish how a model was trained.

**Where did turnover come from?** separates purchases of new names (`opened`), sales of dropped names (`closed`) and absolute changes in retained positions (`resized`). The three columns in the rotation CSV sum to turnover. Even identical selections can need trades after prices move.

**Monthly performance against all industries** lists the after-cost gap for each entry and counts periods ahead. The CSV supplies both net returns and their arithmetic difference in decimals. Compare compounded outcomes separately in the portfolio summary.

The default `--study both` combines both sections. A single-study command rejects a CSV intended for the other study so that an input cannot be silently ignored.

**Recovery from the largest drawdown** uses the first deepest trough, the latest preceding high-water mark and the first subsequent period that regained that level. Start represents the initial 100. Periods are labelled by their entry date because the input has no exit timestamps.

**Entry coverage** shows the observed range and universe size. Gaps between calendar months are listed explicitly. The report never fills in absent months. It cannot identify missing periods before the first entry or after the last one.

**Daily cash reconciliation** provides a downloadable ledger for each policy in one CSV. Each starts with zero cash. Add the signed stock, put and dividend flows and subtract fees. Intermediate balances exclude open positions and cannot be interpreted as daily profits.

**What did trading the ETF add?** uses the same long put without shares as a reference. Each policy’s change equals stock gains plus dividends less stock fees. Put prices and option fees cancel from that difference.

**Greek timing** checks an optional `greeks_date` column in the put CSV. Supply a date earlier than the first trade, then the previous supplied session date on the next four decision rows. Leave the liquidation cell blank. The check also applies to fallback delta. The first date cannot be checked against an exchange calendar, and no date check proves intraday availability.

**Which industries drove the gap?** shows the largest positive and negative contributions to each rule’s monthly gross difference from equal weight. Both selected and omitted industries matter. The cost effect equals the benchmark’s drag less the rule’s drag. These differences apply to one period at a time.

**Portfolio size sensitivity** compares fixed counts up to the smallest available universe. Each alternative runs the same replay with its own turnover. A total loss in an alternative marks that size unavailable for comparison. A total loss in the requested portfolio still stops the report.

**How well did the scores rank returns?** compares saved scores with subsequent gross returns using the full cross-section at each entry. The rank information coefficient is descriptive. Realised returns enter this diagnostic after selection and never determine the portfolio. No model is fitted.

## Inspect a selection before returns are available

Run `python rotation.py --picks-only --csv examples/industries.csv --slots 5`. The same command accepts a scores file without `next_return`. It ignores any outcomes, checks supplied score dates and emits equal-weight holdings for each rule. Fees and returns are only computed in a regular replay, which still requires realised returns.

## Find a trade or industry

Expand a table with two or more rows and type a date, industry or policy in **Filter rows**. Search matches text within any individual cell, ignoring case. Clear removes the filter and keeps any active sort order. The filter affects that table only. Charts, totals and CSV downloads retain all observations. Without JavaScript the full tables remain available.

## Output safety

Choose a regular HTML output file separate from the input CSVs. The report rejects symbolic links and hard links to the supplied inputs. It writes a temporary file in the destination directory before replacing an existing report, so an interrupted write leaves the previous report intact.

## Follow portfolio changes

Open **Which holdings changed?** to search for an industry across the three selection rules. Dropped means it was present but no longer selected. Missing means it disappeared from the supplied universe, which may warrant checking data coverage. The first row for each rule shows its opening positions.

**How close was the selection cut-off?** compares the two scores on either side of the final slot. A gap of zero flags a choice made by the alphabetical tie-break. The comparison uses only saved scores and ignores holding-period returns.

### Review selections before returns arrive

Run `python report.py --study picks --industries examples/industries.csv --slots 5 --output picks.html`. Open **Target portfolios** to search by month or industry and check the score cut-off below. The same command accepts a file without `next_return`. Any returns supplied are ignored. Optional `score_date` must precede entry on every row. Without it the report flags that timing cannot be checked. Use `--study rotation` for realised results once returns are available.

**What if one late quote were missing?** drops each available intraday price in turn. The simulation uses lagged delta at the affected close and follows subsequent trades through exit. Compare signed changes in absolute share volume and net P&L to see whether the band carried an earlier position into later sessions. Already missing quotes stay missing.

**How much cash does the hedge tie up?** measures overnight borrowing from negative closing balances. Multiply the cost per percentage point by an annual rate expressed in percentage points (e.g. 5 for 5%). The calculation uses simple ACT/365 interest, includes weekend gaps and ends at liquidation. It leaves the original zero-financing ledger unchanged.

**What if the position closed earlier?** appears in the hedge report when you enter a closing `put_bid` on any of rows 2 to 5 of the six observations. For a synthetic example with four interim quotes, run `python report.py --study hedging --put examples/put-bids.csv --output exits.html`. Each alternative unwinds the previous position at the close after collecting dividends. Blank bids are skipped and a zero bid is a real zero. The scheduled trade ledger still holds the option to the final close.

### Replay a specific entry window

Run `python report.py --study rotation --from-entry 2025-02-02 --to-entry 2025-03-02 --output window.html` for the final two synthetic entries. Either bound can be omitted. Dates are inclusive and select whole entry groups after checking the source. The first portfolio starts in cash and pays entry costs. The last holding return can extend beyond the end date. Charts and downloads use the selected entries. The flags also work with `--study picks` and leave the ETF path unchanged in combined reports.

**Sort numeric columns** in the holdings, trade, cash and diagnostic tables using the arrow buttons. Select a heading once for ascending order, twice for descending and three times to restore the original order. Sorting uses the displayed precision, leaves missing values last and keeps the current filter. Downloads keep their original order.

To jump directly to a diagnostic, choose its title under the study heading and use **Open table**. **Back to table list** returns keyboard focus to that study’s selector without clearing filters or changing the sort order. With JavaScript disabled, expand each table directly.

### Inspect growth by entry

Move **Inspect period** below the growth chart with a pointer or the arrow keys. Start is 100 before costs. Each subsequent reading shows wealth after the holding period labelled by its entry date. The legend retains final values. Missing months do not create observations. Without JavaScript the holdings tables still provide the numbers.

**Cash fees versus lost growth** separates money paid at rebalance from its effect on final wealth. For example, a fee of 1 on a starting 100 followed by a 20% gain reduces final wealth by 1.20. The extra 0.20 is growth foregone. The table also identifies the most expensive rebalance for each rule.

**Rolling results against all industries** compares compounded net performance across overlapping 3, 6 and 12 period windows. Sort a rule to find its weakest window. The calculation keeps the actual trades at each entry, unlike starting a fresh replay from cash. A missing month breaks the window. Entry dates alone cannot verify the duration of each holding return.

**How was the hedge target calculated?** traces each decision before the closing trade. In the synthetic example on 5 March the move is 98.1 + 0.3 − 101 = −2.6. Gamma of 0.04 changes delta by −0.104, giving 55.4 raw shares and a target of 55. On 6 March the quote is missing, so the signal uses prior delta alone.

**What exit bid covers the hedge costs?** compares the actual exit bid with the minimum non-negative bid needed to avoid a loss on each fixed path. One cent per share changes the result by one dollar for the contract. Fees, dividends and the stock unwind are included. The calculation assumes the same trades and zero financing, with no prediction of future prices.

### Check the intraday cut-off

Run `python report.py --study hedging --put examples/put-timed.csv --output timed.html` to replay the same synthetic trades with timing checks. The optional pair `late_at` and `close_at` uses exchange-local `YYYY-MM-DDTHH:MM` on each of the five decision rows. Each late quote must be on that session date exactly 30 minutes before its supplied close. Leave both `late` and `late_at` blank for a missing quote and still provide `close_at`. The last row only settles the trade. These checks cannot independently verify exchange hours, historical availability or source accuracy.

**Where did each industry rank?** in the picks report shows every candidate, including those that missed all three cut-offs. Filter by identifier to compare its positions over time. For example, run `python report.py --study picks --slots 5` and search for `Industry-09`. The resulting file includes every candidate name and position. Review these before sharing it.

Choose a column to limit a search to that field. In **Where did each industry rank?**, choose **Rank**, enable **Exact cell** and type `1` to find only the top industry at each entry. In **Which holdings changed?**, search **Dropped** with exact matching off to find a name within a list. Run `node test_filters.cjs` with Node.js and Python available to exercise the generated filter controls in a simulated DOM.

**Save visible rows (JSON)** captures the current table in display order, along with column names, study, source label and filter settings. Values are formatted strings at the precision shown. The file includes the search text and may contain industry names, so check it before sharing. Use the existing CSV links for full-precision metrics across the whole selected window.

### Try every hedge band offline

Run `python report.py --study hedging --threshold 7` and move **Try a different band**. Each of the 101 whole-share thresholds uses the same validated six closes, stock costs and option fees. The preview compares net P&L with gamma hedging at zero threshold. **Restore band and fees** returns to seven shares in this example. The preview trade table follows the slider. The saved ledgers and CSV exports keep the original assumptions.

**Try a trading cost per side** accepts fractional basis points. Change the rate to 12.5 and compare the preview with `python report.py --study rotation --rotation-bps 12.5 --output check.html`. The preview uses each period’s unrounded gross return and traded weight, including benchmark turnover. It holds the portfolio selections fixed.

Run `python report.py --study picks` and open `report.html` to explore a single entry. **Positions per rule** shows equal weights, selections and the names shared by all three rules. Changing the date resets the preview to the report size and adjusts the slider limit to that entry’s universe. Only saved scores determine the order.

### Reconcile each rebalance

Run `python report.py --study rotation --trades --output trades.html`. Open **Trades by industry** and filter **Side** to **Sell**. A prior holding can drift above its target even when its membership is unchanged. Costs use the absolute weight change times the per-side rate. The report includes benchmark trades and names that left the universe. Omit the flag to keep long reports smaller.

**Did rebalancing improve the result?** holds the original shares of each policy through exit and compares that result with actual rebalancing. Each comparison starts with the same number of shares on both sides. This isolates the effect of subsequent trades, dividends and fees on one realised path. It cannot measure protection across different market paths.

**Which periods explain the final gap?** converts monthly gaps to contributions that add up to the compounded net difference against all industries. Multiply each net gap by the strategy’s growth before the entry and benchmark growth after that holding period. The table separates the gross selection effect from the difference due to costs under the same weighting. These values use subsequent returns for attribution only.

### Match a saved table to its input

The study label and visible-row JSON include the original replay settings. CSV reports show the filename and SHA-256 of the exact bytes parsed, including line endings, optional fields and rows outside a selected window. Compare with `sha256sum examples/industries.csv` on Linux. The digest identifies a file version. It cannot verify the publisher or signal timing. The picks report still ignores returns for all selections.

### Print a focused report

Expand the diagnostic tables you want, filter their rows and choose Print or Save as PDF in the browser. The print layout requests landscape pages and wraps long holdings. It omits closed tables and interactive previews. Filter text, row counts and the original summary remain visible. Check the print preview before sharing, particularly for sensitive search terms or identifiers.

### Check persistent picks

In either rotation report, open **Which industries keep getting selected?** and sort by **Current run**. A selection share of 100% can reflect a single eligible month. Compare **Available** and **Longest run** to distinguish that case from a persistent pick. A missing calendar month breaks a run. These counts use the original report size and window, even while previewing a different size.

### Trace the compounded gap to individual industries

Open **Which industries explain the final selection effect?** and filter to one rule. Sort **Omitted** to see whether leaving out a name helped or hurt over the whole window. A name outside the available universe contributes nothing that month. Sum **Total** across industries and add the linked cost effects from **Which periods explain the final gap?** to reconcile to the final net gap, allowing for display rounding. The calculation uses future growth only to explain completed periods.

### Test a different execution quote

In the hedge preview, set **Stock cost** to 7.25 bps and **Fee per option trade** to 1.30 USD. Move the band slider. Both the selected and zero bands pay the new stock rate on their own traded dollar amounts, including liquidation. The two option fees change net P&L equally and cancel in the difference. Restore the original settings before comparing with the saved ledgers.

### Compare early exits with the scheduled unwind

Open `exits.html` from the **What if the position closed earlier?** example. Each bar compares one quoted exit with the same policy held to the last close. Use **Download early exit scenarios CSV** for unrounded results. The additional synthetic file keeps the prices and decision times in `put-timed.csv` and adds four illustrative bids. These comparisons use the eventual exit in hindsight and cannot guide an earlier trade.

### Find a diagnostic quickly

Use **Find a table or column** at the start of a study. For example, type `longest industry` to find the selection history by its column names. Words can appear in any order across the title, table name and headings. Press Enter to open the first match. Clearing the search restores the full list without changing any row filters.

### Combine text and numeric filters

In **Linked industry effects**, set the text column to **Rule**, type `Rank`, and choose **Total** in the numeric menu. Enter 0 as the maximum to isolate non-positive contributions. Bounds are inclusive and use the displayed precision. Type 5 for 5%. Choosing a metric excludes missing values and switching metrics clears both bounds. The JSON and print views record the range. **Clear** restores all rows.

### Compare declines across portfolios

Open **Recovery from the largest drawdown** and move the period slider to compare each portfolio with its own running high, including the starting 100. Zero means the portfolio reached or matched its high. **Download wealth and drawdown CSV** includes the benchmark and every observed period at full precision. A drawdown of −0.05 in the file means 5% below peak. Entry dates identify holding periods, with values measured at the end of each period.

### Audit score freshness before relying on a selection

Run `python report.py --study picks --industries examples/dated-picks.csv --slots 1 --max-score-age 6 --output dates.html`. Open **How old were the scores at entry?** to see the six-day-old Steel score. Change the limit to 3 to reject the report. Add `--from-entry 2025-02-01` to check only February against that limit.

The optional limit counts calendar days, includes the boundary and applies to every candidate within the requested window in picks and rotation reports. It requires dated scores. The existing check for same-day or future scores still covers the whole input. The synthetic sample contains no holding returns.

### Separate daily stock P&L from cash flows

Open **When did the stock hedge gain or lose?**, filter **Policy** to `band` and sort **Daily net**. Stock purchases reduce cash immediately, while price P&L depends on the shares held overnight. The `daily-stock.csv` export includes dividends, stock charges and running net P&L. Add the final cumulative amount for one policy to the put-only result to recover that policy’s terminal net P&L. The stock series alone cannot measure daily changes in the value of the put.

### Replay an entry window in the browser

In the rotation cost preview, set both entry dates to February 2025 and enter 12.5 bps. The preview buys the entire portfolio from cash, even if no names changed in February. Later periods use their original turnover. The last entry includes its full return without an extra liquidation. For matching tables and exports, run `python report.py --study rotation --from-entry 2025-02-02 --to-entry 2025-02-02 --rotation-bps 12.5 --output feb.html`.

### Compare up and down periods

Open **Did the rules hold up in falling markets?** and filter **Market** to **Down**. Read the mean net return alongside the mean gap to see whether a rule lost money while outperforming. The sign of the equal-weight benchmark before costs determines the group. The chart uses the whole sample and the table shows the group size. These are retrospective averages, not compounded returns or trading signals.

### Check whether alphabetical ties matter

Run `python report.py --study rotation --industries examples/tied-scores.csv --slots 3 --output ties.html`. In **How much did the tie-break matter?**, Steel is fixed and three names compete for two places. The synthetic Rank portfolio holds Banks and Farming alongside Steel. Its gross return is 0%, versus 7% if the two best realised returns among the tied names had been known. Cloud is below the cutoff and cannot enter either bound. The table only appears for split ties in a realised replay.

### Find thresholds that change actual trades

Open **Which bands produce identical trades?**. Each row represents an inclusive interval of slider settings with exactly the same sequence of positions on this path. Move one step beyond the selected interval to see the next distinct sequence, if available. Equal trading volume alone does not imply the trades happened at the same closes.

### Find a stock fee that changes the comparison

In **At what stock fee do two hedges break even?**, divide the zero-fee P&L gap by the extra dollar amount traded and multiply by 10,000. The tie rate compares two policies on this path, including opening and closing trades. It does not imply either hedge earned a profit or that such a rate is available.

### Estimate overnight borrowing costs

In **How much cash does the hedge tie up?**, enter an annual rate and compare zero available cash with USD 5,000. Each close borrows only the remaining shortfall. A Friday deficit held until Monday accrues three days of simple interest. The preview deducts interest once and leaves the original trade settings, fixed 5% table and zero-financing headline intact.

### Explain changes in the selected names

Run `python report.py --study picks --industries examples/dated-picks.csv --slots 1 --output moves.html`. Open **Which industries crossed the selection boundary?** and filter by Rank in the Rule column. Solar dropped from first to third and Rail entered from third. A missing candidate has no rank. The comparison uses adjacent observations even when calendar months are missing and never uses holding returns.

### Follow one industry through the rankings

Choose **Follow an industry** in the picks report. Each row shows three ranks for the same observation. **In** marks a selection at the saved portfolio size. A dash means the name was absent from that entry. Only supplied entry dates are shown. Moving the separate size preview leaves this history unchanged.

### Save a selection at a different portfolio size

Choose a date in **Explore entry**, change the number of positions and click **Save preview (JSON)**. Read `preview.holdings` for ordered arrays by rule. The decimal weight applies to each selected name within one rule. The source label describes the original report, while `preview` records your actual selection. The file contains the selected identifiers and no holding returns.

### Stress multiple missing quotes

Run `python report.py --study hedging --put examples/put-timed.csv --threshold 7 --stock-bps 4 --output outages.html`. Open **What if several late quotes were missing?** and sort by **Difference**. Each scenario falls back to lagged delta on the specified dates, then continues through liquidation. A non-zero difference shows why adding single-day effects would misstate the combined change. The exercise assigns no probabilities to outages.

### Check interim exit thresholds without inventing quotes

Open **What bid would cover an early exit?** in the comparison report. Each minimum uses that close and the shares carried into it. A dash means no bid was supplied. For a quoted example run `python report.py --study hedging --put examples/put-bids.csv --output bids.html`. Compare the signed net result with **What if the position closed earlier?**. Displayed thresholds are rounded and assume zero financing.

### Inspect the preview trades

Move the hedge band and compare **Held** with **Zero band**. Both show positions after each close. **Trade** is the change from the previous preview holding. The first and last fees include the option charge. Intermediate rows charge only for shares traded. Clear a cost field and the preview hides stale trades until both costs are valid.

### Compare consecutive selections

In the picks preview, choose an entry and adjust the position count. Each rule compares its holdings with the preceding available entry at that same size, even across calendar gaps. The preview flags an undersized previous universe. These are membership changes only. Measuring actual turnover requires the portfolio weights after returns.

### Identify disagreements

Open **Compare pairs of rules** in the picks preview. The meters show how many positions each pair shares at the selected entry and size. The lists below a meter show the industries unique to either side of that pair, even if a third rule also holds them.

The position slider flags exact ties that cross the selected boundary. For example, run `python report.py --study picks --industries examples/tied-scores.csv --slots 2 --output ties.html` and move the slider to see when alphabetical ordering affects membership.

### Trace the hedge difference by session

In the band preview, read **Daily edge** for each of the six closes. The incoming share difference earns the ETF move and dividend, then the closing trade changes costs. Both paths hold the same put. Sum daily edges to recover the change versus zero band up to display rounding.

**Save hedge preview (JSON)** records the live band, cost assumptions, unrounded trades and daily differences in USD. The source label describes the original report. The numeric settings in the file describe the preview. Invalid fee inputs disable saving.

### Compare trading under a gap limit

Choose **Reduce trading under a share gap limit**. Set the largest acceptable observed deviation from zero-band holdings. The tool compares all 101 integer bands by traded dollar value. **Preview this band** loads the result with your current fees. This is a retrospective path comparison and gives no guarantee on another path.

### Reconcile costs for a custom window

Change the entry dates and cost per side in the rotation report. Each portfolio starts with 100 in cash. **Paid** sums charges against opening net wealth. **Total drag** compares final wealth before and after costs. Their difference is the return forgone on the fees. The preview includes the first purchase and no extra liquidation.

**Break-even bps** solves for the trading cost that reduces final wealth to the starting 100. A loss even before costs has no non-negative solution. If the portfolio still covers initial capital at the excluded upper bound, the table reports ≥ 5000. This is a cost sensitivity check on the selected history.

Choose **Save window ledger (JSON)** to audit the dated calculations outside the browser. For each entry, multiply opening wealth by turnover and cost in bps divided by 10,000. Subtract this fee before applying the gross decimal return. The report source identifies the original run and `cost_bps_per_side` identifies the preview.

### Trace overnight borrowing

In **How much cash does the hedge tie up?**, enter available cash and the annual borrowing rate. Each line runs from the displayed close to the next supplied close. A Friday to Monday interval accrues three days of simple interest on the uncovered amount. The exit close starts no new loan.

### Check late prices against fills

Expand **What changed between the late quote and the fill?** in the hedge report. Signed shares traded times the change from late price to close give the extra cost. A sale above the reference price therefore shows a negative cost. The comparison keeps the executed trades fixed and cannot establish market impact.

### Stress put execution prices

Open **What exit bid covers the hedge costs?** Increase the entry ask by $0.10 per share to reduce each policy’s result by $10 on the synthetic contract. Raising the exit bid by the same amount offsets the change. The preview isolates execution prices and does not recalculate Greeks.

### Compare net wealth paths

Change the first entry, last entry or trading cost in the rotation preview. Each chart starts at 100 and adds one point per completed holding period. Compare the lows and highs on a common scale. The charts use equal horizontal spacing even if calendar intervals differ.

Each path also dates its largest percentage fall from a running peak. The calculation includes starting cash, takes the latest equal peak before the first worst trough and checks for recovery only within the selected window. Dates label the entry of each completed period. Intraperiod losses are outside the data.

For a rolling comparison, shorten the window and use **Shift one period later**. Both dates move together and the fee stays fixed. Save the ledger after each move to compare windows of equal length, each with a fresh purchase from cash.

### Find the funding rate that consumes the profit

In **How much cash does the hedge tie up?**, vary the cash reserve. The break-even annual percentage equals net P&L before interest divided by the cost of one annual percentage point on the remaining loans, weighted by calendar days. No borrowing means the rate has no effect. A loss before interest cannot be recovered at a non-negative borrowing rate.

### Audit the five hedge decisions

Run `python report.py --study hedging --put examples/put-timed.csv --output timed.html` and open **How was the hedge target calculated?** The synthetic Monday entry uses Friday’s Greeks, three calendar days old. On 6 March the quote is absent and the signal falls back to lagged delta. The table leaves unsupplied dates and times unverified. It does not infer an exchange calendar.

### Stress ETF execution in cents

In **Stock execution costs**, try 0.5 cents per traded share. A purchase of 40 shares followed by a sale of 40 adds $0.40 to the reported costs. This is a hypothetical surcharge on absolute volume, independent of the stock fee in basis points. Set it to zero to recover the report P&L.

### Combine share slippage and borrowing

In **How much cash does the hedge tie up?**, enter 1 cent of ETF slippage and compare the overnight balances with zero slippage. Every fill reduces cash by the absolute shares traded times the surcharge. Positive balances absorb costs before borrowing starts. The closing trade affects final P&L only. The preview keeps signals and original fees fixed and charges simple interest without financing past interest.

Use **Save funding ledger (JSON)** to check the result outside the browser. For each policy, sum interval interest and subtract it and total slippage from the original net. The ledger includes exit volume separately because liquidation starts no new interval. All monetary amounts are USD except the explicitly labelled cents per share.

### Locate an advantage erased by fees

Raise the per-side rate in the rotation window. **When did costs erase an advantage?** lists only periods where a strategy beat all industries gross but tied or fell behind net. Both portfolios pay on their own turnover before earning the holding return. The first entry always has identical purchase turnover. The window JSON includes `lost_edges` with gaps as decimal returns, while the table displays percentage points.

### Check dependence on a single period

Open **Dependence on a single holding period** in `examples/compare.html`. Sort by remaining gap to find entries whose removal changes the sign of the strategy’s lead over all industries. Each omission excludes both net observations and keeps the rest as recorded. This sensitivity check does not rebuild trades or estimate statistical significance.

### Compare cumulative performance with the benchmark

Move the slider in **Time spent behind all industries**. A reading of −3 means a portfolio that started at 100 is three units behind the benchmark, even if both made money. The table measures runs of observed period ends below the benchmark. A positive monthly gap alone need not close a cumulative deficit.

### Separate holdings from execution

Open **Rule comparisons by selection agreement**. Each pair has separate results for matching and differing holdings where observed. Read left minus right. A negative fee effect means trading costs reduced the left rule’s relative performance. Wins, ties and losses all include fees.

### Stress a missed ETF rebalance

In **One-close execution delay**, compare the missed shares with the combined order. Delaying a sale leaves extra shares exposed to the next price move and dividend. The order at the next close restores the original post-trade position even if that close is the final unwind. Financing is excluded.

### Model a minimum commission per order

In **Stock execution costs**, compare the order minimum with the original proportional stock fee. A $1 minimum adds $0.75 to a $0.25 charge and nothing to a $2 charge. A held position without a fill incurs no ticket cost. Select **Remove minimum** to return to the original result.

### Measure how long the band holds a gap

Open **Time away from the rounded hedge target**. In the synthetic example with a five-share band, three extra shares from Friday to Monday contribute nine absolute share-days. Opposite deviations do not cancel. The $1 move column is a per-interval sensitivity of the stock difference only.

In the historical dashboard, select both entry years and try a cost between 0 and 100 bps per side. A shorter window compounds the recorded observations from a base of 100. It retains the turnover inherited from the prior month, so this view is not a fresh purchase from cash. Restore the full sample at 5 bps for the published comparison.

Use **Download monthly ledger (CSV)** to reconcile the historical comparison. It writes two rows per selected entry with the source file, cost assumption, turnover, gross and net returns in decimals and unrounded wealth. For each portfolio, subtract cost from opening wealth before multiplying by one plus gross return.

### Compare historical ETF put hedges

In the historical dashboard select **ETF put hedges** and switch between QQQ and SPY. Choose schedule 1 for SPY to see a case where the gamma update increases RMSE. Compare mean signed P&L with mean absolute error to distinguish profits from proximity to zero. The bars start at zero and scale to the largest error in each selection. The five schedules overlap.

Use **Which paths drive the error?** to inspect large residuals, improvements, deteriorations or paths with fallback decisions. The concentration figure divides the displayed rows' squared gamma errors by the total for the selected ETF and schedule. The CSV includes every match in the chosen order, with all available policy outcomes at ledger precision.

### Test a minimum hedge order

In **Minimum trade size**, set QQQ to all schedules and compare one share with five. The four intermediate decisions per path trade 19,980 shares at five, down from 23,284. Move the slider to explore other thresholds. Share targets suffice to calculate orders and volume. Only the recorded one-share and five-share policies have net outcomes for this comparison.

**Where trading costs went** separates direct charges from the growth effect. To check the two amounts, sum the CSV cost column for one portfolio and compare its last closing wealth with the same window at zero bps. Subtract direct charges from that end gap to obtain the growth effect. The display rounds each amount separately.

### Check both extremes of industry selection

Select 49 or 30 industries in the historical dashboard. **Where the selected industries finished** compares the classifier with the rank forecast for the chosen years. Move the period slider to inspect one month. In the full 49-industry sample the classifier held at least one top-ten and one bottom-ten industry together in 440 of 492 months. This measures selection frequency, independent of the cost setting.

### Inspect portfolio losses

Use **Drawdown and recovery** with the period slider. Both lines share a percentage scale. The table dates the deepest decline from the latest equal or higher peak and records the first return to that peak. Filtering years restarts the high at 100. An open decline has no observed recovery in the selection.

Open **Monthly returns by entry year** for a calendar of net returns or their spread. The final column compounds each portfolio separately over its 12 entries. Select a cell to inspect the same month on the wealth and drawdown charts.

**Rolling holding periods** compares every complete 12, 36 or 60 month window inside the selected years. The table ranks the strategy minus comparator spread in percentage points. The comparison is descriptive because windows share observations.

### Compare like dates

**Same-day ETF comparison** joins the afternoon records by signal date. The 326 matched dates exclude 661 QQQ paths with no SPY counterpart. Download the paired ledger to inspect all four policies in entry-value bps. The last column counts a win only when absolute errors fall for both funds on the same signal.

In **Inspect one hedge**, select QQQ on 2020-01-02. The five-share minimum skips the move from 53 to 52 and trades from 53 to 48 at the next decision. The table shows signed orders and outstanding gaps, including skipped trades.
