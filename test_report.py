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
