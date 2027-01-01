"""Build an offline viewer from the public historical records only."""
import csv
import gzip
import json
from pathlib import Path

from . import verify_cv

ROOT = Path(__file__).resolve().parent


def read(name):
    with gzip.open(verify_cv.HERE / (name + ".csv.gz"), "rt", encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def monthly(rows, first, second):
    return [[r["entry"], *[float(r[key + suffix]) for key in (first, second)
                           for suffix in ("_gross", "_turn")]] for r in rows]


def build():
    industries, etfs, hedges = map(read, verify_cv.FILES)
    verify_cv.portfolio(industries, etfs)
    verify_cv.hedging(hedges)
    data = {n: monthly([r for r in industries if r["assets"] == n], "classifier", "difference")
            for n in ("49", "30")}
    for n in ("49", "30"):
        for month, r in zip(data[n], (r for r in industries if r["assets"] == n), strict=True):
            slots = int(r["slots"])
            hits = [int(r[f"{model}_{side}"]) for model in ("classifier", "rank")
                    for side in ("top", "bottom")]
            verify_cv.check(all(sum(hits[i:i+2]) <= slots for i in (0, 2)), "Overlapping tails")
            month.append([slots, *hits])
    data["23"] = monthly(etfs, "equal", "difference")
    def targets(row):
        verify_cv.rebalance(row, 1)  # Validate all five share counts for both symbols.
        return [int(v) for v in row["positions"].split()]

    data["hedges"] = {}
    for ticker in ("QQQ", "SPY"):
        policies = ["delta_bp", "update_bp", "forest_bp", "limit_bp"]
        data["hedges"][ticker] = [
            [r["origin"], int(r["phase"]), int(r["fallbacks"]), [float(r[k]) for k in policies],
             targets(r)]
            for r in hedges if r["ticker"] == ticker and r["phase"]
        ]
    payload = json.dumps(data, separators=(",", ":"), allow_nan=False).replace("<", r"\u003c")
    page = (ROOT / "dashboard_template.html").read_text(encoding="utf-8")
    script = (ROOT / "dashboard.js").read_text(encoding="utf-8")
    return page.replace("/*SCRIPT*/", script).replace("/*DATA*/", payload)


if __name__ == "__main__":
    (ROOT / "dashboard.html").write_text(build(), encoding="utf-8")

