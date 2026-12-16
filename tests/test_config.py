"""Проверки настроек и содержимого запроса без обращения к сети."""

from io import BytesIO
import json
from unittest.mock import Mock

import pytest

from config import ConfigError, load_config
from event_analysis import complete
from tests import constants as sample


@pytest.fixture
def env_file(tmp_path, monkeypatch):
    for name in (sample.MODEL_SUFFIX, sample.TEMPERATURE_SUFFIX, sample.TOKEN_LIMIT_SUFFIX, sample.TIMEOUT_SUFFIX, sample.TOKEN_SUFFIX):
        monkeypatch.delenv(sample.GIGACHAT_ENV_TEMPLATE.format(name), raising=False)
    return tmp_path / sample.ENV_FILE


def test_request_uses_local_settings(env_file, monkeypatch):
    model = sample.SAMPLE_MODEL
    temperature = 0.25
    max_tokens = 101
    timeout = 5
    fake_token = sample.CONFIG_TOKEN
    env_file.write_text(
        sample.ENV_SETTINGS_TEMPLATE.format(model, temperature, max_tokens, timeout, fake_token),
        encoding=sample.UTF8_BOM,
    )
    settings = load_config(env_file=env_file)
    assert fake_token not in json.dumps(settings)
    opener = Mock()
    opener.open.return_value = BytesIO(sample.GIGACHAT_REPLY)
    monkeypatch.setattr(sample.OPENER_TARGET, lambda handler: opener)
    assert complete([], token=fake_token, settings=settings) == sample.OK
    request = opener.open.call_args.args[0]
    assert opener.open.call_args.kwargs[sample.TIMEOUT_KEY] == timeout
    assert json.loads(request.data) == {
        sample.MODEL_KEY: model, sample.TEMPERATURE_KEY: temperature, sample.MAX_TOKENS_KEY: max_tokens, sample.MESSAGES_KEY: [],
    }


def test_environment_overrides_file_and_blank_uses_json(env_file, monkeypatch):
    defaults = load_config(env_file=env_file)
    env_file.write_text(sample.ENV_OVERRIDES, encoding=sample.UTF8)
    monkeypatch.setenv(sample.TEMPERATURE_ENV, sample.HALF_TEMPERATURE)
    monkeypatch.setenv(sample.MAX_TOKENS_ENV, sample.EMPTY_TEXT)
    settings = load_config(env_file=env_file)
    assert settings[sample.AI_TEMPERATURE] == 0.5
    assert settings[sample.AI_MAX_TOKENS] == defaults[sample.AI_MAX_TOKENS]


@pytest.mark.parametrize((sample.NAME_PARAM, sample.VALUE_PARAM), [
    (sample.TOKEN_LIMIT_SUFFIX, sample.ZERO_TEXT), (sample.TOKEN_LIMIT_SUFFIX, sample.FRACTIONAL_TOKEN_LIMIT), (sample.TEMPERATURE_SUFFIX, sample.NAN_TEXT),
    (sample.TEMPERATURE_SUFFIX, sample.NEGATIVE_TEMPERATURE), (sample.TEMPERATURE_SUFFIX, sample.HIGH_TEMPERATURE), (sample.TIMEOUT_SUFFIX, sample.LONG_TIMEOUT),
    (sample.TIMEOUT_SUFFIX, sample.ZERO_TEXT),
])
def test_bad_option_identifies_setting(env_file, monkeypatch, name, value):
    monkeypatch.setenv(sample.GIGACHAT_ENV_TEMPLATE.format(name), value)
    with pytest.raises(ConfigError, match=sample.GIGACHAT_ENV_TEMPLATE.format(name)):
        load_config(env_file=env_file)


def test_paths_ignore_working_directory(env_file, tmp_path, monkeypatch):
    import config

    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(config, sample.ENV_FILE_ATTR, env_file)
    monkeypatch.delenv(sample.LOG_ENV, raising=False)
    env_file.write_text(sample.LOG_ENV_CONTENT, encoding=sample.UTF8)
    assert config.read_path(sample.LOG_ENV, config.DEFAULT_LOG) == config.ROOT / sample.RELATIVE_LOG
    monkeypatch.setenv(sample.LOG_ENV, str(tmp_path / sample.ABSOLUTE_LOG_NAME))
    assert config.read_path(sample.LOG_ENV, config.DEFAULT_LOG) == tmp_path / sample.ABSOLUTE_LOG_NAME
    monkeypatch.setenv(sample.LOG_ENV, sample.EMPTY_TEXT)
    assert config.read_path(sample.LOG_ENV, config.DEFAULT_LOG) == config.DEFAULT_LOG
