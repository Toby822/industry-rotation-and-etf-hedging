"""Assess the opposite tail. One additional fixed test in a disjoint historical period."""

from statlib import write, OUT, boot, ci
from models import panel
from rotation import targets, account, annual
import pandas as pd, numpy as np
from sklearn.ensemble import RandomForestRegressor
from concurrent.futures import ThreadPoolExecutor


def estimate():
    datasets = {lab: panel(lab) for lab in ["49", "12", "ETF", "30"]}

    def model_year(y):
        lab = "30" if y < 1985 else "49"
        panels = (
            ["30"] if lab == "30" else ["49", "12"] + (["ETF"] if y >= 2010 else [])
        )
        fit = datasets[lab]
        cut = min(datasets[l]["signal"][datasets[l]["yr"] == y][0] for l in panels)
        train = np.where(fit["end"] < cut)[0][-120:]
        assert len(train) == 120 and fit["end"][train[-1]] < cut
        X = fit["x"][train].reshape(-1, 8)
        resp = {"loser": fit["rank"] <= fit["k"] / len(fit["raw"][0])}
        if lab == "30":
            resp.update(forest=fit["rank"], classifier=fit["hit"])
        maps = {}
        for name, tar in resp.items():
            rf = RandomForestRegressor(
                n_estimators=96,
                max_depth=5,
                min_samples_leaf=80,
                max_features=0.75,
                random_state=71,
                n_jobs=1,
            )
            rf.fit(X, tar[train].astype(float).ravel())
            for u in panels:
                d = datasets[u]
                maps[u, name] = rf.predict(d["x"][d["yr"] == y].reshape(-1, 8))
        return (
            dict(
                panel=lab,
                year=y,
                cut=cut,
                end=fit["end"][train[-1]],
                oldest=fit["signal"][train[0]],
                n=len(X),
            ),
            maps,
        )

    with ThreadPoolExecutor(max_workers=3) as ex:
        fitted = list(ex.map(model_year, [*range(1940, 1972), *range(1985, 2026)]))
    write("tail_training", [r[0] for r in fitted])
    base = pd.read_csv(OUT / "predictions.csv.gz")
    frames = []
    stats = []
    pred = []
    raw = []
    comparisons = []
    for lab in ["49", "30", "12", "ETF"]:
        d = datasets[lab]
        mask = d["yr"] >= d["first"]
        k = d["k"]
        y = d["y"][mask]
        n, m = y.shape
        monthly = np.column_stack([y + 1, np.ones(n)])
        if lab == "ETF":
            monthly[:, -1] = (
                d["px"][d["dates"].get_indexer(d["end"][mask]), -1]
                / d["px"][d["dates"].get_indexer(d["entry"][mask]), -1]
            )
        top = d["hit"][mask].astype(bool)
        bottom = d["rank"][mask] <= k / m
        assert np.all(top.sum(1) == k) and np.all(bottom.sum(1) == k)

        def forname(name):
            if name == "loser" or lab == "30":
                return np.concatenate(
                    [b[lab, name] for _, b in fitted if (lab, name) in b]
                ).reshape(n, m)
            return base[base.panel == lab][name].to_numpy().reshape(n, m)

        pwin = forname("classifier")
        plose = forname("loser")
        rank = forname("forest")
        assert np.isfinite(pwin + plose + rank).all()
        pred.append(
            pd.DataFrame(
                dict(
                    panel=lab,
                    entry=np.repeat(d["entry"][mask], m),
                    asset=np.tile(d["tick"][:-1], n),
                    p_top=pwin.ravel(),
                    p_bottom=plose.ravel(),
                    rank_score=rank.ravel(),
                    next_return=y.ravel(),
                    top=top.ravel().astype(int),
                    bottom=bottom.ravel().astype(int),
                )
            )
        )
        rec = {}
        for mod, scores in [
            ("forest", rank),
            ("classifier", pwin),
            ("difference", pwin - plose),
            ("volatile", d["x"][mask, :, 6]),
            ("momentum", d["raw"][mask]),
            ("skip", d["skip"][mask]),
            ("equal", rank),
        ]:
            t = targets(scores, d["eligible"][mask], k, k)
            if mod == "equal":
                t[:, :-1] = 1 / m
                t[:, -1] = 0
            # Express the exposure in slot equivalents. For equal weights this is an expectation.
            win = (top * t[:, :-1] * k).sum(1)
            lose = (bottom * t[:, :-1] * k).sum(1)
            volrank = (d["x"][mask, :, 6] * t[:, :-1]).sum(1)
            for fee in [0, 5, 25]:
                prev, turn, gross, net = account(t, monthly, fee)
                r = pd.DataFrame(
                    dict(
                        panel=lab,
                        model=mod,
                        signal=d["signal"][mask],
                        entry=d["entry"][mask],
                        end=d["end"][mask],
                        top=win,
                        bottom=lose,
                        gross=gross,
                        net=net,
                        turnover=turn,
                        volrank=volrank,
                    )
                )
                stats.append(
                    dict(
                        panel=lab,
                        model=mod,
                        bps=fee,
                        slots=k,
                        top=win.mean(),
                        bottom=lose.mean(),
                        volrank=volrank.mean(),
                        **annual(r)
                    )
                )
                if fee == 5:
                    frames.append(r)
                    rec[mod] = r
                    if mod in ["difference", "classifier", "forest", "skip"]:
                        ii, jj = np.nonzero(t + prev)
                        raw.append(
                            pd.DataFrame(
                                dict(
                                    panel=lab,
                                    model=mod,
                                    entry=d["entry"][mask][ii],
                                    asset=np.array(d["tick"])[jj],
                                    target=t[ii, jj],
                                    before=prev[ii, jj],
                                    trade=t[ii, jj] * (1 - turn[ii] * 0.0005)
                                    - prev[ii, jj],
                                    asset_return=monthly[ii, jj] - 1,
                                )
                            )
                        )
        for mod, ref in [
            ("classifier", "forest"),
            ("difference", "classifier"),
            ("difference", "forest"),
            ("classifier", "volatile"),
            ("difference", "skip"),
        ]:
            g = rec[mod]
            h = rec[ref]
            x = np.column_stack(
                [
                    g.top - h.top,
                    g.bottom - h.bottom,
                    (g.net - h.net) * 1200,
                    (g.turnover - h.turnover) * 12,
                    g.volrank - h.volrank,
                ]
            )
            for block in [6, 12, 24]:
                dist = boot(x, block)
                for j, metric in enumerate(
                    ["top", "bottom", "annual_mean_pp", "annual_turn", "volrank"]
                ):
                    comparisons.append(
                        dict(
                            panel=lab,
                            model=mod,
                            base=ref,
                            measure=metric,
                            block=block,
                            change=x[:, j].mean(),
                            **ci(dist[:, j])
                        )
                    )
    write("tail_scores", stats)
    write("tail_pairs", comparisons)
    write("tail_months", pd.concat(frames), True)
    write("tail_predictions", pd.concat(pred), True)
    write("tail_orders", pd.concat(raw), True)


if __name__ == "__main__":
    estimate()
