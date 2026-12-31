"""Audit full historical exports and keep only derived, study-level outcomes."""

import csv
import gzip
import io
import math
from collections import defaultdict
from statistics import mean


def require(ok, key):
    if not ok:
        raise ValueError(f"Historical export mismatch for {key}")


def close(a, b, key, tolerance=1e-7):
    require(math.isclose(a, b, abs_tol=tolerance, rel_tol=1e-9), (key, a, b))


def rows(path):
    opener = gzip.open if path.suffix == ".gz" else open
    with opener(path, "rt", newline="", encoding="utf-8") as f:
        yield from csv.DictReader(f)


def encode(records):
    buf = io.StringIO()
    writer = csv.DictWriter(buf, fieldnames=list(records[0]), lineterminator="\n")
    writer.writeheader()
    writer.writerows(records)
    return buf.getvalue().encode()


def rotation(out):
    # Replay the actual selections. Individual constituent returns never leave this step.
    predictions, orders, months = (defaultdict(dict) for _ in range(3))
    for r in rows(out / "tail_predictions.csv.gz"):
        key = (r["panel"], r["entry"])
        require(r["asset"] not in predictions[key], key)
        predictions[key][r["asset"]] = float(r["next_return"])
    for r in rows(out / "tail_orders.csv.gz"):
        if r["model"] in ("forest", "classifier", "difference"):
            key = (r["panel"], r["entry"], r["model"])
            require(r["asset"] not in orders[key], key)
            orders[key][r["asset"]] = r
    for r in rows(out / "tail_months.csv.gz"):
        require(r["signal"] < r["entry"] < r["end"], r["entry"])
        months[r["panel"], r["entry"]][r["model"]] = r

    industries, etfs = [], []
    for (panel, entry), group in sorted(months.items()):
        if panel not in ("30", "49", "ETF"):
            continue
        returns = predictions[panel, entry]
        k = {"30": 6, "49": 10, "ETF": 5}[panel]
        ranked = sorted(returns, key=returns.get)
        record = dict(entry=entry, assets=len(returns))
        if panel != "ETF":
            require(len(returns) == int(panel), (panel, entry))
            record["slots"] = k
        strategies = ("difference", "equal") if panel == "ETF" else ("forest", "classifier", "difference")
        for model in strategies:
            key = (panel, entry, model)
            month = group[model]
            gross, turn = float(month["gross"]), float(month["turnover"])
            close((1 + gross) * (1 - 0.0005 * turn) - 1, float(month["net"]), key)
            if model == "equal":
                close(gross, mean(returns.values()), key)
            else:
                trades = orders[key]
                target = {asset: float(o["target"]) for asset, o in trades.items() if float(o["target"])}
                close(sum(target.values()), 1, key)
                close(sum(abs(float(r["trade"])) for r in trades.values()), turn, key)
                close(sum(w * float(trades[s]["asset_return"]) for s, w in target.items()), gross, key)
                if panel != "ETF":
                    require(len(target) == k and target.keys() <= returns.keys(), key)
                    for w in target.values():
                        close(w, 1 / k, key)
                    close(mean(returns[s] for s in target), gross, key)
                    if model in ("classifier", "forest"):
                        label = "classifier" if model == "classifier" else "rank"
                        for side, names in [("top", ranked[-k:]), ("bottom", ranked[:k])]:
                            hits = len(target.keys() & set(names))
                            close(hits, float(month[side]), key)
                            record[label + "_" + side] = hits
            if model != "forest":
                record[model + "_gross"] = month["gross"]
                record[model + "_turn"] = month["turnover"]
        (etfs if panel == "ETF" else industries).append(record)
    return encode(industries), encode(etfs)


def hedging(root, out):
    # Select one baseline per ticker and signal day, not one row per model or schedule.
    baseline = {}
    for r in rows(root / "base/results/hedge_trades.csv.gz"):
        if r["model"] != "delta":
            continue
        key = r["ticker"], r["origin"]
        require(key not in baseline and r["origin"] < r["entry"] < r["end"], key)
        option = 100 * (float(r["option_exit"]) - float(r["option_entry"]))
        close(option, float(r["option_mid_usd"]) - float(r["spread_usd"]), key)
        pnl = (option + float(r["stock_usd"]) + float(r["dividends_usd"]) + float(r["funding_usd"])
               - float(r["stock_cost_usd"]) - float(r["option_fees_usd"]))
        close(pnl, float(r["net_usd"]), key)
        close(100 * pnl / float(r["stock_entry"]), float(r["net_bp"]), key)
        baseline[key] = r

    bars = {}
    for symbol in ("SPY", "QQQ"):
        for r in rows(root / "data" / (symbol + ".csv")):
            bars[symbol, r["dt"]] = r
    decisions, paths = defaultdict(list), defaultdict(dict)
    for d in rows(out / "available_decisions.csv.gz"):
        key = d["ticker"], d["origin"]
        require(d["dt"] < d["trade_day"] and d["cid"] == baseline[key]["cid"], key)
        delta = float(d["delta"])
        close(round(-100 * delta), int(d["lagged"]), key)
        if int(d["observed"]):
            bar = bars[d["ticker"], d["trade_day"]]
            # 'late' is the close of the 15:29 bar, available at 15:30 Eastern.
            price = float(bar["late"]) * float(bar["open"]) / float(bar["first"])
            close(price, float(d["late_price"]), key)
            delta += float(d["gamma"]) * (price + float(d["ex"]) - float(d["spot"]))
        close(round(100 * min(1, max(0, -delta))), int(d["shares"]), key)
        decisions[key].append(d)
    for r in rows(out / "available_paths.csv.gz"):
        key = r["ticker"], r["origin"]
        require(r["cid"] == baseline[key]["cid"] and r["model"] not in paths[key], key)
        close(100 * float(r["pnl"]) / float(r["underlying"]), float(r["net_bp"]), key)
        paths[key][r["model"]] = r
    require(paths.keys() == decisions.keys(), "afternoon coverage")
    records = []
    for key, case in sorted(baseline.items()):
        record = dict(ticker=key[0], origin=key[1], delta_bp=case["net_bp"], phase="",
                      update_bp="", forest_bp="", limit_bp="", positions="", fallbacks="")
        if key in paths:
            group, leg = paths[key], decisions[key]
            require(len(leg) == 5 and leg[0]["dt"] == key[1], key)
            require([d["trade_day"] for d in leg[:-1]] == [d["dt"] for d in leg[1:]], key)
            record["phase"] = group["delta"]["phase"]
            close(float(case["net_bp"]), float(group["delta"]["net_bp"]), key)
            record["positions"] = " ".join(d["shares"] for d in leg)
            record["fallbacks"] = sum(d["observed"] == "0" for d in leg)
            held = []
            for d in leg:
                shares = int(d["shares"])
                held.append(held[-1] if held and abs(shares - held[-1]) < 5 else shares)
            for model, column in [("delta", "lagged"), ("update", "shares"),
                                  ("limit", None), ("forest", "forest_shares")]:
                q = [int(d[column]) for d in leg] if column else held
                path = group[model]
                require(path["phase"] == record["phase"], key)
                require(q == [int(path[f"close{j}"]) for j in range(1, 6)], key)
                close(sum(abs(x-y) for x, y in zip(q, q[1:])), float(path["rebalance"]), key)
                if model != "delta":
                    record[model + "_bp"] = path["net_bp"]
        records.append(record)
    return encode(records)


def build(root):
    out = root / "results"
    industries, etfs = rotation(out)
    return dict(industries=industries, etfs=etfs, hedges=hedging(root, out))
