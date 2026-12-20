"""Загрузка и поиск карточек локальной базы «ИИ-тамады»."""

import argparse
import hashlib
import json
import math
import re
from dataclasses import dataclass
from pathlib import Path

import constants as const
import messages as msg
from config import CONFIG_FILE, KNOWLEDGE_FILE
from event_rules import is_active_contest
from text_normalization import normalize


class KnowledgeError(ValueError):
    """Файл базы или его содержимое нельзя использовать."""


@dataclass
class KnowledgeBase:
    """Карточки из файла и SHA-256 исходных байтов."""

    cards: list[dict]
    sha256: str


def _words(text):
    return set(re.findall(const.WORD_PATTERN, normalize(text))) - const.STOP_WORDS


def _read_bytes(path, label):
    try:
        return Path(path).read_bytes()
    except FileNotFoundError as error:
        raise KnowledgeError(msg.FILE_MISSING.format(label, path)) from error
    except OSError as error:
        raise KnowledgeError(msg.READ_ERROR.format(label, path)) from error


def _decode_json(raw, label):
    try:
        return json.loads(raw.decode(const.TEXT_ENCODING))
    except UnicodeError as error:
        raise KnowledgeError(msg.INVALID_ENCODING.format(label)) from error
    except json.JSONDecodeError as error:
        raise KnowledgeError(
            msg.INVALID_JSON.format(label, error.lineno, error.colno)
        ) from error


def _validate_card(card, number, used_ids):
    if not isinstance(card, dict):
        raise KnowledgeError(msg.CARD_NOT_OBJECT.format(number))
    label = msg.CARD_LABEL.format(number)
    for field in const.REQUIRED_CARD_FIELDS:
        value = card.get(field)
        if not isinstance(value, str) or (field != const.BODY and not value.strip()):
            raise KnowledgeError(msg.INVALID_FIELD.format(label, field))
    if card[const.TYPE] not in const.TYPES:
        raise KnowledgeError(msg.INVALID_TYPE.format(label, card[const.TYPE]))
    tags = card.get(const.TAGS)
    if not isinstance(tags, list) or not all(
        isinstance(tag, str) and tag.strip() for tag in tags
    ):
        raise KnowledgeError(msg.INVALID_TAGS.format(label))
    if const.DURATION_MIN in card and (
        type(card[const.DURATION_MIN]) is not int or card[const.DURATION_MIN] < const.MIN_CARD_MINUTES
    ):
        raise KnowledgeError(msg.INVALID_DURATION.format(label))
    if const.WARNING in card and not isinstance(card[const.WARNING], str):
        raise KnowledgeError(msg.INVALID_WARNING.format(label))
    card_id = card[const.ID].strip()
    if card_id in used_ids:
        raise KnowledgeError(msg.DUPLICATE_ID.format(label, card_id))
    used_ids.add(card_id)


def load_knowledge(path=KNOWLEDGE_FILE, *, expected_sha256=None):
    """Прочитать UTF-8 JSON, проверить карточки и при необходимости сверить хеш."""
    raw = _read_bytes(path, msg.DATABASE_LABEL)
    digest = hashlib.sha256(raw).hexdigest()
    if expected_sha256 is not None:
        expected = expected_sha256.strip().lower()
        if not re.fullmatch(const.SHA256_PATTERN, expected):
            raise KnowledgeError(msg.INVALID_HASH)
        if digest != expected:
            raise KnowledgeError(msg.HASH_MISMATCH)
    cards = _decode_json(raw, msg.DATABASE_LABEL)
    if not isinstance(cards, list):
        raise KnowledgeError(msg.DATABASE_NOT_LIST)
    used_ids = set()
    for number, card in enumerate(cards, start=1):
        _validate_card(card, number, used_ids)
    return KnowledgeBase(cards, digest)


def _search_rules(config):
    values = []
    for key in const.SEARCH_KEYS:
        value = config.get(key)
        if (type(value) not in (int, float) or not (0 <= value <= const.MAX_SEARCH_WEIGHT)
                or not math.isfinite(value)):
            raise KnowledgeError(msg.INVALID_WEIGHT.format(key))
        values.append(value)
    tag_weight, title_weight, body_weight, threshold = values
    if tag_weight + title_weight + body_weight == 0:
        raise KnowledgeError(msg.ZERO_WEIGHTS)
    if threshold > const.MAX_RELEVANCE:
        raise KnowledgeError(msg.INVALID_THRESHOLD)
    return tag_weight, title_weight, body_weight, threshold


def _blocks_for(card, tags):
    explicit = set(const.BLOCKS) & tags
    if explicit:
        return explicit
    # Если метки блока нет, выводим его только из однозначного типа.
    if card[const.TYPE] in const.DIRECT_BLOCK_TYPES:
        return {card[const.TYPE]}
    return set()


def search_cards(cards, *, section, block, config, query=const.EMPTY_TEXT, required_tags=(),
                 music_available=False, exact=False, reserve=False, calm_contests=False):
    """Выдать до трёх обычных или запасных карточек для блока."""
    tag_weight, title_weight, body_weight, threshold = _search_rules(config)
    section = normalize(section)
    block = normalize(block)
    if not section or block not in const.BLOCKS:
        return []
    query_words = _words(query)
    required = {normalize(tag) for tag in required_tags}
    matches = []
    for card in cards:
        card_section = normalize(card[const.SECTION])
        if card_section != section and (reserve or card_section != const.UNIVERSAL):
            continue
        if not card[const.BODY].strip() or card.get(const.WARNING, const.EMPTY_TEXT).strip():
            continue
        if (card[const.TYPE] == const.RESERVE_TYPE) != reserve:
            continue
        tags = {normalize(tag) for tag in card[const.TAGS]}
        if block not in _blocks_for(card, tags) or not required <= tags:
            continue
        if not music_available and const.MUSIC_TAG in tags:
            continue
        if calm_contests and block == "конкурс" and is_active_contest(card[const.TITLE], card[const.BODY], tags):
            continue

        title_words = _words(card[const.TITLE])
        body_words = _words(card[const.BODY])
        title_hit = bool(query_words & title_words)
        body_hit = bool(query_words & body_words)
        if exact and (not query_words or not query_words <= title_words | body_words):
            continue
        points = tag_weight + title_weight * title_hit + body_weight * body_hit
        score = points / (tag_weight + title_weight + body_weight)
        if score >= threshold:
            matches.append((card_section != section, -score, card[const.ID], card))

    matches.sort(key=lambda result: result[:-1])
    return [card for _, _, _, card in matches[:const.MAX_CARDS_PER_BLOCK]]


def main(argv=None):
    """Проверить загрузку и поиск из консоли, без Streamlit и GigaChat."""
    parser = argparse.ArgumentParser(description="Загрузка и поиск карточек ИИ-тамады")
    parser.add_argument("--db", default=KNOWLEDGE_FILE)
    parser.add_argument("--config", default=CONFIG_FILE)
    parser.add_argument("--hash-file", help="Файл с ожидаемым SHA-256 (первое слово)")
    parser.add_argument("--section", required=True)
    parser.add_argument("--block", required=True, choices=const.BLOCKS)
    parser.add_argument("--query", default="")
    parser.add_argument("--require", action="append", default=[], help="Обязательная метка")
    parser.add_argument("--music", action="store_true", help="Музыка доступна")
    parser.add_argument("--exact", action="store_true", help="Искать по словам, не только меткам")
    args = parser.parse_args(argv)
    try:
        expected = None
        if args.hash_file:
            parts = _read_bytes(args.hash_file, "Файл хеша").decode(const.TEXT_ENCODING).split()
            if not parts:
                raise KnowledgeError("Файл хеша пуст.")
            expected = parts[0]
        base = load_knowledge(args.db, expected_sha256=expected)
        config = _decode_json(_read_bytes(args.config, "Конфиг"), "Конфиг")
        if not isinstance(config, dict):
            raise KnowledgeError("Конфиг: в корне JSON должен быть объект.")
        result = search_cards(
            base.cards, section=args.section, block=args.block, config=config,
            query=args.query, required_tags=args.require,
            music_available=args.music, exact=args.exact,
        )
    except (KnowledgeError, UnicodeError) as error:
        parser.error(str(error))
    print(f"Карточек в файле: {len(base.cards)}. SHA-256: {base.sha256}")
    if not result:
        print(const.NO_RESULTS)
    for card in result:
        minutes = card.get("duration_min", "не указано")
        duration = f"{minutes} мин" if isinstance(minutes, int) else minutes
        print(f"{card['id']} | {card['section']} | {card['title']} | {duration}")
    return const.EXIT_SUCCESS


if __name__ == const.MAIN_MODULE:
    raise SystemExit(main())
