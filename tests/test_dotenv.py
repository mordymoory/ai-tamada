"""Проверка локального .env без реальных токенов и сетевых запросов."""

import json

from event_analysis import analyze_event, get_gigachat_token
from event_reporting import log_analysis


def test_analysis_reads_token_from_file_and_log_hides_it(tmp_path, monkeypatch):
    def fake_client(messages, *, token, settings):
        assert token == "example-test-token"
        return json.dumps({"event_type": "свадьба", "constraints": []})

    env_file = tmp_path / ".env"
    env_file.write_text("GIGACHAT_TOKEN=example-test-token\n", encoding="utf-8")
    journal = tmp_path / "journal.jsonl"
    text = "Свадьба на 45 минут. example-test-token"
    monkeypatch.delenv("GIGACHAT_TOKEN", raising=False)
    monkeypatch.setattr("event_analysis.ENV_FILE", env_file)

    result = analyze_event(text, client=fake_client)
    assert result.source == "base"
    log_analysis(text, result, path=journal)
    assert "example-test-token" not in journal.read_text(encoding="utf-8")


def test_environment_takes_priority_even_when_empty(tmp_path, monkeypatch):
    env_file = tmp_path / ".env"
    env_file.write_text("GIGACHAT_TOKEN=example-test-token\n", encoding="utf-8")
    monkeypatch.setattr("event_analysis.ENV_FILE", env_file)
    monkeypatch.setenv("GIGACHAT_TOKEN", "")
    assert get_gigachat_token() == ""
