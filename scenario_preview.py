"""Предварительный просмотр на основе проверенной базы карточек."""

from itertools import product
from pathlib import Path

from knowledge import BLOCKS, load_knowledge, search_cards


ROOT = Path(__file__).resolve().parent
# Безопасный набор по умолчанию: например, даже если разбор не заметил «Будут дети».
PREVIEW_TAGS = ("дети", "без алкоголя", "без пошлости", "без микрофона", "без музыки")


def build_preview(description, event_type, planned_minutes, settings):
    rows, missing, _ = build_scenario(description, event_type, planned_minutes, settings)
    return rows, missing


def build_scenario(description, event_type, planned_minutes, settings):
    """Выбрать карточки с указанными минутами и запасные варианты."""
    expected_hash = (ROOT / "knowledge.sha256").read_text(encoding="utf-8").split(maxsplit=1)
    base = load_knowledge(
        ROOT / "data" / "knowledge.json",
        expected_sha256=expected_hash[0] if expected_hash else "",
    )
    blocks = []
    missing = []
    for block in BLOCKS:
        # Минуты нужны для суммы. Если они не заданы, пробуем следующую карточку.
        cards = search_cards(
            base.cards, section=event_type, block=block, config=settings,
            query=description, required_tags=PREVIEW_TAGS,
        )
        timed = [item for item in cards if "duration_min" in item]
        if timed:
            blocks.append((block, timed))
        else:
            missing.append(block)

    if not blocks:
        return [], missing, {}

    def distance(cards):
        delta = sum(card["duration_min"] for card in cards) - planned_minutes
        return abs(delta), delta > 0

    # До 3 вариантов на каждый из 6 блоков: максимум 729 комбинаций.
    # При равенстве сохраняем порядок поиска и предпочитаем не выходить за план.
    selected = min(product(*(cards for _, cards in blocks)), key=distance)

    def make_row(order, block, card):
        return {
            "order": order,
            "type": block,
            "title": card["title"],
            "duration_min": card["duration_min"],
            "say_text": card["body"],
            "card_id": card["id"],
        }

    rows = []
    alternatives = {}
    for order, ((block, _), card) in enumerate(zip(blocks, selected), start=1):
        rows.append(make_row(order, block, card))
        reserves = search_cards(
            base.cards, section=card["section"], block=block, config=settings,
            query=description, required_tags=PREVIEW_TAGS, reserve=True,
        )
        alternatives[order] = [
            make_row(order, block, candidate)
            for candidate in reserves if "duration_min" in candidate
        ]
    return rows, missing, alternatives
