# Historical inputs

The public ledgers contain simulated outcomes. The underlying market data stay local. The [Kenneth French Data Library](https://mba.tuck.dartmouth.edu/pages/faculty/ken.french/data_library.html) permits academic analysis and prohibits redistribution of its data. Check each provider's terms before obtaining a copy.

## Reproduce a fixed snapshot

From `historical/`, run `python reproduce.py /path/to/QuantStrategyResearch.zip` or pass a directory containing the 15 files in [inputs.sha256](inputs.sha256). Add `--inputs-only` to check the files without fitting models. The full run reads historical inputs directly and ignores any code, fitted models or results in the supplied archive.

## Obtain the source series separately

Use a disposable local copy of this folder. With the dependencies in `requirements.txt` installed, the optional extraction steps also need curl, DuckDB and lxml. The option archive alone requires about 1.2 GB of downloads.

```sh
python -m pip install duckdb==1.4.3 lxml
python engine/tools/daily_panel.py
python engine/base/tools/option_panel.py
python engine/base/tools/iwm_dividends.py
python engine/tools/extract.py
python reproduce.py engine --inputs-only
python reproduce.py engine
```

These commands describe how the extracts are built. Providers can revise data, change their file format or require an account. A new download may therefore fail validation. For an exact rerun use the archived extracts and retain the original checksums.

### Adjusted closes and financing

[Daily adjusted prices](https://github.com/manisahni/marketdata/blob/05fee83dc091e75cd27d03bd813432298246c4a9/daily_adjclose.csv) supply 23 investable ETFs, SHY as a reserve, and the 13 week Treasury bill series. The prices cover 2 January 2008 to 20 November 2026. The rotation study cuts the panel at 6 January 2026. The funding series spans 2013 to 2025.

The original study used [Cboe VIX closes](https://www.cboe.com/tradable-products/vix/vix-historical-data) from 2013. The extractor uses a [pinned mirror](https://github.com/datasets/finance-vix/blob/b7ebd12e087bea0afdcbbcba1a6836743f9ab592/data/vix-daily.csv) for this column. Both `base/inputs/funds.csv` and `base/inputs/rates.csv` were rebuilt from these two public files and matched the archived bytes. To run this step offline, place `daily_adjclose.csv` and `vix-daily.csv` in `engine/raw/`.

### Industry portfolios

`engine/tools/extract.py` reads the daily value weighted returns from the French library's 12, 30 and 49 industry ZIP files. The 30 industry extract covers July 1926 to January 1972. The other two start in January 1972 and end in January 2026. The longer histories provide training observations. The script checks the original ZIP digests before extracting the panels to `data/`.

### Options and intraday bars

[Philipp D. Dubach's archived option chains](https://github.com/anahatsingh-ui/options-dataset-hist/tree/37f6c456fe1a4775c875673fb8ef907d5cd2fd66) supply daily quotes, Greeks and underlying prices for SPY from 2015 and QQQ and IWM from 2020 through December 2025. The [manifest](engine/base/docs/option_sources.json) identifies the source files. The [licence](engine/base/docs/DubachLicense.txt) accompanies the mirror. The option script writes the selected put paths and spot series under `base/inputs/`. The separate distribution script takes 23 IWM ex dates and payments from [iShares](https://www.ishares.com/us/products/239710/ishares-russell-2000-etf) through 15 December 2025.

The same extraction script used for industries joins the daily underlying series to minute bars for [SPY](https://www.kaggle.com/datasets/rockinbrock/spy-1min-intraday-data-cleaned) and [QQQ](https://huggingface.co/datasets/Maxim37/timeseries-1m-QQQ-10y/tree/7d6147322d1eca6d0cc591bfcc2d0556b730a2f9). Place the original `spy-1min-intraday-data-cleaned.zip` and `QQQ.parquet` in `engine/raw/` if manual download is needed. The SPY clock adjustment of two hours is inferred. The afternoon hedge uses the 15:29 minute close scaled to the daily opening price. Short days and missing eligible bars fall back to the previous delta. IWM has daily observations only.
