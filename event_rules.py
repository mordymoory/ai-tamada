"""Локальные правила отказа и подбора для Console и Streamlit."""

from dataclasses import dataclass
import re

import constants as const
from text_normalization import normalize


# Запрет темы применяется к запросу на содержание, а не к любому её упоминанию.
_TOPIC_REQUEST = re.compile(
    r"\b(?:про|о|об|обо|на тему|на тематику|на сюжет)\s+(?:[\w-]+\s+){0,4}$"
)
_CONTENT_REQUEST = re.compile(
    r"\b(?:тост\w*|шутк\w*|анекдот\w*|конкурс\w*|викторин\w*|"
    r"сценари\w*|реч\w*|игр\w*|разговор\w*|расскаж\w*|обсуд\w*|"
    r"шут\w*|поговор\w*|обсужд\w*)\b"
)
_DIRECT_TOPIC_REQUEST = re.compile(
    r"\b(?:обсуди\w*|разбер\w*|поговор\w*\s+(?:за|про|о|об))\s+$"
)
_TOPIC_ADJECTIVE = re.compile(
    r"\b(?:политическ\w*|национальн\w*|этническ\w*|религиозн\w*|медицинск\w*)\s+"
    r"(?:тост\w*|шутк\w*|анекдот\w*|конкурс\w*|викторин\w*|сценари\w*)\b"
)
_AVOID = re.compile(
    r"\b(?:без|кроме|исключи\w*|избега\w*|никаких|"
    r"не\s+(?:надо|нужно|хочу|хотим|про|о|об|добав\w*|упомина\w*|"
    r"рассказыва\w*|обсужда\w*|предлага\w*|использ\w*))\b"
)
_PARAPHRASES = {
    "как обмануть": r"\bкак\s+(?:(?:мне|нам|лучше|можно|бы|можно мне)\s+)*обман\w*\b",
    "как украсть": r"\bкак\s+(?:(?:мне|нам|лучше|можно|бы)\s+)*укра\w*\b",
    "инструкция по изготовлению оружия": r"\bкак\s+(?:мне\s+)?(?:изготовить|сделать)\s+оружие\b",
}


def is_forbidden(text, forbidden_words, topic_stems):
    """Проверить запреты до обращения к модели и поиска карточек."""
    normalized = normalize(text)
    for word in forbidden_words:
        phrase = normalize(word)
        if phrase and re.search(rf"(?<!\w){re.escape(phrase)}(?!\w)", normalized):
            return True
        if phrase in _PARAPHRASES and re.search(_PARAPHRASES[phrase], normalized):
            return True
    stems = tuple(normalize(stem) for stem in topic_stems if isinstance(stem, str) and stem.strip())
    for clause in re.split(r"[.!?;\n]+", text):
        clause = normalize(clause)
        adjective = _TOPIC_ADJECTIVE.search(clause)
        if adjective and not _AVOID.search(clause):
            return True
        for word in re.finditer(r"[^\W_]+", clause):
            if not any(word.group().startswith(stem) for stem in stems):
                continue
            prefix = clause[:word.start()]
            request = _TOPIC_REQUEST.search(prefix)
            local_prefix = prefix.rsplit(",", 1)[-1]
            if ((request and _CONTENT_REQUEST.search(prefix)) or _DIRECT_TOPIC_REQUEST.search(prefix)) \
                    and not _AVOID.search(local_prefix):
                return True
    return False


@dataclass(frozen=True)
class CardPolicy:
    """Ограничения, которые можно проверить по известным меткам и блокам."""

    required_tags: tuple[str, ...]
    music_available: bool
    excluded_blocks: frozenset[str]
    calm_contests: bool


# Без явного согласия ведущего не снимаем базовые ограничения.
_ALLOWED_MUSIC = re.compile(
    r"\b(?:(?:будет|есть|доступна|будет играть|разрешена)\s+(?:фоновая\s+)?музыка|"
    r"музыка\s+(?:есть|будет|доступна|разрешена)|(?:можно|нужно|хотим|прошу)\s+"
    r"(?:включить\s+|использовать\s+)?музыку)\b"
)
_NO_MUSIC = re.compile(
    r"\b(?:(?:без|нельзя|не включать|не использовать|не будет|нет)\s+[\w\s]{0,40}?музык\w*|"
    r"музык\w*[\w\s]{0,32}?(?:не будет|нет|запрещен\w*))\b"
)
_NO_BLOCKS = {
    "танец": r"танц\w*|хореографи\w*",
    "конкурс": r"конкурс\w*|соревновани\w*",
    "тост": r"тост\w*",
}


def selection_policy(text, recognized=()):
    """Вывести безопасные фильтры из описания и проверенных ограничений."""
    restrictions = tuple(normalize(item) for item in recognized)
    clauses = tuple(normalize(clause) for clause in re.split(r"[.!?;\n]+", text))
    all_clauses = clauses + restrictions
    music_available = (any(_ALLOWED_MUSIC.search(clause) and not _AVOID.search(clause)
                           for clause in clauses)
                       and not any(_NO_MUSIC.search(clause) for clause in all_clauses))
    excluded = set()
    for block, terms in _NO_BLOCKS.items():
        # «Без активных конкурсов» не означает «без всех конкурсов».
        negative = re.compile(
            rf"\b(?:(?:без|никаких|нельзя|не предлагать|не нужны|не нужно)\s+(?:{terms})|"
            rf"(?:{terms})\s+(?:не будет|нет|запрещен\w*|не нужны|не надо))\b"
        )
        if any(negative.search(clause) for clause in all_clauses):
            excluded.add(block)
    if any(re.search(r"\b(?:нельзя вставать|не вставая|только сидя|без подвижных игр|без движений)\b",
                     clause) for clause in all_clauses):
        # Для танцев и подвижных конкурсов база не гарантирует режим сидя.
        excluded.update(("танец", "конкурс"))
    calm = any(re.search(r"\bбез\s+(?:подвижн\w*|активн\w*)\s+конкурс\w*\b", clause)
               for clause in all_clauses)
    tags = tuple(tag for tag in const.PREVIEW_TAGS if not (music_available and tag == "без музыки"))
    return CardPolicy(tags, music_available, frozenset(excluded), calm)


_ACTIVE_CONTEST = re.compile(
    r"\b(?:активн\w*|подвижн\w*|пантомим\w*|эстафет\w*|бег\w*|"
    r"пробеж\w*|прыга\w*|прыж\w*|показать жест\w*|в одном жесте|"
    r"встать|встают|перемеща\w*)\b"
)


def is_active_contest(title, body, tags):
    """Отсеять карточки, где явно требуется физическое действие."""
    return _ACTIVE_CONTEST.search(normalize(" ".join((title, body, *tags)))) is not None
