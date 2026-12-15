"""Проверка формы Streamlit и её журнала без GigaChat."""

from pathlib import Path

from streamlit.testing.v1 import AppTest

import event_reporting

ROOT = Path(__file__).resolve().parents[1]


def test_form_runs_fallback_and_requests_missing_duration(tmp_path, monkeypatch):
    log = tmp_path / "ai_log.jsonl"
    log_analysis = event_reporting.log_analysis

    def write_local_log(text, result, **kwargs):
        log_analysis(text, result, path=log, **kwargs)

    monkeypatch.setenv("GIGACHAT_TOKEN", "")
    monkeypatch.setattr(event_reporting, "log_analysis", write_local_log)
    app = AppTest.from_file(str(ROOT / "app.py"), default_timeout=10).run()

    app.text_area[0].set_value("Свадьба на 60 минут. Без алкоголя.")
    app.button[0].click().run()
    assert not app.exception
    assert any("<dt>По плану</dt><dd>60 " in text.value for text in app.markdown)

    app.text_area[0].set_value("Свадьба. Без алкоголя.")
    app.button[0].click().run()
    assert not app.exception
    assert "Сколько минут" in app.warning[0].value
    assert len(log.read_text(encoding="utf-8").splitlines()) == 2
