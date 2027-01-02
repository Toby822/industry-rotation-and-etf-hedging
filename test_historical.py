"""Public historical regression tests run offline without a scientific Python installation."""

import hashlib
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
from zipfile import ZipFile

from historical import reproduce, verify_cv


class HistoricalTests(unittest.TestCase):
    def test_afternoon_records_fail_closed(self):
        row = dict(origin="2020-01-02", ticker="SPY", phase="0", fallbacks="0",
                   update_bp="1", limit_bp="-2", forest_bp="3", positions="1 2 3 4 5")
        verify_cv.validate_paths([row, dict(row, ticker="QQQ")])
        for field, value in [("phase", ""), ("phase", "10"), ("ticker", "IWM"),
                             ("origin", "2020-02-30"), ("forest_bp", "nan"),
                             ("limit_bp", "inf"), ("fallbacks", "6"),
                             ("fallbacks", "-1"), ("positions", "10 10 5 4 101")]:
            with self.subTest(field=field, value=value), self.assertRaises(ValueError):
                verify_cv.validate_paths([dict(row, **{field: value})])
        with self.assertRaisesRegex(ValueError, "Signal order"):
            verify_cv.validate_paths([row, dict(row, origin="2020-01-01")])

    def test_public_ledgers(self):
        check = subprocess.run(
            [sys.executable, "-B", str(reproduce.HERE / "verify_cv.py")],
            check=True, capture_output=True, text=True,
        )
        for finding in ["492 entries", "384 entries", "192 entries", "4,414", "987 paths",
                        "QQQ forest RMSE", "All reported comparisons passed."]:
            self.assertIn(finding, check.stdout)

    def test_small_changes_accumulate_against_shares_held(self):
        row = {"positions": "41 44 46 42 40"}
        self.assertEqual(verify_cv.rebalance(row, 1), 11)
        self.assertEqual(verify_cv.rebalance(row, 5), 11)
        self.assertEqual(verify_cv.rebalance({"positions": "41 44 41 39 41"}, 5), 0)

    def test_fee_applies_before_holding_return(self):
        row = {"x_gross": "0.2", "x_turn": "1.5"}
        self.assertAlmostEqual(next(verify_cv.net([row], "x")), 0.1991)

    def test_calendar_rejects_duplicate(self):
        months = [{"entry": f"2025-{m:02}-02"} for m in range(1, 13)]
        months[-1] = months[0]
        with self.assertRaises(ValueError):
            verify_cv.calendar(months, 2025, 2025)

    def test_tampered_data_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / "source.zip"
            with ZipFile(source, "w") as archive:
                archive.writestr("QuantStrategyResearch/data/IWM.csv", b"wrong")
            with self.assertRaisesRegex(ValueError, "Input mismatch"):
                reproduce.stage(source, root / "run")

    def test_archive_can_only_supply_inputs(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / "source.zip"
            data = b"fixture"
            with ZipFile(source, "w") as archive:
                archive.writestr("data/IWM.csv", data)
                archive.writestr("models.py", b"raise Exception")
                archive.writestr("../outside", data)
                archive.writestr("results/predictions.csv", b"old predictions")
            wanted = [("data/IWM.csv", hashlib.sha256(data).hexdigest())]
            with patch.object(reproduce, "manifest", return_value=wanted):
                reproduce.stage(source, root / "run")
            self.assertEqual((root / "run/data/IWM.csv").read_bytes(), data)
            self.assertFalse((root / "run/models.py").exists())
            self.assertFalse((root / "run/results").exists())
            self.assertFalse((root / "outside").exists())


if __name__ == "__main__":
    unittest.main()
