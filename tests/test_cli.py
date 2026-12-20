"""Проверки стартовой команды."""

from pathlib import Path

import pytest

from tamada import main
from tests import constants as sample


def test_reads_example(monkeypatch, capsys):
    path = Path(__file__).resolve().parents[1] / sample.EXAMPLES_DIR / sample.EVENT_FILE
    monkeypatch.setenv(sample.TOKEN_ENV, sample.EMPTY_TEXT)
    monkeypatch.setattr(sample.CLI_LOG_ANALYSIS, lambda *args, **kwargs: None)

    assert main([sample.EVENT_ARG, str(path)]) == 0
    assert sample.DURATION_LABEL in capsys.readouterr().out


@pytest.mark.parametrize(
    (sample.CONTENTS_PARAM, sample.MESSAGE_PARAM),
    [(None, sample.READ_FAILURE), (sample.SPACES, sample.EMPTY_EVENT_ERROR)],
    ids=[sample.MISSING_FILE_CASE, sample.EMPTY_FILE_CASE],
)
def test_rejects_bad_event(tmp_path, capsys, contents, message):
    path = tmp_path / sample.EVENT_FILE
    if contents is not None:
        path.write_text(contents, encoding=sample.UTF8)

    with pytest.raises(SystemExit) as failure:
        main([sample.EVENT_ARG, str(path)])
    assert failure.value.code == 2
    assert message in capsys.readouterr().err.lower()


def test_console_preview_and_host_match_streamlit(tmp_path, monkeypatch, capsys):
    import builtins
    import re

    from streamlit.testing.v1 import AppTest

    import event_reporting

    description = "День рождения на 20 минут. Будут дети. Без музыки."
    event = tmp_path / "event.txt"
    event.write_text(description, encoding="utf-8")
    monkeypatch.setenv("GIGACHAT_TOKEN", "")
    monkeypatch.setattr(event_reporting, "LOG", tmp_path / "journal.jsonl")
    monkeypatch.setattr(event_reporting, "log_analysis", lambda *a, **k: None)
    monkeypatch.setattr("tamada.log_analysis", lambda *a, **k: None)
    shown = []
    monkeypatch.setattr(event_reporting, "log_block_shown",
                        lambda card, order, **k: shown.append((card, order)))
    app_path = Path(__file__).resolve().parents[1] / "main.py"
    app = AppTest.from_file(str(app_path), default_timeout=10).run()
    app.text_area[0].set_value(description)

    def click(label):
        next(button for button in app.button if button.label == label).click().run()
        assert not app.exception

    click("Собрать сценарий")
    cards = app.session_state[sample.RUN_STATE]["rows"]
    assert cards
    click("Подтвердить сценарий")
    actions = ["Стоп", "Продолжить", "Повтори", "Не хотят", "Пропустить блок",
               "Далее", "Не хотят", "Далее", "Далее", "Далее", "Далее"]
    for action in actions:
        click(action)
    web_shown = shown.copy()
    shown.clear()

    commands = iter(["да", *(action.lower() for action in actions), "выход"])
    monkeypatch.setattr(builtins, "input", lambda prompt: next(commands))
    monkeypatch.setattr("constants.ROOT", tmp_path)
    assert main(["--event", str(event), "--host"]) == 0
    assert (tmp_path / "output" / "program.csv").is_file()
    assert len(list((tmp_path / "output" / "charts").glob("*.png"))) == 3
    output = capsys.readouterr().out
    preview = re.findall(r"^\d+\. (.+) · (\d+) мин\. \[([^\]]+)\]$", output, re.M)
    assert preview == [(row["title"], str(row["duration_min"]), row["card_id"]) for row in cards]
    assert shown == web_shown
    assert "Сценарий на паузе." in output
    assert "Подходящих запасных карточек нет." in output
    assert app.success[0].value in output
    assert all(f"{m.label}: {m.value}" in output for m in app.metric)
    assert app.text[-1].value in output


def test_console_does_not_start_without_confirmation(tmp_path, monkeypatch, capsys):
    import builtins

    import event_reporting

    event = tmp_path / "event.txt"
    event.write_text("Свадьба на 60 минут. Без алкоголя.", encoding="utf-8")
    monkeypatch.setenv("GIGACHAT_TOKEN", "")
    monkeypatch.setattr("tamada.log_analysis", lambda *a, **k: None)
    shown = []
    monkeypatch.setattr(event_reporting, "log_block_shown", lambda *a, **k: shown.append(a))
    monkeypatch.setattr(builtins, "input", lambda prompt: "нет")
    assert main(["--event", str(event), "--host"]) == 0
    assert shown == []
    assert "В сценарии:" in capsys.readouterr().out


@pytest.mark.parametrize(("description", "tip"), [
    ("День рождения на 1 минуту.", "Вариант: сократить программу"),
    ("День рождения на 90 минут.", "Вариант: добавить"),
])
def test_console_suggests_specific_timing_adjustments(description, tip, tmp_path, monkeypatch, capsys):
    event = tmp_path / "event.txt"
    event.write_text(description, encoding="utf-8")
    monkeypatch.setenv("GIGACHAT_TOKEN", "")
    monkeypatch.setattr("tamada.log_analysis", lambda *a, **k: None)
    assert main(["--event", str(event)]) == 0
    assert tip in capsys.readouterr().out
