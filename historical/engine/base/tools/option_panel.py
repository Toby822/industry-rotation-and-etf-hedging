"""Build compact, reproducible put paths from the pinned public Parquet archives.
Optional. Only this extraction step needs duckdb and network access.
"""

from pathlib import Path
import sys, subprocess, json, hashlib, concurrent.futures as cf
import numpy as np
import pandas as pd
import duckdb

BASE = Path(__file__).resolve().parents[1]
INDEX = json.loads((BASE / "docs/option_sources.json").read_text())
REPO = "anahatsingh-ui/options-dataset-hist"
OUT = BASE / "inputs"


def source(f):
    return next(z for z in INDEX["tree"] if z["path"] == f)


def fetch(fname, folder):
    p = folder / fname.split("/")[-1].replace("options_", "opt")

    def ok():
        if not p.exists() or p.stat().st_size != source(fname)["size"]:
            return False
        h = hashlib.sha1(("blob " + str(p.stat().st_size) + "\0").encode())
        with p.open("rb") as handle:
            for block in iter(lambda: handle.read(2**20), b""):
                h.update(block)
        return h.hexdigest() == source(fname)["sha"]

    if not ok():
        for ref in [INDEX["sha"], "main"]:
            url = f"https://raw.githubusercontent.com/{REPO}/{ref}/{fname}"
            if (
                subprocess.run(
                    [
                        "curl",
                        "--max-time",
                        "120",
                        "--retry",
                        "1",
                        "-fsSL",
                        url,
                        "-o",
                        str(p),
                    ]
                ).returncode
                == 0
                and ok()
            ):
                break
    if not ok():
        raise ValueError("Archive mismatch " + fname)
    return p


def build(ticker, folder):
    OUT.mkdir(parents=True, exist_ok=True)
    folder.mkdir(exist_ok=True, parents=True)
    start = 2015 if ticker == "SPY" else 2020
    key = ticker.lower()
    names = [key + "/underlying_prices.parquet"] + [
        f"{key}/options_{y}.parquet" for y in range(start, 2026)
    ]
    with cf.ThreadPoolExecutor(max_workers=3) as pool:
        files = list(pool.map(lambda f: fetch(f, folder), names))
    db = duckdb.connect(config={"threads": 3, "memory_limit": "420MB"})
    db.read_parquet([str(p) for p in files[1:]]).create_view("opts")
    db.read_parquet(str(files[0])).create_view("stk")
    counts = db.sql(
        "select year(date::date) as year,count(*) as quotes,countif(type='put') as puts,count(distinct date) as dates from opts group by 1 order by 1"
    ).df()
    counts.to_csv(OUT / (key + "_counts.csv"), index=False)
    s = db.sql(
        f"select date::date as dt,close as spot,dividend_amount as div_amt,volume as vol,split_coefficient as split from stk where year(date::date)>={start} order by dt"
    ).df()
    assert s.dt.is_unique and (s.split.dropna() == 1).all()
    if ticker != "IWM":
        assert s.split.notna().all() and s.div_amt.notna().all()
    s["k"] = np.arange(len(s))
    s.to_csv(OUT / (key + "_spot.csv"), index=False, float_format="%.10g")
    db.register("s", s)
    db.execute("""create temp table puts as
       select k, dt, spot,contract_id as cid, expiration::date as expiry,strike, bid,ask,bid_size,ask_size,
       delta, gamma, vega, implied_volatility as iv, volume, open_interest as oi, (ask-bid)/nullif((ask+bid)*.5,0) as spread,
       expiry-dt::date as dte
       from opts inner join s on opts.date::date=s.dt
       where type='put' and expiration::date-opts.date::date between 12 and 42""")
    # Rank contracts exclusively on the signal date. Later data can never replace a contract.
    sub = db.sql(
        """with candidates as (
      select k as start_k, cid from puts where dte between 28 and 42 and abs(strike/spot-1)<=0.02
      and bid>0 and ask>bid and spread<=0.15 and bid_size>=1 and ask_size>=1
      and volume>0 and oi>0 and delta between -0.75 and -0.25 and iv between 0.02 and 2.5
      qualify row_number() over(partition by k order by abs(dte-35),abs(strike-spot),spread,cid)=1),
      pos as (select c.*,r.i as age,start_k+r.i as k from candidates c cross join range(7) r(i))
      select p.start_k,p.age,p.cid,m.expiry,m.strike,m.bid,m.ask,m.bid_size,m.ask_size,m.delta,m.gamma,m.vega,m.iv,m.volume,m.oi
      from pos p left join puts m on m.k=p.k and m.cid=p.cid order by start_k,age"""
    ).df()
    assert not sub.duplicated(["start_k", "age"]).any()
    sub.to_csv(
        OUT / (key + "_puts.csv.gz"),
        index=False,
        float_format="%.9g",
        compression={"method": "gzip", "mtime": 0},
    )
    db.close()
    print(
        ticker,
        "Total quotes",
        counts.quotes.sum(),
        "dates",
        len(s),
        "selected",
        len(sub) // 7,
        "missing path rows",
        sub.bid.isna().sum(),
        flush=True,
    )


if __name__ == "__main__":
    for sym in sys.argv[1:] or ["SPY", "QQQ", "IWM"]:
        build(sym, BASE / "raw" / sym)
