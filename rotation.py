"""Industry rotation from saved scores. Run without arguments for a synthetic example."""
import argparse
import csv
import math
import sys
from datetime import date
from itertools import groupby

from replay_csv import read_rows


class PortfolioWipeout(ValueError):
    """No capital remains for the next rebalance."""


def example():
    """Three synthetic monthly cross-sections with precomputed model scores."""
    for month in range(1, 4):
        for i in range(49):
            yield dict(entry=f"2025-{month:02d}-02", asset=f"Industry-{i+1:02d}",
                       rank_score=(17*i+month*3) % 49 / 48,
                       p_top=(11*i+month*5) % 49 / 100,
                       p_bottom=(7*i+month*2) % 49 / 100,
                       next_return=((13*i+month*9) % 31 - 15) / 100)


def scoring_rules():
    return {
        "rank": lambda x: x["rank_score"],
        "top": lambda x: x["p_top"],
        "top_minus_bottom": lambda x: x["p_top"] - x["p_bottom"],
    }


def select(signals, slots):
    """Use only information available at formation. Break ties by identifier."""
    if not 1 <= slots <= len(signals):
        raise ValueError("Require at least as many distinct assets as slots")
    for rule, score in scoring_rules().items():
        yield rule, sorted(signals, key=lambda a: (-score(signals[a]), a))[:slots]


def cross_sections(rows, *, require_returns):
    last = None
    dated = None
    for entry, group in groupby(rows, key=lambda r: r["entry"]):
        stamp = date.fromisoformat(entry)
        if last and (stamp.year, stamp.month) <= (last.year, last.month):
            raise ValueError("Supply one entry per month in ascending order")
        last = stamp
        signals, realised = {}, {}
        for row in group:
            if dated is None:
                dated = "score_date" in row
            if dated != ("score_date" in row):
                raise ValueError("Supply score_date on every row or omit it throughout")
            if dated:
                try:
                    score_date = date.fromisoformat(row["score_date"])
                except (TypeError, ValueError) as exc:
                    raise ValueError(f"Invalid score_date for entry {entry}") from exc
                if score_date >= stamp:
                    raise ValueError(f"score_date must precede entry {entry}")
            asset = row["asset"].strip()
            if not asset or asset in signals:
                raise ValueError("Expected unique non-empty assets per entry")
            scores = {k: float(row[k]) for k in ("rank_score", "p_top", "p_bottom")}
            if not all(math.isfinite(x) for x in scores.values()) or not all(
                    0 <= scores[k] <= 1 for k in ("p_top", "p_bottom")):
                raise ValueError("Check finite scores and probabilities")
            signals[asset] = scores
            if require_returns:
                realised[asset] = float(row["next_return"])
                if not math.isfinite(realised[asset]) or realised[asset] < -1:
                    raise ValueError("Invalid decimal holding return")
        yield entry, signals, realised
    if last is None:
        raise ValueError("No monthly scores")


def selections_only(rows, slots=10):
    """List equal-weight picks without reading any holding-period outcomes."""
    for entry, signals, _ in cross_sections(rows, require_returns=False):
        for rule, picks in select(signals, slots):
            yield dict(entry=entry, rule=rule, holdings=picks, weight_per_asset=1 / slots)


def rotation(rows, slots=10, cost_bps=5, *, benchmark=False, include_weights=False):
    if not math.isfinite(cost_bps) or not 0 <= cost_bps < 5000:
        raise ValueError("Per-side cost must be in [0, 5000) bps")
    previous = {}
    for entry, signals, realised in cross_sections(rows, require_returns=True):
        selections = list(select(signals, slots))
        if benchmark:
            selections.append(("equal_weight", sorted(signals)))
        for rule, picks in selections:
            count = len(picks)
            target = {a: 1 / count for a in picks}
            prior = previous.get(rule, {})
            turnover = math.fsum(abs(target.get(a, 0) - prior.get(a, 0))
                                 for a in target.keys() | prior.keys())
            opened = math.fsum(target[a] for a in target.keys() - prior.keys())
            closed = math.fsum(prior[a] for a in prior.keys() - target.keys())
            resized = math.fsum(abs(target[a] - prior[a]) for a in target.keys() & prior.keys())
            gross = math.fsum(realised[a] / count for a in picks)
            if gross <= -1:
                raise PortfolioWipeout("Portfolio wiped out, no capital for next rebalance")
            previous[rule] = {a: (1 + realised[a]) / count / (1 + gross) for a in picks}
            result = dict(entry=entry, rule=rule, holdings=picks, turnover=turnover,
                       gross=gross, net=(1 - turnover * cost_bps / 10000) * (1 + gross) - 1,
                       opened=opened, closed=closed, resized=resized)
            if include_weights:
                result["weights"] = [(a, prior.get(a, 0), target.get(a, 0))
                                     for a in sorted(prior.keys() | target.keys())]
            yield result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--csv", help="Monthly scores and decimal forward returns")
    parser.add_argument("--slots", type=int, default=10)
    parser.add_argument("--bps", type=float, default=5)
    parser.add_argument("--benchmark", action="store_true",
                        help="Include a monthly equal-weight portfolio of all supplied assets")
    parser.add_argument("--picks-only", action="store_true",
                        help="Select from saved scores without next_return or performance metrics")
    args = parser.parse_args()
    if args.picks_only and args.benchmark:
        parser.error("--benchmark is available for replays only")
    try:
        if args.csv:
            required = set(next(example()))
            if args.picks_only:
                required.remove("next_return")
            rows = read_rows(args.csv, required)
        else:
            rows = example()
            print("Synthetic scores and returns. No model fitting.", file=sys.stderr)
        if args.picks_only:
            results = list(selections_only(rows, args.slots))
        else:
            results = list(rotation(rows, args.slots, args.bps, benchmark=args.benchmark))
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as exc:
        parser.error(str(exc))
    writer = csv.DictWriter(sys.stdout, fieldnames=list(results[0]))
    writer.writeheader()
    for r in results:
        writer.writerow({**r, "holdings": " | ".join(r["holdings"])})


if __name__ == "__main__":
    main()
