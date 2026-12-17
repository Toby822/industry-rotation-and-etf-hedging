"""Industry rotation from saved scores. Run without arguments for a synthetic example."""
import argparse
import csv
import math
import sys
from datetime import date
from itertools import groupby


def example():
    """Three synthetic monthly cross-sections with precomputed model scores."""
    for month in range(1, 4):
        for i in range(49):
            yield dict(entry=f"2025-{month:02d}-02", asset=f"Industry-{i+1:02d}",
                       rank_score=(17*i+month*3) % 49 / 48,
                       p_top=(11*i+month*5) % 49 / 100,
                       p_bottom=(7*i+month*2) % 49 / 100,
                       next_return=((13*i+month*9) % 31 - 15) / 100)


def select(signals, slots):
    """Use only information available at formation. Break ties by identifier."""
    if not 1 <= slots <= len(signals):
        raise ValueError("Require at least as many distinct assets as slots")
    rules = {
        "rank": lambda x: x["rank_score"],
        "top": lambda x: x["p_top"],
        "top_minus_bottom": lambda x: x["p_top"] - x["p_bottom"],
    }
    for rule, score in rules.items():
        yield rule, sorted(signals, key=lambda a: (-score(signals[a]), a))[:slots]


def rotation(rows, slots=10, cost_bps=5):
    if not math.isfinite(cost_bps) or not 0 <= cost_bps < 5000:
        raise ValueError("Per-side cost must be in [0, 5000) bps")
    previous, last = {}, None
    for entry, group in groupby(rows, key=lambda r: r["entry"]):
        stamp = date.fromisoformat(entry)
        if last and stamp.strftime("%Y-%m") <= last.strftime("%Y-%m"):
            raise ValueError("Supply one entry per month in ascending order")
        last = stamp
        signals, realised = {}, {}
        for row in group:
            asset = row["asset"].strip()
            if not asset or asset in signals:
                raise ValueError("Expected unique non-empty assets per entry")
            scores = {k: float(row[k]) for k in ("rank_score", "p_top", "p_bottom")}
            if not all(math.isfinite(x) for x in scores.values()) or not all(
                    0 <= scores[k] <= 1 for k in ("p_top", "p_bottom")):
                raise ValueError("Check finite scores and probabilities")
            signals[asset] = scores
            realised[asset] = float(row["next_return"])
            if not math.isfinite(realised[asset]) or realised[asset] < -1:
                raise ValueError("Invalid decimal holding return")
        for rule, picks in select(signals, slots):
            target = {a: 1 / slots for a in picks}
            prior = previous.get(rule, {})
            turnover = math.fsum(abs(target.get(a, 0) - prior.get(a, 0))
                                 for a in target.keys() | prior.keys())
            gross = math.fsum(realised[a] / slots for a in picks)
            if gross <= -1:
                raise ValueError("Portfolio wiped out, no capital for next rebalance")
            previous[rule] = {a: (1 + realised[a]) / slots / (1 + gross) for a in picks}
            yield dict(entry=entry, rule=rule, holdings=picks, turnover=turnover,
                       gross=gross, net=(1 - turnover * cost_bps / 10000) * (1 + gross) - 1)
    if last is None:
        raise ValueError("No monthly scores")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--csv", help="Monthly scores and decimal forward returns")
    parser.add_argument("--slots", type=int, default=10)
    parser.add_argument("--bps", type=float, default=5)
    args = parser.parse_args()
    try:
        if args.csv:
            with open(args.csv, encoding="utf-8-sig", newline="") as f:
                rows = list(csv.DictReader(f))
        else:
            rows = example()
            print("Synthetic scores and returns. No model fitting.", file=sys.stderr)
        results = list(rotation(rows, args.slots, args.bps))
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as exc:
        parser.error(str(exc))
    writer = csv.DictWriter(sys.stdout, fieldnames=list(results[0]))
    writer.writeheader()
    for r in results:
        writer.writerow({**r, "holdings": " | ".join(r["holdings"])})


if __name__ == "__main__":
    main()
