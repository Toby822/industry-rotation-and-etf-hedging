"""Build a standalone offline comparison of the two replays."""
import argparse
import csv
import json
from hashlib import sha256
from datetime import date
from io import StringIO
from urllib.parse import quote
from html import escape
from math import fsum, prod
from itertools import combinations, groupby
from statistics import correlation
from pathlib import Path
from tempfile import NamedTemporaryFile

import hedge
import rotation
from replay_csv import read_rows, read_stream


STYLE = """
*{box-sizing:border-box}
body{margin:0;background:#eff3f6;color:#14293d;font:16px/1.55 system-ui,sans-serif}
main{max-width:980px;margin:auto;padding:clamp(12px,4vw,44px)}
header{background:#132a42;color:white;padding:clamp(20px,4vw,40px);border-radius:18px}
small{font-weight:700;letter-spacing:.1em;text-transform:uppercase;color:#007366}
section small{display:block;overflow-wrap:anywhere;text-transform:none;letter-spacing:normal}
header small,header a{color:#91ebcd}
h1,h2{line-height:1.15;letter-spacing:-.03em;margin:.35em 0}
h1{font-size:clamp(30px,5vw,46px)}
nav{display:flex;flex-wrap:wrap;gap:1.3rem}
section{background:white;padding:clamp(14px,3vw,32px);border-radius:18px;margin:20px 0}
p{max-width:75ch;color:#475b70}
header p{color:#d9e8f2}
figure{margin:1.4rem 0}
.inspect{margin-top:14px;padding:12px;background:#edf4f4;border-radius:8px;font-variant-numeric:tabular-nums}
.inspect input{display:block;width:100%;margin:10px 0;accent-color:#007366}
.inspect label{font-weight:650}
.scenario{background:#eef7f5;border-left:4px solid #007366;border-radius:8px;padding:16px;margin:16px 0}
.execution{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,14rem),1fr));gap:12px}
.execution select{display:block;width:100%;margin:8px 0;padding:7px;font:inherit}
.execution input{padding:8px;font:inherit}
.overlaps meter{width:100%;display:block;accent-color:#007366}
.overlaps{margin:12px 0;overflow-wrap:anywhere}
.overlaps div{margin-bottom:10px}
.window-paths{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(205px,100%),1fr));gap:12px;margin:12px 0}
.window-paths figure{margin:0;background:white;border-radius:8px;padding:12px;font-size:.9rem}
.window-paths svg{display:block;width:100%;height:76px;margin:8px 0}
.scenario label{font-weight:650}
.scenario input{width:100%;margin:12px 0;accent-color:#007366}
.scenario output{display:block;margin-bottom:12px;font-variant-numeric:tabular-nums}
.scenario p{margin:0;font-size:.9rem}
.minimum output,.slippage output,.funding output,.picks-preview output{white-space:pre-line;overflow-wrap:anywhere}
.trail td{background:white}
.trail td.picked{background:#00675c;color:white;font-weight:700}
.trail select,.picks-preview select{font:inherit;color:inherit;padding:4px;max-width:100%}
.picks-preview label{display:block;margin-bottom:8px}
.warning{background:#fff4dc;border-left:4px solid #a45405;padding:14px}
figcaption,summary{font-weight:650}
.bar{display:grid;grid-template-columns:9rem 1fr 6rem;gap:10px;align-items:center;
margin:12px 0;font-variant-numeric:tabular-nums}
.track{position:relative;height:18px;background:#edf2f6;border-radius:3px}
.track:after{position:absolute;content:"";left:50%;height:100%;border-left:1px solid #647889}
i{position:absolute;top:2px;height:14px;background:#00796b;border-radius:2px}
.loss{background:#b34023}
b,td,th{text-align:right}
.scroll{overflow:auto;margin:15px 0 24px}
table{border-collapse:collapse;min-width:100%;white-space:nowrap;font-size:.92rem;
font-variant-numeric:tabular-nums}
td,th{padding:9px 12px;border-bottom:1px solid #dae3ec}
th{color:#36506b;background:#f1f5f8}
th button{border:0;background:transparent;padding:4px;color:#006b61;font:inherit;cursor:pointer}
th button::after{content:" ↕"}
th[aria-sort=ascending] button::after{content:" ↑"}
th[aria-sort=descending] button::after{content:" ↓"}
tr>:first-child{text-align:left;position:sticky;left:0;background:#f5f8fa}
td.wrap{white-space:normal;min-width:16rem;overflow-wrap:anywhere;text-align:left}
.filter{display:flex;align-items:center;flex-wrap:wrap;gap:8px;margin:8px 0}
.filter input,.filter button,.filter select,.back{max-width:100%;font:inherit;padding:7px 12px;border:1px solid #8593a0;
border-radius:6px;background:white;color:inherit}
.jump{padding:12px;background:#eff5f7;border-radius:8px}
.back{color:#006b61;cursor:pointer;margin:0 0 16px}
.jump,details{scroll-margin-top:12px}
.filter input,.filter select{flex:1 1 180px;min-width:0}
.filter button:enabled{background:#006b61;color:white;cursor:pointer}
.filter label{white-space:nowrap}
.filter input[type=checkbox]{accent-color:#007366}
.filter output{font-size:.9rem;color:#475b70}
section a{display:inline-block;color:#006b61;margin-bottom:14px}
.positions td:not(:last-child){min-width:7.5rem;text-align:left}
.shares{display:block;height:6px;background:#00796b;border-radius:3px}
.positions td:nth-child(3) .shares{background:#544abe}
.positions td:nth-child(4) .shares{background:#a13918}
.print-note{display:none}
@media print{
  @page{size:landscape;margin:12mm}
  body,header,main,section{margin:0;padding:0;background:white;color:#14293d;font-size:10pt;max-width:none}
  header p,header small{color:inherit}
  h1{font-size:17pt}h2{font-size:14pt}
  h2,h3,summary,figcaption{break-after:avoid}
  figure,tr,.bar{break-inside:avoid}
  section+section{break-before:page}
  nav,a[download],.jump,.back,.scenario,.inspect,.cursor,.filter> :not(output),details:not([open]){display:none}
  .print-note,.filter output{display:block;overflow-wrap:anywhere}
  .filter output::after{content:attr(data-filter)}
  .scroll{overflow:visible}
  table{width:100%;table-layout:fixed;white-space:normal;font-size:8pt}
  tr>:first-child{position:static}
  td,th,td.wrap,.positions td:not(:last-child){min-width:0;padding:4px;overflow-wrap:anywhere}
  th button{padding:0;color:inherit}
  th:not([aria-sort]) button::after{content:none}
  .track,.shares,i{print-color-adjust:exact}
}
summary{cursor:pointer;color:#006b61;padding:8px 0}
details{border-top:1px solid #dae3ec}
@media(max-width:560px){.bar{grid-template-columns:1fr auto;gap:3px}
.track{grid-row:2;grid-column:1/-1}td,th{padding:8px}}
"""


def download(name, label, rows):
    """Embed only calculated summaries with fixed labels, never raw asset names."""
    stream = StringIO(newline="")
    writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
    writer.writeheader()
    writer.writerows(rows)
    data = quote(stream.getvalue(), safe="")
    return (f'<a download="{name}.csv" href="data:text/csv;charset=utf-8,{data}">'
            f'Download {label} CSV</a>')


def table(title, headings, rows, *, sortable=()):
    head = "".join('<th scope="col"' + (' data-numeric' if i in sortable else '')
                   + f'>{escape(h)}</th>' for i, h in enumerate(headings))
    body = []
    for row in rows:
        cells = []
        for value in row:
            if isinstance(value, list):
                cells.append('<td class="wrap">' + escape(", ".join(value)) + '</td>')
            else:
                cells.append(f'<td>{escape(str(value))}</td>')
        body.append("<tr>" + "".join(cells) + "</tr>")
    label = escape(title)
    return (f'<div class="scroll" role="region" aria-label="{label}" tabindex="0">'
            f'<table aria-label="{label}"><thead><tr>{head}</tr></thead>'
            f'<tbody>{"".join(body)}</tbody></table></div>')


def bars(title, values, fmt):
    scale = max(map(abs, values.values())) or 1
    lines = []
    for name, value in values.items():
        width = 50 * abs(value) / scale
        start = 50 - width if value < 0 else 50
        colour = "loss" if value < 0 else "gain"
        lines.append(f'<div class="bar"><span>{escape(name)}</span>'
                     f'<div class="track" aria-hidden="true"><i class="{colour}" '
                     f'style="left:{start:.5f}%;width:{width:.5f}%"></i></div>'
                     f'<b>{value:{fmt}}</b></div>')
    return f'<figure><figcaption>{escape(title)}</figcaption>{"".join(lines)}</figure>'


def portfolio_totals(path):
    gross = prod(1 + r["gross"] for r in path) - 1
    net = prod(1 + r["net"] for r in path) - 1
    return gross, net, fsum(r["turnover"] for r in path)


def wealth_path(path):
    """Value and drawdown after each holding period, starting from 100."""
    wealth = peak = 100.0
    for r in path:
        wealth *= 1 + r["net"]
        peak = max(peak, wealth)
        yield wealth, wealth / peak - 1


def wealth_chart(paths, entries=None, *, drawdown=False, gaps=False):
    if gaps:
        start, fmt, title = 0.0, "+.3f", "Cumulative net gap vs all industries (pp)"
        series = {name: [start, *points] for name, points in paths.items()}
    elif drawdown:
        start, fmt, title = 0.0, ".2%", "Drawdown from each portfolio’s own peak"
        series = {name: [start] + [d for _, d in points] for name, points in paths.items()}
    else:
        start, fmt, title = 100.0, ".2f", "Growth of 100 after costs"
        series = {name: [start] + [w for w, _ in points] for name, points in paths.items()}
    low = min(map(min, series.values()))
    high = max(map(max, series.values()))
    spread = high - low or 1

    def y(value):
        return 145 - (value - low) * 130 / spread

    base = y(start)
    lines = [f'<path d="M 0 {base:.3f} h 640" stroke="#8a9daf"/>']
    inspector = ""
    if entries is not None:
        labels = ["Start"] + ["Entry " + entry for entry in entries]
        if any(len(values) != len(labels) for values in series.values()):
            raise ValueError("Each wealth series must match the entry dates")
        readings = []
        for i, label in enumerate(labels):
            numbers = " · ".join(f"{name} {values[i]:{fmt}}" for name, values in series.items())
            readings.append(f'<option>{escape(label)} · {escape(numbers)}</option>')
        inspector = (f'<div class="inspect" hidden><label>Inspect period · {title} '
                     f'<input type="range" min="0" max="{len(entries)}" value="{len(entries)}"></label>'
                     f'<select hidden>{"".join(readings)}</select><output></output></div>')
        lines.append('<line class="cursor" x1="640" x2="640" y1="0" y2="160" '
                     'stroke="#132a42" stroke-width="2" visibility="hidden"/>')
    keys = []
    for (name, values), colour, dash in zip(series.items(),
            ("#007366", "#a13918", "#544abe", "#30425d"), ("none", "9 4", "3 4", "12 3 2 3")):
        points = " ".join(f"{640*i/(len(values)-1):.3f},{y(v):.3f}" for i,v in enumerate(values))
        lines.append(f'<polyline points="{points}" fill="none" stroke="{colour}" '
                     f'stroke-dasharray="{dash}" stroke-width="3"/>')
        keys.append(f'<span style="color:{colour}"><svg width="34" height="14" aria-hidden="true">'
                    f'<path d="M0 9h30" stroke="{colour}" stroke-width="3" stroke-dasharray="{dash}"/>'
                    f'</svg>{escape(name)} {values[-1]:{fmt}}</span>')
    return (f'<figure><figcaption>{title}</figcaption>'
            f'<p>Range {low:{fmt}} to {high:{fmt}} · horizontal line at {start:{fmt}} · equal steps per period</p>'
            f'<svg viewBox="0 0 640 160" width="100%" role="img" aria-label="{title} by period. '
            f'Rounded values appear in the holdings tables.">{"".join(lines)}</svg>'
            f'<div style="display:flex;flex-wrap:wrap;gap:1rem">{"".join(keys)}</div>{inspector}</figure>')


def fee_scenarios(paths, bps):
    """Reprice the same trades. Fees scale wealth but do not change relative weights."""
    for cost in sorted({0, 5, 10, 25, 50, bps}):
        returns = {
            name: prod((1 + r["gross"]) * (1 - cost * r["turnover"] / 10000)
                       for r in path) - 1
            for name, path in paths.items()
        }
        yield cost, returns


def fee_explorer(paths, bps):
    periods = {name: [[r["gross"], r["turnover"]] for r in path]
               for name, path in paths.items()}
    payload = escape(json.dumps(periods, allow_nan=False, separators=(",", ":")))
    dates = [escape(r["entry"]) for r in next(iter(paths.values()))]
    options = "".join(f"<option>{d}</option>" for d in dates)
    return (f'<div class="scenario fee-preview" data-periods="{payload}" hidden>'
            '<div class="execution">'
            f'<label>First entry<select class="first">{options}</select></label>'
            f'<label>Last entry<select class="last">{options}</select></label></div>'
            '<button class="back earlier" type="button">← Shift one period earlier</button> '
            '<button class="back later" type="button">Shift one period later →</button>'
            '<label>Try a trading cost per side (bps) '
            f'<input type="number" min="0" step="any" value="{bps}"></label>'
            '<output aria-live="polite"></output>'
            '<div class="scroll" role="region" tabindex="0" aria-label="Selected window costs">'
            '<table aria-label="Window costs per 100 invested"><thead><tr><th>Portfolio</th>'
            '<th>Gross ending</th><th>Net ending</th><th>Paid</th><th>Lost growth</th>'
            '<th>Total drag</th><th>Break-even bps</th></tr></thead><tbody></tbody></table></div>'
            '<div class="window-paths"></div>'
            '<p>Net wealth by holding period. All paths share a scale. The dashed line marks the initial 100. '
            'Drawdown dates identify periods by entry. Recovery means the first subsequent period end '
            'back at or above the peak.</p>'
            '<div class="lost-edge" hidden>'
            '<h4>When did costs erase an advantage?</h4>'
            '<p class="edge-count" role="status"></p>'
            '<div class="scroll" role="region" tabindex="0" aria-label="Lost advantages">'
            '<table aria-label="Period leads erased by trading costs"><thead><tr>'
            '<th>Entry</th><th>Portfolio</th><th>Gross lead (pp)</th><th>Net gap (pp)</th>'
            '<th>Turnover</th><th>All industries turnover</th></tr></thead>'
            '<tbody class="edge-rows"></tbody></table></div>'
            '<p>Each row compares a single holding period against all industries at the same fee. '
            'Turnover is traded value divided by opening wealth. Both sides start the window in cash.</p></div>'
            '<p>Break-even is the per-side rate that leaves 100 at the end. Rates are rounded. '
            'This uses the selected returns retrospectively and ignores financing.</p>'
            '<p>Per 100 invested. Lost growth can be negative when the money spent on fees would have lost value.</p>'
            '<button type="button" class="back restore-window">Restore dates and cost</button>'
            '<button type="button" class="back save-window">Save window ledger (JSON)</button>'
            '<p>Preview only. Each window starts in cash, pays for the first purchase and includes the full last period. '
            'Gaps are percentage points against all industries at the same rate. '
            'Other tables and charts keep the original dates and cost.</p></div>')


def fee_table(paths, bps):
    strategies = [name for name in paths if name != "All industries"]
    rows, export = [], []
    for cost, returns in fee_scenarios(paths, bps):
        base = returns["All industries"]
        for name, net in returns.items():
            export.append(dict(bps_per_side=cost, rule=name, net_return=net,
                               excess_return=net-base, selected=int(cost == bps)))
        label = f"{cost:g}" + (" (selected)" if cost == bps else "")
        rows.append([label, f"{base:.3%}",
                     *[f"{100*(returns[name]-base):+.3f}" for name in strategies]])
    return ("<details><summary>Trading cost sensitivity</summary>"
            "<p>The benchmark column shows net return. Strategy columns show the net gap "
            "against that benchmark in percentage points at each fee. Holdings stay fixed.</p>"
            + table("Fee scenarios", ["Bps per side", "All industries", *strategies], rows)
            + download("fee-scenarios", "fee scenarios", export)
            + "</details>")


def overlap_rows(paths):
    """Count shared positions, excluding the full-universe benchmark."""
    for rank, top, spread in zip(paths["Rank"], paths["Top probability"],
                                 paths["Top − bottom"], strict=True):
        if not rank["entry"] == top["entry"] == spread["entry"]:
            raise ValueError("Cannot compare selections from different dates")
        a, b, c = (set(r["holdings"]) for r in (rank, top, spread))
        yield [rank["entry"], len(a | b | c), len(a & b), len(a & c), len(b & c),
               len(a & b & c), sorted(a & b & c) or "—"]


def overlap_panel(paths):
    return ("<details><summary>Which industries do the rules share?</summary>"
            "<p>Counts compare holdings on the same entry date. Spread means top minus bottom. "
            "Distinct counts each selected industry once across all three rules. "
            "The all-industry benchmark is excluded.</p>"
            + table("Selection overlap", ["Entry", "Distinct", "Rank ∩ top", "Rank ∩ spread",
                                          "Top ∩ spread", "All three", "Shared industries"],
                    overlap_rows(paths))
            + "</details>")


def paired_results(paths):
    rules = [name for name in paths if name != "All industries"]
    for left, right in combinations(rules, 2):
        groups = {"Same": [], "Different": []}
        for a, b in zip(paths[left], paths[right], strict=True):
            if a["entry"] != b["entry"]:
                raise ValueError("Paired rules need aligned entries")
            key = "Same" if set(a["holdings"]) == set(b["holdings"]) else "Different"
            groups[key].append((a["gross"] - b["gross"], a["net"] - b["net"]))
        for label, pairs in groups.items():
            if not pairs:
                continue
            count = len(pairs)
            gross = fsum(g for g, _ in pairs) / count
            net = fsum(n for _, n in pairs) / count
            wins = sum(n > 1e-12 for _, n in pairs)
            losses = sum(n < -1e-12 for _, n in pairs)
            yield left, right, label, count, wins, count - wins - losses, losses, gross, net - gross, net


def paired_panel(paths):
    return ("<details><summary>Rule comparisons by selection agreement</summary>"
            "<p>Compare the left rule with the right on matching entries. The same holdings "
            "can incur different costs when previous positions differ. Wins and losses use net "
            "returns with ties within 1e-12. Mean gaps in percentage points are arithmetic. "
            "The fee effect includes the return forgone on costs paid before the period.</p>"
            + table("Paired rule outcomes", ["Left", "Right", "Holdings", "Periods", "Wins",
                    "Ties", "Losses", "Mean gross gap", "Fee effect", "Mean net gap"],
                    ([*row[:7], *[f"{v * 100:+.5f}" for v in row[7:]]]
                     for row in paired_results(paths)), sortable=range(3, 10))
            + "</details>")


def turnover_panel(paths):
    rows = []
    for name, path in paths.items():
        for r in path:
            rows.append([r["entry"], name, *[f"{r[k]:.2%}"
                         for k in ("opened", "closed", "resized", "turnover")]])
    rows.sort(key=lambda row: date.fromisoformat(row[0]))
    return ("<details><summary>Where did turnover come from?</summary>"
            "<p>Weights traded as a percentage of portfolio value. New holdings include initial funding. "
            "Sales use drifted weights. Resizing covers trades in names held across both entries.</p>"
            + table("Turnover by source", ["Entry", "Rule", "New", "Sold out", "Resized", "Total"], rows)
            + "</details>")


def monthly_gaps(paths):
    base = paths["All industries"]
    for name, path in paths.items():
        if name == "All industries":
            continue
        for rule, benchmark in zip(path, base, strict=True):
            if rule["entry"] != benchmark["entry"]:
                raise ValueError("Benchmark entry dates do not match")
            yield dict(entry=rule["entry"], rule=name, net_return=rule["net"],
                       benchmark_return=benchmark["net"], gap=rule["net"] - benchmark["net"])


def monthly_panel(paths):
    data = sorted(monthly_gaps(paths), key=lambda r: date.fromisoformat(r["entry"]))
    names = [name for name in paths if name != "All industries"]
    by_date = {}
    for row in data:
        by_date.setdefault(row["entry"], {})[row["rule"]] = row["gap"]
    rows = [[day, *[f"{100 * values[n]:+.3f}" for n in names]] for day, values in by_date.items()]
    rows.append(["Periods ahead", *[sum(v[n] > 1e-12 for v in by_date.values()) for n in names]])
    return ("<details><summary>Monthly performance against all industries</summary>"
            "<p>Net return minus benchmark return in percentage points by entry date. "
            "Periods ahead exclude ties within 1e-12 in decimal returns. "
            "Monthly gaps do not add up to the compounded difference.</p>"
            + table("Monthly net gaps", ["Entry", *names], rows)
            + download("monthly-gaps", "monthly gaps", data)
            + "</details>")


def longest_deficit(gaps):
    """Return the first longest sequence of negative cumulative gaps."""
    first, length, current = None, 0, 0
    for i, gap in enumerate(gaps):
        current = current + 1 if gap < -1e-10 else 0
        if current > length:
            first, length = i + 1 - current, current
    return first, length


def deficit_panel(curves, entries):
    reference = curves["All industries"]
    gaps, rows = {}, []
    for name, curve in curves.items():
        if name == "All industries":
            continue
        values = [w - b for (w, _), (b, _) in zip(curve, reference, strict=True)]
        gaps[name] = values
        first, length = longest_deficit(values)
        if length:
            end = first + length
            rows.append([name, length, entries[first], entries[end - 1],
                         entries[end] if end < len(entries) else "Still behind",
                         f"{min(values[first:end]):+.3f}"])
        else:
            rows.append([name, 0, "—", "—", "—", "—"])
    return ("<details><summary>Time spent behind all industries</summary>"
            "<p>Each point subtracts benchmark wealth from strategy wealth, both starting at 100. "
            "The table shows the first longest run below the benchmark across observed period ends. "
            "A tie within 1e-10 percentage points ends a run. Dates identify entries, including "
            "the first period back at or above the benchmark. Missing months are not filled.</p>"
            + wealth_chart(gaps, entries, gaps=True)
            + table("Longest cumulative deficits", ["Rule", "Periods behind", "First", "Last",
                    "Caught up", "Worst in run (pp)"], rows, sortable=(1, 5))
            + "</details>")


def omitted_growth(path):
    """Compound all but one observation in linear time, without dividing by wealth."""
    suffix = [1.0] * (len(path) + 1)
    for i in reversed(range(len(path))):
        suffix[i] = (1 + path[i]["net"]) * suffix[i + 1]
    prefix = 1.0
    for i, row in enumerate(path):
        yield prefix * suffix[i + 1]
        prefix *= 1 + row["net"]


def omission_panel(paths):
    base = paths["All industries"]
    if len(base) < 2:
        return ""
    reference = list(omitted_growth(base))
    full = prod(1 + row["net"] for row in base)
    rows, worst = [], {}
    for name, path in paths.items():
        if name == "All industries":
            continue
        if [r["entry"] for r in path] != [r["entry"] for r in base]:
            raise ValueError("Omission comparisons require aligned entries")
        gap = prod(1 + row["net"] for row in path) - full
        gaps = [a - b for a, b in zip(omitted_growth(path), reference, strict=True)]
        weakest = min(range(len(gaps)), key=gaps.__getitem__)
        worst[f'{name} · omit {path[weakest]["entry"]}'] = gaps[weakest]
        for row, remaining in zip(path, gaps, strict=True):
            rows.append([name, row["entry"], f"{gap * 100:+.4f}", f"{remaining * 100:+.4f}",
                         f"{(remaining - gap) * 100:+.4f}"])
    return ("<details><summary>Dependence on a single holding period</summary>"
            "<p>Drop the same net period from the strategy and all industries, then compound "
            "the remaining returns. Other trades and fees stay fixed. This tests sensitivity "
            "without simulating a new trading path. The chart shows each rule’s lowest remaining "
            "gap and the first omitted entry producing it.</p>"
            + bars("Weakest remaining gap vs all industries", worst, "+.3%")
            + table("Single period omissions", ["Rule", "Omitted entry", "Full gap (pp)",
                    "Remaining gap (pp)", "Change (pp)"], rows, sortable=(2, 3, 4))
            + "</details>")


def market_groups(paths):
    """Classify realised periods independently of the trading fee."""
    benchmark = paths["All industries"]
    for name, path in paths.items():
        if name == "All industries":
            continue
        groups = {"Down": [], "Flat": [], "Up": []}
        for row, base in zip(path, benchmark, strict=True):
            if row["entry"] != base["entry"]:
                raise ValueError("Benchmark entry dates do not match")
            move = base["gross"]
            label = "Down" if move < 0 else "Up" if move > 0 else "Flat"
            groups[label].append((row["net"], base["net"]))
        for label, values in groups.items():
            if values:
                n = len(values)
                net = fsum(x for x, _ in values) / n
                base = fsum(y for _, y in values) / n
                yield name, label, n, sum(x - y > 1e-12 for x, y in values), net, base, net - base


def market_panel(paths):
    groups = list(market_groups(paths))
    return ("<details><summary>Did the rules hold up in falling markets?</summary>"
            "<p>Up, flat and down refer to the gross return of all supplied industries. "
            "Only observed groups appear. Returns are arithmetic means after costs. "
            "Ahead counts net gaps above 1e-12 in decimal returns. A positive gap can still "
            "mean a loss. Market direction is known only after the period.</p>"
            + bars("Mean net gap by market direction (pp)",
                   {name + " · " + label: 100 * gap for name, label, *_, gap in groups}, "+.3f")
            + table("Results by market direction",
                    ["Rule", "Market", "Periods", "Ahead", "Mean net", "Mean benchmark", "Gap (pp)"],
                    ([name, label, n, ahead, f"{net:.3%}", f"{base:.3%}", f"{100*gap:+.3f}"]
                     for name, label, n, ahead, net, base, gap in groups), sortable=range(2, 7))
            + "</details>")


def worst_drawdown(curve):
    """Indices refer to period ends, with index zero reserved for initial capital."""
    wealth = [100.0] + [w for w, _ in curve]
    trough = min(range(1, len(wealth)), key=lambda i: curve[i-1][1])
    if curve[trough-1][1] >= 0:
        return None
    peak = max(range(trough), key=lambda i: (wealth[i], i))
    recovery = next((i for i in range(trough+1, len(wealth))
                     if wealth[i] >= wealth[peak]), None)
    return peak, trough, recovery


def recovery_panel(paths, curves):
    rows = []
    for name, curve in curves.items():
        episode = worst_drawdown(curve)
        if episode is None:
            rows.append([name, "No decline", "—", "—", "—"])
            continue
        labels = ["Start"] + [r["entry"] for r in paths[name]]
        peak, trough, recovery = episode
        rows.append([name, labels[peak], labels[trough],
                     labels[recovery] if recovery else "Unrecovered",
                     recovery - trough if recovery else "—"])
    entries = [r["entry"] for r in paths["All industries"]]
    export = [dict(entry=entry, rule=name, net_wealth=wealth, drawdown=decline)
              for name, curve in curves.items()
              for entry, (wealth, decline) in zip(entries, curve, strict=True)]
    return ("<details><summary>Recovery from the largest drawdown</summary>"
            "<p>Dates label the entry for each period, with wealth measured at its end. "
            "Recovery means the first return to the previous peak. Unrecovered means the sample "
            "ended first. Durations count observed periods from the trough.</p>"
            + wealth_chart(curves, entries, drawdown=True)
            + download("wealth-paths", "wealth and drawdown", export)
            + table("Drawdown recovery", ["Rule", "Peak", "Trough", "Recovery", "Periods to recover"], rows)
            + "</details>")


def coverage_panel(benchmark):
    dates = [date.fromisoformat(r["entry"]) for r in benchmark]
    counts = [len(r["holdings"]) for r in benchmark]
    gaps = []
    for previous, current in zip(dates, dates[1:]):
        missing = 12 * (current.year - previous.year) + current.month - previous.month - 1
        if missing > 0:
            gaps.append([previous.isoformat(), current.isoformat(), missing])
    overview = (f"<p><strong>Entry coverage</strong> · {dates[0]} to {dates[-1]} · "
                f"{min(counts)} to {max(counts)} industries per entry</p>")
    if not gaps:
        return overview
    return (overview + f'<aside class="warning"><strong>Missing entry months · {sum(g[2] for g in gaps)}</strong>'
            "<p>Returns compound only the supplied periods. No returns are filled in. "
            "The next trade uses the last observed drifted weights. Check the holding intervals "
            "before treating the chart as a continuous monthly series.</p>"
            + table("Gaps between entries", ["Previous entry", "Next entry", "Missing months"], gaps)
            + "</aside>")


def active_contributions(returns, holdings):
    """Per-industry contribution to this period’s gross gap to equal weight."""
    selected = set(holdings)
    benchmark = 1 / len(returns)
    return {asset: ((1 / len(selected) if asset in selected else 0) - benchmark) * ret
            for asset, ret in returns.items()}


def attribution_by_industry(paths, rows):
    realised = {}
    for row in rows:
        realised.setdefault(row["entry"], {})[row["asset"].strip()] = float(row["next_return"])
    data = []
    for name, path in paths.items():
        if name == "All industries":
            continue
        for r, base in zip(path, paths["All industries"], strict=True):
            effects = active_contributions(realised[r["entry"]], r["holdings"])
            gross = fsum(effects.values())
            net = r["net"] - base["net"]
            high = min(effects, key=lambda a: (-effects[a], a))
            low = min(effects, key=lambda a: (effects[a], a))

            def label(asset):
                if asset is None:
                    return "—"
                status = "held" if asset in r["holdings"] else "omitted"
                return f"{asset} ({status}) {100*effects[asset]:+.3f}"
            data.append([r["entry"], name, label(high if high and effects[high] > 0 else None),
                         label(low if low and effects[low] < 0 else None),
                         f"{100*gross:+.3f}", f"{100*(net-gross):+.3f}", f"{100*net:+.3f}"])
    return ("<details><summary>Which industries drove the gap?</summary>"
            "<p>Each industry contributes its weight difference from equal weight times its return. "
            "Omitting a falling industry can help. Only the largest positive and negative effects "
            "are named. Gross includes all industries. The cost effect reconciles gross to net. "
            "All figures are percentage points per period.</p>"
            + table("Active return drivers", ["Entry", "Rule", "Largest gain", "Largest drag",
                                              "Gross gap", "Cost effect", "Net gap"], data, sortable=range(4, 7))
            + "</details>")


def breadth_panel(rows, slots, bps, names, paths):
    limit = min(len(r["holdings"]) for r in paths["All industries"])
    data = []
    for size in sorted({1, 5, 10, 20, slots, limit}):
        if size > limit:
            continue
        label = str(size) + (" (selected)" if size == slots else "")
        if size == slots:
            scenarios = paths
        else:
            scenarios = {n: [] for n in paths if n != "All industries"}
            try:
                for row in rotation.rotation(rows, size, bps):
                    scenarios[names[row["rule"]]].append(row)
            except rotation.PortfolioWipeout:
                data.append([label, "Wipeout in at least one rule", "—", "—", "—"])
                continue
        for name, path in scenarios.items():
            if name == "All industries":
                continue
            _, net, turnover = portfolio_totals(path)
            worst = min(dd for _, dd in wealth_path(path))
            data.append([label, name, f"{net:+.3%}", f"{turnover:.3f}×", f"{worst:.2%}"])
    return ("<details><summary>Portfolio size sensitivity</summary>"
            "<p>Each fixed position count uses the same scores, dates and per-side fees. "
            "The smallest monthly universe limits the range. Comparing these paths after the "
            "fact cannot select a future optimum.</p>"
            + table("Position count comparison", ["Positions", "Rule", "Net", "Turnover", "Max drawdown"], data, sortable=range(2, 5))
            + "</details>")


def midranks(values):
    """Average the one-based ranks of ties, preserving input order."""
    ranks = [0.0] * len(values)
    start = 1
    for _, tied in groupby(sorted(range(len(values)), key=values.__getitem__), key=values.__getitem__):
        indices = list(tied)
        for i in indices:
            ranks[i] = start + (len(indices) - 1) / 2
        start += len(indices)
    return ranks


def rank_ic(scores, returns):
    if len(set(scores)) < 2 or len(set(returns)) < 2:
        return None
    return correlation(midranks(scores), midranks(returns))


def ranking_panel(rows, names):
    rules = rotation.scoring_rules()
    data = []
    for entry, group in groupby(rows, key=lambda r: r["entry"]):
        records = list(group)
        signals = [{k: float(r[k]) for k in ("rank_score", "p_top", "p_bottom")} for r in records]
        returns = [float(r["next_return"]) for r in records]
        values = [rank_ic([score(x) for x in signals], returns) for score in rules.values()]
        data.append([entry, len(records), *["—" if v is None else f"{v:+.3f}" for v in values]])
    return ("<details><summary>How well did the scores rank returns?</summary>"
            "<p>Spearman rank correlation across all industries at each entry. "
            "Positive values mean higher scores tended to precede higher gross returns. "
            "Ties receive average ranks. A dash means insufficient variation.</p>"
            + table("Rank information coefficient", ["Entry", "Industries", *[names[k] for k in rules]], data, sortable=range(1, 5))
            + "</details>")


def membership_changes(path, benchmark):
    previous = set()
    for r, universe in zip(path, benchmark, strict=True):
        if r["entry"] != universe["entry"]:
            raise ValueError("Universe date mismatch")
        current = set(r["holdings"])
        available = set(universe["holdings"])
        dropped = previous - current
        yield (r["entry"], sorted(current - previous), sorted(previous & current),
               sorted(dropped & available), sorted(dropped - available))
        previous = current


def membership_panel(paths):
    universe = paths["All industries"]
    records = []
    for name, path in paths.items():
        if name == "All industries":
            continue
        for entry, added, kept, dropped, absent in membership_changes(path, universe):
            records.append([entry, name, len(kept), added or "—", dropped or "—", absent or "—"])
    records.sort(key=lambda r: date.fromisoformat(r[0]))
    return ("<details><summary>Which holdings changed?</summary>"
            "<p>Each comparison uses the preceding observed entry. The first selection is all new. "
            "Dropped names remain in the supplied universe. Missing names have no row at this entry. "
            "These are membership changes, so trades to resize retained positions are excluded.</p>"
            + table("Holdings changes", ["Entry", "Rule", "Kept", "Added", "Dropped", "Missing"], records)
            + "</details>")


def selection_boundary(signals, size, score):
    ranked = sorted(signals, key=lambda asset: (-score(signals[asset]), asset))
    last = ranked[size-1]
    if size == len(ranked):
        return last, None, None, 0
    first = ranked[size]
    gap = score(signals[last]) - score(signals[first])
    tied = sum(score(x) == score(signals[last]) for x in signals.values()) if gap == 0 else 0
    return last, first, gap, tied


def tie_ranges(rows, slots):
    """Post-trade gross bounds over exact ties that straddle the last slot."""
    for entry, signals, returns in rotation.cross_sections(rows, require_returns=True):
        for key, picks in rotation.select(signals, slots):
            score = rotation.scoring_rules()[key]
            cutoff = score(signals[picks[-1]])
            tied = sorted(returns[a] for a in signals if score(signals[a]) == cutoff)
            fixed = [returns[a] for a in picks if score(signals[a]) > cutoff]
            free = slots - len(fixed)
            if free == len(tied):
                continue
            low = fsum(r / slots for r in fixed + tied[:free])
            actual = fsum(returns[a] / slots for a in picks)
            high = fsum(r / slots for r in fixed + tied[-free:])
            yield entry, RULE_NAMES[key], len(tied), free, low, actual, high


def tie_panel(rows, slots):
    ranges = list(tie_ranges(rows, slots))
    if not ranges:
        return ""
    return ("<details><summary>How much did the tie-break matter?</summary>"
            "<p>Only exact ties crossing the selection boundary appear. Keep higher scores fixed "
            "and fill the remaining slots with the worst or best realised returns among tied names. "
            "These one-period gross bounds use hindsight and ignore turnover. The replay still "
            "selects alphabetically without looking at returns.</p>"
            + table("Tie sensitivity", ["Entry", "Rule", "Tied", "Slots in tie", "Low",
                                        "Actual", "High", "Span (pp)"],
                    ([day, rule, n, k, f"{low:.3%}", f"{actual:.3%}", f"{high:.3%}",
                      f"{100*(high-low):.3f}"] for day, rule, n, k, low, actual, high in ranges),
                    sortable=range(2, 8)) + "</details>")


def boundary_panel(rows, slots, names):
    data = []
    for entry, signals, _ in rotation.cross_sections(rows, require_returns=False):
        for key, score in rotation.scoring_rules().items():
            last, first, gap, tied = selection_boundary(signals, slots, score)
            data.append([entry, names[key], [last], [first] if first else "—",
                         f"{gap:.5g}" if gap is not None else "—", tied])
    return ("<details><summary>How close was the selection cut-off?</summary>"
            "<p>Compare the last selected industry with the first excluded one. "
            "The gap is in each rule’s own score units. Ties counts all industries sharing "
            "a score across the boundary. Alphabetical order decides exact ties. "
            "A dash means every industry was selected.</p>"
            + table("Selection boundary", ["Entry", "Rule", "Last in", "First out", "Gap", "Ties"], data, sortable=(4, 5))
            + "</details>")


RULE_NAMES = {"rank": "Rank", "top": "Top probability", "top_minus_bottom": "Top − bottom"}


def industry_ranks(rows, slots):
    """One record per candidate, in entry and identifier order."""
    for entry, signals, _ in rotation.cross_sections(rows, require_returns=False):
        positions = {}
        for key, ordered in rotation.select(signals, len(signals)):
            positions[key] = {asset: i for i, asset in enumerate(ordered, 1)}
        for asset in sorted(signals):
            ranks = [positions[key][asset] for key in RULE_NAMES]
            yield entry, asset, ranks, sum(rank <= slots for rank in ranks)


def rank_changes(rows, slots):
    """Report crossings and universe changes between successive observed entries."""
    previous, prior_date = {}, None
    for entry, group in groupby(industry_ranks(rows, slots), key=lambda r: r[0]):
        current = {asset: ranks for _, asset, ranks, _ in group}
        if prior_date is not None:
            for asset in sorted(previous.keys() | current.keys()):
                for i, name in enumerate(RULE_NAMES.values()):
                    old = previous[asset][i] if asset in previous else None
                    new = current[asset][i] if asset in current else None
                    was_in = old is not None and old <= slots
                    now_in = new is not None and new <= slots
                    if was_in == now_in:
                        continue
                    if old is None:
                        action = "New to universe"
                    elif new is None:
                        action = "Missing from universe"
                    else:
                        action = "Entered" if now_in else "Dropped"
                    yield prior_date, entry, name, asset, action, old, new
        previous, prior_date = current, entry


def changes_panel(rows, slots):
    changes = list(rank_changes(rows, slots))
    if not changes:
        return "<p>No changes in selected names between supplied entries.</p>" if len({r["entry"] for r in rows}) > 1 else ""
    return ("<details><summary>Which industries crossed the selection boundary?</summary>"
            "<p>Compare consecutive supplied entries, even across gaps. Rank 1 is best. "
            "A dash means the industry was absent from that entry. Only changes to selected "
            "names appear. Ranks reflect identifier tie-breaking.</p>"
            + table("Rank changes", ["From", "To", "Rule", "Industry", "Change", "Prior rank", "New rank"],
                    ([start, end, name, [asset], change, old or "—", new or "—"]
                     for start, end, name, asset, change, old, new in changes), sortable=(5, 6))
            + "</details>")


def ranks_panel(rows, slots):
    return ("<details><summary>Where did each industry rank?</summary>"
            f"<p>Search the full candidate list, including excluded industries. Position 1 is best. "
            f"Each rule selects positions 1 to {slots}. The final column counts how many rules "
            "selected the industry. Identifiers decide ties in ascending order.</p>"
            + table("Industry ranks", ["Entry", "Industry", *RULE_NAMES.values(), "Rules selecting"],
                    ([entry, [asset], *ranks, count] for entry, asset, ranks, count in industry_ranks(rows, slots)),
                    sortable=range(2, 6)) + "</details>")


def picks_explorer(rows, slots):
    options = []
    for entry, signals, _ in rotation.cross_sections(rows, require_returns=False):
        if not options:
            first_size = len(signals)
        ranked = {RULE_NAMES[key]: assets for key, assets in rotation.select(signals, len(signals))}
        ties = {}
        for key, score in rotation.scoring_rules().items():
            name = RULE_NAMES[key]
            values = [score(signals[asset]) for asset in ranked[name]]
            start = 0
            spans = []
            for end in range(1, len(values) + 1):
                if end == len(values) or values[end] != values[start]:
                    if end - start > 1:
                        spans.append((start, end))
                    start = end
            ties[name] = spans
        options.append(f'<option data-ranked="{escape(json.dumps(ranked))}" '
                       f'data-ties="{escape(json.dumps(ties))}">{escape(entry)}</option>')
    return ('<div class="scenario picks-preview" hidden>'
            f'<label>Explore entry <select>{"".join(options)}</select></label>'
            f'<label> Positions per rule <input type="range" min="1" value="{slots}" '
            f'max="{first_size}"></label>'
            '<output aria-live="polite"></output>'
            '<details><summary>Compare pairs of rules</summary><div class="overlaps"></div></details>'
            '<button type="button" class="back">Restore report size</button>'
            '<button type="button" class="back save-picks">Save preview (JSON)</button>'
            '<p>Preview only. The JSON uses the chosen entry and size. Report tables stay unchanged.</p></div>')


def rank_trail(rows, slots):
    dates, tracks = {}, {}
    for entry, asset, ranks, _ in industry_ranks(rows, slots):
        index = dates.setdefault(entry, len(dates))
        tracks.setdefault(asset, {})[index] = ranks
    options = "".join(f'<option data-ranks="{escape(json.dumps(tracks[a]))}">{escape(a)}</option>'
                      for a in sorted(tracks))
    headings = "".join(f'<th scope="col">{escape(name)}</th>' for name in RULE_NAMES.values())
    return (f'<div class="scenario trail" data-dates="{escape(json.dumps(list(dates)))}" '
            f'data-slots="{slots}" hidden><label>Follow an industry <select>{options}</select></label>'
            f'<p>Ranks 1 to {slots} qualify at the original report size. A dash means unavailable.</p>'
            '<div class="scroll" role="region" tabindex="0" aria-label="Industry rank history">'
            '<table aria-label="Ranks by entry"><thead><tr><th scope="col">Entry</th>'
            f'{headings}</tr></thead><tbody></tbody></table></div></div>')


def selection_history(rows, slots):
    """Count eligible entries separately from streaks of calendar months."""
    eligible, held = {}, {}
    for entry, signals, _ in rotation.cross_sections(rows, require_returns=False):
        day = date.fromisoformat(entry)
        month = day.year * 12 + day.month
        for asset in signals:
            eligible[asset] = eligible.get(asset, 0) + 1
        for key, assets in rotation.select(signals, slots):
            for asset in assets:
                count, last, run, longest, _ = held.get((asset, key), (0, None, 0, 0, None))
                run = run + 1 if last == month - 1 else 1
                held[asset, key] = count + 1, month, run, max(run, longest), entry
    for asset in sorted(eligible):
        for key, rule in RULE_NAMES.items():
            count, last, run, longest, entry = held.get((asset, key), (0, None, 0, 0, None))
            yield asset, rule, eligible[asset], count, longest, run if last == month else 0, entry


def history_panel(rows, slots):
    data = [([asset], rule, n, count, f"{count / n:.1%}", longest, current, last or "—")
            for asset, rule, n, count, longest, current, last in selection_history(rows, slots)]
    return ("<details><summary>Which industries keep getting selected?</summary>"
            "<p>Share uses only entries where the industry was available. Runs count consecutive "
            "calendar months and break on missing months. Current ends at the last report entry. "
            "A dash means never selected in this window.</p>"
            + table("Selection history", ["Industry", "Rule", "Available", "Selected", "Share",
                                          "Longest run", "Current run", "Last selected"],
                    data, sortable=range(2, 7)) + "</details>")


def picks_panel(rows, slots):
    data = [[r["entry"], RULE_NAMES[r["rule"]], f'{r["weight_per_asset"]:.3%}', r["holdings"]]
            for r in rotation.selections_only(rows, slots)]
    timing = ("All supplied score dates precede entry." if "score_date" in rows[0]
              else "Score dates unavailable. Check signal timing before use.")
    return (f"<p>{timing} These are equal-weight targets in score order. "
            "No holding returns or trading costs are used.</p>"
            + picks_explorer(rows, slots)
            + rank_trail(rows, slots)
            + "<details open><summary>Target portfolios</summary>"
            + table("Saved score selections", ["Entry", "Rule", "Weight each", "Holdings"], data)
            + "</details>" + boundary_panel(rows, slots, RULE_NAMES)
            + changes_panel(rows, slots) + history_panel(rows, slots) + ranks_panel(rows, slots))


def cost_ledger(path, bps):
    """Charge each trade on net opening capital before the holding return."""
    capital = 100.0
    for r in path:
        charge = capital * r["turnover"] * bps / 10000
        yield r["entry"], capital, charge
        capital *= 1 + r["net"]


def cost_breakdown(path, bps):
    paid = fsum(charge for _, _, charge in cost_ledger(path, bps))
    gross, net, _ = portfolio_totals(path)
    drag = 100 * (gross - net)
    return paid, drag - paid, drag


def cost_panel(paths, bps):
    rows = []
    for name, path in paths.items():
        paid, growth, drag = cost_breakdown(path, bps)
        day, _, largest = max(cost_ledger(path, bps), key=lambda item: item[2])
        rows.append([name, f"{paid:.5f}", f"{growth:+.5f}", f"{drag:.5f}",
                     day if largest else "—", f"{largest:.5f}"])
    return ("<details><summary>Cash fees versus lost growth</summary>"
            "<p>Amounts per 100 invested. Cash fees use actual opening wealth before each trade. "
            "Total drag compares terminal wealth with and without fees. The difference beyond "
            "cash fees is lost growth, which can be negative when the withheld money would have lost value. "
            "Peak date is the first entry with the largest charge.</p>"
            + table("Cost breakdown per 100", ["Portfolio", "Paid", "Lost growth", "Total drag",
                    "Peak date", "Peak fee"], rows, sortable=(1, 2, 3, 5)) + "</details>")


def rolling_gaps(paths, horizons=(3, 6, 12)):
    """Compare compounded net returns on uninterrupted monthly entries."""
    base = paths["All industries"]
    entries = [r["entry"] for r in base]
    dates = [date.fromisoformat(day) for day in entries]
    months = [stamp.year * 12 + stamp.month for stamp in dates]
    for name, path in paths.items():
        if [r["entry"] for r in path] != entries:
            raise ValueError("Rolling comparisons require aligned entries")
    for size in horizons:
        for stop in range(size, len(base) + 1):
            start = stop - size
            if months[stop - 1] - months[start] != size - 1:
                continue
            benchmark = prod(1 + r["net"] for r in base[start:stop])
            gaps = [prod(1 + r["net"] for r in path[start:stop]) - benchmark
                    for name, path in paths.items() if name != "All industries"]
            yield size, entries[start], entries[stop - 1], gaps


def rolling_panel(paths):
    names = [name for name in paths if name != "All industries"]
    rows = [[size, first, last, *[f"{gap * 100:+.3f}" for gap in gaps]]
            for size, first, last, gaps in rolling_gaps(paths)]
    if not rows:
        return "<p>Rolling comparisons need at least three consecutive monthly entries.</p>"
    return ("<details><summary>Rolling results against all industries</summary>"
            "<p>Compounded net return minus the benchmark in percentage points over "
            "3, 6 or 12 consecutive entries. Periods keep their original trades and fees. "
            "Windows overlap and skip gaps. Dates identify the first and last entries.</p>"
            + table("Rolling excess returns", ["Periods", "First", "Last", *names], rows,
                    sortable=(0, *range(3, 3 + len(names)))) + "</details>")


def weight_panel(paths, bps):
    def records():
        for name, path in paths.items():
            for period in path:
                for asset, before, after in period["weights"]:
                    change = after - before
                    if not change:
                        continue
                    yield [period["entry"], name, [asset], "Buy" if change > 0 else "Sell",
                           f"{before:.5%}", f"{after:.5%}", f"{change:+.5%}", f"{abs(change)*bps:.6f}"]
    return ("<details><summary>Trades by industry</summary>"
            "<p>Prior weights include drift from the preceding return. Each non-zero change "
            "is target less prior weight. Absolute changes sum to turnover before rounding. "
            "Cost is in basis points of opening wealth. The first entry starts from cash.</p>"
            + table("Rebalance ledger", ["Entry", "Rule", "Industry", "Side", "Prior", "Target",
                    "Change", "Cost (bps)"], records(), sortable=range(4, 8)) + "</details>")


def linked_periods(path, benchmark):
    """Replace benchmark periods with strategy periods in chronological order."""
    suffix = [1.0]
    for row in reversed(benchmark):
        suffix.append(suffix[-1] * (1 + row["net"]))
    prefix = 1.0
    for index, (rule, base) in enumerate(zip(path, benchmark, strict=True)):
        if rule["entry"] != base["entry"]:
            raise ValueError("Benchmark entry dates do not match")
        factor = prefix * suffix[len(benchmark) - index - 1]
        yield rule, base, factor
        prefix *= 1 + rule["net"]


def linked_gaps(path, benchmark):
    for rule, base, factor in linked_periods(path, benchmark):
        gross = rule["gross"] - base["gross"]
        net = rule["net"] - base["net"]
        yield rule["entry"], factor * gross, factor * (net - gross), factor * net


def industry_effects(path, benchmark, returns):
    """Split linked selection into overweight and omission effects by name."""
    parts = {}
    for rule, _, factor in linked_periods(path, benchmark):
        selected = set(rule["holdings"])
        for asset, effect in active_contributions(returns[rule["entry"]], selected).items():
            held, omitted = parts.setdefault(asset, ([], []))
            (held if asset in selected else omitted).append(effect * factor)
    for asset, (held, omitted) in sorted(parts.items()):
        yield asset, fsum(held), fsum(omitted), fsum(held + omitted)


def linked_industries_panel(paths, rows):
    returns = {entry: realised for entry, _, realised in rotation.cross_sections(rows, require_returns=True)}
    data = []
    for rule, path in paths.items():
        if rule == "All industries":
            continue
        effects = industry_effects(path, paths["All industries"], returns)
        for asset, held, omitted, total in sorted(effects, key=lambda row: -row[3]):
            data.append([rule, [asset], *[f"{100*v:+.5f}" for v in (held, omitted, total)]])
    return ("<details><summary>Which industries explain the final selection effect?</summary>"
            "<p>Contributions in percentage points use the same growth factors as the period breakdown. "
            "Held measures the extra weight over equal weight. Omitted measures the effect of zero "
            "weight when available. Each rule’s totals sum to its linked selection effect before "
            "rounding. The separate cost effect stays in the period breakdown.</p>"
            + table("Linked industry effects", ["Rule", "Industry", "Held", "Omitted", "Total"],
                    data, sortable=(2, 3, 4)) + "</details>")


def linked_panel(paths):
    data = []
    for name, path in paths.items():
        if name == "All industries":
            continue
        for entry, selection, fees, total in linked_gaps(path, paths["All industries"]):
            data.append([entry, name, *[f"{v * 100:+.5f}" for v in (selection, fees, total)]])
    return ("<details><summary>Which periods explain the final gap?</summary>"
            "<p>Each row replaces one benchmark period with the strategy, earliest first. "
            "Earlier periods use strategy growth and later ones use benchmark growth, both net. "
            "For each rule, the contributions sum to its final net gap in percentage points "
            "before rounding. This retrospective split depends on the replacement order.</p>"
            + table("Linked contributions in percentage points",
                    ["Entry", "Rule", "Selection", "Cost effect", "Contribution"], data,
                    sortable=range(2, 5)) + "</details>")


def rotation_panel(rows, slots, bps, *, trades=False):
    rows = list(rows)
    names = RULE_NAMES.copy()
    names["equal_weight"] = "All industries"
    paths = {name: [] for name in names.values()}
    for r in rotation.rotation(rows, slots, bps, benchmark=True, include_weights=trades):
        paths[names[r["rule"]]].append(r)
    summary, values, details = [], {}, []
    benchmark_net = portfolio_totals(paths["All industries"])[1]
    export = []
    curves = {name: list(wealth_path(path)) for name, path in paths.items()}
    for name, path in paths.items():
        gross, net, turnover = portfolio_totals(path)
        values[name] = net
        export.append(dict(rule=name, bps_per_side=bps, turnover=turnover, gross_return=gross,
                           net_return=net, excess_return=net-benchmark_net,
                           drag_bps=(gross-net)*10000, max_drawdown=min(d for _, d in curves[name])))
        summary.append([name, f"{turnover:.3f}×", f"{gross:.3%}", f"{net:.3%}",
                        f"{(net-benchmark_net)*100:+.3f}", f"{(gross-net)*10000:.2f}", f"{min(d for _, d in curves[name]):.2%}"])
        ledger = table(name + " holdings", ["Entry", "Turnover", "Gross", "Net", "Wealth", "Drawdown", "Holdings"],
                       ([r["entry"], f'{r["turnover"]:.3f}×', f'{r["gross"]:.3%}',
                         f'{r["net"]:.3%}', f"{wealth:.2f}", f"{dd:.2%}", r["holdings"]]
                        for r, (wealth, dd) in zip(path, curves[name])), sortable=range(1, 6))
        details.append(f"<details><summary>{name} · monthly holdings</summary>{ledger}</details>")
    timing = ("All supplied score dates precede entry. Model training cutoffs remain unverified."
              if "score_date" in rows[0] else "No score dates supplied. Signal timing is unverified.")
    return (f"<p>{len(paths['Rank'])} periods · {slots} selected positions · {bps:g} bps per side. "
            "Drag is the gap between compounded gross and net returns. Turnover includes entry. "
            "The benchmark holds all supplied industries at equal weights each month. "
            "Differences are in percentage points after costs.</p>"
            + f"<p><strong>Signal timing</strong> · {timing}</p>"
            + coverage_panel(paths["All industries"])
            + bars("Cumulative net return", values, "+.2%")
            + table("Portfolio comparison", ["Rule", "Turnover", "Gross", "Net", "vs all (pp)", "Drag (bps)", "Max drawdown"], summary)
            + download("portfolios", "portfolio comparison", export)
            + fee_explorer(paths, bps)
            + wealth_chart(curves, [r["entry"] for r in paths["Rank"]])
            + recovery_panel(paths, curves)
            + deficit_panel(curves, [r["entry"] for r in paths["All industries"]])
            + monthly_panel(paths)
            + omission_panel(paths)
            + market_panel(paths)
            + ranking_panel(rows, names)
            + attribution_by_industry(paths, rows)
            + boundary_panel(rows, slots, names)
            + tie_panel(rows, slots)
            + membership_panel(paths)
            + history_panel(rows, slots)
            + turnover_panel(paths)
            + (weight_panel(paths, bps) if trades else "")
            + overlap_panel(paths)
            + paired_panel(paths)
            + cost_panel(paths, bps)
            + rolling_panel(paths)
            + linked_panel(paths)
            + linked_industries_panel(paths, rows)
            + fee_table(paths, bps)
            + breadth_panel(rows, slots, bps, names, paths)
            + "".join(details))


def hedge_totals(path):
    stock = fsum(a["position"] * (b["close"] - a["close"]) for a, b in zip(path, path[1:]))
    option, income, fees = (fsum(r[key] for r in path)
                            for key in ("option_flow", "dividend_income", "costs"))
    return stock, option, income, fees, path[-1]["net_pnl"]


def band_sweep(rows, threshold, bps, fee, *, all_sizes=False):
    """Compare stock trades on one common path. Zero band follows gamma."""
    rows = list(rows)
    sizes = range(101) if all_sizes else sorted({0, 2, 5, 10, 20, threshold})
    for size in sizes:
        path = list(hedge.replay(rows, "band", size, bps, fee))
        total_fees = fsum(r["costs"] for r in path)
        net = path[-1]["net_pnl"]
        if size == 0:
            base_fees, base_net = total_fees, net
        yield dict(band=size, positions=tuple(r["position"] for r in path[:-1]),
                   rebalances=sum(r["trade"] != 0 for r in path[1:-1]),
                   volume=sum(abs(r["trade"]) for r in path),
                   max_gap=max(abs(r["share_gap"]) for r in path[:-1]),
                   stock_notional=fsum(abs(r["trade"]) * r["close"] for r in path),
                   gross_pnl=fsum(hedge_totals(path)[:3]),
                   fees=total_fees, saved=base_fees - total_fees,
                   net=net, change=net - base_net)


def band_ranges(cases):
    """Combine neighbouring integer bands only when all five positions match."""
    for positions, group in groupby(cases, key=lambda case: case["positions"]):
        members = list(group)
        first, last = members[0], members[-1]
        yield first["band"], last["band"], positions, first


def band_range_panel(cases, threshold):
    data = []
    for start, end, positions, case in band_ranges(cases):
        label = str(start) if start == end else f"{start}–{end}"
        if start <= threshold <= end:
            label += " (selected)"
        data.append([label, " → ".join(map(str, positions)), case["volume"], case["max_gap"],
                     f'{case["fees"]:.3f}', f'{case["net"]:+.3f}'])
    return ("<details><summary>Which bands produce identical trades?</summary>"
            "<p>Each inclusive range holds the same shares at all five decision closes. "
            "The sixth close always sells the remaining shares. Volume includes that sale. "
            "Fees and net P&amp;L use the original report settings in USD.</p>"
            + table("Equivalent hedge bands", ["Band", "Shares at closes 1–5", "Volume",
                    "Max gap", "Fees", "Net P&L"], data, sortable=range(2, 6)) + "</details>")


def band_explorer(rows, threshold, bps, fee):
    rows = list(rows)
    cases = list(band_sweep(rows, threshold, bps, fee, all_sizes=True))
    closes = escape(json.dumps([[r["date"], float(r["close"])] for r in rows], allow_nan=False))
    dividends = escape(json.dumps([float(r["dividend"]) for r in rows], allow_nan=False))
    ranges = band_range_panel(cases, threshold)
    payload = escape(json.dumps(cases, allow_nan=False, separators=(",", ":")))
    return (f'<div class="scenario band-preview" data-cases="{payload}" data-closes="{closes}" data-dividends="{dividends}" hidden>'
            '<label>Try a different band (shares) '
            f'<input type="range" min="0" max="100" value="{threshold}"></label>'
            '<div class="execution">'
            f'<label>Stock cost (bps)<input class="stock" type="number" min="0" step="any" value="{bps}"></label>'
            f'<label>Fee per option trade (USD)<input class="option" type="number" min="0" step="any" value="{fee}"></label>'
            '</div>'
            '<output aria-live="polite"></output>'
            '<div class="scroll" role="region" aria-label="Preview trades" tabindex="0">'
            '<table aria-label="Preview trades by date"><thead><tr><th>Date</th><th>Zero band</th>'
            '<th>Held</th><th>Trade</th><th>Fees (USD)</th><th>Incoming gap</th>'
            '<th>Move + income ($)</th><th>Fees saved ($)</th><th>Daily edge ($)</th></tr></thead><tbody></tbody></table></div>'
            '<p>Daily edge compares this band with zero. The incoming share gap earns the price move and dividend before the close trade.</p>'
            '<button type="button" class="back">Restore band and fees</button>'
            '<p>Preview only. Compare with a zero band on this same path. '
            'The original ledgers retain the report settings.</p>'
            '<button type="button" class="back save-band">Save hedge preview (JSON)</button>'
            '<details><summary>Reduce trading under a share gap limit</summary>'
            '<label>Maximum observed gap (shares)<input class="gap-limit" type="range" '
            'min="0" max="100" value="0"></label><output class="gap-result" aria-live="polite"></output>'
            '<button class="back apply-gap" type="button">Preview this band</button>'
            '<p>Compares stock notional including liquidation on this path only. '
            'Ties favour a smaller gap, then a narrower band. Future gaps can differ.</p></details></div>' + ranges)


def band_panel(rows, threshold, bps, fee):
    sweep = [dict(r, stock_bps=bps, option_fee=fee, selected=int(r["band"] == threshold))
             for r in band_sweep(rows, threshold, bps, fee)]
    for case in sweep:
        del case["positions"]
    comparison = table("Hedge threshold comparison",
                       ["Band", "Rebalances", "Shares traded", "Max gap", "Fees", "Fees saved", "Net P&L", "P&L change"],
                       ([str(r["band"]) + (" (selected)" if r["band"] == threshold else ""),
                         r["rebalances"], r["volume"], r["max_gap"], f'{r["fees"]:.2f}', f'{r["saved"]:+.2f}',
                         f'{r["net"]:.2f}', f'{r["change"]:+.2f}'] for r in sweep))
    return ("<h3>How much does skipping trades save?</h3>"
            "<p>Changes are in USD against the zero band (gamma). Rebalances exclude entry and exit. "
            "Share volume and fees include both. Max gap is the largest absolute difference in shares between the position and the rounded signal. This is one path, so it cannot identify an optimal band.</p>"
            + comparison + download("bands", "hedge bands", sweep))


def band_attribution(band, gamma):
    """Attribute each close's difference using the position held overnight."""
    gap = 0
    previous = None
    for actual, base in zip(band, gamma, strict=True):
        if actual["date"] != base["date"] or actual["close"] != base["close"]:
            raise ValueError("Hedge paths must share dates and closes")
        stock = 0.0 if previous is None else gap * (actual["close"] - previous)
        income = actual["dividend_income"] - base["dividend_income"]
        saving = base["costs"] - actual["costs"]
        yield (actual["date"], gap, stock, income, saving, fsum([stock, income, saving]))
        previous = actual["close"]
        gap = actual["position"] - base["position"]


def attribution_panel(band, gamma):
    rows = list(band_attribution(band, gamma))
    return ("<details><summary>What changed P&amp;L against gamma?</summary>"
            "<p>Each row uses the previous close’s extra shares under the band. "
            "The same put cash flows cancel. Positive fees saved increase net P&amp;L. "
            "The exit includes the last overnight move and liquidation fees.</p>"
            + bars("Daily change versus gamma (USD)", {r[0]: r[-1] for r in rows}, "+.2f")
            + table("Band versus gamma", ["Date", "Prior gap", "Stock", "Dividends", "Fees saved", "Net change"],
                    ([day, gap, *[f"{v:+.4f}" for v in parts]] for day, gap, *parts in rows))
            + f"<p>Total difference in USD <strong>{fsum(r[-1] for r in rows):+.2f}</strong></p></details>")


def stock_fee_grid(ledgers, selected, fee):
    """Reprice only stock turnover. The option trades twice at a fixed fee."""
    inputs = {}
    for mode, path in ledgers.items():
        stock, option, dividends, _, _ = hedge_totals(path)
        notional = fsum(abs(r["trade"]) * r["close"] for r in path)
        inputs[mode] = (fsum([stock, option, dividends, -2 * fee]), notional)
    for rate in sorted({0, 1, 5, 10, 25, selected}):
        yield rate, {k: pnl - volume * rate / 10000 for k, (pnl, volume) in inputs.items()}


def stock_crossings(ledgers):
    """Compare stock overlays directly so the common option cash flows cancel."""
    overlays = {}
    for name, path in ledgers.items():
        stock, _, dividends, _, _ = hedge_totals(path)
        volume = fsum(abs(r["trade"]) * r["close"] for r in path)
        overlays[name] = (stock + dividends, volume)
    for (left, (a, x)), (right, (b, y)) in combinations(overlays.items(), 2):
        gap, extra = a - b, x - y
        if not extra:
            crossing = "All rates" if not gap else "None"
        elif gap * extra < 0:
            crossing = "None"
        else:
            crossing = 10000 * gap / extra if gap else 0.0
        yield left, right, gap, extra, crossing


def crossing_panel(ledgers, bps):
    rows = []
    for left, right, gap, extra, crossing in stock_crossings(ledgers):
        current = gap - extra * bps / 10000
        label = crossing if isinstance(crossing, str) else f"{crossing:.6g}"
        rows.append([left, right, f"{gap:+.4f}", f"{extra:+.2f}", label, f"{current:+.4f}"])
    return ("<details><summary>At what stock fee do two hedges break even?</summary>"
            "<p>Each difference is left minus right in USD. The same put and option fees cancel. "
            "The tie rate is the non-negative stock charge in bps that equalises the two net results "
            "on these trades. A positive extra notional means higher costs hurt the left policy more. "
            "None means the paths never tie at a non-negative rate.</p>"
            + table("Stock fee crossings", ["Left", "Right", "Gap at zero", "Extra notional",
                    "Tie rate (bps)", "Gap at report rate"], rows, sortable=(2, 3, 5))
            + "</details>")


def slippage_explorer(ledgers):
    fills = {mode: dict(shares=sum(abs(r["trade"]) for r in path), net=path[-1]["net_pnl"])
             for mode, path in ledgers.items()}
    return (f'<div class="scenario slippage" data-fills="{escape(json.dumps(fills, allow_nan=False))}" hidden>'
            '<label>Extra adverse slippage (US cents per ETF share)'
            '<input type="number" value="1" min="0" step="any"></label>'
            '<output aria-live="polite"></output>'
            '<button type="button" class="back">Restore one cent</button>'
            '<p>This adds a flat charge to both purchases and sales, including entry and exit. '
            'It keeps reported fees and signals fixed. The bps table excludes this charge.</p></div>')


def minimum_commission(ledgers, bps):
    paths = {name: dict(net=path[-1]["net_pnl"],
                        charges=[abs(r["trade"]) * r["close"] * bps / 10000
                                 for r in path if r["trade"]])
             for name, path in ledgers.items()}
    return (f'<div class="scenario minimum" data-orders="{escape(json.dumps(paths, allow_nan=False))}" hidden>'
            '<label>Minimum ETF commission per filled order (USD)'
            '<input type="number" min="0" step="any" value="1"></label>'
            '<output aria-live="polite"></output>'
            '<button type="button" class="back">Remove minimum</button>'
            '<p>Each non-zero stock order pays the greater of the minimum and its reported fee. '
            'Includes entry and exit. Option charges stay fixed. This scenario runs independently '
            'of the extra slippage preview.</p></div>')


def stock_cost_panel(ledgers, selected, fee):
    rows = []
    for rate, pnl in stock_fee_grid(ledgers, selected, fee):
        label = f"{rate:g}" + (" (selected)" if rate == selected else "")
        rows.append([label, *[f"{pnl[k]:+.2f}" for k in ("lag", "gamma", "band")],
                     f'{pnl["band"] - pnl["gamma"]:+.2f}'])
    return ("<details><summary>Stock execution costs</summary>"
            "<p>Net P&amp;L in USD per put. Only the fee per dollar of stock traded changes. "
            "Option fees and holdings stay fixed. Zero bps removes stock fees only.</p>"
            + minimum_commission(ledgers, selected)
            + slippage_explorer(ledgers)
            + table("Stock cost scenarios", ["Stock bps", "Lagged delta", "Gamma", "Band", "Band − gamma"], rows)
            + "</details>")


def band_exposure(path):
    """Carry the signed deviation from the rounded signal until the next close."""
    for held, following in zip(path, path[1:]):
        days = (date.fromisoformat(following["date"]) - date.fromisoformat(held["date"])).days
        gap = held["position"] - held["signal_shares"]
        yield held["date"], following["date"], days, gap, abs(gap) * days


def exposure_panel(path):
    rows = list(band_exposure(path))
    total = sum(r[-1] for r in rows)
    duration = sum(r[2] for r in rows)
    return ("<details><summary>Time away from the rounded hedge target</summary>"
            f"<p>{total} absolute share-days over {duration} calendar days. "
            f"Time-weighted mean absolute gap {total / duration:.3f} shares. "
            "Each close fixes the reference until the next supplied close, including weekends. "
            "A positive gap means extra shares. The last column isolates the extra stock P&amp;L "
            "for a hypothetical $1 ETF rise over that interval, with no option repricing. "
            "The target is a rounded signal, not a continuously observed delta.</p>"
            + bars("Absolute share-days by starting close", {r[0]:r[-1] for r in rows}, "d")
            + table("Band exposure intervals", ["From", "Until", "Days", "Gap (shares)",
                    "Absolute share-days", "Effect of +$1 (USD)"],
                    ([day, end, days, gap, weight, f"{gap:+d}"] for day, end, days, gap, weight in rows),
                    sortable=range(2, 6)) + "</details>")


def position_panel(ledgers):
    """Show the holdings after each decision on the same 0–100 share scale."""
    rows = []
    missing = []
    for lag, gamma, band in zip(ledgers["lag"], ledgers["gamma"], ledgers["band"], strict=True):
        if gamma["source"] == "exit":
            continue
        fallback = gamma["source"] == "fallback"
        if fallback:
            missing.append(gamma["date"])
        cells = []
        for line in (lag, gamma, band):
            n = line["position"]
            cells.append(f'<td><span class="amount">{n}</span>'
                         f'<span class="shares" aria-hidden="true" style="width:{n}%"></span></td>')
        flag = "Lag fallback" if fallback else "Intraday"
        rows.append(f'<tr><th scope="row">{escape(gamma["date"])}</th>{"".join(cells)}<td>{flag}</td></tr>')
    return (f"<h3>Shares after each decision</h3><p>Gamma used lagged delta on "
            f"{len(missing)} of {len(rows)} decisions. Bars run from 0 to 100 shares. "
            "All stock positions close at exit.</p>"
            '<div class="scroll" role="region" aria-label="Stock positions" tabindex="0">'
            '<table class="positions"><thead><tr><th>Date</th><th>Lagged delta</th><th>Gamma</th>'
            '<th>Band</th><th>Gamma input</th></tr></thead>'
            f'<tbody>{"".join(rows)}</tbody></table></div>')


def cash_flows(ledgers):
    for policy, path in ledgers.items():
        opening = 0.0
        for r in path:
            stock = -r["trade"] * r["close"]
            change = fsum([stock, r["option_flow"], r["dividend_income"], -r["costs"]])
            yield dict(policy=policy, date=r["date"], opening_cash=opening, stock_flow=stock,
                       put_flow=r["option_flow"], dividends=r["dividend_income"],
                       fees=r["costs"], cash_change=change, closing_cash=r["cash"])
            opening = r["cash"]


def cash_panel(ledgers):
    flows = list(cash_flows(ledgers))
    return ("<details><summary>Daily cash reconciliation</summary>"
            "<p>Purchases use cash and sales release it. Fees are positive charges. "
            "Opening cash plus stock, put and dividend flows less fees gives closing cash. "
            "Only the last balance includes liquidation.</p>"
            + table("Cash movements in USD", ["Policy", "Date", "Opening", "Stock", "Put",
                    "Dividends", "Fees", "Change", "Closing"],
                    ([r["policy"], r["date"], *[f"{v:,.4f}" for v in list(r.values())[2:]]]
                     for r in flows), sortable=range(2, 9))
            + download("cash-flows", "daily cash", flows) + "</details>")


def daily_stock_pnl(ledgers, bps):
    """Mark the incoming shares at the close before charging today's stock trade."""
    for policy, path in ledgers.items():
        shares, previous, cumulative = 0, None, 0.0
        for row in path:
            close = row["close"]
            move = 0.0 if previous is None else shares * (close - previous)
            cost = abs(row["trade"]) * close * bps / 10000
            net = fsum([move, row["dividend_income"], -cost])
            cumulative += net
            yield dict(policy=policy, date=row["date"], incoming_shares=shares, price_pnl=move,
                       dividends=row["dividend_income"], stock_fees=cost, daily_net=net,
                       cumulative_net=cumulative)
            shares, previous = row["position"], close


def daily_stock_panel(ledgers, bps):
    data = list(daily_stock_pnl(ledgers, bps))
    return ("<details><summary>When did the stock hedge gain or lose?</summary>"
            "<p>Stock P&amp;L in USD uses shares held since the previous close. Entry incurs "
            "only stock fees. The final row includes the last price move and the cost to unwind. "
            "The cumulative result measures the change from the put alone. It excludes the "
            "option itself, so no interim put quotes are needed.</p>"
            + table("Daily stock P&L", ["Policy", "Date", "Incoming shares", "Price P&L", "Dividends",
                    "Stock fees", "Daily net", "Cumulative net"],
                    ([r["policy"], r["date"], r["incoming_shares"], *[f"{r[k]:+.4f}" for k in
                      ("price_pnl", "dividends", "stock_fees", "daily_net", "cumulative_net")]]
                     for r in data), sortable=range(2, 8))
            + download("daily-stock", "daily stock P&amp;L", data) + "</details>")


def put_comparison(ledgers, fee):
    """Measure the incremental result of adding shares to the same long put."""
    for mode, path in ledgers.items():
        stock, put, income, _, net = hedge_totals(path)
        standalone = put - 2 * fee
        yield mode, standalone, stock + income, net - standalone


def put_panel(ledgers, fee):
    comparisons = list(put_comparison(ledgers, fee))
    return ("<details><summary>What did trading the ETF add?</summary>"
            f"<p>The put on its own earned USD {comparisons[0][1]:+.2f} after both option fees. "
            "Each bar shows the change from adding stock trades. A hedge can reduce gains "
            "as well as losses. One path cannot measure risk reduction.</p>"
            + bars("Change from put alone (USD)", {r[0]: r[-1] for r in comparisons}, "+.2f")
            + table("Stock overlay in USD", ["Policy", "Put alone", "Stock plus dividends", "After stock fees"],
                    ([mode, f"{base:+.2f}", f"{gross:+.2f}", f"{change:+.2f}"]
                     for mode, base, gross, change in comparisons))
            + "</details>")


def without_quotes(rows, indices):
    scenario = rows.copy()
    for i in indices:
        scenario[i] = dict(rows[i], late="")
        if "late_at" in rows[i]:
            scenario[i]["late_at"] = ""
    return scenario


def joint_outages(rows, ledgers, threshold, bps, fee):
    """Replay every joint outage of observed intraday quotes, at most 26 subsets."""
    available = [i for i, r in enumerate(rows[:-1]) if r["late"] != ""]
    singles = {(day, mode): change for day, mode, *_, change
               in quote_outages(rows, ledgers, threshold, bps, fee)}
    for size in range(2, len(available) + 1):
        for indices in combinations(available, size):
            days = [rows[i]["date"] for i in indices]
            scenario = without_quotes(rows, indices)
            for mode in ("gamma", "band"):
                path = list(hedge.replay(scenario, mode, threshold, bps, fee))
                change = path[-1]["net_pnl"] - ledgers[mode][-1]["net_pnl"]
                separate = fsum(singles[day, mode] for day in days)
                yield days, mode, change, separate, change - separate


def joint_panel(rows, ledgers, threshold, bps, fee):
    cases = list(joint_outages(rows, ledgers, threshold, bps, fee))
    if not cases:
        return ""
    return ("<details><summary>What if several late quotes were missing?</summary>"
            "<p>Each scenario removes two or more available quotes together. Existing gaps remain. "
            "Joint is the net P&amp;L change in USD through exit. Separate adds the individual "
            "outage effects. The difference captures interactions in trades and fees.</p>"
            + table("Joint quote outages", ["Removed dates", "Policy", "Joint", "Separate", "Difference"],
                    ([days, mode, *[f"{x:+.4f}" for x in amounts]] for days, mode, *amounts in cases),
                    sortable=(2, 3, 4)) + "</details>")


def quote_outages(rows, ledgers, threshold, bps, fee):
    """Drop one observed late price at a time and replay through the unwind."""
    for i, row in enumerate(rows[:-1]):
        if row["late"] == "":
            continue
        scenario = without_quotes(rows, [i])
        for mode in ("gamma", "band"):
            base = ledgers[mode]
            alt = list(hedge.replay(scenario, mode, threshold, bps, fee))
            volume_change = sum(abs(a["trade"]) - abs(b["trade"]) for a, b in zip(alt, base))
            yield (row["date"], mode, base[i]["position"], alt[i]["position"],
                   volume_change, alt[-1]["net_pnl"] - base[-1]["net_pnl"])


def outage_panel(rows, ledgers, threshold, bps, fee):
    cases = list(quote_outages(rows, ledgers, threshold, bps, fee))
    if not cases:
        return "<p>No late quotes to test. All five decisions use lagged signals.</p>"
    return ("<details><summary>What if one late quote were missing?</summary>"
            "<p>Remove one observed quote per scenario, keeping all other inputs fixed. "
            "Shares show the position on that date. Volume and net P&amp;L changes cover "
            "the full replay including exit, relative to each original policy. "
            "The lagged policy never uses late prices.</p>"
            + table("Single quote outages", ["Date", "Policy", "Original shares", "Fallback shares",
                    "Volume change", "Net change (USD)"],
                    ([day, mode, old, new, f"{volume:+d}", f"{change:+.4f}"]
                     for day, mode, old, new, volume, change in cases), sortable=range(2, 6))
            + "</details>")


def funding_intervals(path):
    for current, following in zip(path, path[1:]):
        span = (date.fromisoformat(following["date"]) - date.fromisoformat(current["date"])).days
        yield current["date"], max(0.0, -current["cash"]), span


def funding_exposure(path):
    """Measure closing cash deficits carried to the next supplied close."""
    peak, first, days, exposures = 0.0, None, 0, []
    for day, deficit, span in funding_intervals(path):
        if deficit <= 0:
            continue
        if deficit > peak:
            peak, first = deficit, day
        days += span
        exposures.append(deficit * span)
    return peak, first, days, fsum(exposures) / 36500


def funding_explorer(ledgers):
    data = {name: dict(net=path[-1]["net_pnl"], loans=list(funding_intervals(path)),
                       cash=[r["cash"] for r in path[:-1]],
                       volume=[abs(r["trade"]) for r in path])
            for name, path in ledgers.items()}
    return (f'<div class="scenario funding" data-loans="{escape(json.dumps(data, allow_nan=False))}" hidden>'
            '<div class="execution"><label>Annual borrowing rate (%)'
            '<input type="number" value="5" step="any" min="0"></label>'
            '<label>Cash available (USD)<input class="capital" type="number" value="0" '
            'step="any" min="0"></label>'
            '<label>Extra ETF slippage (US cents per share)'
            '<input class="fund-slip" type="number" min="0" step="any" value="0"></label></div>'
            '<output aria-live="polite"></output>'
            '<div class="scroll" role="region" tabindex="0" aria-label="Borrowing by close">'
            '<table aria-label="Funding intervals"><thead><tr><th>Policy</th><th>From close</th>'
            '<th>Days</th><th>Deficit ($)</th><th>Borrowed ($)</th><th>Interest ($)</th></tr></thead>'
            '<tbody></tbody></table></div>'
            '<button type="button" class="back">Restore funding assumptions</button>'
            '<button type="button" class="back save-funding">Save funding ledger (JSON)</button>'
            '<p>Slippage reduces cash from each fill onwards. Exit slippage reduces profit without '
            'another night of borrowing. This control is independent of Stock execution costs. '
            'Only the deficit above available cash accrues '
            'interest. Cash itself earns nothing and is excluded from profit. '
            'Break-even is the annual rate at which simple interest consumes the entire net profit '
            'after trading fees. It is independent of the trial rate.</p></div>')


def funding_panel(ledgers):
    data = []
    for mode, path in ledgers.items():
        peak, first, days, per_point = funding_exposure(path)
        data.append([mode, f"{peak:,.2f}", first or "—", days, f"{per_point:.4f}",
                     f'{path[-1]["net_pnl"] - 5 * per_point:+.4f}'])
    return ("<details><summary>How much cash does the hedge tie up?</summary>"
            "<p>Each negative closing cash balance is funded until the next close, including weekends. "
            "Simple interest uses actual calendar days over 365 with no interest on positive cash. "
            "Peak shows the largest overnight deficit, excluding intraday and margin requirements. "
            "The 5% annual rate is illustrative. Headline results still use zero financing.</p>"
            + funding_explorer(ledgers)
            + table("Funding sensitivity in USD", ["Policy", "Peak deficit", "First peak",
                    "Days funded", "Cost per 1% annual", "Net at 5%"], data)
            + "</details>")


def unwind_floor(path, index, bps, fee):
    """Cash after closing incoming shares and paying exit charges, before put proceeds."""
    before, current = path[index - 1], path[index]
    proceeds = before["position"] * current["close"]
    return fsum([before["cash"], current["dividend_income"], proceeds,
                 -proceeds * bps / 10000, -fee])


def interim_bids(rows, ledgers, bps, fee):
    for index, row in enumerate(rows[1:-1], 1):
        bid = hedge.price(row["put_bid"]) if row["put_bid"] != "" else None
        for mode, path in ledgers.items():
            floor = unwind_floor(path, index, bps, fee)
            required = max(0.0, -floor / 100)
            net = None if bid is None else floor + 100 * bid
            yield row["date"], mode, required, bid, net


def interim_panel(rows, ledgers, bps, fee):
    data = list(interim_bids(rows, ledgers, bps, fee))
    return ("<details><summary>What bid would cover an early exit?</summary>"
            "<p>Minimum put bid in USD per share to avoid a loss if the incoming shares were "
            "sold instead of rebalanced. Includes dividends and exit fees. Zero means the hedge "
            "already covers costs. Missing bids leave both the observed bid and net result blank (—). "
            "No later prices enter the calculation.</p>"
            + table("Interim bid thresholds", ["Date", "Policy", "Minimum bid", "Observed bid", "Net (USD)"],
                    ([day, name, f"{required:.5f}", "—" if bid is None else f"{bid:.5f}",
                      "—" if net is None else f"{net:+.4f}"] for day, name, required, bid, net in data),
                    sortable=(2, 3, 4)) + "</details>")


def early_exits(rows, ledgers, bps, fee):
    """Sell the put and the incoming shares instead of rebalancing at this close."""
    for i in range(1, len(rows) - 1):
        raw = rows[i]["put_bid"]
        if raw == "":
            continue
        bid = hedge.price(raw)
        results = [unwind_floor(path, i, bps, fee) + 100 * bid for path in ledgers.values()]
        yield rows[i]["date"], bid, results


def exit_panel(rows, ledgers, bps, fee):
    scenarios = list(early_exits(rows, ledgers, bps, fee))
    if not scenarios:
        return ("<p>To compare earlier exits, supply optional put bids in "
                "<code>put_bid</code> on closes 2 to 5.</p>")
    outcomes = [dict(date=day, policy=mode, bid=bid, net_pnl=value,
                     scheduled_net=path[-1]["net_pnl"], change=value - path[-1]["net_pnl"])
                for day, bid, values in scenarios
                for (mode, path), value in zip(ledgers.items(), values, strict=True)]
    changes = {r["date"] + " · " + r["policy"]: r["change"] for r in outcomes}
    scenarios.append((rows[-1]["date"] + " (scheduled)", hedge.price(rows[-1]["put_bid"]),
                      [path[-1]["net_pnl"] for path in ledgers.values()]))
    return ("<details><summary>What if the position closed earlier?</summary>"
            "<p>Each row sells the put at that close’s supplied bid and unwinds incoming "
            "shares instead of rebalancing. Includes dividends and both exit charges. "
            "Only quoted dates appear. Scenarios have different holding periods and assume zero financing.</p>"
            + table("Net exit P&L in USD", ["Close", "Put bid", *ledgers],
                    ([day, f"{bid:g}", *[f"{value:+.4f}" for value in values]]
                     for day, bid, values in scenarios))
            + bars("Early exit minus scheduled P&L by policy (USD)", changes, "+.2f")
            + "<p>Positive values mean closing early would have improved that policy’s result. "
              "The comparison uses the final bid in hindsight.</p>"
            + download("early-exits", "early exit scenarios", outcomes)
            + "</details>")


def close_differences(rows, ledgers):
    """Signed extra cash spent at the close, fixing the actual trade size."""
    for policy, path in ledgers.items():
        for quote, fill in zip(rows[:-1], path[:-1], strict=True):
            late = None if quote["late"] == "" else float(quote["late"])
            trade = fill["trade"]
            cost = None if late is None else trade * (fill["close"] - late)
            yield policy, fill["date"], trade, late, fill["close"], cost


def close_panel(rows, ledgers):
    pairs = list(close_differences(rows, ledgers))
    observed = sum(row["late"] != "" for row in rows[:-1])
    if not observed:
        return "<p>No late prices available for comparison with closing fills.</p>"
    totals = {policy: fsum(cost for name, _, _, _, _, cost in pairs
                           if name == policy and cost is not None) for policy in ledgers}
    return ("<details><summary>What changed between the late quote and the fill?</summary>"
            f"<p>Quoted decisions: {observed} of {len(rows) - 1}. Positive means a worse price "
            "for that trade direction. Totals omit missing quotes and the exit. The late price "
            "is a reference, with no assumption that a trade could execute there. "
            "Closing fills already enter P&amp;L. Do not subtract this difference again.</p>"
            + bars("Extra cost at the close on quoted decisions (USD)", totals, "+.3f")
            + table("Late quote versus closing fill", ["Policy", "Date", "Signed trade",
                     "Late", "Close", "Extra cost ($)"],
                    ([name, day, trade, "—" if late is None else f"{late:g}", f"{close:g}",
                      "—" if cost is None else f"{cost:+.4f}"]
                     for name, day, trade, late, close, cost in pairs), sortable=range(2, 6))
            + "</details>")


def decision_timing(rows, band):
    """Use only validated decision sessions. Liquidation needs no new signal."""
    for quote, trade in zip(rows[:-1], band[:-1], strict=True):
        observed = quote.get("greeks_date")
        age = ((date.fromisoformat(trade["date"]) - date.fromisoformat(observed)).days
               if observed else "Unknown")
        late = quote["late_at"][-5:] if quote.get("late_at") else "Unverified"
        if quote["late"] == "":
            late = "Missing quote"
        yield [trade["date"], observed or "Unverified", age,
               late, quote["close_at"][-5:] if quote.get("close_at") else "Unverified", trade["source"]]


def decision_panel(rows, band):
    data = []
    for quote, trade in zip(rows[:-1], band[:-1], strict=True):
        move, adjustment, raw = hedge.signal_inputs(quote, True)
        data.append([trade["date"], f'{float(quote["prior_delta"]):.5g}',
                     "—" if move is None else f"{move:+.5g}",
                     "—" if move is None else f"{adjustment:+.5g}", f"{raw:.6g}",
                     trade["signal_shares"], trade["position"], trade["source"]])
    return ("<details><summary>How was the hedge target calculated?</summary>"
            "<p>Move is the late quote plus dividend less the prior close. Multiply by prior gamma "
            "to get the delta change. Raw shares equal −100 times the updated delta. Round to the nearest "
            "integer (ties to even), limit to 0–100, then apply the band. Dashes mark a missing quote. "
            "The closing fill does not enter this signal.</p>"
            + "<p>Greek age counts calendar days, including weekends. Times are exchange local. "
            "A missing quote triggers a lagged signal. Unverified means no timestamp was supplied. "
            "The final close only liquidates the position.</p>"
            + table("Band signal timing", ["Decision", "Greeks dated", "Age (days)", "Late quote",
                                           "Close", "Signal"], decision_timing(rows, band), sortable=(2,))
            + table("Band decision inputs", ["Date", "Prior delta", "Move", "Delta change",
                    "Raw shares", "Target", "Held", "Source"], data, sortable=range(1, 7)) + "</details>")


def bid_thresholds(ledgers):
    """Hold trades fixed and remove the one-contract sale proceeds from final cash."""
    for policy, path in ledgers.items():
        last = path[-1]
        bid = last["option_flow"] / 100
        zero_bid_net = last["net_pnl"] - last["option_flow"]
        required = max(0.0, -zero_bid_net / 100)
        yield policy, bid, zero_bid_net, required


def premium_explorer(ledgers):
    example = next(iter(ledgers.values()))
    ask, bid = -example[0]["option_flow"] / 100, example[-1]["option_flow"] / 100
    values = {name: path[-1]["net_pnl"] for name, path in ledgers.items()}
    return (f'<div class="scenario premiums" data-results="{escape(json.dumps(values, allow_nan=False))}" hidden>'
            '<div class="execution"><label>Entry put ask ($ per share)'
            f'<input class="ask" type="number" min="0" step="any" value="{ask}"></label>'
            '<label>Exit put bid ($ per share)'
            f'<input class="bid" type="number" min="0" step="any" value="{bid}"></label></div>'
            '<output aria-live="polite"></output>'
            '<button type="button" class="back">Restore put quotes</button>'
            '<p>One 100-share contract. This preview keeps ETF trades, fees and Greeks fixed, '
            'assumes zero financing and leaves the tables unchanged.</p></div>')


def bid_panel(ledgers):
    cases = list(bid_thresholds(ledgers))
    data = [[name, f"{bid:.4f}", f"{required:.4f}", f"{bid - required:+.4f}",
             f"{floor_net:+.2f}"] for name, bid, floor_net, required in cases]
    return ("<details><summary>What exit bid covers the hedge costs?</summary>"
            "<p>Minimum put bid per share for a non-negative net result on this ETF path. "
            "The gap is the supplied bid less that minimum. A minimum of zero means the "
            "stock and dividend flows already cover the premium and fees. The last column "
            "shows contract P&amp;L in USD with no put sale proceeds.</p>"
            + premium_explorer(ledgers)
            + table("Exit bid sensitivity", ["Policy", "Supplied bid", "Minimum bid", "Gap", "Net at zero"],
                    data, sortable=range(1, 5))
            + bars("Bid gap in USD per share", {name: bid - required for name, bid, _, required in cases}, "+.4f")
            + "</details>")


def delayed_trades(path, rows, bps):
    """Miss one rebalance and rejoin the recorded position at the following close."""
    for i in range(1, len(path) - 1):
        now, after = path[i:i + 2]
        trade = now["trade"]
        if not trade:
            continue
        combined = trade + after["trade"]
        price = -trade * (after["close"] - now["close"])
        income = -trade * float(rows[i + 1]["dividend"])
        saved = (abs(trade) * now["close"] +
                 (abs(after["trade"]) - abs(combined)) * after["close"]) * bps / 10000
        change = fsum([price, income, saved])
        yield (now["date"], after["date"], trade, combined, price, income, saved,
               change, path[-1]["net_pnl"] + change)


def delay_panel(ledgers, rows, bps):
    data = [[name, day, following, trade, combined, *[f"{v:+.4f}" for v in parts]]
            for name, path in ledgers.items()
            for day, following, trade, combined, *parts in delayed_trades(path, rows, bps)]
    if not data:
        return "<p>No intermediate stock trades to delay.</p>"
    return ("<details><summary>One-close execution delay</summary>"
            "<p>Each row skips one intermediate ETF trade and restores the recorded position "
            "at the next close with a single order, including liquidation when due. "
            "Positive changes favour the delay. All amounts are USD. Signals and option trades "
            "stay fixed. These separate scenarios cannot be added together.</p>"
            + table("Delayed ETF trades", ["Policy", "Missed", "Rejoin", "Missed shares",
                    "Combined order", "Price effect", "Dividend effect", "Fees saved", "Net change",
                    "Revised P&L"], data, sortable=range(3, 10)) + "</details>")


def frozen_hedge(path, rows, bps, fee):
    """Keep the entry shares through exit, including all subsequent dividends."""
    shares = path[0]["position"]
    stock = shares * (path[-1]["close"] - path[0]["close"])
    dividends = shares * fsum(float(r["dividend"]) for r in rows[1:])
    volume_usd = shares * (path[0]["close"] + path[-1]["close"])
    fees = 2 * fee + volume_usd * bps / 10000
    option = path[0]["option_flow"] + path[-1]["option_flow"]
    return stock + dividends + option - fees, fees


def rebalance_panel(ledgers, rows, bps, fee):
    data, changes = [], {}
    for name, path in ledgers.items():
        frozen, charges = frozen_hedge(path, rows, bps, fee)
        actual = path[-1]["net_pnl"]
        changes[name] = actual - frozen
        additional = fsum(r["costs"] for r in path) - charges
        data.append([name, path[0]["position"], f"{frozen:+.4f}", f"{actual:+.4f}",
                     f"{additional:+.4f}", f"{changes[name]:+.4f}"])
    return ("<details><summary>Did rebalancing improve the result?</summary>"
            "<p>Hold each policy’s opening shares until liquidation. Both paths own the same "
            "put, collect dividends on incoming shares and pay trading costs. Additional fees "
            "compare the actual path with the fixed position. Net change already includes them.</p>"
            + bars("Net change from rebalancing (USD)", changes, "+.2f")
            + table("Fixed versus rebalanced hedge", ["Policy", "Entry shares", "Fixed net",
                    "Actual net", "Additional fees", "Net change"], data, sortable=range(1, 6))
            + "</details>")


def hedge_panel(rows, threshold, bps, fee):
    rows = list(rows)
    summary, values, details = [], {}, []
    export = []
    ledgers = {}
    for mode, name in [("lag", "Lagged delta"), ("gamma", "Gamma"), ("band", "Band")]:
        path = list(hedge.replay(rows, mode, threshold, bps, fee))
        ledgers[mode] = path
        totals = hedge_totals(path)
        values[name] = totals[-1]
        export.append(dict(policy=name, stock_bps=bps, option_fee=fee,
                           band=threshold if mode == "band" else "",
                           stock=totals[0], put=totals[1], dividends=totals[2],
                           fees=totals[3], net_pnl=totals[4]))
        summary.append([name, *[f"{x:.2f}" for x in totals]])
        ledger = table(name + " trades", ["Date", "Signal", "Target", "Shares", "Gap", "Trade", "Close", "Fees", "Cash"],
                       ([r["date"], r["source"], r["signal_shares"], r["position"], r["share_gap"], f'{r["trade"]:+d}',
                         f'{r["close"]:.2f}', f'{r["costs"]:.2f}', f'{r["cash"]:.2f}'] for r in path), sortable=range(2, 9))
        details.append(f"<details><summary>{name} · trades and cash</summary>{ledger}</details>")
    timing = ("Greek dates precede entry and match the preceding supplied sessions thereafter."
              if "greeks_date" in rows[0] else "Greek dates not supplied. Lag timing is unverified.")
    quote_timing = ("Supplied intraday quotes are dated 30 minutes before the supplied closes."
                    if "close_at" in rows[0] else "Quote times not supplied. Intraday timing is unverified.")
    return (f"<p>One put · {threshold} share band · {bps:g} bps on shares · ${fee:g} per option trade. "
            "All amounts in USD. Cash excludes open positions. Fallback uses lagged delta.</p>"
            + f"<p><strong>Greek timing</strong> · {timing}</p>"
            + f"<p><strong>Quote timing</strong> · {quote_timing}</p>"
            + bars("Net P&L at exit (USD)", values, "+.2f")
            + table("Hedge attribution", ["Policy", "Stock", "Put", "Dividends", "Fees", "Net P&L"], summary)
            + download("hedges", "hedge attribution", export)
            + band_explorer(rows, threshold, bps, fee)
            + put_panel(ledgers, fee)
            + daily_stock_panel(ledgers, bps)
            + position_panel(ledgers)
            + exposure_panel(ledgers["band"])
            + cash_panel(ledgers)
            + "".join(details)
            + outage_panel(rows, ledgers, threshold, bps, fee)
            + joint_panel(rows, ledgers, threshold, bps, fee)
            + decision_panel(rows, ledgers['band'])
            + close_panel(rows, ledgers)
            + bid_panel(ledgers)
            + rebalance_panel(ledgers, rows, bps, fee)
            + delay_panel(ledgers, rows, bps)
            + funding_panel(ledgers)
            + interim_panel(rows, ledgers, bps, fee)
            + exit_panel(rows, ledgers, bps, fee)
            + stock_cost_panel(ledgers, bps, fee)
            + crossing_panel(ledgers, bps)
            + band_panel(rows, threshold, bps, fee)
            + attribution_panel(ledgers["band"], ledgers["gamma"]))


def source(path, example, *, picks=False):
    if path is None:
        return "Synthetic example", list(example())
    required = set(next(example()))
    if picks:
        required.remove("next_return")
    snapshot = path.read_bytes()
    with StringIO(snapshot.decode("utf-8-sig"), newline="") as stream:
        rows = read_stream(stream, required)
    label = f"CSV · {escape(path.name)} · SHA-256 {sha256(snapshot).hexdigest()}"
    return label, rows


FILTER_SCRIPT = """
function saveJson(filename, snapshot) {
  const file = new Blob([JSON.stringify(snapshot, null, 2)], {type: "application/json"})
  const link = document.createElement("a")
  link.download = filename
  link.href = URL.createObjectURL(file)
  document.body.append(link)
  link.click()
  link.remove()
  setTimeout(() => URL.revokeObjectURL(link.href), 1000)
}

for (const box of document.querySelectorAll(".picks-preview")) {
  const date = box.querySelector("select")
  const size = box.querySelector("input")
  const output = box.querySelector("output")
  const overlaps = box.querySelector(".overlaps")
  function comparePairs(groups, n) {
    overlaps.replaceChildren()
    for (const [i, [left, a]] of groups.entries()) {
      for (const [right, b] of groups.slice(i + 1)) {
        const onlyA = a.filter(asset => !b.includes(asset))
        const onlyB = b.filter(asset => !a.includes(asset))
        const row = document.createElement("div")
        row.textContent = left + " / " + right + " · " + (n - onlyA.length) + "/" + n + " shared"
        const bar = document.createElement("meter")
        bar.max = n
        bar.value = n - onlyA.length
        bar.setAttribute("aria-label", row.textContent)
        row.append(bar)
        for (const [rule, assets] of [[left, onlyA], [right, onlyB]]) {
          if (!assets.length) continue
          const detail = document.createElement("p")
          detail.textContent = rule + " only · " + assets.join(", ")
          row.append(detail)
        }
        overlaps.append(row)
      }
    }
  }
  let ranked, previous, selection, ties
  function tieWarnings(n) {
    const warnings = []
    for (const [rule, spans] of Object.entries(ties)) {
      for (const [start, end] of spans) {
        if (start < n && n < end) {
          warnings.push(rule + " · exact tie for " + (n - start) + " of " + (end - start) +
            " candidates · alphabetical picks: " + ranked[rule].slice(start, n).join(", ") +
            " · tied outside: " + ranked[rule].slice(n, end).join(", "))
        }
      }
    }
    return warnings
  }
  function changes(groups, n) {
    if (!previous) return ["First entry in window · no earlier selection"]
    if (Object.values(previous)[0].length < n)
      return ["Previous entry had fewer than " + n + " industries"]
    return ["Vs " + date.options[date.selectedIndex - 1].textContent + " at the same size",
      ...groups.map(([name, assets]) => {
        const before = previous[name].slice(0, n)
        const added = assets.filter(a => !before.includes(a))
        const dropped = before.filter(a => !assets.includes(a))
        return name + " · kept " + (n - added.length) + "/" + n +
          " · in " + (added.join(", ") || "—") + " · out " + (dropped.join(", ") || "—")
      })]
  }
  function preview() {
    const n = Number(size.value)
    const groups = Object.entries(ranked).map(([name, assets]) => [name, assets.slice(0, n)])
    const common = groups[0][1].filter(asset => groups.every(([, names]) => names.includes(asset)))
    comparePairs(groups, n)
    selection = {
      entry: date.options[date.selectedIndex].textContent,
      positions_per_rule: n,
      weight_per_asset: 1 / n,
      holdings: Object.fromEntries(groups),
      shared: common
    }
    output.textContent = [
      n + " positions at " + (100 / n).toFixed(3) + "% each",
      ...groups.map(([name, assets]) => name + " · " + assets.join(", ")),
      "Shared by all · " + (common.join(", ") || "None"),
      ...tieWarnings(n),
      ...changes(groups, n)
    ].join(String.fromCharCode(10))
  }
  function loadDate() {
    ranked = JSON.parse(date.options[date.selectedIndex].dataset.ranked)
    ties = JSON.parse(date.options[date.selectedIndex].dataset.ties)
    previous = date.selectedIndex ? JSON.parse(date.options[date.selectedIndex - 1].dataset.ranked) : null
    size.max = Object.values(ranked)[0].length
    size.value = size.defaultValue
    preview()
  }
  box.querySelector(".save-picks").addEventListener("click", () => {
    saveJson("selection-preview.json", {
      schema_version: 1,
      report_source: box.closest("section").querySelector("small").textContent,
      preview: selection
    })
  })
  date.addEventListener("change", loadDate)
  size.addEventListener("input", preview)
  box.querySelector("button").addEventListener("click", loadDate)
  loadDate()
  box.hidden = false
}

for (const box of document.querySelectorAll(".trail")) {
  const select = box.querySelector("select")
  const body = box.querySelector("tbody")
  const dates = JSON.parse(box.dataset.dates)
  function draw() {
    const history = JSON.parse(select.options[select.selectedIndex].dataset.ranks)
    body.replaceChildren()
    dates.forEach((date, index) => {
      const row = document.createElement("tr")
      const label = document.createElement("th")
      label.scope = "row"
      label.textContent = date
      row.append(label)
      for (const rank of history[index] ?? [null, null, null]) {
        const cell = document.createElement("td")
        const picked = rank !== null && rank <= Number(box.dataset.slots)
        if (picked) cell.className = "picked"
        cell.textContent = picked ? rank + " · In" : String(rank ?? "—")
        row.append(cell)
      }
      body.append(row)
    })
  }
  select.addEventListener("change", draw)
  draw()
  box.hidden = false
}

function windowLedger(periods, bps) {
  let capital = 100
  return periods.map(([gross, turnover], index) => {
    const opening = capital
    const traded = index === 0 ? 1 : turnover
    const fee = opening * traded * bps / 10000
    capital = (opening - fee) * (1 + gross)
    return {opening, gross, turnover:traded, fee, closing:capital}
  })
}

function lostEdges(portfolios, bps) {
  const benchmark = portfolios["All industries"]
  const net = row => (1 - row.turnover * bps / 10000) * (1 + row.gross) - 1
  const losses = []
  for (const [i, base] of benchmark.entries()) {
    for (const [name, path] of Object.entries(portfolios)) {
      if (name === "All industries") continue
      const row = path[i]
      const grossGap = row.gross - base.gross
      const netGap = net(row) - net(base)
      if (grossGap > 0 && row.turnover > base.turnover && netGap <= 0 && bps > 0) {
        losses.push({entry:row.entry, name, grossGap, netGap,
          turnover:row.turnover, benchmarkTurnover:base.turnover})
      }
    }
  }
  return losses
}

function windowDecline(values, rows) {
  let high = 0, peak = 0, trough = 0, worst = 0
  for (let i = 1; i < values.length; i++) {
    if (values[i] >= values[high]) high = i
    const drawdown = values[i] / values[high] - 1
    if (drawdown < worst) {
      worst = drawdown
      peak = high
      trough = i
    }
  }
  if (!trough) return "No decline"
  const label = i => i === 0 ? "Start" : rows[i - 1].entry
  const recovery = values.findIndex((v,i) => i > trough && v >= values[peak])
  return "Max drawdown " + (worst * 100).toFixed(2) + "% · " +
    label(peak) + " → " + label(trough) + " · " +
    (recovery < 0 ? "Unrecovered" : "Recovered " + label(recovery))
}

function drawWindowPaths(target, portfolios) {
  const paths = Object.entries(portfolios).map(([name, rows]) =>
    [name, [100, ...rows.map(r => r.closing)]])
  let low = 100, high = 100
  for (const [, values] of paths) for (const value of values) {
    low = Math.min(low, value)
    high = Math.max(high, value)
  }
  const y = v => high === low ? 40 : 75 - 70 * (v - low) / (high - low)
  const svgNode = (tag, attrs) => {
    const node = document.createElementNS("http://www.w3.org/2000/svg", tag)
    for (const [key, value] of Object.entries(attrs)) node.setAttribute(key, value)
    return node
  }
  for (const [name, values] of paths) {
    const figure = document.createElement("figure")
    const title = document.createElement("figcaption")
    title.textContent = name + " · " + values.at(-1).toFixed(2)
    const chart = svgNode("svg", {viewBox:"0 0 240 80", preserveAspectRatio:"none", "aria-hidden":"true"})
    const points = values.map((v,i) => (240 * i / (values.length - 1)) + "," + y(v)).join(" ")
    chart.append(svgNode("line", {x1:0, x2:240, y1:y(100), y2:y(100), stroke:"#677688", "stroke-dasharray":"4 3"}),
      svgNode("polyline", {points, stroke:"#00685a", fill:"none", "stroke-width":2.5, "vector-effect":"non-scaling-stroke"}))
    const range = document.createElement("div")
    range.textContent = "Low " + values.reduce((a,b) => Math.min(a,b)).toFixed(2) +
      " · High " + values.reduce((a,b) => Math.max(a,b)).toFixed(2)
    const timing = document.createElement("div")
    timing.textContent = windowDecline(values, portfolios[name])
    figure.append(title, chart, range, timing)
    target.append(figure)
  }
}

function breakEvenRate(periods) {
  // The first purchase makes positive terminal wealth strictly decreasing in the rate.
  const gross = reprice(periods, 0)
  if (gross < 0) return "Loss at zero cost"
  if (gross === 0) return "0.000"
  if (reprice(periods, 5000) >= 0) return "≥ 5000"
  let low = 0, high = 5000
  for (let i = 0; i < 48; i++) {
    const mid = (low + high) / 2
    if (reprice(periods, mid) >= 0) low = mid
    else high = mid
  }
  return low.toFixed(3)
}

function reprice(periods, bps) {
  return windowLedger(periods, bps).at(-1).closing / 100 - 1
}

for (const box of document.querySelectorAll(".fee-preview")) {
  const periods = JSON.parse(box.dataset.periods)
  const costs = box.querySelector("tbody")
  const saveWindow = box.querySelector(".save-window")
  let snapshot
  saveWindow.addEventListener("click", () => {
    if (snapshot) saveJson("rotation-window.json", snapshot)
  })
  const first = box.querySelector(".first")
  const last = box.querySelector(".last")
  const end = periods["All industries"].length - 1
  last.selectedIndex = end
  const earlier = box.querySelector(".earlier"), later = box.querySelector(".later")
  function shift(step) {
    first.selectedIndex += step
    last.selectedIndex += step
    preview()
  }
  earlier.addEventListener("click", () => shift(-1))
  later.addEventListener("click", () => shift(1))
  const input = box.querySelector("input")
  const output = box.querySelector("output")
  function preview() {
    const reversed = first.selectedIndex > last.selectedIndex
    earlier.disabled = reversed || first.selectedIndex === 0
    later.disabled = reversed || last.selectedIndex === end
    const charts = box.querySelector(".window-paths")
    charts.replaceChildren()
    costs.replaceChildren()
    const edgePanel = box.querySelector(".lost-edge")
    const edges = box.querySelector(".edge-rows")
    edgePanel.hidden = true
    edges.replaceChildren()
    box.querySelector(".edge-count").textContent = ""
    saveWindow.disabled = true
    snapshot = null
    const bps = Number(input.value)
    if (!input.value.trim() || !Number.isFinite(bps) || bps < 0 || bps >= 5000) {
      output.textContent = "Enter a rate from 0 up to, but excluding, 5000 bps."
      return
    }
    if (reversed) {
      output.textContent = "Choose a last entry on or after the first."
      return
    }
    const windowOf = path => path.slice(first.selectedIndex, last.selectedIndex + 1)
    const base = reprice(windowOf(periods["All industries"]), bps)
    const portfolios = {}
    output.textContent = Object.entries(periods).map(([name, path]) => {
      const selected = windowOf(path)
      const ledger = windowLedger(selected, bps)
      portfolios[name] = ledger.map((row, i) => ({
        entry:first.options[first.selectedIndex + i].textContent, ...row
      }))
      const paid = ledger.reduce((sum, row) => sum + row.fee, 0)
      const gross = windowLedger(selected, 0).at(-1).closing
      const ending = ledger.at(-1).closing
      const drag = gross - ending
      const tr = document.createElement("tr")
      for (const value of [name, gross, ending, paid, drag - paid, drag, breakEvenRate(selected)]) {
        const td = document.createElement("td")
        td.textContent = typeof value === "string" ? value : value.toFixed(4)
        tr.append(td)
      }
      costs.append(tr)
      const net = ending / 100 - 1
      const gap = 100 * (net - base)
      return name + " " + (100 * net).toFixed(3) + "%" +
        (name === "All industries" ? "" : " (" + (gap > 0 ? "+" : "") + gap.toFixed(3) + " pp)")
    }).join(" · ")
    drawWindowPaths(charts, portfolios)
    const lost = lostEdges(portfolios, bps)
    for (const row of lost) {
      const tr = document.createElement("tr")
      for (const value of [row.entry, row.name, (100 * row.grossGap).toFixed(4),
          (100 * row.netGap).toFixed(4), row.turnover.toFixed(4), row.benchmarkTurnover.toFixed(4)]) {
        const td = document.createElement("td")
        td.textContent = value
        tr.append(td)
      }
      edges.append(tr)
    }
    edgePanel.hidden = false
    box.querySelector(".edge-count").textContent = lost.length ?
      lost.length + " positive gross leads became ties or losses after costs." :
      "No positive gross lead disappeared at this rate."
    snapshot = {schema_version:1, report_source:box.closest("section").querySelector("small").textContent,
      cost_bps_per_side:bps, initial_capital:100, portfolios, lost_edges:lost}
    saveWindow.disabled = false
  }
  first.addEventListener("change", preview)
  last.addEventListener("change", preview)
  input.addEventListener("input", preview)
  box.querySelector(".restore-window").addEventListener("click", () => {
    first.selectedIndex = 0
    last.selectedIndex = end
    input.value = input.defaultValue
    preview()
  })
  preview()
  box.hidden = false
}

for (const box of document.querySelectorAll(".premiums")) {
  const results = JSON.parse(box.dataset.results)
  const ask = box.querySelector(".ask"), bid = box.querySelector(".bid")
  const output = box.querySelector("output")
  function show() {
    const change = 100 * ((bid.value - bid.defaultValue) - (ask.value - ask.defaultValue))
    const adjusted = Object.entries(results).map(([name, net]) => [name, net + change])
    if ([ask, bid].some(field => !field.value.trim() || Number(field.value) < 0) ||
        adjusted.some(([, net]) => !Number.isFinite(net))) {
      output.textContent = "Enter two finite non-negative quotes within range."
      return
    }
    output.textContent = ["Change per policy $" + change.toFixed(2),
      ...adjusted.map(([name, net]) => name + " net $" + net.toFixed(2))].join(" · ")
  }
  for (const field of [ask, bid]) field.addEventListener("input", show)
  box.querySelector("button").addEventListener("click", () => {
    for (const field of [ask, bid]) field.value = field.defaultValue
    show()
  })
  show()
  box.hidden = false
}

for (const box of document.querySelectorAll(".minimum")) {
  const orders = JSON.parse(box.dataset.orders)
  const input = box.querySelector("input")
  const output = box.querySelector("output")
  function preview() {
    const floor = Number(input.value)
    if (!input.value.trim() || !Number.isFinite(floor) || floor < 0) {
      output.textContent = "Enter a non-negative commission."
      return
    }
    output.textContent = Object.entries(orders).map(([name, {charges, net}]) => {
      const affected = charges.filter(fee => fee < floor)
      const extra = affected.reduce((sum, fee) => sum + (floor - fee), 0)
      if (!Number.isFinite(net - extra)) return name + " · amount out of range"
      return name + " · " + affected.length + " of " + charges.length +
        " orders affected · extra $" + extra.toFixed(2) + " · net $" + (net - extra).toFixed(2)
    }).join(String.fromCharCode(10))
  }
  input.addEventListener("input", preview)
  box.querySelector("button").addEventListener("click", () => {
    input.value = "0"
    preview()
  })
  preview()
  box.hidden = false
}

for (const box of document.querySelectorAll(".slippage")) {
  const fills = JSON.parse(box.dataset.fills)
  const input = box.querySelector("input")
  const output = box.querySelector("output")
  function preview() {
    const cents = Number(input.value)
    if (!input.value.trim() || !Number.isFinite(cents) || cents < 0) {
      output.textContent = "Enter a non-negative number of cents."
      return
    }
    output.textContent = Object.entries(fills).map(([name, {shares, net}]) => {
      const cost = cents / 100 * shares
      if (!Number.isFinite(net - cost)) return name + " · amount out of range"
      return name + " · " + shares + " shares traded · extra $" + cost.toFixed(2) +
        " · net $" + (net - cost).toFixed(2)
    }).join(String.fromCharCode(10))
  }
  input.addEventListener("input", preview)
  box.querySelector("button").addEventListener("click", () => {
    input.value = input.defaultValue
    preview()
  })
  preview()
  box.hidden = false
}

for (const box of document.querySelectorAll(".funding")) {
  const paths = JSON.parse(box.dataset.loans)
  const rate = box.querySelector("input")
  const capital = box.querySelector(".capital")
  const output = box.querySelector("output")
  const slip = box.querySelector(".fund-slip")
  const fields = [rate, capital, slip]
  const save = box.querySelector(".save-funding")
  let snapshot
  save.addEventListener("click", () => {
    if (snapshot) saveJson("hedge-funding.json", snapshot)
  })
  const intervals = box.querySelector("tbody")
  function preview() {
    intervals.replaceChildren()
    save.disabled = true
    snapshot = null
    if (fields.some(f => !f.value.trim() || !Number.isFinite(Number(f.value)) || Number(f.value) < 0)) {
      output.textContent = "Enter non-negative cash, annual rate and slippage."
      return
    }
    const policies = {}
    let valid = true
    output.textContent = Object.entries(paths).map(([name, path]) => {
      const ledger = []
      let interest = 0, perPoint = 0
      const charge = Number(slip.value) / 100
      let traded = 0
      for (const [i, [day, original, days]] of path.loans.entries()) {
        traded += path.volume[i]
        const deficit = charge ? Math.max(0, traded * charge - path.cash[i]) : original
        const borrowed = Math.max(0, deficit - Number(capital.value))
        const amount = borrowed * (Number(rate.value) / 36500) * days
        interest += amount
        perPoint += borrowed / 36500 * days
        ledger.push({from_close:day, days, original_cash:path.cash[i], shares_traded:path.volume[i],
          cumulative_slippage:traded * charge, deficit, borrowed, interest:amount})
        const tr = document.createElement("tr")
        for (const value of [name, day, days, deficit.toFixed(4), borrowed.toFixed(4),
                             Number.isFinite(amount) ? amount.toFixed(4) : "Out of range"]) {
          const td = document.createElement("td")
          td.textContent = String(value)
          tr.append(td)
        }
        intervals.append(tr)
      }
      const cost = (traded + path.volume.at(-1)) * charge
      const beforeInterest = path.net - cost
      const net = beforeInterest - interest
      if (!Number.isFinite(net)) valid = false
      policies[name] = {intervals:ledger, exit_shares_traded:path.volume.at(-1),
        original_net:path.net, total_slippage:cost, total_interest:interest, adjusted_net:net}
      const limit = beforeInterest < 0 ? "Loss before interest" :
        perPoint === 0 ? "No borrowing" :
        Number.isFinite(beforeInterest / perPoint) && Number.isFinite(perPoint) ?
          (beforeInterest / perPoint).toFixed(3) + "% annual" : "Out of range"
      return Number.isFinite(net) ? name + " · slippage $" + cost.toFixed(2) + " · interest $" + interest.toFixed(2) +
        " · net $" + net.toFixed(2) + " · break-even " + limit : name + " · amount out of range"
    }).join(String.fromCharCode(10))
    if (valid) {
      snapshot = {schema_version:1, report_source:box.closest("section").querySelector("small").textContent,
        currency:"USD", day_count:"ACT/365 simple", cash_available:Number(capital.value),
        annual_percent:Number(rate.value), cents_per_share:Number(slip.value), policies}
      save.disabled = false
    }
  }
  for (const field of fields) field.addEventListener("input", preview)
  box.querySelector("button").addEventListener("click", () => {
    for (const field of fields) field.value = field.defaultValue
    preview()
  })
  preview()
  box.hidden = false
}

for (const box of document.querySelectorAll(".band-preview")) {
  const cases = JSON.parse(box.dataset.cases)
  const closes = JSON.parse(box.dataset.closes)
  const dividends = JSON.parse(box.dataset.dividends)
  const saveBand = box.querySelector(".save-band")
  let snapshot
  saveBand.addEventListener("click", () => {
    if (snapshot) saveJson("hedge-preview.json", snapshot)
  })
  const trades = box.querySelector("tbody")
  const slider = box.querySelector("input")
  const stock = box.querySelector(".stock")
  const option = box.querySelector(".option")
  const output = box.querySelector("output")
  function preview() {
    snapshot = null
    saveBand.disabled = true
    trades.replaceChildren()
    const r = cases[Number(slider.value)]
    const charge = item => item.stock_notional * Number(stock.value) / 10000 + 2 * Number(option.value)
    const fees = charge(r)
    const net = r.gross_pnl - fees
    const change = net - (cases[0].gross_pnl - charge(cases[0]))
    if ([stock, option].some(field => !field.value.trim() || Number(field.value) < 0) ||
        !Number.isFinite(change) || !Number.isFinite(net)) {
      output.textContent = "Enter finite non-negative costs for both trades."
      return
    }
    const fills = []
    let previous = 0, priorReference = 0
    closes.forEach(([day, price], index) => {
      const exit = index === closes.length - 1
      const position = exit ? 0 : r.positions[index]
      const reference = exit ? 0 : cases[0].positions[index]
      const trade = position - previous
      const cost = Math.abs(trade) * price * Number(stock.value) / 10000 +
        (index === 0 || exit ? Number(option.value) : 0)
      const row = document.createElement("tr")
      const action = trade === 0 ? "Hold" : (trade > 0 ? "Buy " : "Sell ") + Math.abs(trade)
      const gap = previous - priorReference
      const move = index ? gap * (price - closes[index-1][1] + dividends[index]) : 0
      const saving = (Math.abs(reference - priorReference) - Math.abs(trade)) * price * Number(stock.value) / 10000
      for (const value of [day, reference, position, action, cost.toFixed(4), gap,
                           move.toFixed(4), saving.toFixed(4), (move + saving).toFixed(4)]) {
        const cell = document.createElement("td")
        cell.textContent = String(value)
        row.append(cell)
      }
      fills.push({date:day, close:price, dividend_per_share:dividends[index],
        zero_band_shares:reference, shares:position, trade, fees:cost,
        incoming_gap:gap, exposure_pnl:move, fees_saved:saving, daily_edge:move + saving})
      trades.append(row)
      previous = position
      priorReference = reference
    })
    snapshot = {schema_version:1, report_source:box.closest("section").querySelector("small").textContent,
      currency:"USD", band:r.band, stock_bps:Number(stock.value), option_fee:Number(option.value),
      gross_pnl:r.gross_pnl, fees, net_pnl:net, change_vs_zero:change, fills}
    saveBand.disabled = false
    output.textContent = [
      r.band + " share band", r.rebalances + " rebalances", r.volume + " shares traded",
      "Max gap " + r.max_gap + " shares", "Fees $" + fees.toFixed(2),
      "Net P&L $" + net.toFixed(2), "Change vs zero band $" + change.toFixed(2)
    ].join(" · ")
  }
  const limit = box.querySelector(".gap-limit")
  const result = box.querySelector(".gap-result")
  let candidate
  function compareTrading() {
    const allowed = cases.filter(item => item.max_gap <= Number(limit.value))
    candidate = allowed.sort((a,b) => a.stock_notional - b.stock_notional ||
      a.max_gap - b.max_gap || a.band - b.band)[0]
    result.textContent = "Limit " + limit.value + " shares · " + allowed.length +
      " eligible band" + (allowed.length === 1 ? "" : "s") + " · band " + candidate.band + " reached a gap of " + candidate.max_gap +
      " · $" + candidate.stock_notional.toFixed(2) + " traded · $" +
      (cases[0].stock_notional - candidate.stock_notional).toFixed(2) + " less than zero band"
  }
  limit.addEventListener("input", compareTrading)
  compareTrading()
  box.querySelector(".apply-gap").addEventListener("click", () => {
    slider.value = String(candidate.band)
    preview()
    slider.focus()
  })
  const fields = [slider, stock, option]
  for (const field of fields) field.addEventListener("input", preview)
  box.querySelector("button").addEventListener("click", () => {
    for (const field of fields) field.value = field.defaultValue
    preview()
  })
  preview()
  box.hidden = false
}

for (const panel of document.querySelectorAll(".inspect")) {
  const slider = panel.querySelector("input")
  const output = panel.querySelector("output")
  const readings = panel.querySelector("select").options
  const line = panel.parentElement.querySelector(".cursor")
  function showPeriod() {
    const index = Number(slider.value)
    const x = 640 * index / (readings.length - 1)
    line.setAttribute("x1", x)
    line.setAttribute("x2", x)
    line.setAttribute("visibility", "visible")
    output.textContent = readings[index].textContent
    slider.setAttribute("aria-valuetext", output.textContent)
  }
  slider.addEventListener("input", showPeriod)
  panel.hidden = false
  showPeriod()
}

for (const section of document.querySelectorAll("main section")) {
  const panels = Array.from(section.querySelectorAll("details"))
  if (panels.length < 2) continue
  const heading = section.querySelector("h2")
  const controls = document.createElement("div")
  controls.className = "filter jump"
  const select = document.createElement("select")
  select.setAttribute("aria-label", "Choose a table in " + heading.textContent)
  const search = document.createElement("input")
  search.type = "search"
  search.placeholder = "Find a table or column"
  search.setAttribute("aria-label", "Find a table or column in " + heading.textContent)
  const count = document.createElement("output")
  count.setAttribute("aria-live", "polite")
  const records = panels.map(panel => {
    const title = panel.querySelector("summary").textContent
    const names = Array.from(panel.querySelectorAll("table"), table => table.getAttribute("aria-label"))
    const columns = Array.from(panel.querySelectorAll("th"), cell => cell.textContent)
    return {panel, title, index: [title, ...names, ...columns].join(" ").toLowerCase()}
  })
  let matches
  const go = document.createElement("button")
  go.type = "button"
  go.textContent = "Open table"
  function findTables() {
    const terms = search.value.toLowerCase().trim().split(/\\s+/)
    matches = records.filter(record => terms.every(term => record.index.includes(term)))
    select.replaceChildren()
    for (const record of matches) {
      const option = document.createElement("option")
      option.textContent = record.title
      select.append(option)
    }
    go.disabled = select.disabled = !matches.length
    count.textContent = matches.length + " of " + panels.length + " tables"
  }
  search.addEventListener("input", findTables)
  search.addEventListener("keydown", event => {
    if (event.key === "Enter" && matches.length) go.click()
  })
  findTables()
  go.addEventListener("click", () => {
    const panel = matches[select.selectedIndex].panel
    panel.open = true
    panel.querySelector("summary").focus({preventScroll: true})
    panel.scrollIntoView({block: "start"})
  })
  controls.append(search, select, go, count)
  heading.after(controls)
  for (const panel of panels) {
    const back = document.createElement("button")
    back.type = "button"
    back.className = "back"
    back.textContent = "Back to table list"
    back.addEventListener("click", () => {
      search.focus({preventScroll: true})
      controls.scrollIntoView({block: "start"})
    })
    panel.append(back)
  }
}

function measurement(label) {
  const number = Number(label.replaceAll(",", "").replace(/[%×]$/, ""))
  return label && Number.isFinite(number) ? number : null
}

for (const box of document.querySelectorAll("details")) {
  const table = box.querySelector("table")
  if (!table || table.tBodies[0].rows.length < 2) continue
  const rows = Array.from(table.tBodies[0].rows)
  const text = rows.map(row => Array.from(row.cells, cell => cell.textContent.toLowerCase()))
  const controls = document.createElement("div")
  controls.className = "filter"
  const input = document.createElement("input")
  input.type = "search"
  input.placeholder = "Filter rows"
  input.setAttribute("aria-label", "Filter " + table.getAttribute("aria-label"))
  const column = document.createElement("select")
  column.setAttribute("aria-label", "Search column in " + table.getAttribute("aria-label"))
  const headings = Array.from(table.tHead.rows[0].cells, cell => cell.textContent)
  for (const label of ["All columns", ...headings]) {
    const option = document.createElement("option")
    option.textContent = label
    column.append(option)
  }
  const metrics = Array.from(table.tHead.rows[0].cells)
    .filter(cell => cell.hasAttribute("data-numeric")).map(cell => cell.cellIndex)
  const metric = document.createElement("select")
  metric.setAttribute("aria-label", "Numeric range for " + table.getAttribute("aria-label"))
  for (const name of ["No numeric range", ...metrics.map(i => headings[i])]) {
    const option = document.createElement("option")
    option.textContent = name
    metric.append(option)
  }
  const bounds = ["Minimum", "Maximum"].map(name => {
    const field = document.createElement("input")
    field.type = "number"
    field.step = "any"
    field.placeholder = name
    field.setAttribute("aria-label", name + " in displayed units")
    field.addEventListener("input", update)
    return field
  })
  function range() {
    const index = metrics[metric.selectedIndex - 1]
    if (index === undefined) return null
    const [min, max] = bounds.map(field => field.value === "" ? null : Number(field.value))
    return {index, column: headings[index], min, max}
  }
  metric.addEventListener("change", () => {
    for (const field of bounds) field.value = ""
    update()
  })
  const exact = document.createElement("input")
  exact.type = "checkbox"
  const match = document.createElement("label")
  match.append(exact, " Exact cell")
  const count = document.createElement("output")
  count.setAttribute("aria-live", "polite")
  const reset = document.createElement("button")
  reset.type = "button"
  reset.textContent = "Clear"
  const save = document.createElement("button")
  save.type = "button"
  save.textContent = "Save visible rows (JSON)"
  save.addEventListener("click", () => {
    const records = Array.from(table.tBodies[0].rows)
      .filter(row => !row.hidden)
      .map(row => Array.from(row.cells, cell => cell.textContent))
    if (!records.length) return
    const section = box.closest("section")
    const snapshot = {
      study: section.id,
      source: section.querySelector("small").textContent,
      table: table.getAttribute("aria-label"),
      filter: {column: headings[column.selectedIndex - 1] ?? null,
               query: input.value.trim(), exact: exact.checked},
      columns: headings,
      display_rows: records
    }
    if (range()) snapshot.filter.range = range()
    saveJson(section.id + "-visible-rows.json", snapshot)
  })
  function update() {
    const query = input.value.trim().toLowerCase()
    const limit = range()
    for (const field of bounds) field.hidden = !limit
    const invalid = limit && (bounds.some(field => field.validity.badInput) ||
      (limit.min !== null && limit.max !== null && limit.min > limit.max))
    let matches = 0
    rows.forEach((row, index) => {
      row.hidden = query !== "" && !text[index].some((cell, i) =>
        (column.selectedIndex === 0 || column.selectedIndex === i + 1) &&
        (exact.checked ? cell === query : cell.includes(query)))
      if (limit && !row.hidden) {
        const value = measurement(text[index][limit.index].trim())
        row.hidden = invalid || value === null || (limit.min !== null && value < limit.min) ||
          (limit.max !== null && value > limit.max)
      }
      if (!row.hidden) matches++
    })
    count.textContent = invalid ? "Check the numeric range" : matches + " of " + rows.length + " rows"
    const field = headings[column.selectedIndex - 1] ?? "All columns"
    const mode = exact.checked ? "exact" : "contains"
    const terms = query ? " · " + field + " " + mode + " “" + input.value.trim() + "”" : ""
    const interval = limit ? " · " + limit.column + " [" + (limit.min ?? "−∞") +
      ", " + (limit.max ?? "+∞") + "]" : ""
    count.setAttribute("data-filter", terms + interval)
    save.disabled = matches === 0
    reset.disabled = !limit && !input.value && !exact.checked && !column.selectedIndex
  }
  input.addEventListener("input", update)
  column.addEventListener("change", update)
  exact.addEventListener("change", update)
  reset.addEventListener("click", () => {
    input.value = ""
    exact.checked = false
    column.selectedIndex = metric.selectedIndex = 0
    for (const field of bounds) field.value = ""
    update()
    input.focus()
  })
  controls.append(column, input, match)
  if (metrics.length) controls.append(metric, ...bounds)
  controls.append(reset, count, save)
  table.parentElement.before(controls)
  update()
}

for (const table of document.querySelectorAll("table")) {
  const body = table.tBodies[0]
  if (!body || body.rows.length < 2) continue
  const original = Array.from(body.rows)
  const headers = table.querySelectorAll("th[data-numeric]")
  for (const header of headers) {
    const values = new Map(original.map(row => {
      const label = row.cells[header.cellIndex].textContent.trim()
      return [row, measurement(label)]
    }))
    const button = document.createElement("button")
    button.type = "button"
    button.textContent = header.textContent
    button.title = "Sort by displayed value. Select three times to restore original order."
    header.replaceChildren(button)
    button.addEventListener("click", () => {
      const state = header.getAttribute("aria-sort")
      for (const other of headers) other.removeAttribute("aria-sort")
      if (state === "descending") {
        body.replaceChildren(...original)
        return
      }
      const sign = state === "ascending" ? -1 : 1
      header.setAttribute("aria-sort", sign === 1 ? "ascending" : "descending")
      const sorted = original.slice().sort((left, right) => {
        const a = values.get(left), b = values.get(right)
        if (a === null || b === null) return Number(a === null) - Number(b === null)
        return sign * (a - b)
      })
      body.replaceChildren(...sorted)
    })
  }
}
"""


def entry_window(rows, start, end, *, require_returns):
    """Validate the source before restricting complete monthly cross-sections."""
    if start and end and start > end:
        raise ValueError("--from-entry must not follow --to-entry")
    entries = set()
    for entry, _, _ in rotation.cross_sections(rows, require_returns=require_returns):
        stamp = date.fromisoformat(entry)
        if (not start or stamp >= start) and (not end or stamp <= end):
            entries.add(entry)
    if not entries:
        raise ValueError("No entries in the selected date range")
    return [row for row in rows if row["entry"] in entries]


def score_age_panel(scores, limit):
    """Audit validated candidates in the selected window without reading outcomes."""
    if "score_date" not in scores[0]:
        if limit is not None:
            raise ValueError("--max-score-age requires score_date on every row")
        return ""
    data = []
    for row in scores:
        age = (date.fromisoformat(row["entry"]) - date.fromisoformat(row["score_date"])).days
        if limit is not None and age > limit:
            raise ValueError(f"Score for {row['asset']} at {row['entry']} is {age} days old "
                             f"and exceeds --max-score-age {limit}")
        data.append([row["entry"], [row["asset"].strip()], row["score_date"], age])
    data.sort(key=lambda item: -item[-1])
    return ("<details><summary>How old were the scores at entry?</summary>"
            "<p>Calendar days from the supplied score date to entry, oldest first. "
            "Includes all eligible candidates. These dates cannot establish a training cutoff.</p>"
            + table("Score age", ["Entry", "Industry", "Score date", "Age (days)"], data,
                    sortable=(3,)) + "</details>")


def render(args):
    sections = []
    start, end = getattr(args, "from_entry", None), getattr(args, "to_entry", None)
    trades = getattr(args, "trades", False)
    limit = getattr(args, "max_score_age", None)
    if limit is not None and (limit < 1 or args.study == "hedging"):
        raise ValueError("--max-score-age requires industry scores and a positive day count")
    if trades and args.study not in ("rotation", "both"):
        raise ValueError("--trades requires a rotation replay")
    if args.study == "hedging" and (start or end):
        raise ValueError("Entry dates apply only to industry scores")
    if args.study in ("picks", "both", "rotation"):
        picks = args.study == "picks"
        label, scores = source(args.industries, rotation.example, picks=picks)
        note = ""
        if start or end:
            scores = entry_window(scores, start, end, require_returns=not picks)
            note = f'<p>Selected entries from {escape(scores[0]["entry"])} to {escape(scores[-1]["entry"])}. '
            if not picks:
                note += "Replay starts in cash and charges for initial purchases. Each selected return covers its full holding period."
            note += "</p>"
        label += f' · {args.slots} slots · {escape(scores[0]["entry"])} to {escape(scores[-1]["entry"])}' if scores else ""
        if limit is not None:
            label += f" · maximum score age {limit} days"
        if not (start or end) and (limit is not None or (scores and "score_date" in scores[0])):
            scores = entry_window(scores, None, None, require_returns=not picks)
        ages = score_age_panel(scores, limit) if scores else ""
        if picks:
            panel = picks_panel(scores, args.slots)
            sections.append(("picks", "Industry selections", label, note + panel + ages))
        else:
            label += f" · {args.rotation_bps} bps per side"
            panel = rotation_panel(scores, args.slots, args.rotation_bps, trades=trades)
            sections.append(("rotation", "Industry rotation", label, note + panel + ages))
    if args.study in ("both", "hedging"):
        label, quotes = source(args.put, hedge.example)
        label += f" · band {args.threshold} · stock {args.stock_bps} bps · option fee USD {args.fee}"
        sections.append(("hedging", "ETF put hedging", label,
                         hedge_panel(quotes, args.threshold, args.stock_bps, args.fee)))
    title = " and ".join(item[1] for item in sections)
    nav = "".join(f'<a href="#{key}">{name}</a>' for key, name, _, _ in sections)
    body = "".join(f'<section id="{key}"><small>{i:02d} · {label}</small>'
                   f'<h2>{name}</h2>{panel}</section>'
                   for i, (key, name, label, panel) in enumerate(sections, 1))
    intro = ("Selections use saved scores only." if args.study == "picks" else
             "Signed bars start at the centre. Each chart has its own scale.")
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{title}</title><style>{STYLE}</style></head>
<body><main><header><small>Strategy comparison</small><h1>{title}</h1>
<p>{intro}
Built-in examples use synthetic data and cannot establish historical performance.
Open the tables you want to print. Table filters only change visible rows. Charts, totals and CSV downloads use the full data. JSON saves visible rows in display order. Select a marked column to sort by displayed value, again to reverse, then again to reset.</p>
<p class="print-note">Original report settings. Only expanded diagnostic tables are included.
Row filters do not change the summary figures.</p>
<nav>{nav}</nav></header>{body}</main><script>{FILTER_SCRIPT}</script></body></html>"""


def write_report(output, page, inputs):
    """Replace a complete HTML report without truncating any linked files."""
    if output.suffix.lower() != ".html" or output.is_symlink():
        raise ValueError("Choose a regular .html output file")
    if output.exists() and (not output.is_file() or any(
            path and output.samefile(path) for path in inputs)):
        raise ValueError("Choose an output file separate from the input CSVs")
    temporary = None
    try:
        with NamedTemporaryFile(mode="w", dir=output.parent, encoding="utf-8", delete=False) as f:
            temporary = Path(f.name)
            f.write(page)
        temporary.replace(output)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--study", choices=("both", "rotation", "hedging", "picks"), default="both",
                   help="Include only the chosen study or both by default")
    p.add_argument("--industries", type=Path)
    p.add_argument("--max-score-age", type=int,
                   help="Reject selected entries with any score older than this many calendar days")
    p.add_argument("--from-entry", type=date.fromisoformat, help="First eligible industry entry (YYYY-MM-DD)")
    p.add_argument("--to-entry", type=date.fromisoformat, help="Last eligible industry entry (YYYY-MM-DD)")
    p.add_argument("--put", type=Path)
    p.add_argument("--slots", type=int, default=10)
    p.add_argument("--trades", action="store_true", help="Include per-industry rebalance weights and costs")
    p.add_argument("--rotation-bps", type=float, default=5)
    p.add_argument("--threshold", type=int, default=5)
    p.add_argument("--stock-bps", type=float, default=1)
    p.add_argument("--fee", type=float, default=.65)
    p.add_argument("--output", type=Path, default=Path("report.html"))
    args = p.parse_args()
    if (args.study == "hedging" and args.industries) or (args.study in ("rotation", "picks") and args.put):
        p.error("Input CSV does not match the selected study")
    try:
        write_report(args.output, render(args), (args.industries, args.put))
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as exc:
        p.error(str(exc))
    print(args.output)


if __name__ == "__main__":
    main()
