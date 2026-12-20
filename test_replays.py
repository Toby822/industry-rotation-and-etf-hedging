import unittest
import hedge
import rotation


class RotationTests(unittest.TestCase):
    def test_future_returns_cannot_change_picks(self):
        rows = list(rotation.example())
        changed = [dict(r, next_return=-r["next_return"]) for r in rows]
        before = list(rotation.rotation(rows))
        after = list(rotation.rotation(changed))
        self.assertEqual([r["holdings"] for r in before], [r["holdings"] for r in after])
        self.assertNotEqual(before[0]["net"], after[0]["net"])

    def test_drift_and_both_sides_of_rebalance(self):
        rows = [dict(entry=date, asset=a, p_top=.2, p_bottom=.1,
                     rank_score=1, next_return=ret)
                for date, returns in [("2025-01-02", [1,0]), ("2025-02-03", [0,0])]
                for a, ret in zip("AB", returns)]
        result = list(rotation.rotation(rows, 2, 10))
        self.assertAlmostEqual(result[0]["net"], 1.5 * .999 - 1)
        self.assertAlmostEqual(result[3]["turnover"], 1/3)
        self.assertAlmostEqual(result[3]["net"], -.001/3)

    def test_invalid_cross_section(self):
        rows = list(rotation.example())
        for bad in (rows + rows, rows[:1]*10, [dict(rows[0], p_top=float("nan"))]):
            with self.assertRaises(ValueError):
                list(rotation.rotation(bad))


class HedgeTests(unittest.TestCase):
    def test_cash_reconciles_independently(self):
        rows = list(hedge.example())
        for mode in ("lag", "gamma", "band"):
            ledger = list(hedge.replay(rows, mode))
            stock = sum(a["position"] * (b["close"] - a["close"])
                        for a,b in zip(ledger, ledger[1:]))
            costs = sum(abs(a["trade"])*a["close"]*.0001 for a in ledger) + 1.3
            self.assertAlmostEqual(ledger[-1]["net_pnl"],
                                   190 + stock + .3*ledger[1]["position"] - costs)
            self.assertEqual(sum(a["trade"] for a in ledger), 0)

    def test_missing_quote_and_threshold(self):
        rows = list(hedge.example())
        lag = list(hedge.replay(rows, "lag"))
        gamma = list(hedge.replay(rows))
        self.assertEqual(gamma[3]["position"], lag[3]["position"])
        band = list(hedge.replay(rows, "band", 2))
        self.assertEqual(band[3]["trade"], 2)
        wide = list(hedge.replay(rows, "band", 100))
        self.assertEqual([r["trade"] for r in wide], [45,0,0,0,0,-45])

    def test_entry_signal_does_not_use_closing_fill(self):
        rows = list(hedge.example())
        position = next(hedge.replay(rows))["position"]
        rows[0]["close"] = 200
        self.assertEqual(next(hedge.replay(rows))["position"], position)

    def test_invalid_path(self):
        rows = list(hedge.example())
        for bad in (rows[:-1], rows[::-1], [dict(rows[0], prior_delta=.2)] + rows[1:]):
            with self.assertRaises(ValueError):
                list(hedge.replay(bad))


class BenchmarkTests(unittest.TestCase):
    def test_changing_universe_and_drift(self):
        rows = [dict(entry=date, asset=a, rank_score=1, p_top=.3, p_bottom=.2,
                     next_return=r)
                for date, assets in [("2025-01-01", [("A", 1), ("B", 0)]),
                                     ("2025-02-01", [("B", 0), ("C", 0), ("D", 0)])]
                for a, r in assets]
        results = list(rotation.rotation(rows, 1, 5, benchmark=True))
        first, second = [r for r in results if r["rule"] == "equal_weight"]
        self.assertEqual(first["gross"], .5)
        self.assertEqual(second["holdings"], ["B", "C", "D"])
        self.assertAlmostEqual(second["turnover"], 4/3)
        self.assertAlmostEqual(second["net"], -4/3 * .0005)
        self.assertEqual([r for r in results if r["rule"] != "equal_weight"],
                         list(rotation.rotation(rows, 1, 5)))

    def test_full_selection_tracks_benchmark(self):
        results = list(rotation.rotation(rotation.example(), 49, benchmark=True))
        for r in results:
            ref = next(b for b in results if b["entry"] == r["entry"] and b["rule"] == "equal_weight")
            self.assertAlmostEqual(r["net"], ref["net"])


class SignalGapTests(unittest.TestCase):
    def test_band_gap_tracks_unconstrained_signal_even_on_missing_quote(self):
        gamma = list(hedge.replay(hedge.example(), "gamma"))
        band = list(hedge.replay(hedge.example(), "band", 100))
        self.assertIn("fallback", band[3]["source"])
        for actual, signal in zip(band[:-1], gamma[:-1]):
            self.assertEqual(actual["signal_shares"], signal["position"])
            self.assertEqual(actual["share_gap"], 45 - signal["position"])
            self.assertEqual(signal["share_gap"], 0)
        self.assertEqual(band[-1]["signal_shares"], "")
        self.assertEqual(band[-1]["share_gap"], "")

    def test_target_is_clipped_before_gap(self):
        rows = list(hedge.example())
        rows[1]["late"] = 150
        rows[2]["late"] = 50
        path = list(hedge.replay(rows, "band", 100))
        self.assertEqual([r["share_gap"] for r in path[1:3]], [45, -55])


class PicksOnlyTests(unittest.TestCase):
    def test_missing_outcomes_do_not_change_picks(self):
        rows = list(rotation.example())
        expected = list(rotation.rotation(rows, 5))
        for r in rows:
            del r["next_return"]
        picks = list(rotation.selections_only(rows, 5))
        self.assertEqual([r["holdings"] for r in picks], [r["holdings"] for r in expected])
        self.assertTrue(all(r["weight_per_asset"] == .2 and "net" not in r for r in picks))
        with self.assertRaises(KeyError):
            list(rotation.rotation(rows, 5))

    def test_picks_keep_timing_checks_and_ignore_outcomes(self):
        row = dict(next(rotation.example()), next_return="unknown", score_date="2025-01-01")
        self.assertEqual(len(list(rotation.selections_only([row], 1))), 3)
        with self.assertRaisesRegex(ValueError, "score_date"):
            list(rotation.selections_only([dict(row, score_date=row["entry"])], 1))
