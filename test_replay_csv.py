import tempfile
import unittest
from pathlib import Path

from replay_csv import read_rows


class InputTests(unittest.TestCase):
    def read(self, text):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "input.csv"
            path.write_text(text, encoding="utf-8-sig")
            return read_rows(path, ["asset", "next_return"])

    def test_duplicate_returns_never_overwrite_each_other(self):
        with self.assertRaisesRegex(ValueError, "Duplicate"):
            self.read("asset,next_return, next_return\nX,-.4,.5")

    def test_bad_headers_and_width(self):
        for source, error in [
            ("asset,other", "Missing CSV columns: next_return"),
            ("asset,next_return,", "non-empty"),
            ("asset,next_return\nX,.1,.2", "line 2"),
            ("asset,next_return\nX", "line 2"),
            ('asset,next_return\n"X,.2', "Invalid CSV"),
        ]:
            with self.subTest(source=source), self.assertRaisesRegex(ValueError, error):
                self.read(source)

    def test_extra_columns_quoted_labels_and_blanks(self):
        rows = self.read('next_return,asset,note\n\n.1,"A,B",\n')
        self.assertEqual(rows, [dict(asset="A,B", next_return=".1", note="")])
