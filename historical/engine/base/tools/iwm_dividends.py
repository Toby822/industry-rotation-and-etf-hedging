"""Supplement missing IWM dividends using ex dates from the iShares distribution history."""

from lxml import html
from pathlib import Path
import pandas as pd
import json, subprocess, sys

root = Path(__file__).resolve().parents[1]
path = Path(sys.argv[1]) if len(sys.argv) > 1 else root / "raw/ishares.html"
if not path.exists():
    path.parent.mkdir(exist_ok=True)
    subprocess.run(
        [
            "curl",
            "-fsSL",
            "--max-time",
            "40",
            "https://www.ishares.com/us/products/239710/ishares-russell-2000-etf",
            "-o",
            str(path),
        ],
        check=True,
    )
d = next(
    json.loads(v)["distributionTableData"]
    for v in html.parse(str(path)).xpath("//@componentprops")
    if "distributionTableData" in v and "distributionTableData" in json.loads(v)
)
x = pd.DataFrame(
    {
        j["name"]: j["formattedValue"]
        for j in d
        if j["name"] in ["exDate", "totalDistribution"]
    }
)
x.exDate = pd.to_datetime(x.exDate, format="%b %d, %Y")
x = x.set_index("exDate").sort_index().loc["2020-01-01":"2025-12-15"]
assert len(x) == 23 and x.index.is_unique
(root / "inputs").mkdir(exist_ok=True)
x.to_csv(root / "inputs/iwm_distributions.csv")
