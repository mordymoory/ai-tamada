"""Audit records and grounded reports shared by CLI and Streamlit."""

from datetime import datetime, timezone
import json
import os
from pathlib import Path
from threading import Lock

import constants as const
import messages as msg
from config import LOG_FILE as LOG
from event_analysis import MODEL_ERRORS, complete, complete_with_deadline, get_gigachat_token, load_config
from prompts import summary_messages

_LOG_LOCK = Lock()
HOST_ACTION_KIND = "host_action"
HOST_ACTION_SOURCES = {
    "refused": const.REFUSED,
    "replacement": const.BASE,
    "skipped": const.BASE,
    "replacement_unavailable": const.FALLBACK,
}


def _redact(value, secrets):
    if isinstance(value, str):
        for secret in secrets:
            value = value.replace(secret, const.REDACTED)
        value = const.AUTH_VALUE.sub(const.BEARER_FORMAT.format(const.REDACTED), value)
        return const.SECRET_VALUE.sub(const.FIRST_GROUP + const.REDACTED, value)
    if isinstance(value, dict):
        return {_redact(key, secrets): _redact(item, secrets) for key, item in value.items()
                if key.casefold().replace(const.HYPHEN, const.UNDERSCORE) not in const.SECRET_KEYS}
    if isinstance(value, (list, tuple)):
        return [_redact(item, secrets) for item in value]
    return value


def _active_secrets(token=None):
    return sorted({s for s in (token, get_gigachat_token()) if s},
                  key=len, reverse=True)


def _private_opener(path, flags):
    return os.open(path, flags, 0o600)


def append_record(kind, *, source, path=LOG, token=None, **fields):
    if source not in const.SOURCES:
        raise ValueError(msg.INVALID_SOURCE)
    path = Path(path)
    secrets = _active_secrets(token)
    record = {const.TIME_KEY: datetime.now(timezone.utc).isoformat(),
              const.KIND_KEY: kind, const.SOURCE_KEY: source, **fields}
    line = json.dumps(_redact(record, secrets), ensure_ascii=False, allow_nan=False)
    with _LOG_LOCK:
        path.parent.mkdir(parents=True, exist_ok=True)
        with open(path, const.APPEND_MODE, encoding=const.TEXT_ENCODING, opener=_private_opener) as file:
            file.write(line + const.NEWLINE)


def log_analysis(text, result, *, path=LOG, token=None, run_id=None):
    data = result.model_dump()
    append_record(const.ANALYSIS_KIND, source=data.pop(const.SOURCE_KEY), path=path, token=token,
                  run_id=run_id, request=text, result=data)


def log_block_shown(card_id, order, *, source=const.BASE, path=LOG, run_id=None,
                    title=None, duration_min=None, section=None, token=None, attempt=None):
    if not isinstance(card_id, str) or not card_id.strip():
        raise ValueError(msg.INVALID_CARD_ID)
    if type(order) is not int or order < const.FIRST_BLOCK_NUMBER:
        raise ValueError(msg.INVALID_ORDER)
    details = {"title": title, "duration_min": duration_min, "section": section, "attempt": attempt}
    append_record(const.BLOCK_SHOWN_KIND, source=source, path=path, run_id=run_id,
                  card_id=card_id, order=order, token=token,
                  **{key: value for key, value in details.items() if value is not None})


def log_host_action(action, *, request, response, run_id, source=None, card_id=None,
                    replacement_card_id=None, order=None, path=LOG, token=None, attempt=None):
    """Record a completed host action, rather than a UI redraw."""
    if action not in HOST_ACTION_SOURCES:
        raise ValueError(f"Неизвестное действие ведущего: {action}")
    details = {"card_id": card_id, "replacement_card_id": replacement_card_id,
               "order": order, "attempt": attempt}
    append_record(HOST_ACTION_KIND, source=HOST_ACTION_SOURCES[action] if source is None else source,
                  path=path, token=token, run_id=run_id, action=action, request=request,
                  response=response,
                  **{key: value for key, value in details.items() if value is not None})


def _shareable_record(record):
    """Export structured evidence only, not entered text or generated prose."""
    fields = ("time", "kind", "source", "run_id", "attempt", "action", "card_id",
              "replacement_card_id", "order", "duration_min", "planned_minutes",
              "actual_minutes", "block_count")
    result = {key: record[key] for key in fields if key in record}
    if record.get("kind") == const.ANALYSIS_KIND and isinstance(record.get("result"), dict):
        analysis = record["result"]
        result["result"] = {key: analysis[key] for key in ("status", "event_type", "duration_min")
                            if key in analysis}
    return result


def read_run_journal(run_id, *, path=LOG, attempt=None, shareable=False):
    """Read one run, optionally limiting host events to the latest attempt."""
    if not isinstance(run_id, str) or not run_id.strip():
        raise ValueError("Для выгрузки нужен идентификатор сеанса ведущего.")
    secrets = _active_secrets()
    lines = []
    with _LOG_LOCK:
        try:
            with Path(path).open(encoding=const.TEXT_ENCODING, errors="replace") as file:
                for line in file:
                    try:
                        record = json.loads(line)
                        if isinstance(record, dict) and record.get(const.RUN_ID) == run_id:
                            if (attempt is not None and record.get("kind") != const.ANALYSIS_KIND
                                    and record.get("attempt") != attempt):
                                continue
                            if shareable:
                                record = _shareable_record(record)
                            lines.append(json.dumps(_redact(record, secrets),
                                                    ensure_ascii=False, allow_nan=False))
                    except ValueError:
                        continue
        except FileNotFoundError:
            pass
    return "".join(line + const.NEWLINE for line in lines)


def summarize(*, planned_minutes, actual_minutes, block_count, token=None,
              client=complete, journal_path=None, run_id=None, attempt=None):
    """The model may order two approved lines, never generate numbers or claims."""
    values = (planned_minutes, actual_minutes, block_count)
    if any(type(value) is not int or value < 0 for value in values):
        raise ValueError(msg.INVALID_TOTALS)
    facts = {
        const.DURATION_FACT: msg.DURATION_SUMMARY.format(planned_minutes, actual_minutes),
        const.BLOCKS_FACT: msg.BLOCKS_SUMMARY.format(block_count),
    }
    token = get_gigachat_token() if token is None else token
    order = list(facts)
    source = const.FALLBACK
    if token:
        try:
            raw = complete_with_deadline(
                summary_messages(facts), token=token, settings=load_config(), client=client
            )
            selected = json.loads(raw)
            if (isinstance(selected, list) and len(selected) == len(facts)
                    and all(isinstance(item, str) for item in selected)
                    and set(selected) == set(facts)):
                order, source = selected, const.BASE
        except MODEL_ERRORS:
            pass
    summary = const.NEWLINE.join(facts[key] for key in order)
    if journal_path is not None:
        append_record(const.SUMMARY_KIND, source=source, path=journal_path, token=token,
                      run_id=run_id, response=summary, planned_minutes=planned_minutes,
                      actual_minutes=actual_minutes, block_count=block_count,
                      **({"attempt": attempt} if attempt is not None else {}))
    return summary
