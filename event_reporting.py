"""JSONL and grounded summaries for the scenario and host modules."""

from dataclasses import asdict
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re

from event_analysis import MODEL_ERRORS, complete, load_config

LOG = Path(__file__).with_name("output") / "ai_log.jsonl"


def _redact(value):
    if isinstance(value, str):
        token = os.environ.get("GIGACHAT_TOKEN")
        if token:
            value = value.replace(token, "[скрыто]")
        return re.sub(r"(?i)\bBearer\s+[^\s,;]+", "Bearer [скрыто]", value)
    if isinstance(value, dict):
        return {key: _redact(item) for key, item in value.items()
                if key.casefold() not in {"token", "authorization", "password", "api_key"}}
    if isinstance(value, (list, tuple)):
        return [_redact(item) for item in value]
    return value


def append_record(kind, *, source, path=LOG, **fields):
    if source not in {"base", "unknown", "refused", "fallback"}:
        raise ValueError("Invalid source")
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    record = {"time": datetime.now(timezone.utc).isoformat(),
              "kind": kind, "source": source, **fields}
    with path.open("a", encoding="utf-8") as file:
        file.write(json.dumps(_redact(record), ensure_ascii=False) + "\n")


def log_analysis(text, result, *, path=LOG):
    data = asdict(result)
    append_record("analysis", source=data.pop("source"), path=path, request=text, result=data)


def log_block_shown(card_id, order, *, source="base", path=LOG):
    append_record("block_shown", source=source, path=path, card_id=card_id, order=order)


def summarize(*, planned_minutes, actual_minutes, block_count, token=None, client=complete):
    """Model may select phrasing/order only. Numbers come from the scenario."""
    facts = {
        "duration": f"По плану {planned_minutes} мин., в сценарии {actual_minutes} мин.",
        "blocks": f"Блоков в сценарии: {block_count}.",
    }
    token = os.environ.get("GIGACHAT_TOKEN", "") if token is None else token
    order = list(facts)
    if token:
        try:
            selected = json.loads(client([
                {"role":"system", "content":"Выбери порядок двух строк. Ответ только JSON-массив: duration и blocks, каждое ровно один раз."},
                {"role":"user", "content":json.dumps(facts, ensure_ascii=False)},
            ], token=token, settings=load_config()))
            if isinstance(selected, list) and set(selected) == set(facts) and len(selected) == len(facts):
                order = selected
        except MODEL_ERRORS:
            pass
    return "\n".join(facts[key] for key in order)
