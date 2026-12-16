"""Проверка формы Streamlit и её журнала без GigaChat."""

from pathlib import Path

from streamlit.testing.v1 import AppTest

import event_reporting
from tests import constants as sample

ROOT = Path(__file__).resolve().parents[1]


def test_form_runs_fallback_and_requests_missing_duration(tmp_path, monkeypatch):
    log = tmp_path / sample.JOURNAL_FILE
    log_analysis = event_reporting.log_analysis

    def write_local_log(text, result, **kwargs):
        log_analysis(text, result, path=log, **kwargs)

    monkeypatch.setenv(sample.TOKEN_ENV, sample.EMPTY_TEXT)
    monkeypatch.setattr(event_reporting, sample.LOG_ANALYSIS_ATTR, write_local_log)
    app = AppTest.from_file(str(ROOT / sample.APP_FILE), default_timeout=10).run()

    app.text_area[0].set_value(sample.WEDDING_60)
    app.button[0].click().run()
    assert not app.exception
    assert any("<dt>По плану</dt><dd>60 " in text.value for text in app.markdown)

    app.text_area[0].set_value(sample.WEDDING_NO_DURATION)
    app.button[0].click().run()
    assert not app.exception
    assert sample.ASK_DURATION in app.warning[0].value
    assert len(log.read_text(encoding=sample.UTF8).splitlines()) == 2
