"""Optional exact rebuild of the new input tables. Takes a raw folder containing the named source files."""

from pathlib import Path
import duckdb, pandas as pd, numpy as np, json, hashlib, zipfile, io, sys, subprocess

root = Path(__file__).resolve().parents[1]
raw = Path(sys.argv[1]) if len(sys.argv) > 1 else root / "raw"
raw.mkdir(exist_ok=True)
out = root / "data"
out.mkdir(exist_ok=True)


def get(n, u, h, git=False):
    f = raw / n
    if not f.exists():
        subprocess.run(
            ["curl", "-fsSL", "--max-time", "100", u, "-o", str(f)], check=True
        )
    b = f.read_bytes()
    val = (
        hashlib.sha1(("blob " + str(len(b)) + "\x00").encode() + b).hexdigest()
        if git
        else hashlib.sha256(b).hexdigest()
    )
    if h != val:
        raise ValueError(
            f"Changed source {n}. Use the archived research extracts for exact replication."
        )
    return f


for n, h in [
    (30, "9db76a58419f6809f2ff9be236bc42e7f1ea45f18111a1baaf9a5af902658a24"),
    (49, "40f34cf571d1f6ae4aed9474ef4445adfdd06a34f6bd826b5830853d50d68353"),
    (12, "0c26ec29d943a559afe70205947e7053ab5d97687c808dea7da5fb0958c76d08"),
]:
    z = zipfile.ZipFile(
        get(
            f"{n}_Industry_Portfolios_daily.zip",
            f"https://mba.tuck.dartmouth.edu/pages/faculty/ken.french/ftp/{n}_Industry_Portfolios_daily_CSV.zip",
            h,
        )
    )
    t = z.read(z.namelist()[0]).decode("latin1").replace("\r", "")
    assert "Average Value Weighted Returns -- Daily" in t.split("\n,")[0]
    a = pd.read_csv(io.StringIO(t[t.index("\n,") + 1 :].split("\n\n")[0]), index_col=0)
    a.index = pd.to_datetime(a.index.astype(str))
    a = (
        a.loc["1926-07-01":"1972-01-10"]
        if n == 30
        else a.loc["1972-01-01":"2026-01-06"]
    )
    assert a.shape[1] == n and (a > -99).all().all() and a.index.is_unique
    a.to_csv(
        out / f"industry{n}.csv.gz",
        float_format="%.2f",
        index_label="date",
        compression={"method": "gzip", "mtime": 0},
    )
    print(n, a.shape, a.index[0], a.index[-1], flush=True)
spy = get(
    "spy-1min-intraday-data-cleaned.zip",
    "https://www.kaggle.com/api/v1/datasets/download/rockinbrock/spy-1min-intraday-data-cleaned",
    "7b340b6c5fc1cedc7256e9b1d9a84866a11814ebc49012adf599c881fadba645",
)
qqq = get(
    "QQQ.parquet",
    "https://huggingface.co/datasets/Maxim37/timeseries-1m-QQQ-10y/resolve/7d6147322d1eca6d0cc591bfcc2d0556b730a2f9/data/train-00000-of-00001.parquet",
    "46094fb2a4456329cff5377fabcee21a38d489444a153ac99f31ae63a16c67da",
)
db = duckdb.connect(config={"threads": 3})
j = json.loads((root / "base/docs/option_sources.json").read_text())
for name in ["SPY", "QQQ", "IWM"]:
    path = name.lower() + "/underlying_prices.parquet"
    h = next(x["sha"] for x in j["tree"] if x["path"] == path)
    p = get(
        f"{name}_prices.parquet",
        "https://raw.githubusercontent.com/anahatsingh-ui/options-dataset-hist/"
        + j["sha"]
        + "/"
        + path,
        h,
        True,
    )
    a = (
        db.sql(
            f"select cast(date as date) as dt,open,close,low,high from '{p}' where year(date::date)>={2015 if name=='SPY' else 2020} order by dt"
        )
        .df()
        .set_index("dt")
    )
    assert (a.open > 0).all()
    if name == "SPY":
        b = pd.read_csv(
            spy,
            usecols=["timestamp", "open", "close", "volume"],
            parse_dates=["timestamp"],
        ).set_index("timestamp")
        b.index += pd.Timedelta(hours=2)
        b = b.loc["2015":]
    elif name == "QQQ":
        b = (
            db.sql(
                f"select Timestamp::timestamp dt,Open as o,Close as c,Volume as v from '{qqq}' where Timestamp>='2020-01-01' order by dt"
            )
            .df()
            .set_index("dt")
        )
        b.columns = ["open", "close", "volume"]
    else:
        a.to_csv(out / (name + ".csv"), float_format="%.10g")
        continue
    assert b.index.is_unique
    regular = b.between_time("09:30", "15:59")
    a["bars"] = regular.groupby(regular.index.normalize()).size()
    for col, tm, field in [
        ("first", "09:30", "open"),
        ("morning", "09:59", "close"),
        ("next_trade", "10:05", "open"),
        ("late", "15:29", "close"),
        ("last", "15:59", "close"),
        ("size", "10:05", "volume"),
        ("opening_size", "09:30", "volume"),
        ("morning_size", "09:59", "volume"),
        ("late_size", "15:29", "volume"),
        ("last_size", "15:59", "volume"),
    ]:
        c = b.at_time(tm)[field]
        c.index = c.index.normalize()
        a[col] = c
    a.to_csv(out / (name + ".csv"), float_format="%.12g")
    print(
        name, len(b), b.index.min(), b.index.max(), a.bars.describe().round(2).to_dict()
    )
    print(
        "return errors in bps",
        ((a["last"] / a["first"] - a.close / a.open).abs() * 1e4).quantile(
            [0.5, 0.9, 0.95, 0.99, 1.0]
        ),
    )
    print("year counts", a["last"].groupby(a.index.year).count().to_dict())
