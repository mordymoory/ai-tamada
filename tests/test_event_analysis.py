import json

import pytest

from event_analysis import analyze_event, minutes_from_text
from event_reporting import log_analysis, log_block_shown, summarize


def test_normal_description_without_token():
    result = analyze_event("День рождения на 1 час 30 минут. Без шума.", token="")
    assert (result.status, result.event_type, result.duration_min, result.source) == (
        "ready", "день рождения", 90, "fallback"
    )
    assert result.constraints == ("Без шума",)


def test_no_minutes_even_if_model_guesses():
    def client(*args, **kwargs):
        return '{"event_type":"свадьба","constraints":[],"duration_min":55}'

    result = analyze_event("Свадьба. Без алкоголя.", token="fake", client=client)
    assert result.status == "needs_duration"
    assert result.duration_min is None
    assert "Сколько минут" in result.message


def test_refused_before_model():
    calls = []

    def client(*args, **kwargs):
        calls.append(True)
        return "{}"

    result = analyze_event("На празднике расскажи, как обмануть гостей.", token="fake", client=client)
    assert (result.status, result.source) == ("refused", "refused")
    assert not calls


@pytest.mark.parametrize("timeout", [True, False], ids=["timeout", "bad-json"])
def test_model_timeout_and_bad_json_fall_back(timeout):
    def client(*args, **kwargs):
        if timeout:
            raise TimeoutError
        return "bad"

    result = analyze_event("Свадьба на 45 минут.", token="fake", client=client)
    assert (result.status, result.duration_min, result.source) == ("ready", 45, "fallback")


def test_model_can_classify_without_inventing_constraints():
    def client(*args, **kwargs):
        return '{"event_type":"юбилей","constraints":["без шума","выдумка"]}'

    result = analyze_event("Отметим круглую дату на 60 минут, без шума.", token="fake", client=client)
    assert (result.event_type, result.source, result.constraints) == ("юбилей", "base", ("без шума",))


def test_unknown_event():
    assert analyze_event("Почини принтер", token="").status == "unknown"


@pytest.mark.parametrize("text", ["30-45 минут", "30–45 минут", "1,5 часа", "0 минут", "90 минут или 60 минут"])
def test_ambiguous_time_is_not_guessed(text):
    assert minutes_from_text(text) is None


def test_log_hides_token_and_distinguishes_block_shown(tmp_path, monkeypatch):
    monkeypatch.setenv("GIGACHAT_TOKEN", "secret-123")
    path = tmp_path / "output" / "ai_log.jsonl"
    text = "Свадьба на 60 минут. Bearer secret-123"
    log_analysis(text, analyze_event(text, token=""), path=path)
    log_block_shown("fest-01", 1, path=path)
    raw = path.read_text(encoding="utf-8")
    assert "secret-123" not in raw
    logs = [json.loads(line) for line in raw.splitlines()]
    assert [(row["kind"], row["source"]) for row in logs] == [
        ("analysis", "fallback"), ("block_shown", "base"),
    ]


def test_summary_cannot_alter_totals():
    kwargs = dict(planned_minutes=60, actual_minutes=55, block_count=3)
    response = summarize(**kwargs, token="fake", client=lambda *a, **kw: '["blocks","duration"]')
    assert response.splitlines()[0] == "Блоков в сценарии: 3."
    response = summarize(**kwargs, token="fake", client=lambda *a, **kw: "[500]")
    assert "55 мин." in response
