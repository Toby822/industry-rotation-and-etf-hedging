"""Replay one long ETF put over five sessions. Default prices and Greeks are synthetic."""
import argparse
import csv
import math
import sys
from datetime import date, datetime, timedelta

from replay_csv import read_rows


def example():
    # First five closes are decisions. Last close settles the position.
    for i, (close, late, delta, gamma, div) in enumerate([
        (100, 100.2, -.50, .04, 0), (101, 101.1, -.49, .04, 0),
        (98, 98.1, -.45, .04, .3), (97, "", -.57, .05, 0),
        (99, 98.7, -.61, .05, 0), (96, "", "", "", 0)
    ]):
        yield dict(date=f"2025-03-{[3,4,5,6,7,10][i]:02d}", close=close,
                   prior_close=99 if i == 0 else [100,101,98,97,99][i-1],
                   late=late, prior_delta=delta, prior_gamma=gamma, dividend=div,
                   put_ask=3.2 if i == 0 else "", put_bid=5.1 if i == 5 else "")


def price(raw, minimum=0):
    x = float(raw)
    if not math.isfinite(x) or x < minimum:
        raise ValueError("Invalid price, Greek or cost")
    return x


def signal_inputs(row, use_gamma):
    """Return adjusted stock move, delta change and unrounded shares before the close."""
    prior, delta = price(row["prior_close"]), price(row["prior_delta"], -1)
    if not prior or delta > 0:
        raise ValueError("Check prior close and put delta")
    move, adjustment = None, 0.0
    if use_gamma and row["late"] != "":
        late = price(row["late"])
        if not late:
            raise ValueError("Intraday price must be positive or blank")
        move = late + price(row["dividend"]) - prior
        adjustment = price(row["prior_gamma"]) * move
    raw = -100 * (delta + adjustment)
    if not math.isfinite(raw):
        raise ValueError("Non-finite hedge signal")
    return move, adjustment, raw


def check_quote_time(row, session):
    """Compare supplied exchange-local times without inferring a trading calendar."""
    def stamp(field):
        value = row.get(field, "")
        try:
            parsed = datetime.strptime(value, "%Y-%m-%dT%H:%M")
        except (ValueError, TypeError) as exc:
            raise ValueError(f"Invalid {field} for {session}, expected YYYY-MM-DDTHH:MM") from exc
        if parsed.date() != session or parsed.isoformat(timespec="minutes") != value:
            raise ValueError(f"Check {field} format and session date for {session}")
        return parsed

    close = stamp("close_at")
    if row["late"] == "":
        if row.get("late_at") != "":
            raise ValueError(f"Leave late_at blank for missing quote on {session}")
    elif close - stamp("late_at") != timedelta(minutes=30):
        raise ValueError(f"late_at must be 30 minutes before close_at for {session}")


def replay(rows, mode="gamma", threshold=5, bps=1, fee=.65):
    rows = list(rows)
    if len(rows) != 6 or mode not in {"lag", "gamma", "band"}:
        raise ValueError("Provide six closes for one contract and a valid mode")
    if not 0 <= threshold <= 100:
        raise ValueError("Threshold must be between 0 and 100 shares")
    bps, fee = price(bps), price(fee)
    timed = any("late_at" in r or "close_at" in r for r in rows)
    dated = any("greeks_date" in r for r in rows)
    shares, cash, last = 0, 0.0, None
    for i, r in enumerate(rows):
        day = date.fromisoformat(r["date"])
        if last and day <= last:
            raise ValueError("Dates must strictly increase")
        if timed and i < 5:
            check_quote_time(r, day)
        if dated and i < 5:
            try:
                observed = date.fromisoformat(r["greeks_date"])
            except (KeyError, ValueError, TypeError) as exc:
                raise ValueError(f"Missing or invalid greeks_date for {day}") from exc
            if observed >= day or (last is not None and observed != last):
                raise ValueError(f"greeks_date must match the prior session for {day}")
        last = day
        close, dividend = price(r["close"]), price(r["dividend"])
        if not close:
            raise ValueError("ETF close must be positive")
        target, source = 0, "exit"
        desired = residual = ""
        if i < 5:
            if i and price(r["prior_close"]) != float(rows[i-1]["close"]):
                raise ValueError("Check prior close and put delta")
            move, _, raw = signal_inputs(r, mode != "lag")
            source = "lag" if mode == "lag" else ("fallback" if move is None else "gamma")
            target = min(100, max(0, round(raw)))
            desired = target
            if mode == "band" and i and abs(target - shares) < threshold:
                target, source = shares, source + " held"
            # Signed stock gap to the rounded and clipped signal, before the band.
            residual = target - desired
        traded = target - shares
        income = shares * dividend
        option = -100 * price(r["put_ask"]) if i == 0 else (
            100 * price(r["put_bid"]) if i == 5 else 0)
        fees = abs(traded) * close * bps / 10000 + (fee if i in (0, 5) else 0)
        cash += income + option - traded * close - fees
        shares = target
        yield dict(mode=mode, date=r["date"], source=source, position=shares,
                   trade=traded, close=close, dividend_income=income, option_flow=option,
                   costs=fees, cash=cash, net_pnl=cash if i == 5 else "",
                   signal_shares=desired, share_gap=residual)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--csv")
    p.add_argument("--threshold", type=int, default=5)
    p.add_argument("--bps", type=float, default=1)
    p.add_argument("--fee", type=float, default=.65)
    args = p.parse_args()
    try:
        if args.csv:
            rows = read_rows(args.csv, next(example()))
        else:
            print("Synthetic one-contract path. Zero financing.", file=sys.stderr)
            rows = list(example())
        out = [line for mode in ("lag", "gamma", "band")
               for line in replay(rows, mode, args.threshold, args.bps, args.fee)]
    except (ValueError, OSError, KeyError, TypeError) as exc:
        p.error(str(exc))
    writer = csv.DictWriter(sys.stdout, fieldnames=list(out[0]))
    writer.writeheader()
    writer.writerows(out)


if __name__ == "__main__":
    main()
