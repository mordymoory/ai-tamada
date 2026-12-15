"""Audit records and grounded reports shared by CLI and Streamlit."""

from dataclasses import asdict
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
from threading import Lock

from event_analysis import MODEL_ERRORS, complete, complete_with_deadline, load_config

LOG = Path(__file__).with_name("output") / "ai_log.jsonl"
_LOG_LOCK = Lock()
SOURCES = {"base", "unknown", "refused", "fallback"}
_AUTH_VALUE = re.compile(r"(?i)\bBearer\s+[^\s,;\"']+", re.UNICODE)
_SECRET_VALUE = re.compile(
    r"(?i)(\b(?:gigachat_token|access_token|refresh_token|api[_-]?key|password|token)"
    r"\s*[:=]\s*)(?:\"[^\"]*\"|'[^']*'|[^\s,;]+)"
)
_SECRET_KEYS = {"token", "authorization", "password", "api_key", "access_token",
                "refresh_token", "gigachat_token", "secret", "credentials"}


def _redact(value, secrets):
    if isinstance(value, str):
        for secret in secrets:
            value = value.replace(secret, "[скрыто]")
        value = _AUTH_VALUE.sub("Bearer [скрыто]", value)
        return _SECRET_VALUE.sub(r"\1[скрыто]", value)
    if isinstance(value, dict):
        return {_redact(key, secrets): _redact(item, secrets) for key, item in value.items()
                if key.casefold().replace("-", "_") not in _SECRET_KEYS}
    if isinstance(value, (list, tuple)):
        return [_redact(item, secrets) for item in value]
    return value


def append_record(kind, *, source, path=LOG, token=None, **fields):
    if source not in SOURCES:
        raise ValueError("Invalid source")
    path = Path(path)
    secrets = sorted({s for s in (token, os.environ.get("GIGACHAT_TOKEN")) if s},
                     key=len, reverse=True)
    record = {"time": datetime.now(timezone.utc).isoformat(),
              "kind": kind, "source": source, **fields}
    line = json.dumps(_redact(record, secrets), ensure_ascii=False, allow_nan=False)
    with _LOG_LOCK:
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("a", encoding="utf-8") as file:
            file.write(line + "\n")


def log_analysis(text, result, *, path=LOG, token=None, run_id=None):
    data = asdict(result)
    append_record("analysis", source=data.pop("source"), path=path, token=token,
                  run_id=run_id, request=text, result=data)


def log_block_shown(card_id, order, *, source="base", path=LOG, run_id=None):
    if not isinstance(card_id, str) or not card_id.strip():
        raise ValueError("Expected a card id")
    if type(order) is not int or order < 1:
        raise ValueError("Expected a positive block index")
    append_record("block_shown", source=source, path=path, run_id=run_id,
                  card_id=card_id, order=order)


def summarize(*, planned_minutes, actual_minutes, block_count, token=None,
              client=complete, journal_path=None, run_id=None):
    """The model may order two approved lines, never generate numbers or claims."""
    values = (planned_minutes, actual_minutes, block_count)
    if any(type(value) is not int or value < 0 for value in values):
        raise ValueError("Expected non-negative integer totals")
    facts = {
        "duration": f"По плану {planned_minutes} мин., в сценарии {actual_minutes} мин.",
        "blocks": f"Блоков в сценарии: {block_count}.",
    }
    token = os.environ.get("GIGACHAT_TOKEN", "") if token is None else token
    order = list(facts)
    source = "fallback"
    if token:
        try:
            selected = json.loads(complete_with_deadline([
                {"role": "system", "content": (
                    "Выбери порядок двух строк. Ответь только JSON-массивом: "
                    "duration и blocks, каждое ровно один раз.")},
                {"role": "user", "content": json.dumps(facts, ensure_ascii=False)},
            ], token=token, settings=load_config(), client=client))
            if (isinstance(selected, list) and len(selected) == len(facts)
                    and all(isinstance(item, str) for item in selected)
                    and set(selected) == set(facts)):
                order, source = selected, "base"
        except MODEL_ERRORS:
            pass
    summary = "\n".join(facts[key] for key in order)
    if journal_path is not None:
        append_record("summary", source=source, path=journal_path, token=token,
                      run_id=run_id, response=summary, planned_minutes=planned_minutes,
                      actual_minutes=actual_minutes, block_count=block_count)
    return summary
