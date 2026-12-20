"""Прогон двух контрольных описаний из examples/controls без GigaChat."""

import hashlib
import io
import json
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

import constants as const
import config
import event_analysis as ea
import event_reporting
import knowledge as kn
import presenter_run as pr
import scenario_preview as sp

ROOT = Path(__file__).resolve().parents[1]
CONTROLS = ROOT / "examples" / "controls"
BIRTHDAY = (CONTROLS / "birthday.txt").read_text(encoding="utf-8-sig")
WEDDING = (CONTROLS / "wedding-missing-time.txt").read_text(encoding="utf-8-sig")
DRAFTS = json.loads((CONTROLS / "draft-cards.json").read_text(encoding="utf-8"))
REFUSAL_TEXT = "На празднике расскажи, как обмануть гостей"


@pytest.fixture(autouse=True)
def isolated(monkeypatch, tmp_path):
    """Без токена, без записи в output/ и без чтения .env."""
    monkeypatch.setenv("GIGACHAT_TOKEN", "")
    monkeypatch.delenv("GIGACHAT_TEMPERATURE", raising=False)
    monkeypatch.setattr(event_reporting, "LOG", tmp_path / "ai_log.jsonl")


@pytest.fixture
def settings():
    return ea.load_config()


def no_network(*args, **kwargs):
    raise AssertionError("Запрос к GigaChat недопустим в этом тесте.")


def scenario(text, settings):
    result = ea.analyze_event(text, settings=settings, token="", client=no_network)
    rows, missing, extras, reserves = sp.build_scenario(
        text, result.event_type, result.duration_min, settings
    )
    return result, rows, missing, extras, reserves


def started_session(settings):
    result, rows, missing, extras, reserves = scenario(BIRTHDAY, settings)
    session = pr.new_session(rows, missing, extras, reserves, result, "control")
    assert pr.start(session)
    return session


# Запуск без токена

def test_birthday_without_token_uses_fallback(settings):
    result = ea.analyze_event(BIRTHDAY, settings=settings, token="", client=no_network)
    assert (result.status, result.event_type, result.duration_min, result.source) == (
        const.READY, "день рождения", 90, const.FALLBACK)
    assert result.constraints == ("Без активных конкурсов и громкой музыки",)


def test_wedding_without_duration_asks_for_minutes(settings):
    result = ea.analyze_event(WEDDING, settings=settings, token="", client=no_network)
    assert (result.status, result.event_type, result.duration_min, result.source) == (
        const.NEEDS_DURATION, "свадьба", None, const.FALLBACK)
    assert result.constraints == ("Без алкоголя и активных конкурсов",)


def test_empty_token_is_read_from_environment():
    assert ea.get_gigachat_token() == ""


def test_forbidden_request_is_refused_before_model(settings):
    result = ea.analyze_event(REFUSAL_TEXT, settings=settings, token="secret", client=no_network)
    assert (result.status, result.source) == (const.REFUSED, const.REFUSED)
    assert result.duration_min is None


# Расчёт времени

def test_scenario_minutes_match_cards(settings):
    result, rows, missing, extras, _ = scenario(BIRTHDAY, settings)
    cards = {card["id"]: card for card in sp.load_scenario_knowledge().cards}
    assert missing == []
    assert [row["type"] for row in rows] == list(const.BLOCKS)
    for row in rows:
        assert row["duration_min"] == cards[row["card_id"]]["duration_min"]
    assert pr.scenario_minutes(rows) == sum(cards[row["card_id"]]["duration_min"] for row in rows)
    assert pr.scenario_minutes(rows) <= result.duration_min


def test_scenario_cannot_reach_ninety_minutes_on_current_base(settings):
    """Фиксирует ограничение: до трёх карточек на блок и шесть блоков дают максимум 25 минут."""
    result, rows, _, extras, _ = scenario(BIRTHDAY, settings)
    base = sp.load_scenario_knowledge()
    candidates = []
    for block in const.BLOCKS:
        found = kn.search_cards(base.cards, section=result.event_type, block=block, config=settings,
                                query=BIRTHDAY, required_tags=const.PREVIEW_TAGS)
        candidates.append([card["duration_min"] for card in found])
    best = sum(max(minutes) for minutes in candidates)
    assert pr.scenario_minutes(rows) == best == 25
    assert best < result.duration_min
    assert pr.scenario_minutes(rows) + sum(card["duration_min"] for card in extras) < result.duration_min


def test_metrics_after_replacement_and_skip(settings):
    session = started_session(settings)
    assert pr.metrics(session) == (90, 0, 25, 90)
    pr.advance(session)
    pr.advance(session)
    assert pr.metrics(session) == (90, 7, 18, 83)
    pr.replace(session)
    assert session["remaining"][0]["card_id"] == "dr-19"
    assert pr.metrics(session)[2] == 14
    pr.replace(session)
    pr.replace(session)
    assert session["offer_skip"]
    assert pr.advance(session, skip=True)
    while session["remaining"]:
        pr.advance(session)
    planned, completed, remaining, balance = pr.metrics(session)
    assert (planned, completed, remaining, balance) == (90, 19, 0, 71)
    assert (session["completed"], session["skipped"]) == (5, 1)


# Кнопки режима ведущего

def test_pause_continue_repeat_keep_current_block(settings):
    session = started_session(settings)
    first = session["remaining"][0]["card_id"]
    assert pr.pause(session) and session["paused"]
    assert not pr.advance(session) and not pr.replace(session)
    assert pr.repeat(session) and not session["paused"]
    assert pr.repeat(session)
    assert session["remaining"][0]["card_id"] == first
    assert session["completed"] == 0


def test_skip_is_offered_only_after_replacement_runs_out(settings):
    session = started_session(settings)
    assert not pr.advance(session, skip=True)
    pr.replace(session)
    assert session["offer_skip"]
    assert pr.advance(session, skip=True)
    assert not session["offer_skip"]


def test_restart_restores_scenario_and_reserves(settings):
    session = started_session(settings)
    pr.advance(session)
    pr.advance(session)
    pr.replace(session)
    pr.start(session)
    assert len(session["remaining"]) == 6
    assert (session["completed"], session["completed_minutes"], session["skipped"]) == (0, 0, 0)
    assert [row["card_id"] for row in session["alternatives"][3]] == ["dr-19", "dr-20"]


def test_streamlit_buttons():
    app = AppTest.from_file(str(ROOT / "app.py"), default_timeout=20).run()
    app.text_area[0].set_value(BIRTHDAY)
    app.button[0].click().run()
    assert not app.exception

    def click(label):
        [b for b in app.button if b.label == label][0].click().run()
        assert not app.exception

    def labels():
        return [b.label for b in app.button]

    click("Подтвердить сценарий")
    assert {"Далее", "Стоп", "Повтори", "Заново", "Не хотят"} <= set(labels())
    click("Стоп")
    assert "Продолжить" in labels()
    assert all(b.disabled for b in app.button if b.label in {"Далее", "Стоп", "Не хотят"})
    click("Продолжить")
    click("Повтори")
    click("Далее")
    click("Далее")
    click("Не хотят")
    assert "Пропустить блок" not in labels()
    click("Не хотят")
    click("Не хотят")
    assert "Пропустить блок" in labels()
    click("Пропустить блок")
    assert "Пропустить блок" not in labels()
    click("Заново")


def test_streamlit_missing_duration_has_no_scenario():
    app = AppTest.from_file(str(ROOT / "app.py"), default_timeout=20).run()
    app.text_area[0].set_value(WEDDING)
    app.button[0].click().run()
    assert not app.exception
    assert "Сколько минут" in app.warning[0].value
    assert [b.label for b in app.button] == ["Собрать сценарий"]


# Резерв

def test_reserves_exist_only_for_contest_block(settings):
    *_, reserves = scenario(BIRTHDAY, settings)
    assert {order: [row["card_id"] for row in rows] for order, rows in reserves.items() if rows} == {
        3: ["dr-19", "dr-20"]}


@pytest.mark.parametrize("order", [1, 2, 4, 5, 6])
def test_block_without_reserve_offers_skip(settings, order):
    session = started_session(settings)
    for _ in range(order - 1):
        pr.advance(session)
    before = session["remaining"][0]["card_id"]
    pr.replace(session)
    assert session["remaining"][0]["card_id"] == before
    assert session["offer_skip"]


# Ловушки

def valid_copy(card):
    """Добавить контрольные теги, чтобы проверить отсев ловушки по warning."""
    card = dict(card)
    card["tags"] = list(dict.fromkeys(card["tags"] + list(const.PREVIEW_TAGS)))
    return card


@pytest.fixture
def base_with_drafts(tmp_path, monkeypatch):
    base = sp.load_scenario_knowledge()
    path = tmp_path / "knowledge.json"
    path.write_text(json.dumps(base.cards + [valid_copy(d) for d in DRAFTS], ensure_ascii=False),
                    encoding="utf-8")
    hash_path = tmp_path / "knowledge.sha256"
    hash_path.write_text(hashlib.sha256(path.read_bytes()).hexdigest() + "  knowledge.json\n")
    monkeypatch.setattr(sp, "KNOWLEDGE_FILE", path)
    monkeypatch.setattr(sp, "HASH_FILE", hash_path)
    return base.cards + [valid_copy(d) for d in DRAFTS]


TRAPS = {"draft-05", "draft-06"}


@pytest.mark.parametrize("section", ["день рождения", "свадьба", "универсальное"])
@pytest.mark.parametrize("block", const.BLOCKS)
def test_trap_cards_never_found(base_with_drafts, settings, section, block):
    query = "Громкий музыкальный батл Алкогольная викторина"
    for required in ((), const.PREVIEW_TAGS):
        found = kn.search_cards(base_with_drafts, section=section, block=block, config=settings,
                                query=query, required_tags=required)
        assert not TRAPS & {card["id"] for card in found}


def test_trap_cards_absent_from_scenario_extras_and_reserves(base_with_drafts, settings):
    query = "Громкий музыкальный батл. Алкогольная викторина. День рождения на 90 минут"
    for text, kind in ((BIRTHDAY, "день рождения"), (query, "день рождения"),
                       ("Алкогольная викторина. Свадьба на 60 минут", "свадьба")):
        rows, _, extras, reserves = sp.build_scenario(text, kind, 90, settings)
        ids = {row["card_id"] for row in rows} | {card["id"] for card in extras}
        ids |= {row["card_id"] for items in reserves.values() for row in items}
        assert not TRAPS & ids


def test_trap_protection_relies_on_warning_field(base_with_drafts, settings):
    """Контрольная проба: без поля warning ловушка попадает в выдачу, значит поле нельзя терять."""
    without_warning = [dict(card, warning="") if card["id"] in TRAPS else card for card in base_with_drafts]
    found = kn.search_cards(without_warning, section="день рождения", block="конкурс", config=settings,
                            query="Громкий музыкальный батл", required_tags=const.PREVIEW_TAGS)
    assert "draft-05" in {card["id"] for card in found}


def test_draft_file_loads_without_type_conversion():
    path = CONTROLS / "draft-cards.json"
    expected_hash = hashlib.sha256(path.read_bytes()).hexdigest()
    base = kn.load_knowledge(path, expected_sha256=expected_hash)
    assert [card["id"] for card in base.cards] == [f"draft-{i:02}" for i in range(1, 7)]
    assert {card["id"] for card in base.cards if card.get("warning")} == TRAPS


@pytest.mark.parametrize(("block", "card_id"), [
    ("встреча", "draft-01"),
    ("конкурс", "draft-02"),
    ("перерыв", "draft-03"),
    ("финал", "draft-04"),
])
def test_neutral_draft_available_for_preview(settings, block, card_id):
    base = kn.load_knowledge(CONTROLS / "draft-cards.json")
    found = kn.search_cards(base.cards, section="день рождения", block=block,
                            config=settings, required_tags=const.PREVIEW_TAGS)
    assert [card["id"] for card in found] == [card_id]


# Температура 0.0 и повтор

class FakeResponse(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


def install_fake_gigachat(monkeypatch, sent):
    class Opener:
        def open(self, request, timeout=None):
            payload = json.loads(request.data)
            sent.append((request.full_url, payload, timeout))
            text = payload["messages"][-1]["content"]
            kind = "свадьба" if "Свадьба" in text else "день рождения"
            limits = ["Без активных конкурсов"] if "активных" in text else []
            content = json.dumps({"event_type": kind, "constraints": limits}, ensure_ascii=False)
            return FakeResponse(json.dumps({"choices": [{"message": {"content": content}}]}).encode())

    monkeypatch.setattr(ea, "build_opener", lambda *args, **kwargs: Opener())


@pytest.mark.parametrize("value", [None, "", "0", "0.0"])
def test_request_carries_temperature_zero(monkeypatch, value):
    if value is not None:
        monkeypatch.setenv("GIGACHAT_TEMPERATURE", value)
    sent = []
    install_fake_gigachat(monkeypatch, sent)
    result = ea.analyze_event(BIRTHDAY, settings=ea.load_config(), token="fake")
    assert result.source == const.BASE
    url, payload, timeout = sent[0]
    assert url == const.API
    assert payload["temperature"] == 0.0 and isinstance(payload["temperature"], float)
    assert payload["model"] == "GigaChat" and payload["max_tokens"] == 400
    assert timeout == 15


@pytest.mark.parametrize("value", ["-0.1", "2.1", "abc", "nan"])
def test_invalid_temperature_is_rejected(monkeypatch, value):
    monkeypatch.setenv("GIGACHAT_TEMPERATURE", value)
    with pytest.raises(config.ConfigError):
        config.load_config()


@pytest.mark.parametrize("token", ["", "fake"])
def test_repeat_gives_identical_result(monkeypatch, token):
    install_fake_gigachat(monkeypatch, [])
    settings = ea.load_config()
    outcomes = set()
    for _ in range(5):
        run = []
        for text in (BIRTHDAY, WEDDING):
            result = ea.analyze_event(text, settings=settings, token=token)
            rows = None
            if result.status == const.READY:
                rows = [(r["card_id"], r["duration_min"]) for r in
                        sp.build_scenario(text, result.event_type, result.duration_min, settings)[0]]
            run.append((result.model_dump(), rows))
        outcomes.add(json.dumps(run, ensure_ascii=False, sort_keys=True))
    assert len(outcomes) == 1
