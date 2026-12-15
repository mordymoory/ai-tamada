"""Проверки формы Streamlit через её элементы, без сетевого токена."""

import json
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def app(monkeypatch):
    monkeypatch.setenv("GIGACHAT_TOKEN", "")
    monkeypatch.setattr("event_reporting.log_analysis", lambda *args, **kwargs: None)
    return AppTest.from_file(str(ROOT / "app.py")).run()


def submit(app, text):
    app.text_area[0].set_value(text)
    app.button[0].click().run()
    assert not app.exception


@pytest.mark.parametrize(
    ("text", "message"),
    [
        ("   ", "Добавьте описание"),
        ("Семейный день рождения. Будут дети.", "Сколько минут"),
        ("Сколько сейчас времени?", "Опиши мероприятие"),
    ],
    ids=["empty", "no-duration", "unknown-event"],
)
def test_invalid_input(app, text, message):
    submit(app, text)
    assert message in app.warning[0].value
    assert not app.dataframe


@pytest.mark.parametrize(("number", "planned"), [(1, 20), (2, 16)])
def test_control_examples_use_real_cards_and_correct_totals(app, number, planned):
    cards = {
        card["id"]: card
        for card in json.loads((ROOT / "data/knowledge.json").read_text(encoding="utf-8"))
    }
    event = (ROOT / f"examples/test_event_{number}.txt").read_text(encoding="utf-8")
    submit(app, event)
    table = app.dataframe[0].value
    assert len(table) == 6
    for row in table.to_dict("records"):
        card = cards[row["card_id"]]
        assert card["body"].strip()
        assert not card.get("warning")
        assert row["duration_min"] == card["duration_min"]
    total = int(table["duration_min"].sum())
    assert total == planned
    summary = next(element.value for element in app.markdown if 'class="cue-time-panel"' in element.value)
    assert f"<dt>По плану</dt><dd>{planned} " in summary
    assert f"<dt>В сценарии</dt><dd>{total} " in summary
    agenda = next(element.value for element in app.markdown if 'class="cue-list"' in element.value)
    assert agenda.count("<details>") == len(table)
    assert all(card_id in agenda for card_id in table["card_id"])


def test_invalid_submission_clears_previous_preview(app):
    submit(app, "День рождения на 20 минут. Будут дети.")
    assert app.dataframe
    submit(app, "День рождения. Будут дети.")
    assert not app.dataframe
