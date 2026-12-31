import unittest
from pathlib import Path

import hedge
import report
import rotation


class ReportTests(unittest.TestCase):
    def test_compound_drag(self):
        gross, net, turnover = report.portfolio_totals([
            dict(gross=.1, net=.09, turnover=1),
            dict(gross=-.1, net=-.12, turnover=2)])
        self.assertAlmostEqual(gross, -.01)
        self.assertAlmostEqual(net, 1.09 * .88 - 1)
        self.assertEqual(turnover, 3)
        self.assertIn("<td>0.00</td>", report.rotation_panel(rotation.example(), 10, 0))

    def test_attribution_for_each_policy(self):
        for policy in ("lag", "gamma", "band"):
            for bps, fee in [(0, 0), (10, .75)]:
                path = list(hedge.replay(hedge.example(), policy, 5, bps, fee))
                stock, put, income, costs, net = report.hedge_totals(path)
                self.assertAlmostEqual(stock + put + income - costs, net)
                self.assertEqual(costs == 0, bps == 0)

    def test_zero_and_negative_bars(self):
        flat = report.bars("Flat", {"A": 0}, ".2f")
        self.assertIn("width:0.00000%", flat)
        mixed = report.bars("Mixed", {"A": -1, "B": 2}, ".2f")
        self.assertIn("left:25.00000%;width:25.00000%", mixed)
        self.assertIn("left:50.00000%;width:50.00000%", mixed)

    def test_asset_labels_are_text(self):
        row = dict(next(rotation.example()), asset="<script>alert(1)</script>")
        page = report.rotation_panel([row], 1, 5)
        self.assertNotIn("<script>", page)
        self.assertIn("&lt;script&gt;", page)

    def test_csv_and_builtin_panels_match(self):
        for name, example, panel, params in [
            ("put.csv", hedge.example, report.hedge_panel, (5, 1, .65)),
            ("industries.csv", rotation.example, report.rotation_panel, (10, 5)),
        ]:
            _, rows = report.source(Path(__file__).parent / "examples" / name, example)
            self.assertEqual(panel(rows, *params), panel(list(example()), *params))

    def test_drawdown_includes_initial_capital_and_resets_at_new_peak(self):
        curve = list(report.wealth_path([{"net": r} for r in (-.2, .5, -.25, 0)]))
        for (value, dd), (expected, loss) in zip(curve, [(80, -.2), (120, 0), (90, -.25), (90, -.25)]):
            self.assertAlmostEqual(value, expected)
            self.assertAlmostEqual(dd, loss)

    def test_flat_wealth_chart(self):
        chart = report.wealth_chart({"A": [(100, 0)]})
        self.assertIn("0.000,145.000 640.000,145.000", chart)
        self.assertIn("A 100.00", chart)

    def test_band_sweep_includes_custom_threshold_and_matches_gamma(self):
        sweep = list(report.band_sweep(hedge.example(), 7, 1, .65))
        self.assertEqual([r["band"] for r in sweep], [0, 2, 5, 7, 10, 20])
        gamma = list(hedge.replay(hedge.example(), "gamma"))
        self.assertEqual(sweep[0]["net"], gamma[-1]["net_pnl"])
        for r in sweep:
            self.assertAlmostEqual(r["saved"] + r["fees"], sweep[0]["fees"])
            self.assertAlmostEqual(r["net"] - r["change"], sweep[0]["net"])

    def test_wide_band_counts_only_intermediate_rebalances(self):
        sweep = list(report.band_sweep(hedge.example(), 100, 0, .75))
        self.assertEqual(sweep[-1]["volume"], 90)
        self.assertEqual(sweep[-1]["rebalances"], 0)
        self.assertEqual(sweep[-1]["fees"], 1.5)
        self.assertEqual(sweep[-1]["saved"], 0)

    def test_repricing_matches_full_replay_at_each_cost(self):
        paths = {}
        for r in rotation.rotation(rotation.example(), 7, 3.5, benchmark=True):
            paths.setdefault(r["rule"], []).append(r)
        grid = list(report.fee_scenarios(paths, 3.5))
        self.assertEqual([cost for cost, _ in grid], [0, 3.5, 5, 10, 25, 50])
        for cost, values in grid:
            replay = list(rotation.rotation(rotation.example(), 7, cost, benchmark=True))
            for rule, value in values.items():
                path = [r for r in replay if r["rule"] == rule]
                self.assertAlmostEqual(value, report.portfolio_totals(path)[1])
        self.assertEqual(len(list(report.fee_scenarios(paths, 5))), 5)

    def test_downloads_round_trip_unrounded_numbers(self):
        import csv
        import io
        import re
        from urllib.parse import unquote

        page = report.rotation_panel(rotation.example(), 10, 3.5)
        page += report.hedge_panel(hedge.example(), 7, 2, .75)
        files = {}
        for name, payload in re.findall(r'download="(.*?)\.csv" href="data:text/csv;charset=utf-8,([^"]+)"', page):
            files[name] = list(csv.DictReader(io.StringIO(unquote(payload))))
        self.assertEqual(set(files), {"portfolios", "fee-scenarios", "hedges", "bands", "monthly-gaps", "cash-flows", "wealth-paths", "daily-stock"})
        self.assertEqual(len(files["cash-flows"]), 18)
        self.assertEqual(files["cash-flows"][-1]["closing_cash"], files["hedges"][-1]["net_pnl"])
        self.assertEqual(len(files["portfolios"]), 4)
        selected = [r for r in files["fee-scenarios"] if r["selected"] == "1"]
        self.assertEqual(len(selected), 4)
        for scenario, rule in zip(selected, files["portfolios"]):
            self.assertEqual(scenario["net_return"], rule["net_return"])
        chosen = [r for r in files["bands"] if r["selected"] == "1"]
        self.assertEqual(len(chosen), 1)
        self.assertEqual(chosen[0]["net"], files["hedges"][-1]["net_pnl"])
        self.assertEqual(float(chosen[0]["net"]), list(hedge.replay(hedge.example(), "band", 7, 2, .75))[-1]["net_pnl"])

    def test_selection_overlap_ignores_benchmark_and_holding_order(self):
        paths = {name: [dict(entry="2025-01-01", holdings=list(assets))]
                 for name, assets in [("Rank", "ABC"), ("Top probability", "CBD"),
                                      ("Top − bottom", "EBF"), ("All industries", "ABCDEFG")]}
        self.assertEqual(list(report.overlap_rows(paths)),
                         [["2025-01-01", 6, 2, 1, 1, 1, ["B"]]])
        paths["Rank"][0]["entry"] = "2025-02-01"
        with self.assertRaisesRegex(ValueError, "different dates"):
            list(report.overlap_rows(paths))

    def test_no_overlap_shows_zero(self):
        paths = {name: [dict(entry="2025-01-01", holdings=[name])]
                 for name in ["Rank", "Top probability", "Top − bottom"]}
        self.assertEqual(next(report.overlap_rows(paths))[1:], [3, 0, 0, 0, 0, "—"])

    def test_band_attribution_reconciles_with_exit_and_dividends(self):
        quotes = list(hedge.example())
        quotes[-1]["dividend"] = .5
        for size in (0, 5, 100):
            band = list(hedge.replay(quotes, "band", size, 7))
            gamma = list(hedge.replay(quotes, "gamma", size, 7))
            parts = list(report.band_attribution(band, gamma))
            self.assertEqual(parts[0][1], 0)
            self.assertAlmostEqual(parts[-1][3], .5 * (band[-2]["position"] - gamma[-2]["position"]))
            self.assertAlmostEqual(sum(r[-1] for r in parts),
                                   band[-1]["net_pnl"] - gamma[-1]["net_pnl"])
            if size == 0:
                self.assertTrue(all(r[-1] == 0 for r in parts))

    def test_stock_fee_grid_matches_fresh_trades_including_exit(self):
        modes = ("lag", "gamma", "band")
        paths = {k: list(hedge.replay(hedge.example(), k, 7, 3.5, .95)) for k in modes}
        rates = list(report.stock_fee_grid(paths, 3.5, .95))
        self.assertEqual([r for r, _ in rates], [0, 1, 3.5, 5, 10, 25])
        for rate, pnls in rates:
            for mode in modes:
                ledger = list(hedge.replay(hedge.example(), mode, 7, rate, .95))
                self.assertAlmostEqual(pnls[mode], ledger[-1]["net_pnl"])

    def test_quote_coverage_counts_only_decisions(self):
        for n in (0, 2, 5):
            quotes = list(hedge.example())
            for i, r in enumerate(quotes[:-1]):
                r["late"] = "" if i < n else r["close"]
            page = report.hedge_panel(quotes, 5, 1, .65)
            self.assertIn(f"{n} of 5 decisions", page)
            self.assertEqual(page.count("Lag fallback"), n)
            self.assertEqual(page.count('class="shares"'), 15)

    def test_score_dates_checked_before_selection(self):
        rows = list(rotation.example())
        dated = [dict(row, score_date="2024-12-31") for row in rows]
        self.assertEqual(list(rotation.rotation(rows)), list(rotation.rotation(dated)))
        self.assertIn("Signal timing is unverified", report.rotation_panel(rows, 10, 5))
        self.assertIn("precede entry", report.rotation_panel(dated, 10, 5))
        for bad in ("", "2025-01-02", "2025-01-03", None):
            with self.assertRaisesRegex(ValueError, "score_date"):
                list(rotation.rotation([dict(dated[0], score_date=bad)] + dated[1:]))
        with self.assertRaisesRegex(ValueError, "every row"):
            list(rotation.rotation(dated[:-1] + rows[-1:]))

    def test_turnover_decomposition_uses_drift_and_membership(self):
        rows = [dict(entry=d, asset=a, rank_score=1, p_top=.2, p_bottom=.2, next_return=r)
                for d, cross in [("2025-01-02", [("A", 1), ("B", 0)]),
                                 ("2025-02-03", [("B", 0), ("C", 0)])]
                for a, r in cross]
        path = list(rotation.rotation(rows, 2, benchmark=True))
        for row in path:
            self.assertAlmostEqual(row["opened"] + row["closed"] + row["resized"], row["turnover"])
        self.assertEqual(path[0]["opened"], 1)
        self.assertAlmostEqual(path[-1]["opened"], .5)
        self.assertAlmostEqual(path[-1]["closed"], 2/3)
        self.assertAlmostEqual(path[-1]["resized"], 1/6)

    def test_monthly_comparison_uses_net_returns_and_excludes_ties(self):
        dates = ["2025-01-02", "2025-02-03", "2025-03-03"]
        paths = {name: [dict(entry=d, net=r) for d, r in zip(dates, returns)]
                 for name, returns in [("Rank", [.1, .02, -.05]), ("All industries", [.1, .01, 0])]}
        rows = list(report.monthly_gaps(paths))
        self.assertEqual([r["entry"] for r in rows], dates)
        self.assertAlmostEqual(rows[1]["gap"], .01)
        self.assertIn("<td>Periods ahead</td><td>1</td>", report.monthly_panel(paths))
        paths["Rank"][0]["entry"] = "2025-01-03"
        with self.assertRaises(ValueError):
            list(report.monthly_gaps(paths))

    def test_standalone_reports_omit_other_dataset(self):
        from types import SimpleNamespace
        for study, excluded in [("rotation", "hedging"), ("hedging", "rotation")]:
            args = SimpleNamespace(study=study, industries=None, put=None, slots=10,
                                   rotation_bps=5, threshold=5, stock_bps=1, fee=.65)
            if study == "rotation":
                args.put = Path("unused-put.csv")
            else:
                args.industries = Path("unused-industries.csv")
            page = report.render(args)
            self.assertEqual(page.count("<section "), 1)
            self.assertIn(f'href="#{study}"', page)
            self.assertNotIn(f'id="{excluded}"', page)
            self.assertNotIn("unused-", page)
            self.assertEqual('download="hedges.csv"' in page, study == "hedging")
            self.assertEqual('download="portfolios.csv"' in page, study == "rotation")

    def test_recovery_from_worst_drawdown(self):
        self.assertIsNone(report.worst_drawdown([(100, 0), (105, 0)]))
        self.assertEqual(report.worst_drawdown([(80, -.2), (99, -.01)]), (0, 1, None))
        self.assertEqual(report.worst_drawdown([(80, -.2), (100, 0)]), (0, 1, 2))
        path = [(120, 0), (120, 0), (90, -.25), (100, -1/6), (125, 0), (120, -.04)]
        self.assertEqual(report.worst_drawdown(path), (2, 3, 5))

    def test_coverage_reports_gaps_across_years_without_imputation(self):
        rows = [dict(next(rotation.example()), entry=day, next_return=.1)
                for day in ("2024-11-01", "2025-02-03", "2025-04-02")]
        page = report.rotation_panel(rows, 1, 0)
        self.assertIn("Missing entry months · 3", page)
        self.assertIn("<td>2024-11-01</td><td>2025-02-03</td><td>2</td>", page)
        self.assertIn("33.100%", page)
        self.assertNotIn("Missing entry months", report.rotation_panel(rotation.example(), 10, 0))

    def test_adjacent_december_and_january_have_no_gap(self):
        rows = [dict(entry=day, holdings=["X"]) for day in ("2024-12-30", "2025-01-02")]
        self.assertNotIn("Missing entry months", report.coverage_panel(rows))

    def test_cash_reconciliation_resets_for_each_policy(self):
        paths = {k: list(hedge.replay(hedge.example(), k)) for k in ("gamma", "lag")}
        flows = list(report.cash_flows(paths))
        for start in (0, 6):
            block = flows[start:start+6]
            self.assertEqual(block[0]["opening_cash"], 0)
            self.assertLess(block[0]["stock_flow"], 0)
            self.assertGreater(block[-1]["stock_flow"], 0)
            self.assertGreater(block[2]["dividends"], 0)
            for row in block:
                self.assertAlmostEqual(row["opening_cash"] + row["cash_change"], row["closing_cash"])
            self.assertAlmostEqual(sum(r["cash_change"] for r in block),
                                   paths[block[0]["policy"]][-1]["net_pnl"])

    def test_put_comparison_cancels_common_fees_and_option_prices(self):
        differences = []
        for fee, bid in ((0, 1), (3.5, 5.1)):
            rows = list(hedge.example())
            rows[-1]["put_bid"] = bid
            path = list(hedge.replay(rows, "band", 5, 2, fee))
            mode, base, gross, change = next(report.put_comparison({"band": path}, fee))
            self.assertAlmostEqual(base, 100 * (bid - 3.2) - 2 * fee)
            self.assertAlmostEqual(change, gross - sum(abs(r["trade"]) * r["close"] * .0002 for r in path))
            differences.append(change)
        self.assertAlmostEqual(*differences)

    def test_lagged_greeks_must_match_the_previous_observation(self):
        rows = list(hedge.example())
        dates = ["2025-02-28"] + [r["date"] for r in rows[:4]] + [""]
        dated = [dict(r, greeks_date=d) for r, d in zip(rows, dates)]
        self.assertEqual(list(hedge.replay(dated)), list(hedge.replay(rows)))
        self.assertIn("Lag timing is unverified", report.hedge_panel(rows, 5, 1, .65))
        for i, bad in ((0, "2025-03-03"), (1, "2025-02-28"), (2, "2025-03-06"), (3, "")):
            changed = dated.copy()
            changed[i] = dict(changed[i], greeks_date=bad)
            with self.assertRaisesRegex(ValueError, "greeks_date"):
                list(hedge.replay(changed))
        with self.assertRaisesRegex(ValueError, "greeks_date"):
            list(hedge.replay([rows[0]] + dated[1:]))

    def test_active_contributions_include_omitted_industries(self):
        effects = report.active_contributions({"A": .06, "B": -.03, "C": .09}, ["A"])
        self.assertAlmostEqual(effects["A"], .04)
        self.assertAlmostEqual(effects["B"], .01)
        self.assertAlmostEqual(effects["C"], -.03)
        self.assertAlmostEqual(sum(effects.values()), .06 - (.06 - .03 + .09) / 3)
        self.assertEqual(report.active_contributions({"A": .1}, ["A"]), {"A": 0})
        page = report.rotation_panel(rotation.example(), 49, 5)
        self.assertNotIn("(omitted)", page)
        self.assertIn("Active return drivers", page)

    def test_size_scenarios_respect_universe_and_report_total_loss(self):
        rows = [dict(next(rotation.example()), asset=asset, rank_score=score, next_return=ret)
                for asset, score, ret in [("A", 1, -1), ("B", 0, .2)]]
        page = report.rotation_panel(rows, 2, 5)
        self.assertIn("Wipeout in at least one rule", page)
        self.assertNotIn("<td>5</td><td>Rank</td>", page)
        self.assertIn("<td>2 (selected)</td><td>Rank</td>", page)
        with self.assertRaises(rotation.PortfolioWipeout):
            report.rotation_panel(rows, 1, 5)

    def test_size_scenario_uses_replayed_costs(self):
        rows = list(rotation.example())
        page = report.rotation_panel(rows, 8, 15)
        rank = [r for r in rotation.rotation(rows, 5, 15) if r["rule"] == "rank"]
        net = report.portfolio_totals(rank)[1]
        self.assertIn(f"<td>5</td><td>Rank</td><td>{net:+.3%}</td>", page)

    def test_rank_ic_handles_ties_and_undefined_cross_sections(self):
        self.assertEqual(report.midranks([5, 3, 3, 4]), [4, 1.5, 1.5, 3])
        self.assertAlmostEqual(report.rank_ic([1, 1, 2], [1, 2, 3]), 3**.5 / 2)
        self.assertAlmostEqual(report.rank_ic([1, 2, 3], [3, 2, 1]), -1)
        self.assertIsNone(report.rank_ic([2, 2], [1, 2]))
        self.assertIsNone(report.rank_ic([1], [2]))

    def test_rank_diagnostic_uses_whole_universe(self):
        rows = [dict(next(rotation.example()), asset=str(i), rank_score=i, next_return=.01*i)
                for i in range(3)]
        self.assertIn("<td>3</td><td>+1.000</td><td>—</td><td>—</td>",
                      report.rotation_panel(rows, 1, 5))

    def test_report_search_does_not_embed_csv_values_in_script(self):
        from types import SimpleNamespace
        from tempfile import TemporaryDirectory
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "scores.csv"
            path.write_text("entry,asset,rank_score,p_top,p_bottom,next_return\n"
                            "2025-01-01,</script><script>bad()</script>,1,.3,.2,.1\n")
            page = report.render(SimpleNamespace(study="rotation", industries=path, slots=1, rotation_bps=5))
        self.assertEqual(page.count("<script>"), 1)
        self.assertNotIn("bad()", page.split("<script>")[1])
        self.assertIn("Table filters only change visible rows", page)

    def test_report_writes_preserve_linked_inputs(self):
        from tempfile import TemporaryDirectory
        with TemporaryDirectory() as tmp:
            source = Path(tmp) / "source.csv"
            source.write_text("original")
            output = Path(tmp) / "report.html"
            output.hardlink_to(source)
            with self.assertRaises(ValueError):
                report.write_report(output, "new", (None, source))
            self.assertEqual(source.read_text(), "original")
            output.unlink()
            output.symlink_to(source)
            with self.assertRaises(ValueError):
                report.write_report(output, "new", (None, source))
            self.assertEqual(source.read_text(), "original")

    def test_failed_replacement_preserves_previous_report(self):
        from tempfile import TemporaryDirectory
        from unittest.mock import patch
        with TemporaryDirectory() as tmp:
            output = Path(tmp) / "report.html"
            report.write_report(output, "previous", ())
            with patch.object(Path, "replace", side_effect=OSError("failed")):
                with self.assertRaises(OSError):
                    report.write_report(output, "partial", ())
            self.assertEqual(output.read_text(), "previous")
            self.assertEqual(list(Path(tmp).iterdir()), [output])
            report.write_report(output, "complete", ())
            self.assertEqual(output.read_text(), "complete")

    def test_replacements_distinguish_missing_from_lower_ranked_assets(self):
        path = [dict(entry="2025-01-02", holdings=list("ABC")),
                dict(entry="2025-02-03", holdings=list("ECD"))]
        universe = [path[0], dict(entry="2025-02-03", holdings=list("ACDE"))]
        initial, change = report.membership_changes(path, universe)
        self.assertEqual(initial[1:], (list("ABC"), [], [], []))
        self.assertEqual(change[1:], (["D", "E"], ["C"], ["A"], ["B"]))
        universe[-1]["entry"] = "2025-03-03"
        with self.assertRaises(ValueError):
            list(report.membership_changes(path, universe))

    def test_selection_boundary_tracks_ties_and_full_selection(self):
        signals = {a: {"rank_score": v} for a, v in zip("DCBA", [1, 1, 1, 2])}
        score = rotation.scoring_rules()["rank"]
        self.assertEqual(report.selection_boundary(signals, 2, score), ("B", "C", 0, 3))
        self.assertEqual(report.selection_boundary(signals, 1, score), ("A", "B", 1, 0))
        self.assertEqual(report.selection_boundary(signals, 4, score), ("D", None, None, 0))

    def test_selection_report_without_outcomes(self):
        from tempfile import TemporaryDirectory
        from types import SimpleNamespace
        with TemporaryDirectory() as folder:
            path = Path(folder) / "signals.csv"
            csv = ("entry,asset,rank_score,p_top,p_bottom,score_date\n"
                   "2025-01-02,A&B,1,.1,.2,2025-01-01\n"
                   "2025-01-02,B,0,.4,.2,2025-01-01\n")
            path.write_text(csv)
            args = SimpleNamespace(study="picks", industries=path, slots=1)
            page = report.render(args)
            self.assertIn("100.000%", page)
            self.assertIn("A&amp;B", page)
            self.assertIn("Selection boundary", page)
            self.assertNotIn("Wealth", page)
            self.assertNotIn("download=", page)
            path.write_text(csv.replace("2025-01-01", "2025-01-02"))
            with self.assertRaisesRegex(ValueError, "must precede"):
                report.render(args)

    def test_picks_ignore_future_data(self):
        rows = list(rotation.example())
        page = report.picks_panel(rows, 5)
        self.assertIn("Score dates unavailable", page)
        self.assertEqual(page, report.picks_panel([dict(r, next_return="unknown") for r in rows], 5))


    def test_quote_outages_replay_subsequent_trades(self):
        rows = list(hedge.example())
        base = {m: list(hedge.replay(rows, m, 10, 0, 0)) for m in ("gamma", "band")}
        cases = list(report.quote_outages(rows, base, 10, 0, 0))
        self.assertEqual(len(cases), 8)
        self.assertEqual(cases[0][:4], ("2025-03-03", "gamma", 45, 50))
        self.assertAlmostEqual(cases[0][-1], 5)  # Five extra shares earn one dollar each.
        self.assertEqual(rows[0]["late"], 100.2)
        self.assertFalse(any(r[0] == rows[3]["date"] for r in cases))
        self.assertIn("No late quotes", report.hedge_panel([dict(r, late="") for r in rows], 5, 1, .65))

    def test_band_outage_persists_until_next_rebalance(self):
        rows = list(hedge.example())
        base = {m: list(hedge.replay(rows, m, 100, 0, 0)) for m in ("gamma", "band")}
        case = list(report.quote_outages(rows, base, 100, 0, 0))[1]
        self.assertEqual(case[4], 10)
        self.assertAlmostEqual(case[-1], 5 * (96 - 100 + .3))


    def test_funding_includes_weekends_but_excludes_terminal_deficit(self):
        path = [dict(date=f"2025-03-{day}", cash=cash) for day, cash in
                [("06", -365), ("07", -730), ("10", 200), ("11", -730), ("12", -1000)]]
        peak, first, days, per_point = report.funding_exposure(path)
        self.assertEqual((peak, first, days), (730, "2025-03-07", 5))
        self.assertAlmostEqual(per_point, .09)
        self.assertEqual(report.funding_exposure(path[2:4]), (0, None, 0, 0))

    def test_funding_does_not_change_reported_cash(self):
        path = list(hedge.replay(hedge.example()))
        original = [r.copy() for r in path]
        panel = report.funding_panel({"gamma": path})
        self.assertIn("Days funded", panel)
        self.assertIn("<td>7</td>", panel)
        self.assertEqual(original, path)


    def test_early_exit_uses_incoming_shares_dividends_and_only_one_unwind(self):
        rows = list(hedge.example())
        rows[2]["put_bid"] = 4
        def scenarios():
            path = list(hedge.replay(rows, "lag", 5, 10, .75))
            return list(report.early_exits(rows, {"lag": path}, 10, .75))
        cases = scenarios()
        self.assertEqual(len(cases), 1)
        # Buy 50, sell one, liquidate 49. Include the dividend on those 49.
        expected = 80 - 5000 + 101 + 49 * 98.3 - (5000 + 101 + 49 * 98) * .001 - 1.50
        self.assertAlmostEqual(cases[0][2][0], expected)
        rows[2]["prior_delta"] = -1
        rows[-1]["put_bid"] = 500
        self.assertEqual(scenarios(), cases)

    def test_early_exit_displays_zero_bid_and_rejects_invalid_marks(self):
        rows = list(hedge.example())
        self.assertIn("optional put bids", report.hedge_panel(rows, 5, 1, .65))
        rows[1]["put_bid"] = "0"
        page = report.hedge_panel(rows, 5, 1, .65)
        self.assertIn("2025-03-10 (scheduled)", page)
        for value in ("-1", "nan", "inf"):
            rows[1]["put_bid"] = value
            with self.assertRaises(ValueError):
                report.hedge_panel(rows, 5, 1, .65)


    def test_entry_window_restarts_from_cash_with_complete_cross_sections(self):
        from datetime import date
        day = date(2025, 2, 2)
        rows = report.entry_window(list(rotation.example()), day, day, require_returns=True)
        self.assertEqual(len(rows), 49)
        self.assertEqual({r["entry"] for r in rows}, {"2025-02-02"})
        for trade in rotation.rotation(rows, 5, 10, benchmark=True):
            self.assertAlmostEqual(trade["turnover"], 1)
            self.assertAlmostEqual(trade["net"], (1 + trade["gross"]) * .999 - 1)

    def test_entry_filter_validates_excluded_rows(self):
        from datetime import date
        start = date(2025, 2, 2)
        rows = list(rotation.example())
        rows[0]["next_return"] = "nan"
        with self.assertRaisesRegex(ValueError, "holding return"):
            report.entry_window(rows, start, None, require_returns=True)
        self.assertEqual(len(report.entry_window(rows, start, None, require_returns=False)), 98)
        rows = [dict(r, score_date="2025-01-02") for r in rows]
        with self.assertRaisesRegex(ValueError, "must precede"):
            report.entry_window(rows, start, None, require_returns=False)

    def test_reversed_and_empty_entry_ranges(self):
        from datetime import date
        start = date(2026, 1, 1)
        for end in (date(2025, 1, 1), None):
            with self.assertRaises(ValueError):
                report.entry_window(list(rotation.example()), start, end, require_returns=True)


    def test_sort_controls_only_on_designated_measurements(self):
        markup = report.table("Example", ["Code", "Return"], [["012", "-2%"], ["2", "10%"]],
                              sortable=(1,))
        self.assertIn('<th scope="col">Code</th><th scope="col" data-numeric>Return</th>', markup)
        self.assertIn('data-numeric>Drawdown', report.rotation_panel(rotation.example(), 5, 5))
        self.assertIn('data-numeric>Cash', report.hedge_panel(hedge.example(), 5, 1, .65))


    def test_table_navigation_targets_are_local_to_each_study(self):
        from html.parser import HTMLParser
        from types import SimpleNamespace

        class Panels(HTMLParser):
            def __init__(self):
                super().__init__()
                self.sections = {}
                self.section = None

            def handle_starttag(self, tag, attrs):
                if tag == "section":
                    self.section = dict(attrs)["id"]
                    self.sections[self.section] = []
                if tag in ("details", "summary"):
                    self.sections[self.section].append(tag)

        parser = Panels()
        parser.feed(report.render(SimpleNamespace(study="both", industries=None, put=None, slots=5,
                                                rotation_bps=5, threshold=5, stock_bps=1, fee=.65)))
        self.assertEqual(set(parser.sections), {"rotation", "hedging"})
        for tags in parser.sections.values():
            self.assertGreaterEqual(len(tags), 4)
            self.assertEqual(tags, ["details", "summary"] * (len(tags) // 2))


    def test_chart_inspector_keeps_entry_dates_and_benchmark_aligned(self):
        chart = report.wealth_chart({"A": [(85, -.15), (102, 0)], "B": [(90, -.1), (99, -.01)]},
                                    ["2025-01-02", "2025-03-02"])
        self.assertIn("Start · A 100.00 · B 100.00", chart)
        self.assertIn("Entry 2025-03-02 · A 102.00 · B 99.00", chart)
        self.assertIn('max="2" value="2"', chart)
        with self.assertRaises(ValueError):
            report.wealth_chart({"A": [(100, 0)]}, [])


    def test_cash_charges_use_net_opening_wealth_then_compound(self):
        path = [dict(entry="A", turnover=1, gross=.2, net=.188),
                dict(entry="B", turnover=2, gross=-.5, net=-.51)]
        paid, growth, drag = report.cost_breakdown(path, 100)
        self.assertAlmostEqual(paid, 1 + 118.8 * .02)
        self.assertAlmostEqual(drag, 60 - 118.8 * .49)
        self.assertAlmostEqual(growth, 1 * (1.2 * .5 - 1) + 2.376 * (.5 - 1))
        self.assertIn("<td>B</td>", report.cost_panel({"Test": path}, 100))

    def test_zero_fees_have_no_peak_entry(self):
        path = list(rotation.rotation(rotation.example(), 10, 0))[:1]
        self.assertEqual(report.cost_breakdown(path, 0), (0, 0, 0))
        self.assertIn("<td>—</td>", report.cost_panel({"Test": path}, 0))


    def test_rolling_gaps_compound_and_skip_missing_months(self):
        dates = ["2024-11-01", "2024-12-01", "2025-01-01", "2025-03-01", "2025-04-01", "2025-05-01"]
        base = [dict(entry=day, net=.01) for day in dates]
        rule = [dict(entry=day, net=r) for day, r in zip(dates, [.1, -.1, 0, .2, 0, .3])]
        paths = {"Rank": rule, "All industries": base}
        cases = list(report.rolling_gaps(paths))
        self.assertEqual([r[:3] for r in cases], [(3, dates[0], dates[2]), (3, dates[3], dates[5])])
        self.assertAlmostEqual(cases[0][3][0], .99 - 1.01 ** 3)
        self.assertAlmostEqual(cases[1][3][0], 1.56 - 1.01 ** 3)
        rule.pop()
        with self.assertRaisesRegex(ValueError, "aligned"):
            list(report.rolling_gaps(paths))

    def test_rolling_horizons_overlap_without_resetting_costs(self):
        base = [dict(entry=f"2025-{i:02d}-01", net=0) for i in range(1, 13)]
        rule = [dict(base[0], net=-.01)] + base[1:]
        cases = list(report.rolling_gaps({"All industries": base, "Test": rule}))
        self.assertEqual(len(cases), 10 + 7 + 1)
        self.assertEqual(cases[1][-1], [0])
        self.assertAlmostEqual(cases[-1][-1][0], -.01)


    def test_decision_panel_matches_dividend_adjusted_signal_and_fallback(self):
        rows = list(hedge.example())
        move, adjustment, raw = hedge.signal_inputs(rows[2], True)
        self.assertAlmostEqual(move, -2.6)
        self.assertAlmostEqual(adjustment, -.104)
        self.assertAlmostEqual(raw, 55.4)
        panel = report.decision_panel(rows, list(hedge.replay(rows, "band")))
        self.assertIn("<td>55.4</td><td>55</td>", panel)
        self.assertIn("<td>—</td><td>—</td><td>57</td>", panel)

    def test_signal_ignores_fill_and_reports_extremes_before_clipping(self):
        row = dict(next(hedge.example()), late=130, close=80)
        self.assertEqual(hedge.signal_inputs(row, True), hedge.signal_inputs(dict(row, close=120), True))
        self.assertLess(hedge.signal_inputs(row, True)[2], 0)
        self.assertEqual(hedge.signal_inputs(dict(row, late="invalid"), False)[2], 50)
        with self.assertRaisesRegex(ValueError, "Non-finite"):
            hedge.signal_inputs(dict(row, prior_gamma=1e308), True)


    def test_required_bid_reconciles_with_new_exit_replay(self):
        rows = list(hedge.example())
        paths = {m: list(hedge.replay(rows, m, 7, 4, .9)) for m in ("lag", "band", "gamma")}
        for mode, bid, at_zero, required in report.bid_thresholds(paths):
            self.assertEqual(bid, 5.1)
            self.assertLess(at_zero, 0)
            for shift in (0, -.01, .01):
                alt = rows[:-1] + [dict(rows[-1], put_bid=required + shift)]
                result = list(hedge.replay(alt, mode, 7, 4, .9))[-1]
                self.assertAlmostEqual(result["net_pnl"], 100 * shift)

    def test_no_negative_required_bids_when_stock_alone_covers_costs(self):
        rows = list(hedge.example())
        rows[-1]["close"] = 140
        path = list(hedge.replay(rows))
        _, _, floor_net, required = next(report.bid_thresholds({"gamma": path}))
        self.assertGreater(floor_net, 0)
        self.assertEqual(required, 0)


    def test_timed_example_has_identical_trades_and_supports_outages(self):
        folder = Path(__file__).parent / "examples"
        rows = report.read_rows(folder / "put-timed.csv", next(hedge.example()))
        for mode in ("lag", "gamma", "band"):
            self.assertEqual(list(hedge.replay(rows, mode)), list(hedge.replay(hedge.example(), mode)))
        panel = report.hedge_panel(rows, 5, 1, .65)
        self.assertIn("30 minutes before", panel)
        self.assertIn("Single quote outages", panel)
        self.assertEqual(rows[0]["late_at"], "2025-03-03T15:30")

    def test_intraday_timing_rejects_late_stale_or_unpaired_observations(self):
        rows = [dict(r, close_at=r["date"]+"T13:00", late_at=r["date"]+"T12:30" if r["late"] else "")
                for r in hedge.example()]
        self.assertEqual(len(list(hedge.replay(rows))), 6)
        for stamp in ["", "2025-03-02T12:30", "2025-03-03T13:05", "2025-03-03T12:29"]:
            with self.assertRaisesRegex(ValueError, "late_at"):
                list(hedge.replay([dict(rows[0], late_at=stamp)] + rows[1:]))
        rows[3]["late_at"] = rows[3]["date"]+"T12:30"
        with self.assertRaisesRegex(ValueError, "missing quote"):
            list(hedge.replay(rows))
        with self.assertRaisesRegex(ValueError, "close_at"):
            list(hedge.replay([dict(r, late_at="") for r in hedge.example()]))


    def test_all_candidate_ranks_match_picks_even_at_ties(self):
        rows = [dict(next(rotation.example()), asset=a, p_top=p, p_bottom=b, next_return="unknown")
                for a, p, b in [("C", .2, .1), ("B", .4, .5), ("A", .3, .1)]]
        records = list(report.industry_ranks(rows, 1))
        self.assertEqual([r[1:] for r in records], [
            ("A", [1, 2, 1], 2), ("B", [2, 1, 3], 1), ("C", [3, 3, 2], 0)])
        for index, picks in enumerate(rotation.selections_only(rows, 1)):
            self.assertEqual([r[1] for r in records if r[2][index] == 1], picks["holdings"])

    def test_excluded_candidates_are_escaped_and_future_returns_omitted(self):
        rows = [dict(next(rotation.example()), asset=name, rank_score=i, p_top=i)
                for i, name in enumerate(["<hidden>", "selected"])]
        panel = report.ranks_panel(rows, 1)
        self.assertIn("&lt;hidden&gt;", panel)
        self.assertNotIn("<hidden>", panel)
        self.assertEqual(panel, report.ranks_panel([dict(r, next_return=999) for r in rows], 1))


    def test_rank_filter_uses_distinct_headers_and_individual_asset_cells(self):
        panel = report.ranks_panel(list(rotation.example()), 5)
        self.assertIn('data-numeric>Rules selecting</th>', panel)
        self.assertIn('<td class="wrap">Industry-09</td>', panel)


    def test_filtered_json_does_not_replace_full_csv_exports(self):
        from types import SimpleNamespace
        page = report.render(SimpleNamespace(study="rotation", industries=None, slots=5, rotation_bps=10))
        self.assertIn("Save visible rows (JSON)", page)
        self.assertIn('download="monthly-gaps.csv"', page)


    def test_interactive_bands_cover_every_threshold_with_same_accounting(self):
        from html import unescape
        import json
        page = report.band_explorer(list(hedge.example()), 7, 2.5, .45)
        cases = json.loads(unescape(page.split('data-cases="')[1].split('"')[0]))
        self.assertEqual([case["band"] for case in cases], list(range(101)))
        for size in (0, 7, 13, 100):
            path = list(hedge.replay(hedge.example(), "band", size, 2.5, .45))
            self.assertAlmostEqual(cases[size]["net"], path[-1]["cash"])
            self.assertEqual(cases[size]["volume"], sum(abs(r["trade"]) for r in path))
            self.assertAlmostEqual(cases[size]["change"], path[-1]["cash"] - cases[0]["net"])


    def test_fee_preview_preserves_unrounded_trades_without_embedding_names_of_assets(self):
        from html import unescape
        import json
        trades = list(rotation.rotation(rotation.example(), 7, 3.25, benchmark=True))
        paths = {rule: [r for r in trades if r["rule"] == rule] for rule in ("rank", "equal_weight")}
        page = report.fee_explorer(paths, 3.25)
        self.assertNotIn("Industry-", page)
        self.assertIn('value="3.25"', page)
        periods = json.loads(unescape(page.split('data-periods="')[1].split('"')[0]))
        for key, path in paths.items():
            self.assertEqual(periods[key], [[r["gross"], r["turnover"]] for r in path])


    def test_candidate_explorer_uses_only_current_entry_scores(self):
        from html import unescape
        import json
        rows = [dict(next(rotation.example()), asset=name, rank_score=1)
                for name in ("Z", "A</option>")]
        rows.append(dict(rows[0], entry="2025-02-02", asset="Other"))
        markup = report.picks_explorer(rows, 1)
        self.assertNotIn("A</option>", markup)
        orders = [json.loads(unescape(t.split('"')[0])) for t in markup.split('data-ranked="')[1:]]
        self.assertEqual(orders[0]["Rank"], ["A</option>", "Z"])
        self.assertEqual(orders[1]["Rank"], ["Other"])
        self.assertNotIn("next_return", markup)


    def test_rebalance_ledger_matches_turnover_and_keeps_csv_shape_by_default(self):
        base = list(rotation.rotation(rotation.example(), 5, 9, benchmark=True))
        audit = list(rotation.rotation(rotation.example(), 5, 9, benchmark=True, include_weights=True))
        for expected, observed in zip(base, audit, strict=True):
            weights = observed.pop("weights")
            self.assertEqual(observed, expected)
            self.assertAlmostEqual(sum(abs(a-b) for _, a, b in weights), observed["turnover"])
            self.assertAlmostEqual(sum(b for _, _, b in weights), 1)

    def test_rebalance_sells_drifted_weight_when_industry_disappears(self):
        rows = [dict(next(rotation.example()), entry=day, asset=asset, next_return=gain)
                for day, names in [("2025-01-02", "AB"), ("2025-02-02", "BC")]
                for asset, gain in zip(names, (1, 0))]
        trade = list(rotation.rotation(rows, 2, include_weights=True))[3]
        self.assertEqual(trade["weights"][0], ("A", 2/3, 0))
        page = report.weight_panel({"Rank": [trade]}, 9)
        self.assertIn("<td>Sell</td><td>66.66667%</td>", page)
        self.assertIn("<td>6.000000</td>", page)
        self.assertNotIn("Rebalance ledger", report.rotation_panel(rows, 2, 9))


    def test_frozen_hedge_keeps_entry_shares_and_includes_exit_dividend(self):
        rows = list(hedge.example())
        rows[0]["dividend"] = 9
        rows[-1]["dividend"] = .5
        path = list(hedge.replay(rows, "lag", 5, 10, .8))
        fixed, fees = report.frozen_hedge(path, rows, 10, .8)
        self.assertAlmostEqual(fees, 50 * (100 + 96) * .001 + 1.6)
        self.assertAlmostEqual(fixed, 190 + 50 * (-4 + .3 + .5) - fees)

    def test_frozen_result_matches_independent_no_rebalance_replay(self):
        rows = list(hedge.example())
        for mode in ("lag", "gamma", "band"):
            path = list(hedge.replay(rows, mode, 7, 2.5, .55))
            fixed, fees = report.frozen_hedge(path, rows, 2.5, .55)
            flat = [dict(r, prior_delta=-path[0]["position"] / 100) for r in rows]
            reference = list(hedge.replay(flat, "lag", 0, 2.5, .55))
            self.assertAlmostEqual(fixed, reference[-1]["net_pnl"])
            self.assertAlmostEqual(fees, sum(r["costs"] for r in reference))


    def test_linked_contributions_reconcile_to_terminal_gap_after_fees(self):
        for bps in (0, 12.5, 100):
            rows = list(rotation.rotation(rotation.example(), 7, bps, benchmark=True))
            base = [r for r in rows if r["rule"] == "equal_weight"]
            for key in rotation.scoring_rules():
                path = [r for r in rows if r["rule"] == key]
                linked = list(report.linked_gaps(path, base))
                gap = report.portfolio_totals(path)[1] - report.portfolio_totals(base)[1]
                self.assertAlmostEqual(sum(r[-1] for r in linked), gap)
                for _, selection, cost, total in linked:
                    self.assertAlmostEqual(selection + cost, total)
                    if not bps:
                        self.assertAlmostEqual(cost, 0)

    def test_linking_order_uses_strategy_before_and_benchmark_after(self):
        def periods(values):
            return [dict(entry=i, gross=r, net=r) for i, r in enumerate(values)]
        path, base = periods([.2, .1]), periods([.1, -.3])
        effects = list(report.linked_gaps(path, base))
        self.assertAlmostEqual(effects[0][-1], .1 * .7)
        self.assertAlmostEqual(effects[1][-1], .4 * 1.2)
        with self.assertRaisesRegex(ValueError, "dates"):
            list(report.linked_gaps(path, base[::-1]))


    def test_snapshot_label_hashes_the_exact_parsed_input_including_bom(self):
        from hashlib import sha256
        from tempfile import TemporaryDirectory
        from unittest.mock import patch
        with TemporaryDirectory() as folder:
            path = Path(folder) / "a&b.csv"
            raw = ("entry,asset,rank_score,p_top,p_bottom\r\n"
                   "2025-01-01,X,1,.5,.4\r\n").encode("utf-8-sig")
            with patch.object(Path, "read_bytes", return_value=raw) as read:
                label, rows = report.source(path, rotation.example, picks=True)
                read.assert_called_once()
            self.assertIn(sha256(raw).hexdigest(), label)
            self.assertIn("a&amp;b.csv", label)
            self.assertNotIn(folder, label)
            self.assertEqual(rows[0]["asset"], "X")

    def test_snapshot_labels_keep_their_own_assumptions(self):
        from types import SimpleNamespace
        from datetime import date
        page = report.render(SimpleNamespace(study="both", industries=None, put=None, slots=7,
                            rotation_bps=3.5, threshold=6, stock_bps=2, fee=.25, from_entry=date(2025, 2, 1)))
        self.assertIn("7 slots · 2025-02-02 to 2025-03-02 · 3.5 bps per side", page)
        self.assertIn("band 6 · stock 2 bps · option fee USD 0.25", page)


    def test_print_view_separates_filtered_tables_from_original_results(self):
        from types import SimpleNamespace
        page = report.render(SimpleNamespace(study="picks", industries=None, slots=5))
        self.assertIn("Only expanded diagnostic tables", page)
        self.assertIn("Row filters do not change the summary figures", page)
        self.assertIn("details:not([open])", page)
        self.assertIn('content:attr(data-filter)', page)


    def test_downloadable_examples_match_the_synthetic_reports(self):
        from types import SimpleNamespace
        folder = Path(__file__).parent / "examples"
        for name, study, slots, trades in [("compare", "both", 10, True), ("picks", "picks", 5, False)]:
            with self.subTest(report=name):
                args = SimpleNamespace(study=study, slots=slots, trades=trades, industries=None,
                                       put=None, rotation_bps=5, threshold=5, stock_bps=1, fee=.65)
                actual = (folder / (name + ".html")).read_text(encoding="utf-8")
                self.assertTrue(actual == report.render(args), "Rebuild the offline examples from README.md")
                self.assertNotIn(" src=", actual)
                self.assertIn("Synthetic example", actual)

    def test_selection_history_tracks_calendar_streaks_without_outcomes(self):
        rows = [dict(entry=f"{y}-{m:02}-01", asset=a, rank_score=int(a == "A"),
                     p_top=0, p_bottom=0) for y, m, assets in
                [(2024, 12, "AB"), (2025, 1, "AB"), (2025, 3, "AC"),
                 (2025, 4, "B"), (2025, 5, "A")] for a in assets]
        history = {(a, rule): values for a, rule, *values in report.selection_history(rows, 1)}
        self.assertEqual(history["A", "Rank"], [4, 4, 2, 1, "2025-05-01"])
        self.assertEqual(history["B", "Rank"], [3, 1, 1, 0, "2025-04-01"])
        self.assertEqual(history["C", "Rank"], [1, 0, 0, 0, None])
        self.assertEqual(list(report.selection_history(rows[:6], 1))[0][4:6], (2, 1))
        self.assertIn("Selection history", report.picks_panel(rows, 1))


    def test_linked_industries_reconcile_with_costs_and_changing_universe(self):
        returns = {"2025-01-01": {"A": .2, "B": -.1}, "2025-02-01": {"A": -.2, "C": .3}}
        rows = [dict(entry=e, asset=a, next_return=r, rank_score=r, p_top=0, p_bottom=0)
                for e, assets in returns.items() for a, r in assets.items()]
        ledger = list(rotation.rotation(rows, 1, 50, benchmark=True))
        path = [r for r in ledger if r["rule"] == "rank"]
        base = [r for r in ledger if r["rule"] == "equal_weight"]
        effects = {a: (held, omitted, total) for a, held, omitted, total
                   in report.industry_effects(path, base, returns)}
        self.assertAlmostEqual(effects["A"][0], .1 * (1 + base[1]["net"]))
        self.assertAlmostEqual(effects["A"][1], .1 * (1 + path[0]["net"]))
        self.assertEqual(effects["B"][0], 0)
        self.assertEqual(effects["C"][1], 0)
        selection = sum(row[2] for row in effects.values())
        fees = sum(row[2] for row in report.linked_gaps(path, base))
        self.assertAlmostEqual(selection + fees,
                               report.portfolio_totals(path)[1] - report.portfolio_totals(base)[1])


    def test_band_preview_repricing_matches_an_independent_replay(self):
        for case in report.band_sweep(list(hedge.example()), 7, 2, .6):
            expected = list(hedge.replay(hedge.example(), "band", case["band"], 7.25, 1.3))
            self.assertAlmostEqual(case["gross_pnl"] - case["stock_notional"] * .000725 - 2.6,
                                   expected[-1]["net_pnl"])


    def test_early_exit_chart_and_download_compare_each_policy_to_its_own_exit(self):
        import csv, io, re
        from urllib.parse import unquote
        path = Path(__file__).parent / "examples/put-bids.csv"
        rows = report.read_rows(path, next(hedge.example()))
        rows[3]["put_bid"] = ""
        page = report.hedge_panel(rows, 7, 2.25, .8)
        self.assertIn("Early exit minus scheduled P&amp;L", page)
        payload = re.search(r'download="early-exits.csv" href="[^,]+,([^"]+)"', page)[1]
        data = list(csv.DictReader(io.StringIO(unquote(payload))))
        self.assertEqual(len(data), 9)
        self.assertNotIn(rows[3]["date"], {r["date"] for r in data})
        for row in data:
            end = list(hedge.replay(rows, row["policy"], 7, 2.25, .8))[-1]["cash"]
            self.assertAlmostEqual(float(row["change"]), float(row["net_pnl"]) - end)

    def test_drawdown_chart_tracks_a_new_high_and_unrecovered_decline(self):
        curve = list(report.wealth_path([{"net": r} for r in (-.2, .5, -.25)]))
        chart = report.wealth_chart({"A": curve}, ["Jan", "Feb", "Mar"], drawdown=True)
        self.assertIn("Entry Jan · A -20.00%", chart)
        self.assertIn("Entry Feb · A 0.00%", chart)
        self.assertIn("Entry Mar · A -25.00%", chart)
        self.assertIn("Range -25.00% to 0.00%", chart)

    def test_download_wealth_paths_keep_full_precision_and_benchmark(self):
        import csv, io, re
        from urllib.parse import unquote
        page = report.rotation_panel(rotation.example(), 4, 2.5)
        payload = re.search(r'download="wealth-paths.csv" href="[^,]+,([^"]+)"', page)[1]
        data = list(csv.DictReader(io.StringIO(unquote(payload))))
        self.assertEqual(len(data), 12)
        self.assertEqual(data[-1]["rule"], "All industries")
        value = peak = 100
        for actual, trade in zip(data[-3:], (r for r in rotation.rotation(rotation.example(), 4, 2.5,
                                  benchmark=True) if r["rule"] == "equal_weight"), strict=True):
            value *= 1 + trade["net"]
            peak = max(value, peak)
            self.assertEqual(actual["entry"], trade["entry"])
            self.assertAlmostEqual(float(actual["net_wealth"]), value)
            self.assertAlmostEqual(float(actual["drawdown"]), value / peak - 1)


    def test_age_limit_covers_unselected_names_and_only_the_chosen_window(self):
        from types import SimpleNamespace
        path = Path(__file__).parent / "examples/dated-picks.csv"
        args = SimpleNamespace(study="picks", industries=path, slots=1, max_score_age=6)
        page = report.render(args)
        self.assertIn("maximum score age 6 days", page)
        self.assertIn("2024-12-27</td><td>6", page)
        args.max_score_age = 3
        with self.assertRaisesRegex(ValueError, "Steel.*6 days"):
            report.render(args)
        args.from_entry = report.date(2025, 2, 1)
        self.assertNotIn("2024-12-27", report.render(args))
        args.industries = None
        with self.assertRaisesRegex(ValueError, "requires score_date"):
            report.render(args)
        args.max_score_age = 0
        with self.assertRaisesRegex(ValueError, "positive day count"):
            report.render(args)

    def test_age_limit_catches_stale_unselected_candidate_in_replay(self):
        from types import SimpleNamespace
        from unittest.mock import patch
        rows = [dict(r, score_date="2025-01-01") for r in list(rotation.example())[:49]]
        rows[0].update(score_date="2024-12-20", rank_score=-1, p_top=0, p_bottom=1)
        args = SimpleNamespace(study="rotation", industries=None, slots=1, rotation_bps=0, max_score_age=2)
        with patch.object(report, "source", return_value=("test", rows)):
            with self.assertRaisesRegex(ValueError, "Industry-01.*13 days"):
                report.render(args)

    def test_daily_stock_uses_prior_shares_and_charges_both_ends(self):
        rows = list(hedge.example())
        rows[-1]["dividend"] = .25
        path = list(hedge.replay(rows, "lag", bps=10, fee=2))
        ledger = list(report.daily_stock_pnl({"lag": path}, 10))
        self.assertEqual(ledger[0]["daily_net"], -5)
        self.assertEqual(ledger[2]["incoming_shares"], 49)
        self.assertAlmostEqual(ledger[2]["daily_net"], 49 * (-3 + .3) - 4 * 98 * .001)
        self.assertAlmostEqual(ledger[-1]["daily_net"], 61 * (-3 + .25) - 61 * 96 * .001)

    def test_daily_stock_and_put_alone_reconcile_for_every_policy(self):
        for threshold in (0, 5, 100):
            paths = {k: list(hedge.replay(hedge.example(), k, threshold, 3.25, 1.45))
                     for k in ("lag", "gamma", "band")}
            data = list(report.daily_stock_pnl(paths, 3.25))
            self.assertEqual(len(data), 18)
            for policy, standalone, _, difference in report.put_comparison(paths, 1.45):
                block = [r for r in data if r["policy"] == policy]
                self.assertAlmostEqual(block[-1]["cumulative_net"], difference)
                self.assertAlmostEqual(standalone + sum(r["daily_net"] for r in block),
                                       paths[policy][-1]["cash"])


    def test_preview_fresh_purchase_matches_replay_for_all_windows(self):
        rows = list(rotation.example())
        trades = list(rotation.rotation(rows, 5, 12.5, benchmark=True))
        dates = sorted({r["entry"] for r in trades})
        for i, start in enumerate(dates):
            for end in dates[i:]:
                chosen = [r for r in rows if start <= r["entry"] <= end]
                fresh = list(rotation.rotation(chosen, 5, 12.5, benchmark=True))
                for rule in {r["rule"] for r in trades}:
                    path = [r for r in trades if start <= r["entry"] <= end and r["rule"] == rule]
                    path[0] = dict(path[0], turnover=1)
                    expected = [r for r in fresh if r["rule"] == rule]
                    for actual, replay in zip(path, expected, strict=True):
                        self.assertEqual(actual["gross"], replay["gross"])
                        self.assertAlmostEqual(actual["turnover"], replay["turnover"], places=14)

    def test_market_groups_keep_direction_before_costs_and_gap_after_costs(self):
        paths = {"All industries": [dict(entry=i, gross=g, net=g-.01)
                                    for i, g in enumerate([-.1, -.2, 0, .005])],
                 "Rank": [dict(entry=i, net=n) for i, n in enumerate([-.08, -.22, -.01, 0])]}
        down, flat, up = report.market_groups(paths)
        self.assertEqual(down[:4], ("Rank", "Down", 2, 1))
        self.assertAlmostEqual(down[-1], .01)
        self.assertEqual(flat[:4], ("Rank", "Flat", 1, 0))
        self.assertEqual(up[:4], ("Rank", "Up", 1, 1))
        self.assertAlmostEqual(up[-1], .005)
        paths["Rank"][0]["entry"] = 2
        with self.assertRaisesRegex(ValueError, "entry dates"):
            list(report.market_groups(paths))

    def test_unobserved_market_directions_are_not_reported_as_zero(self):
        one = [dict(entry="2025-01-01", gross=.1, net=.08)]
        groups = list(report.market_groups({"Rank": one, "All industries": one}))
        self.assertEqual(len(groups), 1)
        self.assertEqual(groups[0][1], "Up")

    def test_tie_range_only_changes_boundary_seats(self):
        rows = report.read_rows(Path(__file__).parent / "examples/tied-scores.csv", next(rotation.example()))
        case, = report.tie_ranges(rows, 3)
        self.assertEqual(case[:4], ("2025-01-02", "Rank", 3, 2))
        self.assertAlmostEqual(case[4], 0)
        self.assertAlmostEqual(case[5], next(rotation.rotation(rows, 3))["gross"])
        self.assertAlmostEqual(case[6], .07)
        self.assertEqual(list(report.tie_ranges(rows, 4)), [])
        self.assertIn("Tie sensitivity", report.rotation_panel(rows, 3, 5))
        self.assertNotIn("Tie sensitivity", report.picks_panel(rows, 3))
        self.assertEqual(list(report.tie_ranges(rows[::-1], 3)), [case])
        picks = list(rotation.selections_only(rows, 3))
        rows[1]["next_return"] = -1
        self.assertEqual(picks, list(rotation.selections_only(rows, 3)))
        self.assertLess(next(report.tie_ranges(rows, 3))[4], 0)

    def test_equivalent_bands_partition_the_full_slider_by_position_path(self):
        rows = list(hedge.example())
        cases = list(report.band_sweep(rows, 7, 2, .4, all_sizes=True))
        previous = None
        seen = []
        for start, end, positions, case in report.band_ranges(cases):
            self.assertNotEqual(previous, positions)
            previous = positions
            for size in range(start, end+1):
                path = list(hedge.replay(rows, "band", size, 2, .4))
                self.assertEqual(positions, tuple(r["position"] for r in path[:-1]))
                self.assertEqual(path[-1]["net_pnl"], case["net"])
                seen.append(size)
        self.assertEqual(seen, list(range(101)))
        self.assertEqual(report.band_range_panel(cases, 7).count("(selected)"), 1)

    def test_equal_final_positions_can_hide_different_trades(self):
        cases = [dict(band=i, positions=(1, x, 3, 3, 3)) for i, x in enumerate((2, 1, 1))]
        self.assertEqual([(a, b) for a, b, *_ in report.band_ranges(cases)], [(0, 0), (1, 2)])

    def test_stock_fee_crossing_reprices_to_equal_net_including_exit(self):
        rows = list(hedge.example())
        def paths(rate):
            return {k: list(hedge.replay(rows, k, 10, rate, .75)) for k in ("lag", "gamma", "band")}
        original = paths(3)
        for left, right, gap, extra, rate in report.stock_crossings(original):
            self.assertAlmostEqual(gap - 3 * extra / 10000,
                                   original[left][-1]["cash"] - original[right][-1]["cash"])
            if isinstance(rate, float):
                at_tie = paths(rate)
                self.assertAlmostEqual(at_tie[left][-1]["cash"], at_tie[right][-1]["cash"])

    def test_fee_crossings_cover_zero_and_parallel_lines(self):
        def compare(close):
            active = list(hedge.replay(hedge.example(), "lag"))
            for i, row in enumerate(active):
                row.update(close=100 if i == 0 else close, dividend_income=0,
                           trade=1 if i == 0 else -1 if i == 5 else 0, position=int(i < 5))
            idle = [dict(row, trade=0, position=0) for row in active]
            return next(report.stock_crossings({"a": active, "b": idle}))[-1]
        self.assertAlmostEqual(compare(101), 10000 / 201)
        self.assertEqual(compare(100), 0)
        self.assertEqual(compare(99), "None")
        path = list(hedge.replay(hedge.example(), "lag"))
        self.assertEqual(next(report.stock_crossings({"a": path, "b": path}))[-1], "All rates")

    def test_funding_preview_uses_same_calendar_and_excludes_exit(self):
        from html import unescape
        import json
        path = list(hedge.replay(hedge.example()))
        page = report.funding_explorer({"gamma": path})
        data = json.loads(unescape(page.split('data-loans="')[1].split('"')[0]))["gamma"]
        self.assertEqual(data["net"], path[-1]["cash"])
        self.assertEqual(data["volume"], [abs(r["trade"]) for r in path])
        self.assertEqual(data["cash"], [r["cash"] for r in path[:-1]])
        self.assertEqual([row[-1] for row in data["loans"]], [1, 1, 1, 1, 3])
        exposure = sum(amount * span for _, amount, span in data["loans"])
        self.assertAlmostEqual(exposure / 36500, report.funding_exposure(path)[-1])

    def test_score_only_crossings_separate_absence_from_rank_changes(self):
        rows = [dict(entry=day, asset=asset, p_top=.5, p_bottom=.2, rank_score=-i)
                for day, names in [("2025-01-01", "ABCD"), ("2025-03-01", "CEAD")]
                for i, asset in enumerate(names)]
        moves = {a: (change, old, new) for _, _, rule, a, change, old, new
                 in report.rank_changes(rows, 2) if rule == "Rank"}
        self.assertEqual(moves, {"A": ("Dropped", 1, 3), "B": ("Missing from universe", 2, None),
                                 "C": ("Entered", 3, 1), "E": ("New to universe", None, 2)})
        self.assertNotIn("Rank changes", report.picks_panel(rows[:4], 2))
        self.assertIn("Rank changes", report.picks_panel(rows, 2))
        self.assertEqual(list(report.rank_changes(rows, 2)),
                         list(report.rank_changes([dict(r, next_return="unused") for r in rows], 2)))

    def test_rank_trail_marks_unavailable_entries_and_escapes_identifiers(self):
        from html import unescape
        import json
        rows = [dict(next(rotation.example()), entry=f"2025-0{i}-02", asset=a)
                for i, a in enumerate(["<A>", "B", "<A>"], 1)]
        page = report.rank_trail(rows, 1)
        self.assertIn("&lt;A&gt;", page)
        self.assertNotIn("<A>", page)
        self.assertEqual(json.loads(unescape(page.split('data-ranks="')[1].split('"')[0])),
                         {"0": [1, 1, 1], "2": [1, 1, 1]})

    def test_joint_outages_preserve_timing_and_replay_all_subsets(self):
        rows = report.read_rows(Path(__file__).parent / "examples/put-timed.csv", next(hedge.example()))
        original = [r.copy() for r in rows]
        paths = {m: list(hedge.replay(rows, m, 7, 4, .5)) for m in ("gamma", "band")}
        cases = list(report.joint_outages(rows, paths, 7, 4, .5))
        self.assertEqual(len(cases), 2 * (16 - 4 - 1))
        self.assertTrue(all(rows[3]["date"] not in days for days, *_ in cases))
        self.assertTrue(any(abs(r[-1]) > .001 for r in cases))
        self.assertEqual(rows, original)
        lag = list(hedge.replay(rows, "lag", 7, 4, .5))
        self.assertAlmostEqual(cases[-2][2], lag[-1]["cash"] - paths["gamma"][-1]["cash"])
        self.assertEqual(cases[-2][1], "gamma")
        self.assertEqual(report.joint_panel(report.without_quotes(rows, [0,1,2]), paths, 7, 4, .5), "")

    def test_unquoted_early_exit_has_a_threshold_but_no_fabricated_net(self):
        rows = list(hedge.example())
        def cases():
            paths = {"lag": list(hedge.replay(rows, "lag", 5, 10, .75))}
            return list(report.interim_bids(rows, paths, 10, .75))
        day, _, required, bid, net = cases()[1]
        self.assertEqual(day, rows[2]["date"])
        self.assertEqual((bid, net), (None, None))
        expected = -320 - 5000 + 101 + 49 * 98.3 - (5000 + 101 + 49 * 98) * .001 - 1.5
        self.assertAlmostEqual(required, -expected / 100)
        rows[2]["put_bid"] = required
        rows[-1]["put_bid"] = 100
        rows[2]["prior_delta"] = -.9
        self.assertAlmostEqual(cases()[1][-1], 0)
        rows[2]["put_bid"] = 0
        self.assertAlmostEqual(cases()[1][-1], expected)

    def test_preview_close_data_can_reconstruct_each_fill(self):
        from html import unescape
        import json
        rows = list(hedge.example())
        page = report.band_explorer(rows, 5, 1, .65)
        closes = json.loads(unescape(page.split('data-closes="')[1].split('"')[0]))
        cases = json.loads(unescape(page.split('data-cases="')[1].split('"')[0]))
        for case in cases:
            previous = 0
            path = hedge.replay(rows, "band", case["band"], 3.5, .8)
            for i, ((day, price), position, trade) in enumerate(zip(closes, case["positions"] + [0], path, strict=True)):
                self.assertEqual((day, position - previous), (trade["date"], trade["trade"]))
                cost = abs(position - previous) * price * .00035 + (.8 if i in (0, 5) else 0)
                self.assertAlmostEqual(cost, trade["costs"])
                previous = position

    def test_tie_preview_reports_only_exact_groups_without_outcomes(self):
        from html import unescape
        import json
        rows = [dict(next(rotation.example()), asset=str(i), rank_score=value)
                for i, value in enumerate((1, .5, .5, .5, .49999999999))]
        for row in rows:
            del row["next_return"]
        page = report.picks_explorer(rows, 2)
        ties = json.loads(unescape(page.split('data-ties="')[1].split('"')[0]))
        self.assertEqual(ties["Rank"], [[1, 4]])
        self.assertEqual(ties["Top probability"], [[0, 5]])

    def test_late_reference_respects_trade_direction_and_missing_quotes(self):
        rows = list(hedge.example())
        path = list(hedge.replay(rows, "lag"))
        pairs = list(report.close_differences(rows, {"lag":path}))
        self.assertEqual(len(pairs), 5)
        self.assertAlmostEqual(pairs[0][-1], -10)
        self.assertAlmostEqual(pairs[1][-1], .1)
        self.assertIsNone(pairs[3][-1])
        self.assertIn("Quoted decisions: 4 of 5", report.close_panel(rows, {"lag":path}))
        self.assertNotIn("<table", report.close_panel([dict(r, late="") for r in rows], {"lag":path}))

    def test_signal_timing_reports_age_and_missing_quote_without_inventing_times(self):
        _, rows = report.source(Path(__file__).parent / "examples/put-timed.csv", hedge.example)
        band = list(hedge.replay(rows, "band"))
        times = list(report.decision_timing(rows, band))
        self.assertEqual(len(times), 5)
        self.assertEqual(times[0][:5], ["2025-03-03", "2025-02-28", 3, "15:30", "16:00"])
        self.assertEqual(times[3][2:5], [1, "Missing quote", "16:00"])
        self.assertTrue(times[3][-1].startswith("fallback"))
        self.assertIn("Band signal timing", report.hedge_panel(rows, 5, 1, .65))
        plain = list(hedge.example())
        first = next(report.decision_timing(plain, list(hedge.replay(plain, "band"))))
        self.assertEqual(first[1:5], ["Unverified", "Unknown", "Unverified", "Unverified"])
        rows[0]["late_at"] = "2025-03-03T15:31"
        with self.assertRaisesRegex(ValueError, "30 minutes"):
            report.hedge_panel(rows, 5, 1, .65)

    def test_slippage_charges_both_sides_including_final_liquidation(self):
        import json
        from html import unescape

        path = list(hedge.replay(hedge.example(), "band", 100))
        page = report.slippage_explorer({"band": path})
        fills = json.loads(unescape(page.split('data-fills="')[1].split('"')[0]))
        self.assertGreater(path[0]["trade"], 0)
        self.assertEqual(fills["band"]["shares"], 2 * path[0]["trade"])
        self.assertEqual(fills["band"]["net"], path[-1]["net_pnl"])

    def test_omission_compounds_remaining_pairs_without_rebalancing(self):
        def path(*values):
            return [dict(entry=f"2025-0{i}-01", net=v) for i, v in enumerate(values, 1)]
        rule = path(.5, -.1, .2)
        base = path(0, .1, .1)
        page = report.omission_panel({"Rank":rule, "All industries":base})
        self.assertIn("Rank · omit 2025-01-01", page)
        self.assertIn("<td>+41.0000</td><td>-13.0000</td><td>-54.0000</td>", page)
        self.assertEqual(list(report.omitted_growth(path(-1, .25))), [1.25, 0])
        self.assertEqual(report.omission_panel({"Rank":rule[:1], "All industries":base[:1]}), "")
        with self.assertRaisesRegex(ValueError, "aligned"):
            report.omission_panel({"Rank":rule[::-1], "All industries":base})

    def test_deficits_compare_wealth_even_when_positive_and_end_on_ties(self):
        self.assertEqual(report.longest_deficit([-1, -2, -1e-12, -3, -4]), (0, 2))
        self.assertEqual(report.longest_deficit([1, 0]), (None, 0))
        curves = {"Rank":[(102, 0), (104, 0), (108, 0)],
                  "All industries":[(103, 0), (107, 0), (108, 0)]}
        page = report.deficit_panel(curves, ["Jan", "Feb", "Mar"])
        self.assertIn("Entry Feb · Rank -3.000", page)
        self.assertIn("<td>2</td><td>Jan</td><td>Feb</td><td>Mar</td><td>-3.000</td>", page)
        curves["Rank"][-1] = (107, 0)
        self.assertIn("Still behind", report.deficit_panel(curves, ["Jan", "Feb", "Mar"]))

    def test_paired_results_group_by_membership_and_keep_costs(self):
        def row(entry, names, gross, net):
            return dict(entry=entry, holdings=list(names), gross=gross, net=net)
        left = [row(1,"AB",.1,.09), row(2,"AC",.1,.1), row(3,"AD",0,0)]
        right = [row(1,"BA",.1,.1), row(2,"AB",0,0), row(3,"AB",0,0)]
        same, diff = report.paired_results({"L":left, "R":right, "All industries":[]})
        self.assertEqual(same[2:7], ("Same", 1, 0, 0, 1))
        self.assertAlmostEqual(same[8], -.01)
        self.assertEqual(diff[2:7], ("Different", 2, 1, 1, 0))
        self.assertAlmostEqual(diff[9], .05)
        with self.assertRaisesRegex(ValueError, "aligned"):
            list(report.paired_results({"L":left, "R":right[::-1]}))

    def test_delayed_fills_match_independent_cash_replay_through_exit(self):
        rows = list(hedge.example())
        for mode in ("lag", "gamma", "band"):
            path = list(hedge.replay(rows, mode, 5, 10, .65))
            cases = list(report.delayed_trades(path, rows, 10))
            for day, following, trade, combined, price, income, saved, change, pnl in cases:
                shares, cash = 0, 0
                for row, fill in zip(rows, path):
                    target = shares if fill["date"] == day else fill["position"]
                    order = target - shares
                    cash += shares * float(row["dividend"]) + fill["option_flow"]
                    cash -= (order + abs(order) * .001) * fill["close"]
                    shares = target
                self.assertEqual(shares, 0)
                self.assertAlmostEqual(pnl, cash - 1.30)
            if mode == "lag":
                self.assertAlmostEqual(cases[0][5], .30)
                self.assertEqual(cases[-1][3], -57)
            if mode == "band":
                self.assertEqual(len(cases), 1)

    def test_minimum_order_fee_excludes_holds_and_option_charges(self):
        import json
        from html import unescape
        path = list(hedge.replay(hedge.example(), "band", 100, 10, 4))
        html = report.minimum_commission({"band": path}, 10)
        charges = json.loads(unescape(html.split('data-orders="')[1].split('"')[0]))["band"]["charges"]
        self.assertEqual(len(charges), 2)
        self.assertAlmostEqual(sum(charges), sum(r["costs"] for r in path) - 8)

    def test_band_exposure_counts_weekend_without_cancelling_opposite_gaps(self):
        path = list(hedge.replay(hedge.example(), "band", 5))
        spans = list(report.band_exposure(path))
        self.assertEqual(len(spans), 5)
        self.assertEqual(spans[-2][2:], (1, -2, 2))
        self.assertEqual(spans[-1][2:], (3, 3, 9))
        self.assertIn("11 absolute share-days over 7 calendar days", report.exposure_panel(path))
        exact = list(hedge.replay(hedge.example(), "band", 0))
        self.assertIn("0 absolute share-days", report.exposure_panel(exact))
