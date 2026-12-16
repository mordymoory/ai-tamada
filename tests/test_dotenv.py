"""Проверка локального .env без реальных токенов и сетевых запросов."""

import json

from event_analysis import analyze_event, get_gigachat_token
from event_reporting import log_analysis
from tests import constants as sample


def test_analysis_reads_token_from_file_and_log_hides_it(tmp_path, monkeypatch):
    def fake_client(messages, *, token, settings):
        assert token == sample.DOTENV_TOKEN
        return json.dumps({sample.EVENT_TYPE_KEY: sample.WEDDING, sample.CONSTRAINTS_KEY: []})

    env_file = tmp_path / sample.ENV_FILE
    env_file.write_text(sample.DOTENV_TOKEN_LINE, encoding=sample.UTF8)
    journal = tmp_path / sample.DOTENV_JOURNAL
    text = sample.WEDDING_WITH_DOTENV_TOKEN
    monkeypatch.delenv(sample.TOKEN_ENV, raising=False)
    monkeypatch.setattr(sample.ENV_FILE_TARGET, env_file)

    result = analyze_event(text, client=fake_client)
    assert result.source == sample.BASE
    log_analysis(text, result, path=journal)
    assert sample.DOTENV_TOKEN not in journal.read_text(encoding=sample.UTF8)


def test_environment_takes_priority_even_when_empty(tmp_path, monkeypatch):
    env_file = tmp_path / sample.ENV_FILE
    env_file.write_text(sample.DOTENV_TOKEN_LINE, encoding=sample.UTF8)
    monkeypatch.setattr(sample.ENV_FILE_TARGET, env_file)
    monkeypatch.setenv(sample.TOKEN_ENV, sample.EMPTY_TEXT)
    assert get_gigachat_token() == sample.EMPTY_TEXT
