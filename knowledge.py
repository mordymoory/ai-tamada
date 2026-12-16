"""Загрузка и поиск карточек локальной базы «ИИ-тамады»."""

import argparse
import hashlib
import json
import math
import re
from dataclasses import dataclass
from pathlib import Path


BLOCKS = ("встреча", "тост", "конкурс", "перерыв", "танец", "финал")
TYPES = {"конкурс", "тост", "подводка", "запасной"}
UNIVERSAL = "универсальное"
NO_RESULTS = "В моей базе такого нет"
STOP_WORDS = {
    "а", "без", "бы", "в", "во", "для", "до", "и", "из", "или", "к",
    "как", "за", "на", "не", "но", "о", "об", "от", "по", "при", "про",
    "с", "со", "у", "это", "есть", "нужно", "можно", "найди", "покажи",
    *BLOCKS,
}


class KnowledgeError(ValueError):
    """Файл базы или его содержимое нельзя использовать."""


@dataclass
class KnowledgeBase:
    """Карточки из файла и SHA-256 исходных байтов."""

    cards: list[dict]
    sha256: str


def _normalize(text):
    return " ".join(text.casefold().replace("ё", "е").split())


def _words(text):
    return set(re.findall(r"[^\W_]+", _normalize(text))) - STOP_WORDS


def _read_bytes(path, label):
    try:
        return Path(path).read_bytes()
    except FileNotFoundError as error:
        raise KnowledgeError(f"{label}: файл не найден ({path}).") from error
    except OSError as error:
        raise KnowledgeError(f"{label}: не удалось прочитать файл ({path}).") from error


def _decode_json(raw, label):
    try:
        return json.loads(raw.decode("utf-8"))
    except UnicodeError as error:
        raise KnowledgeError(f"{label}: ожидается кодировка UTF-8.") from error
    except json.JSONDecodeError as error:
        raise KnowledgeError(
            f"{label}: некорректный JSON (строка {error.lineno}, "
            f"столбец {error.colno})."
        ) from error


def _validate_card(card, number, used_ids):
    if not isinstance(card, dict):
        raise KnowledgeError(f"Карточка №{number}: ожидается объект JSON.")
    label = f"Карточка №{number}"
    for field in ("id", "type", "section", "title", "body"):
        value = card.get(field)
        if not isinstance(value, str) or (field != "body" and not value.strip()):
            raise KnowledgeError(f"{label}: неверное или отсутствующее поле {field}.")
    if card["type"] not in TYPES:
        raise KnowledgeError(f"{label}: неизвестный type {card['type']!r}.")
    tags = card.get("tags")
    if not isinstance(tags, list) or not all(
        isinstance(tag, str) and tag.strip() for tag in tags
    ):
        raise KnowledgeError(f"{label}: tags должен быть списком непустых строк.")
    if "duration_min" in card and (
        type(card["duration_min"]) is not int or card["duration_min"] <= 0
    ):
        raise KnowledgeError(f"{label}: duration_min должен быть целым числом > 0.")
    if "warning" in card and not isinstance(card["warning"], str):
        raise KnowledgeError(f"{label}: warning должен быть строкой.")
    card_id = card["id"].strip()
    if card_id in used_ids:
        raise KnowledgeError(f"{label}: повторяется id {card_id!r}.")
    used_ids.add(card_id)


def load_knowledge(path="data/knowledge.json", *, expected_sha256=None):
    """Прочитать UTF-8 JSON, проверить карточки и при необходимости сверить хеш."""
    raw = _read_bytes(path, "База карточек")
    digest = hashlib.sha256(raw).hexdigest()
    if expected_sha256 is not None:
        expected = expected_sha256.strip().lower()
        if not re.fullmatch(r"[a-f0-9]{64}", expected):
            raise KnowledgeError("Ожидаемый SHA-256 должен содержать 64 шестнадцатеричных знака.")
        if digest != expected:
            raise KnowledgeError("SHA-256 не совпадает. База отличается от зафиксированной.")
    cards = _decode_json(raw, "База карточек")
    if not isinstance(cards, list):
        raise KnowledgeError("База карточек: в корне JSON должен быть массив.")
    used_ids = set()
    for number, card in enumerate(cards, start=1):
        _validate_card(card, number, used_ids)
    return KnowledgeBase(cards, digest)


def _search_rules(config):
    keys = ("tag_weight", "title_weight", "body_weight", "relevance_threshold")
    values = []
    for key in keys:
        v = config.get(key)
        if (type(v) not in (int, float) or not (0 <= v <= 1e9)
                or not math.isfinite(v)):
            raise KnowledgeError(f"Конфигурация: неверное числовое значение {key}.")
        values.append(v)
    tag_weight, title_weight, body_weight, threshold = values
    if sum(values[:3]) == 0:
        raise KnowledgeError("Конфигурация: хотя бы один вес должен быть больше нуля.")
    if threshold > 1:
        raise KnowledgeError("Конфигурация: relevance_threshold должен быть от 0 до 1.")
    return tag_weight, title_weight, body_weight, threshold


def _blocks_for(card, tags):
    explicit = set(BLOCKS) & tags
    if explicit:
        return explicit
    # Если метки блока нет, выводим его только из однозначного типа.
    if card["type"] in {"конкурс", "тост"}:
        return {card["type"]}
    return set()


def search_cards(cards, *, section, block, config, query="", required_tags=(),
                 music_available=False, exact=False, reserve=False):
    """Выдать до трёх карточек, подходящих блоку и ограничениям."""
    tag_weight, title_weight, body_weight, threshold = _search_rules(config)
    section = _normalize(section)
    block = _normalize(block)
    if not section or block not in BLOCKS:
        return []
    query_words = _words(query)
    required = {_normalize(tag) for tag in required_tags}
    matches = []
    for card in cards:
        card_section = _normalize(card["section"])
        if card_section != section and (reserve or card_section != UNIVERSAL):
            continue
        if not card["body"].strip() or card.get("warning", "").strip():
            continue
        if (card["type"] == "запасной") != reserve:
            continue
        tags = {_normalize(tag) for tag in card["tags"]}
        if block not in _blocks_for(card, tags) or not required <= tags:
            continue
        if not music_available and "нужна музыка" in tags:
            continue

        title_words = _words(card["title"])
        body_words = _words(card["body"])
        title_hit = bool(query_words & title_words)
        body_hit = bool(query_words & body_words)
        if exact and (not query_words or not query_words <= title_words | body_words):
            continue
        points = tag_weight + title_weight * title_hit + body_weight * body_hit
        score = points / (tag_weight + title_weight + body_weight)
        if score >= threshold:
            matches.append((card_section != section, -score, card["id"], card))

    matches.sort(key=lambda result: result[:3])
    return [card for _, _, _, card in matches[:3]]


def main(argv=None):
    """Проверить загрузку и поиск из консоли, без Streamlit и GigaChat."""
    parser = argparse.ArgumentParser(description="Загрузка и поиск карточек ИИ-тамады")
    parser.add_argument("--db", default="data/knowledge.json")
    parser.add_argument("--config", default="config.json")
    parser.add_argument("--hash-file", help="Файл с ожидаемым SHA-256 (первое слово)")
    parser.add_argument("--section", required=True)
    parser.add_argument("--block", required=True, choices=BLOCKS)
    parser.add_argument("--query", default="")
    parser.add_argument("--require", action="append", default=[], help="Обязательная метка")
    parser.add_argument("--music", action="store_true", help="Музыка доступна")
    parser.add_argument("--exact", action="store_true", help="Искать по словам, не только меткам")
    args = parser.parse_args(argv)
    try:
        expected = None
        if args.hash_file:
            parts = _read_bytes(args.hash_file, "Файл хеша").decode("utf-8").split()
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
        print(NO_RESULTS)
    for card in result:
        minutes = card.get("duration_min", "не указано")
        duration = f"{minutes} мин" if isinstance(minutes, int) else minutes
        print(f"{card['id']} | {card['section']} | {card['title']} | {duration}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
