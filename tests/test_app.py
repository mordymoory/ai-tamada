"""Run the actual Streamlit form without opening a browser or using GigaChat."""

from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from streamlit.testing.v1 import AppTest

import event_reporting

ROOT = Path(__file__).resolve().parents[1]


class StreamlitAnalysisTest(unittest.TestCase):
    def test_form_runs_fallback_and_requests_missing_duration(self):
        with tempfile.TemporaryDirectory() as tmp:
            log = Path(tmp) / "ai_log.jsonl"
            with patch.dict("os.environ", {"GIGACHAT_TOKEN":""}), patch(
                "event_reporting.log_analysis", autospec=True
            ):
                event_reporting.log_analysis.side_effect = lambda text, result, **kwargs: captured_log_analysis(text, result, path=log, **kwargs)
                app = AppTest.from_file(str(ROOT / "app.py"), default_timeout=10).run()
                app.text_area[0].set_value("Свадьба на 60 минут. Без алкоголя.")
                app.button[0].click().run()
                self.assertFalse(app.exception)
                self.assertTrue(any("По плану: **60 мин.**" in text.value for text in app.markdown))
                app.text_area[0].set_value("Свадьба. Без алкоголя.")
                app.button[0].click().run()
                self.assertFalse(app.exception)
                self.assertIn("Сколько минут", app.warning[0].value)
                self.assertEqual(len(log.read_text(encoding="utf-8").splitlines()), 2)


captured_log_analysis = event_reporting.log_analysis
