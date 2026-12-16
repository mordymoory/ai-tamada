"""Настройки проекта. Токен читается отдельно и не попадает в словарь настроек."""

import json
import os
from pathlib import Path

from dotenv import dotenv_values

import constants as const
import messages as msg
from constants import DEFAULT_LOG, ENV_FILE, ROOT


class ConfigError(ValueError):
    """Ошибка настройки, которую можно показать пользователю без секретов."""


def _read_env(path):
    try:
        return dotenv_values(path, interpolate=False, encoding=const.INPUT_ENCODING)
    except (OSError, UnicodeError):
        return {}


def read_path(name, default):
    """Относительные пути считаем от папки проекта независимо от места запуска."""
    value = os.environ.get(name)
    if value is None:
        value = _read_env(ENV_FILE).get(name)
    value = (value or const.EMPTY_TEXT).strip()
    return ROOT / Path(value).expanduser() if value else default


CONFIG_FILE = read_path(const.CONFIG_ENV, const.DEFAULT_CONFIG)
KNOWLEDGE_FILE = read_path(const.KNOWLEDGE_ENV, const.DEFAULT_KNOWLEDGE_FILE)
HASH_FILE = read_path(const.HASH_ENV, const.DEFAULT_HASH_FILE)
LOG_FILE = read_path(const.LOG_ENV, DEFAULT_LOG)


def get_gigachat_token(env_file=ENV_FILE):
    if const.TOKEN_ENV in os.environ:
        return os.environ[const.TOKEN_ENV].strip()
    return (_read_env(env_file).get(const.TOKEN_ENV) or const.EMPTY_TEXT).strip()


def load_config(path=CONFIG_FILE, *, env_file=ENV_FILE):
    settings = json.loads(Path(path).read_text(encoding=const.INPUT_ENCODING))
    if not isinstance(settings, dict):
        raise ConfigError(msg.CONFIG_NOT_OBJECT)
    local = _read_env(env_file)

    def option(name, key):
        value = (os.environ.get(name, local.get(name)) or const.EMPTY_TEXT).strip()
        return value or settings.get(key)

    def number(name, key, convert, minimum, maximum=None):
        value = option(name, key)
        try:
            if isinstance(value, bool) or (convert is int and isinstance(value, float)):
                raise ValueError
            result = convert(value)
            if result >= minimum and (maximum is None or result <= maximum):
                return result
        except (ValueError, TypeError, OverflowError):
            pass
        raise ConfigError(msg.INVALID_NUMBER.format(name, key))

    model = option(const.MODEL_ENV, const.AI_MODEL)
    if not isinstance(model, str) or not model.strip():
        raise ConfigError(msg.MISSING_MODEL)
    settings[const.AI_MODEL] = model.strip()
    settings[const.AI_TEMPERATURE] = number(
        const.TEMPERATURE_ENV, const.AI_TEMPERATURE, float, const.MIN_TEMPERATURE, const.MAX_TEMPERATURE
    )
    settings[const.AI_MAX_TOKENS] = number(
        const.MAX_TOKENS_ENV, const.AI_MAX_TOKENS, int, const.MIN_TOKEN_LIMIT
    )
    settings[const.TIMEOUT_SEC] = number(
        const.TIMEOUT_ENV, const.TIMEOUT_SEC, float, const.MIN_TIMEOUT_SECONDS, const.MAX_TIMEOUT_SECONDS
    )
    return settings
