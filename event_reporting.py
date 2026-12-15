"""Audit records and grounded reports shared by CLI and Streamlit."""

from datetime import datetime, timezone
import json
from pathlib import Path
from threading import Lock

import constants as const
import messages as msg
from config import LOG_FILE as LOG
from event_analysis import MODEL_ERRORS, complete, complete_with_deadline, get_gigachat_token, load_config
from prompts import summary_messages

_LOG_LOCK = Lock()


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


def append_record(kind, *, source, path=LOG, token=None, **fields):
    if source not in const.SOURCES:
        raise ValueError(msg.INVALID_SOURCE)
    path = Path(path)
    secrets = sorted({s for s in (token, get_gigachat_token()) if s},
                     key=len, reverse=True)
    record = {const.TIME_KEY: datetime.now(timezone.utc).isoformat(),
              const.KIND_KEY: kind, const.SOURCE_KEY: source, **fields}
    line = json.dumps(_redact(record, secrets), ensure_ascii=False, allow_nan=False)
    with _LOG_LOCK:
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open(const.APPEND_MODE, encoding=const.TEXT_ENCODING) as file:
            file.write(line + const.NEWLINE)


def log_analysis(text, result, *, path=LOG, token=None, run_id=None):
    data = result.model_dump()
    append_record(const.ANALYSIS_KIND, source=data.pop(const.SOURCE_KEY), path=path, token=token,
                  run_id=run_id, request=text, result=data)


def log_block_shown(card_id, order, *, source=const.BASE, path=LOG, run_id=None):
    if not isinstance(card_id, str) or not card_id.strip():
        raise ValueError(msg.INVALID_CARD_ID)
    if type(order) is not int or order < const.FIRST_BLOCK_NUMBER:
        raise ValueError(msg.INVALID_ORDER)
    append_record(const.BLOCK_SHOWN_KIND, source=source, path=path, run_id=run_id,
                  card_id=card_id, order=order)


def summarize(*, planned_minutes, actual_minutes, block_count, token=None,
              client=complete, journal_path=None, run_id=None):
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
                      actual_minutes=actual_minutes, block_count=block_count)
    return summary
