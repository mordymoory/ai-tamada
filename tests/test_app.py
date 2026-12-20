"""Проверка формы Streamlit и её журнала без GigaChat."""

from pathlib import Path

from streamlit.testing.v1 import AppTest

import event_reporting
from tests import constants as sample

ROOT = Path(__file__).resolve().parents[1]


def test_form_runs_fallback_and_requests_missing_duration(tmp_path, monkeypatch):
    log = tmp_path / "ai_log.jsonl"
    log_analysis = event_reporting.log_analysis

    def write_local_log(text, result, **kwargs):
        log_analysis(text, result, path=log, **kwargs)

    monkeypatch.setenv("GIGACHAT_TOKEN", "")
    monkeypatch.setattr(event_reporting, "log_analysis", write_local_log)
    app = AppTest.from_file(str(ROOT / "main.py"), default_timeout=10).run()

    app.text_area[0].set_value("Свадьба на 60 минут. Без алкоголя.")
    app.button[0].click().run()
    assert not app.exception
    assert any("<dt>По плану</dt><dd>60 " in text.value for text in app.markdown)

    app.text_area[0].set_value("Свадьба. Без алкоголя.")
    app.button[0].click().run()
    assert not app.exception
    assert sample.ASK_DURATION in app.warning[0].value
    assert len(log.read_text(encoding=sample.UTF8).splitlines()) == 2


def test_host_confirms_replaces_skips_and_finishes(tmp_path, monkeypatch):
    shown = []
    monkeypatch.setattr(event_reporting, "LOG", tmp_path / sample.JOURNAL_FILE)
    monkeypatch.setenv("GIGACHAT_TOKEN", "")
    monkeypatch.setattr(event_reporting, "log_analysis", lambda *args, **kwargs: None)
    monkeypatch.setattr(
        event_reporting, "log_block_shown",
        lambda card_id, order, **kwargs: shown.append((card_id, order, kwargs["run_id"])),
    )
    app = AppTest.from_file(str(ROOT / "main.py"), default_timeout=10).run()

    def click(label):
        next(button for button in app.button if button.label == label).click().run()
        assert not app.exception

    app.text_area[0].set_value("День рождения на 20 минут. Будут дети. Без музыки.")
    click("Собрать сценарий")
    assert shown == []
    click("Подтвердить сценарий")
    first = shown[-1]
    click("Стоп")
    assert next(button for button in app.button if button.label == "Далее").disabled
    click("Продолжить")
    click("Повтори")
    assert shown == [first, first, first]

    click("Не хотят")
    assert any("запасных карточек нет" in info.value for info in app.info)
    click("Пропустить блок")
    click("Далее")
    contest = shown[-1]
    click("Не хотят")
    assert shown[-1][0] != contest[0]
    assert shown[-1][1:] == contest[1:]
    click("Далее")
    click("Далее")
    click("Далее")
    click("Далее")
    assert app.header[-1].value == "Итоги сценария"
    assert "Пропущено: 1" in app.success[0].value
    assert {metric.label: metric.value for metric in app.metric} == {
        "По плану": "20 мин.",
        "Проведено по сценарию": "15 мин.",
        "Остаток до плана": "5 мин.",
    }
    click("Заново")
    assert shown[-1] == first
    assert app.metric[1].value == "0 мин."


def test_report_counts_only_analysis_in_current_streamlit_session(monkeypatch):
    import presenter_run

    monkeypatch.setenv("GIGACHAT_TOKEN", "")
    monkeypatch.setattr(event_reporting, "log_analysis", lambda *a, **k: None)
    monkeypatch.setattr(event_reporting, "log_block_shown", lambda *a, **k: None)
    monkeypatch.setattr(event_reporting, "log_host_action", lambda *a, **k: None)
    first = AppTest.from_file(str(ROOT / "main.py"), default_timeout=10).run()
    second = AppTest.from_file(str(ROOT / "main.py"), default_timeout=10).run()

    def submit(app, text):
        app.text_area[0].set_value(text)
        app.button[0].click().run()
        assert not app.exception

    submit(first, "Неизвестный ввод.")
    submit(first, "Как обмануть гостей?")
    submit(second, "Свадьба на 60 минут.")
    submit(first, "День рождения на 20 минут.")
    first.button(key="presenter_start").click().run()
    session = first.session_state["presenter_run"]
    assert presenter_run.replace(session)  # «Не хотят» не считается отказом на запрос.
    while session["remaining"]:
        assert presenter_run.advance(session)
    report = presenter_run.build_report(session)
    assert (report.unknown, report.refused) == (1, 1)
    assert dict(report.requests_by_type) == {"Не определён": 2, "день рождения": 1}
