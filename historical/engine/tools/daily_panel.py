"""Rebuild the daily ETF, VIX and Treasury bill inputs from two pinned CSVs."""

import argparse
import hashlib
import io
from pathlib import Path
from urllib.request import urlopen

import pandas as pd

ENGINE = Path(__file__).resolve().parents[1]


def source(folder, repo_path, digest):
    path = folder / Path(repo_path).name
    if path.is_file():
        raw = path.read_bytes()
    else:
        with urlopen("https://raw.githubusercontent.com/" + repo_path, timeout=90) as response:
            raw = response.read()
    if hashlib.sha256(raw).hexdigest() != digest:
        raise ValueError(f"Source digest mismatch for {path.name}")
    return pd.read_csv(io.BytesIO(raw), index_col=0, parse_dates=True)


def rebuild(folder, output):
    prices = source(
        folder,
        "manisahni/marketdata/05fee83dc091e75cd27d03bd813432298246c4a9/daily_adjclose.csv",
        "6d05c7a8b7e3cdd03331666c67118d2b27bf1547928c04d6e2dc7d9daa6e53fe",
    )
    vix = source(
        folder,
        "datasets/finance-vix/b7ebd12e087bea0afdcbbcba1a6836743f9ab592/data/vix-daily.csv",
        "6b49ff0f1560170c9739b63f8decaafd893049d65b84c32b6af1ee05b575493a",
    )
    funds = prices.loc["2008-01-02":"2026-11-20"].drop(columns=["^VIX3M", "^IRX"])
    # The archived panel uses Cboe closes from 2013. Keep the old values before then.
    funds.loc["2013":, "^VIX"] = vix["CLOSE"].reindex(funds.loc["2013":].index)
    rates = prices.loc["2013":"2025", ["^IRX"]]
    tables = {
        "funds.csv": funds.to_csv(float_format="%.6f", lineterminator="\n").encode(),
        "rates.csv": rates.to_csv(lineterminator="\n").encode(),
    }
    expected = {}
    for line in (ENGINE.parent / "inputs.sha256").read_text().splitlines():
        digest, name = line.split()
        expected[name] = digest
    for name, data in tables.items():
        if hashlib.sha256(data).hexdigest() != expected["base/inputs/" + name]:
            raise ValueError(f"Archived input mismatch for {name}")
    output.mkdir(parents=True, exist_ok=True)
    for name, data in tables.items():
        (output / name).write_bytes(data)
        print(f"Verified {name}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--raw", type=Path, default=ENGINE / "raw",
                        help="Check here for daily_adjclose.csv and vix-daily.csv before downloading")
    parser.add_argument("--output", type=Path, default=ENGINE / "base" / "inputs")
    args = parser.parse_args()
    rebuild(args.raw, args.output)
