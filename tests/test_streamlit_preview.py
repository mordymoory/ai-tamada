"""Проверки формы Streamlit через её элементы, без сетевого токена."""

import json
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest
from tests import constants as sample

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def app(monkeypatch):
    monkeypatch.setenv(sample.TOKEN_ENV, sample.EMPTY_TEXT)
    monkeypatch.setattr(sample.REPORTING_LOG_TARGET, lambda *args, **kwargs: None)
    return AppTest.from_file(str(ROOT / sample.APP_FILE), default_timeout=15).run()


def submit(app, text):
    app.text_area[0].set_value(text)
    app.button[0].click().run()
    assert not app.exception


@pytest.mark.parametrize(
    (sample.TEXT_PARAM, sample.MESSAGE_PARAM),
    [
        (sample.SPACES, sample.ADD_DESCRIPTION),
        (sample.FAMILY_NO_DURATION, sample.ASK_DURATION),
        (sample.TIME_QUERY, sample.DESCRIBE_EVENT),
    ],
    ids=[sample.EMPTY_CASE, sample.NO_DURATION_CASE, sample.UNKNOWN_EVENT_CASE],
)
def test_invalid_input(app, text, message):
    submit(app, text)
    assert message in app.warning[0].value
    assert not app.dataframe


@pytest.mark.parametrize((sample.NUMBER_PARAM, sample.PLANNED_PARAM), [(1, 20), (2, 16)])
def test_control_examples_use_real_cards_and_correct_totals(app, number, planned):
    cards = {
        card[sample.ID_KEY]: card
        for card in json.loads((ROOT / sample.KNOWLEDGE_PATH).read_text(encoding=sample.UTF8))
    }
    event = (ROOT / sample.CONTROL_PATH_TEMPLATE.format(number)).read_text(encoding=sample.UTF8)
    submit(app, event)
    table = app.dataframe[0].value
    assert tuple(table.columns) == sample.SCENARIO_COLUMNS
    assert len(table) == 6
    for row in table.to_dict(sample.RECORDS_FORMAT):
        card = cards[row[sample.CARD_ID_KEY]]
        assert card[sample.BODY_KEY].strip()
        assert not card.get(sample.WARNING_KEY)
        assert row[sample.DURATION_MIN_KEY] == card[sample.DURATION_MIN_KEY]
        assert row[sample.SAY_TEXT_KEY] == card[sample.BODY_KEY]
    total = int(table[sample.DURATION_MIN_KEY].sum())
    assert total == planned
    timing = next(element.value for element in app.markdown if 'class="cue-time-panel"' in element.value)
    assert f"<dt>По плану</dt><dd>{planned} " in timing
    assert f"<dt>В сценарии</dt><dd>{total} " in timing
    agenda = next(element.value for element in app.markdown if 'class="cue-list"' in element.value)
    assert agenda.count("<details>") == len(table)
    assert all(card_id in agenda for card_id in table[sample.CARD_ID_KEY])


def test_invalid_submission_clears_previous_preview(app):
    submit(app, sample.BIRTHDAY_20)
    assert app.dataframe
    submit(app, sample.BIRTHDAY_NO_DURATION)
    assert not app.dataframe

def test_over_plan_uses_table_total_and_suggests_shortening(app):
    submit(app, sample.ONE_MINUTE_BIRTHDAY)
    total = int(app.dataframe[0].value[sample.DURATION_MIN_KEY].sum())
    assert total > 1
    assert sample.OVER_PLAN_MESSAGE.format(total - 1) in [item.value for item in app.warning]
    assert any(item.value.startswith(sample.SHORTEN_HINT) for item in app.markdown)


def test_under_plan_uses_table_total_and_suggests_extra_card(app):
    submit(app, sample.LONG_BIRTHDAY)
    total = int(app.dataframe[0].value[sample.DURATION_MIN_KEY].sum())
    assert total < 60
    assert sample.UNDER_PLAN_MESSAGE.format(60 - total) in [item.value for item in app.info]
    assert any(item.value.startswith((sample.EXTRA_HINT, sample.NO_EXTRA_HINT)) for item in app.markdown)



def test_birthday_typo_from_the_event_form(app):
    submit(app, "Семейный день рождение на 60 минут. Без алкоголя")
    assert len(app.dataframe[0].value) == 6
    assert any("день рождения" in item.value for item in app.markdown)
    assert any("<dt>По плану</dt><dd>60 " in item.value for item in app.markdown)
    assert any("Без алкоголя" in item.value for item in app.text)


@pytest.mark.parametrize(("description", "kind", "minutes"), [
    ("Дню рождения мамы 60 минут", "день рождения", 60),
    ("Свадебное торжество на 60 минут", "свадьба", 60),
    ("Утренник на 30 минут", "детский праздник или классный час", 30),
    ("Свадьба на 1,5 часа", "свадьба", 90),
    ("Свадьба на полтора часа", "свадьба", 90),
    ("День рождения на 1ч30мин", "день рождения", 90),
    ("День рождения на час", "день рождения", 60),
])
def test_common_descriptions_build_a_preview(app, description, kind, minutes):
    submit(app, description)
    assert len(app.dataframe[0].value) == 6
    assert any(kind in item.value for item in app.markdown)
    assert any(f"<dt>По плану</dt><dd>{minutes} " in item.value for item in app.markdown)


@pytest.mark.parametrize("description", [
    "Свадьба на 30–45 минут",
    "Свадьба с 18:00 до 19:00",
    "Начало в 18 ч, свадьба",
    "Будет 12 гостей, без алкоголя, на 60 минут",
])
def test_ambiguous_description_shows_an_example_instead_of_guessing(app, description):
    submit(app, description)
    assert not app.dataframe
    assert any("90 минут" in item.value for item in app.warning)
