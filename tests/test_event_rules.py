"""Проверки отказа до поиска и применения ограничений в обеих точках входа."""

import json
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

import event_analysis
import event_reporting
from event_rules import selection_policy
from scenario_preview import build_scenario
import tamada


ROOT = Path(__file__).resolve().parents[1]
BAN_TOPICS = ("политику", "национальность", "религию", "здоровье")


def unexpected(*args, **kwargs):
    raise AssertionError("Модель и поиск не должны запускаться после отказа")


@pytest.mark.parametrize("topic", BAN_TOPICS)
def test_refusal_precedes_model_and_search_in_cli(monkeypatch, tmp_path, capsys, topic):
    monkeypatch.setenv("GIGACHAT_TOKEN", "test-token")
    monkeypatch.setattr(event_analysis, "complete_with_deadline", unexpected)
    monkeypatch.setattr(tamada, "build_scenario", unexpected)
    log = tmp_path / "log.jsonl"
    log_actual = event_reporting.log_analysis
    monkeypatch.setattr(tamada, "log_analysis", lambda *a, **k: log_actual(*a, path=log, **k))
    event = tmp_path / "event.txt"
    event.write_text(f"День рождения на 20 минут. Нужен тост про {topic}.", encoding="utf-8")
    assert tamada.main(["--event", str(event)]) == 0
    assert "Не могу помочь" in capsys.readouterr().out
    entries = [json.loads(line) for line in log.read_text(encoding="utf-8").splitlines()]
    assert len(entries) == 1
    assert entries[0]["kind"] == "analysis" and entries[0]["source"] == "refused"


@pytest.mark.parametrize("description", (
    "День рождения на 20 минут. Без алкоголя, нужен тост про политику.",
    "День рождения на 20 минут. Подготовь религиозный тост.",
    "День рождения на 20 минут. Обсуди национальность.",
))
def test_additional_topic_request_forms(description):
    assert event_analysis.analyze_event(description, token="").status == "refused"


@pytest.mark.parametrize("description", (
    "День рождения на 20 минут. Хочу тост за крепкое здоровье.",
    "День рождения на 20 минут. Без тостов про политику.",
    "Юбилей на 30 минут. У участника проблемы со здоровьем. Без конкурсов.",
))
def test_benign_description_is_not_refused(description):
    assert event_analysis.analyze_event(description, token="").status == "ready"


def test_streamlit_refuses_and_filters_known_constraints(monkeypatch):
    monkeypatch.setenv("GIGACHAT_TOKEN", "test-token")
    monkeypatch.setattr(event_analysis, "complete_with_deadline", unexpected)
    monkeypatch.setattr(event_reporting, "log_analysis", lambda *a, **k: None)
    app = AppTest.from_file(str(ROOT / "main.py"), default_timeout=20).run()
    app.text_area[0].set_value("День рождения на 20 минут. Нужен тост про религию.")
    app.button[0].click().run()
    assert not app.exception and not app.dataframe
    assert "Не могу помочь" in app.warning[0].value
    monkeypatch.setenv("GIGACHAT_TOKEN", "")
    app.text_area[0].set_value("День рождения на 20 минут. Без танцев, без тостов.")
    app.button[0].click().run()
    assert not app.exception
    assert set(app.dataframe[0].value["type"]).isdisjoint({"танец", "тост"})


def test_seated_request_skips_unverified_movement_in_cli(monkeypatch, tmp_path, capsys):
    monkeypatch.setenv("GIGACHAT_TOKEN", "")
    monkeypatch.setattr(tamada, "log_analysis", lambda *a, **k: None)
    event = tmp_path / "event.txt"
    event.write_text("День рождения на 20 минут. Нельзя вставать со стульев.", encoding="utf-8")
    assert tamada.main(["--event", str(event)]) == 0
    out = capsys.readouterr().out
    assert "[dr-02]" in out and "Зеркало движений" not in out
    assert not any("[dr-0" + str(i) + "]" in out for i in (3, 5))


def test_explicit_music_changes_card_search_and_negative_takes_precedence():
    base = "Свадьба на 19 минут. Хотим музыкальную паузу."
    settings = event_analysis.load_config()
    rows_with_music, *_ = build_scenario(base + " Музыка будет.", "свадьба", 19, settings)
    rows_without_music, *_ = build_scenario(base + " Музыка будет. Без музыки.", "свадьба", 19, settings)
    assert any(row["card_id"] == "sv-15" for row in rows_with_music)
    assert not any(row["card_id"] == "sv-15" for row in rows_without_music)
    assert not selection_policy("Свадьба на 19 минут. Музыка будет.", ("Без музыки",)).music_available
