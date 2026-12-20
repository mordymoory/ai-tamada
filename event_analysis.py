"""Shared analysis for CLI and Streamlit. Minutes always come from the input."""

from decimal import Decimal
import http.client
import json
from queue import Empty, Queue
import re
from threading import BoundedSemaphore, Thread
from urllib.request import HTTPRedirectHandler, Request, build_opener

from pydantic import BaseModel, ConfigDict

import constants as const
import messages as msg
import config
from constants import ENV_FILE
from event_rules import is_forbidden
from prompts import event_messages
from text_normalization import normalize


class EventAnalysis(BaseModel):
    model_config = ConfigDict(frozen=True, strict=True)

    status: str
    event_type: str | None
    duration_min: int | None
    constraints: tuple[str, ...]
    source: str
    message: str


def load_config(path=config.CONFIG_FILE):
    return config.load_config(path, env_file=ENV_FILE)


def get_gigachat_token():
    return config.get_gigachat_token(ENV_FILE)


def contains(text, phrase):
    return re.search(const.WORD_START + re.escape(normalize(phrase)) + const.WORD_END, text) is not None


def minutes_from_text(text):
    # Reject ranges and multiple incompatible mentions rather than guessing.
    values = set()
    for match in const.DURATION.finditer(text):
        before = text[:match.start()]
        hours = match[const.HOURS_GROUP]
        if (hours or match[const.HOUR_AND_HALF_GROUP]) and const.CLOCK_PREFIX.search(before):
            continue
        if re.search(const.RANGE_PREFIX, before):
            return None
        after = text[match.end():]
        separator = const.RANGE_SEPARATOR.match(after)
        if separator and const.DURATION.match(after[separator.end():]):
            return None
        if match[const.ONE_HOUR_GROUP]:
            values.add(const.MINUTES_PER_HOUR)
        elif match[const.HOUR_AND_HALF_GROUP]:
            values.add(const.MINUTES_PER_HOUR + const.MINUTES_PER_HOUR // 2)
        elif hours:
            minutes = Decimal(hours.replace(",", ".")) * const.MINUTES_PER_HOUR
            if minutes != int(minutes):
                return None
            values.add(int(minutes) + int(match[const.EXTRA_MINUTES_GROUP] or 0))
        else:
            values.add(int(match[const.MINUTES_GROUP]))
    value = next(iter(values)) if len(values) == 1 else None
    return value if value and value <= const.MAX_EVENT_MINUTES else None


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def complete(messages, *, token, settings):
    payload = {
        const.MODEL_KEY: settings[const.AI_MODEL],
        const.TEMPERATURE_KEY: settings[const.AI_TEMPERATURE],
        const.MAX_TOKENS_KEY: settings[const.AI_MAX_TOKENS],
        const.MESSAGES_KEY: messages,
    }
    request = Request(
        const.API,
        data=json.dumps(payload, ensure_ascii=False).encode(const.TEXT_ENCODING),
        headers={
            const.AUTHORIZATION: const.BEARER_FORMAT.format(token),
            const.CONTENT_TYPE: const.JSON_MIME,
        },
        method=const.POST_METHOD,
    )
    timeout = min(const.MAX_TIMEOUT_SECONDS, max(const.MIN_TIMEOUT_SECONDS, settings[const.TIMEOUT_SEC]))
    with build_opener(NoRedirect()).open(request, timeout=timeout) as response:
        return json.load(response)[const.CHOICES_KEY][0][const.MESSAGE_KEY][const.CONTENT_KEY]


MODEL_ERRORS = (OSError, ValueError, KeyError, TypeError, IndexError, http.client.HTTPException)
MODEL_SLOTS = BoundedSemaphore(const.MAX_PARALLEL_REQUESTS)


def complete_with_deadline(messages, *, token, settings, client=complete):
    """Bound the caller's wait even when DNS or a slow response stalls urllib."""
    timeout = float(settings[const.TIMEOUT_SEC])
    seconds = min(const.MAX_TIMEOUT_SECONDS, max(const.MIN_DEADLINE_SECONDS, timeout))
    if not MODEL_SLOTS.acquire(blocking=False):
        raise TimeoutError(msg.MODEL_BUSY)
    result = Queue(maxsize=1)

    def call():
        try:
            result.put((True, client(messages, token=token, settings=settings)))
        except Exception as error:
            result.put((False, error))
        finally:
            MODEL_SLOTS.release()

    try:
        Thread(target=call, daemon=True).start()
    except RuntimeError as error:
        MODEL_SLOTS.release()
        raise OSError(msg.WORKER_FAILED) from error
    try:
        ok, value = result.get(timeout=seconds)
    except Empty as error:
        raise TimeoutError(msg.MODEL_TIMEOUT) from error
    if not ok:
        raise value
    if not isinstance(value, str):
        raise ValueError(msg.INVALID_CONTENT)
    return value


def analyze_event(text, *, settings=None, token=None, client=complete):
    text = text.strip()
    if not text:
        raise ValueError(msg.EMPTY_EVENT)
    settings = load_config() if settings is None else settings
    token = get_gigachat_token() if token is None else token
    normalized = normalize(text)
    if is_forbidden(text, settings[const.FORBIDDEN_WORDS], settings.get("forbidden_topic_stems", ())):
        return EventAnalysis(
            status=const.REFUSED, event_type=None, duration_min=None, constraints=(),
            source=const.REFUSED, message=msg.REFUSAL,
        )
    duration = minutes_from_text(text)
    constraints = tuple(dict.fromkeys(match.group().strip() for match in const.LIMIT.finditer(text)))
    event_type = next((name for name, words in settings[const.KEYWORD_MAP].items()
                       if any(contains(normalized, word) for word in words)), None)
    if event_type is None and any(contains(normalized, word) for word in settings[const.GENERAL_WORDS]):
        event_type = const.UNIVERSAL
    model_used = False
    if token:
        messages = event_messages(text, settings[const.SECTIONS])
        try:
            raw = complete_with_deadline(messages, token=token, settings=settings, client=client).strip()
            raw = re.sub(const.JSON_FENCE, const.EMPTY_TEXT, raw, flags=re.I)
            body = json.loads(raw)
            kind, limits = body[const.EVENT_TYPE], body[const.CONSTRAINTS]
            if kind is not None and kind not in settings[const.SECTIONS]:
                raise ValueError(msg.UNKNOWN_TYPE)
            if not isinstance(limits, list):
                raise ValueError(msg.INVALID_CONSTRAINTS)
            if kind is not None:
                event_type = event_type or kind
                safe_limits = (item.strip() for item in limits if isinstance(item, str) and item.strip())
                constraints = tuple(dict.fromkeys((*constraints, *(item for item in safe_limits
                                   if contains(normalized, item)))))
                model_used = True
        except MODEL_ERRORS:
            pass  # Never expose credentials or vendor errors in the output.
    source = const.BASE if model_used else const.FALLBACK
    if event_type is None:
        return EventAnalysis(
            status=const.UNKNOWN, event_type=None, duration_min=None, constraints=(),
            source=const.UNKNOWN, message=msg.UNKNOWN_EVENT,
        )
    if duration is None:
        return EventAnalysis(
            status=const.NEEDS_DURATION, event_type=event_type, duration_min=None,
            constraints=constraints, source=source, message=msg.ASK_DURATION,
        )
    return EventAnalysis(
        status=const.READY, event_type=event_type, duration_min=duration,
        constraints=constraints, source=source, message=msg.EVENT_DETAILS.format(event_type, duration),
    )
