"""Проверки стартовой команды."""

import contextlib
import io
import tempfile
import unittest
from unittest.mock import patch
from pathlib import Path

from tamada import main


class StartCommandTest(unittest.TestCase):
    def test_reads_example(self):
        path = Path(__file__).resolve().parents[1] / "examples" / "event.txt"
        with contextlib.redirect_stdout(io.StringIO()), patch("tamada.log_analysis", autospec=True):
            self.assertEqual(main(["--event", str(path)]), 0)

    def test_reports_missing_file(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "missing.txt"
            with contextlib.redirect_stderr(io.StringIO()) as stderr:
                with self.assertRaises(SystemExit) as failure:
                    main(["--event", str(path)])
            self.assertEqual(failure.exception.code, 2)
            self.assertIn("не удалось прочитать", stderr.getvalue().lower())

    def test_rejects_empty_file(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "empty.txt"
            path.write_text("   ", encoding="utf-8")
            with contextlib.redirect_stderr(io.StringIO()) as stderr:
                with self.assertRaises(SystemExit) as failure:
                    main(["--event", str(path)])
            self.assertEqual(failure.exception.code, 2)
            self.assertIn("описание события пустое", stderr.getvalue().lower())


if __name__ == "__main__":
    unittest.main()
