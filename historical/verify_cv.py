"""Recompute the two studies' published numbers. Python 3.10+, standard library only."""

import argparse
import csv
import gzip
import io
import math
from collections import Counter
from datetime import date
from pathlib import Path
from statistics import mean, stdev

HERE = Path(__file__).resolve().parent / "ledgers"
FILES = ("industries", "etfs", "hedges")


def check(test, message):
    if not test:
        raise ValueError(message)


def report(label, actual, published):
    value = format(actual, f".{len(published.partition('.')[2])}f")
    check(value == published, f"{label}: got {actual}, expected {published}")
    print(f"  {label}  {actual:.6f}  (reported {value})")


def calendar(rows, first, last):
    months = [f"{year}-{m:02}" for year in range(first, last + 1) for m in range(1, 13)]
    check([row["entry"][:7] for row in rows] == months, f"Missing or duplicate months from {first}")


def net(rows, strategy):
    # Two-sided traded notional incurs five bps per side before returns accrue.
    for row in rows:
        gross = float(row[strategy + "_gross"])
        turnover = float(row[strategy + "_turn"])
        check(0 <= turnover <= 2 and gross > -1, "Invalid monthly ledger")
        yield (1 - 0.0005 * turnover) * (1 + gross) - 1


def portfolio(industries, etfs):
    check(len(industries) == 876, "Incorrect industry month count")
    for n, slots, start, stop in [(49, 10, 1985, 2025), (30, 6, 1940, 1971)]:
        rows = [r for r in industries if int(r["assets"]) == n]
        calendar(rows, start, stop)
        print(f"{n} industries, {slots} equal positions, {len(rows)} entries in {start} to {stop}")
        check(all(int(r["slots"]) == slots for r in rows), "Incorrect position count")
        for side, published in [("top", ("3.04", "2.26")), ("bottom", ("2.89", "2.08"))]:
            hits = []
            for name in ("classifier", "rank"):
                counts = [int(r[f"{name}_{side}"]) for r in rows]
                check(min(counts) >= 0 and max(counts) <= slots, "Invalid tail hits")
                hits.append(mean(counts))
            if n == 49:
                for model, v, target in zip(("classifier", "rank"), hits, published):
                    report(f"{model} mean {side} hits", v, target)
            else:
                check(len(rows) == 384 and hits[0] > hits[1], f"Earlier {side} comparison failed")
                print(f"  {side} six hits, classifier {hits[0]:.4f}, rank {hits[1]:.4f}")
        if n == 49:
            turnover = []
            for name, expected in [("classifier", "22.6"), ("difference", "18.8")]:
                vol = stdev(net(rows, name)) * math.sqrt(12) * 100
                report(f"{name} annual volatility (%)", vol, expected)
                turnover.append(12 * mean(float(r[name + "_turn"]) for r in rows))
            report("turnover increase (%)", 100 * (turnover[1] / turnover[0] - 1), "82")

    calendar(etfs, 2010, 2025)
    check(all(int(r["assets"]) == 23 for r in etfs), "ETF universe size")
    print(f"23 ETFs, {len(etfs)} entries in 2010 to 2025")
    for name, expected in [("difference", "7.55"), ("equal", "9.27")]:
        growth = math.prod(1 + x for x in net(etfs, name))
        report(f"{name} net CAGR (%)", 100 * (growth ** (12 / len(etfs)) - 1), expected)


def rebalance(row, minimum):
    targets = [int(x) for x in row["positions"].split()]
    check(len(targets) == 5 and 0 <= min(targets) <= max(targets) <= 100, "Share path")
    held, traded = targets[0], 0
    for target in targets[1:]:
        if abs(target - held) >= minimum:
            traded += abs(target - held)
            held = target
    return traded


def rmse(rows, model):
    return math.sqrt(mean(float(r[model + "_bp"]) ** 2 for r in rows))


def validate_paths(hedges):
    previous = {}
    extra = ("update_bp", "forest_bp", "limit_bp", "positions", "fallbacks")
    for row in hedges:
        ticker, origin = row["ticker"], row["origin"]
        check(date.fromisoformat(origin).isoformat() == origin, "Non-canonical signal date")
        check(previous.get(ticker, "") < origin, f"Signal order for {ticker} on {origin}")
        previous[ticker] = origin
        if not row["phase"]:
            check(all(row[k] == "" for k in extra), "Partial afternoon record")
            continue
        check(ticker in ("SPY", "QQQ") and row["phase"] in set("01234"), "Invalid schedule")
        check(row["fallbacks"] in set("012345"), "Invalid fallback count")
        check(all(math.isfinite(float(row[k])) for k in extra[:3]), "Invalid policy outcome")
        rebalance(row, 1)


def hedging(hedges):
    validate_paths(hedges)
    counts = Counter(r["ticker"] for r in hedges)
    check(counts == {"IWM": 1462, "SPY": 1482, "QQQ": 1470}, "Baseline cases")
    check(len({(r["ticker"], r["origin"]) for r in hedges}) == 4414, "Unique hedge cases")
    check(all(math.isfinite(float(r["delta_bp"])) for r in hedges), "Missing baseline error")
    print(f"{len(hedges):,} baseline put hedges, {dict(counts)}")
    for ticker, total, wins, expected_fallbacks in [("SPY", 326, 3, 10), ("QQQ", 987, 5, 35)]:
        rows = [r for r in hedges if r["ticker"] == ticker and r["phase"]]
        check(len(rows) == total, f"{ticker} afternoon case count")
        check({r["phase"] for r in rows} == set("01234"), "Five staggered phases")
        fallback = sum(int(r["fallbacks"]) for r in rows)
        check(fallback == expected_fallbacks, "Incomplete update coverage")
        print(f"{ticker} afternoon subset, {total} paths, {fallback} of {5*total} decisions use lagged delta")
        errors = []
        for phase in range(5):
            sample = [r for r in rows if int(r["phase"]) == phase]
            before, after = rmse(sample, "delta"), rmse(sample, "update")
            errors.append(after < before)
            print(f"  phase {phase}  n={len(sample)}  delta {before:.4f}  update {after:.4f} bps")
        report(f"{ticker} phases with lower RMSE", sum(errors), str(wins))
        if ticker == "QQQ":
            for model, target in [("delta", "51.19"), ("update", "39.90"), ("forest", "41.30")]:
                report(f"QQQ {model} RMSE (bps)", rmse(rows, model), target)
            volume, limited = (sum(rebalance(r, k) for r in rows) for k in (1, 5))
            print(f"  QQQ intermediate shares traded  {volume:,} vs {limited:,}")
            report("rebalancing volume reduction (%)", 100 * (1 - limited / volume), "14")
            report("RMSE increase (bps)", rmse(rows, "limit") - rmse(rows, "update"), "0.06")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rebuild", type=Path, help="Root of a completed historical run")
    parser.add_argument("--write", action="store_true", help="Replace reference ledgers after checks")
    args = parser.parse_args()
    if args.write and not args.rebuild:
        parser.error("--write requires --rebuild")
    paths = {name: HERE / (name + ".csv.gz") for name in FILES}
    if args.rebuild:
        from build_ledgers import build
        data = build(args.rebuild)
    else:
        data = {name: gzip.decompress(path.read_bytes()) for name, path in paths.items()}
    industry, etfs, hedges = [list(csv.DictReader(io.StringIO(data[k].decode()))) for k in FILES]
    portfolio(industry, etfs)
    hedging(hedges)
    if args.write:
        HERE.mkdir(exist_ok=True)
        for name, path in paths.items():
            path.write_bytes(gzip.compress(data[name], compresslevel=9, mtime=0))
    elif args.rebuild:
        for name, path in paths.items():
            check(gzip.decompress(path.read_bytes()) == data[name], f"Rebuild differs in {name}")
        print("Rebuilt ledgers match every published observation.")
    print("All reported comparisons passed.")


if __name__ == "__main__":
    main()
