"""Предварительный просмотр на основе проверенной базы карточек."""

from itertools import product

import constants as const
from config import HASH_FILE, KNOWLEDGE_FILE
from event_rules import selection_policy
from knowledge import load_knowledge, search_cards


def load_scenario_knowledge():
    """Загрузить карточки и сверить их с контрольной суммой."""
    expected_hash = HASH_FILE.read_text(encoding=const.TEXT_ENCODING).split(maxsplit=1)
    return load_knowledge(
        KNOWLEDGE_FILE,
        expected_sha256=expected_hash[0] if expected_hash else const.EMPTY_TEXT,
    )


def build_preview(description, event_type, planned_minutes, settings):
    """Подобрать сценарий и дополнительные блоки для свободных минут."""
    rows, missing, extras, _ = build_scenario(
        description, event_type, planned_minutes, settings, include_reserves=False,
    )
    return rows, missing, extras


def build_scenario(description, event_type, planned_minutes, settings, *, include_reserves=True, constraints=()):
    """Подобрать сценарий, дополнительные блоки и замены для ведущего."""
    base = load_scenario_knowledge()
    policy = selection_policy(description, constraints)
    blocks = []
    missing = []
    for block in const.BLOCKS:
        if block in policy.excluded_blocks:
            continue
        # Минуты нужны для суммы. Если они не заданы, пробуем следующую карточку.
        cards = search_cards(
            base.cards, section=event_type, block=block, config=settings,
            query=description, required_tags=policy.required_tags, music_available=policy.music_available,
            calm_contests=policy.calm_contests,
        )
        timed = [item for item in cards if const.DURATION_MIN in item]
        if timed:
            blocks.append((block, timed))
        else:
            missing.append(block)

    if not blocks:
        return [], missing, [], {}

    def distance(cards):
        delta = sum(card[const.DURATION_MIN] for card in cards) - planned_minutes
        return abs(delta), delta > 0

    # До 3 вариантов на каждый из 6 блоков: максимум 729 комбинаций.
    # При равенстве сохраняем порядок поиска и предпочитаем не выходить за план.
    selected = min(product(*(cards for _, cards in blocks)), key=distance)
    def make_row(order, block, card):
        return {
            const.ORDER: order,
            const.TYPE: block,
            const.TITLE: card[const.TITLE],
            const.DURATION_MIN: card[const.DURATION_MIN],
            const.SAY_TEXT: card[const.BODY],
            const.CARD_ID: card[const.ID],
            **({const.SECTION: card[const.SECTION]} if include_reserves else {}),
        }

    rows = [
        make_row(order, block, card)
        for order, ((block, _), card) in enumerate(zip(blocks, selected), start=const.FIRST_BLOCK_NUMBER)
    ]
    used_ids = {row[const.CARD_ID] for row in rows}
    remaining = planned_minutes - sum(row[const.DURATION_MIN] for row in rows)
    extras = []
    if remaining > 0:
        for _, cards in blocks:
            for card in cards:
                card_id = card[const.ID]
                if card_id not in used_ids and card[const.DURATION_MIN] <= remaining:
                    extras.append(card)
                    used_ids.add(card_id)
        extras = extras[:const.MAX_ADJUSTMENTS]
    reserves = {}
    if include_reserves:
        for row, card in zip(rows, selected):
            order, block = row[const.ORDER], row[const.TYPE]
            candidates = search_cards(
                base.cards, section=card[const.SECTION], block=block, config=settings,
                query=description, required_tags=policy.required_tags, music_available=policy.music_available,
                reserve=True, calm_contests=policy.calm_contests,
            )
            reserves[order] = [
                make_row(order, block, candidate)
                for candidate in candidates if const.DURATION_MIN in candidate
            ]
    return rows, missing, extras, reserves
