"""Проверки загрузки и поиска карточек без сети."""

import hashlib
import json
from time import perf_counter

import pytest

from knowledge import KnowledgeError, load_knowledge, search_cards
from tests import constants as sample

CONFIG = {sample.TAG_WEIGHT: 3, sample.TITLE_WEIGHT: 2, sample.BODY_WEIGHT: 1, sample.RELEVANCE_THRESHOLD: 0.5}
SECTION = sample.BIRTHDAY


def make_card(card_id, **changes):
    """Сделать одну маленькую карточку для проверки."""
    card = dict(id=card_id, type=sample.CONTEST, section=SECTION,
                tags=[sample.CONTEST, sample.CHILDREN, sample.NO_ALCOHOL, sample.NO_MUSIC],
                title=sample.CARD_TITLE, body=sample.CARD_BODY, duration_min=3)
    card.update(changes)
    return card


@pytest.fixture
def db(tmp_path):
    return tmp_path / sample.KNOWLEDGE_FILENAME


def write_cards(path, records):
    path.write_text(json.dumps(records, ensure_ascii=False), encoding=sample.UTF8)
    return path


def find(cards, **kwargs):
    options = dict(section=SECTION, block=sample.CONTEST, config=CONFIG)
    return search_cards(cards, **(options | kwargs))


def test_hash_matches_raw_bytes_and_detects_changes(db):
    write_cards(db, [make_card(sample.OK)])
    digest = hashlib.sha256(db.read_bytes()).hexdigest()
    assert load_knowledge(db, expected_sha256=digest).sha256 == digest
    with db.open(sample.APPEND_BYTES) as stream:
        stream.write(sample.NEWLINE_BYTES)
    with pytest.raises(KnowledgeError, match=sample.HASH_MISMATCH):
        load_knowledge(db, expected_sha256=digest)


def test_missing_file(db):
    with pytest.raises(KnowledgeError, match=sample.MISSING_FILE_ERROR):
        load_knowledge(db)


@pytest.mark.parametrize(
    (sample.RAW_PARAM, sample.MESSAGE_PARAM),
    [(sample.MALFORMED_BYTES, sample.INVALID_UTF8_BYTES), (sample.NON_LIST_JSON, sample.MALFORMED_JSON_ERROR), (sample.UTF8_ERROR, sample.LIST_ERROR)],
    ids=[sample.BAD_JSON_CASE, sample.BAD_UTF8_CASE, sample.WRONG_ROOT_CASE],
)
def test_invalid_database(db, raw, message):
    db.write_bytes(raw)
    with pytest.raises(KnowledgeError, match=message):
        load_knowledge(db)


@pytest.mark.parametrize(sample.KEY_PARAM, [sample.ID_KEY, sample.TYPE_KEY, sample.SECTION_KEY, sample.TAGS_KEY, sample.TITLE_KEY, sample.BODY_KEY])
def test_required_field(db, key):
    record = make_card(sample.OK)
    del record[key]
    with pytest.raises(KnowledgeError, match=key):
        load_knowledge(write_cards(db, [record]))


@pytest.mark.parametrize(
    sample.CHANGES_PARAM, [{sample.DURATION_MIN_KEY: True}, {sample.DURATION_MIN_KEY: 0}, {sample.WARNING_KEY: 12}],
    ids=[sample.BOOL_DURATION_CASE, sample.ZERO_DURATION_CASE, sample.NON_TEXT_WARNING_CASE],
)
def test_invalid_optional_field(db, changes):
    with pytest.raises(KnowledgeError):
        load_knowledge(write_cards(db, [make_card(sample.OK, **changes)]))


def test_duration_can_be_absent(db):
    card = make_card(sample.OK)
    del card[sample.DURATION_MIN_KEY]
    assert load_knowledge(write_cards(db, [card])).cards == [card]


def test_duplicate_ids(db):
    with pytest.raises(KnowledgeError, match=sample.DUPLICATE_ID_ERROR):
        load_knowledge(write_cards(db, [make_card(sample.DUPLICATE_CARD), make_card(sample.DUPLICATE_CARD)]))


def test_traps_do_not_break_file_and_never_appear_in_results(db):
    trap_cards = [make_card(sample.EMPTY_CASE, body=sample.EMPTY_TEXT), make_card(sample.SPACES_CARD, body=sample.WHITESPACE_BODY),
                  make_card(sample.WARNING_CARD, title=sample.TOAST_TITLE, warning=sample.WARNING_TEXT)]
    valid = make_card(sample.OK)
    base = load_knowledge(write_cards(db, trap_cards + [valid]))
    assert len(base.cards) == 4
    assert find(base.cards) == [valid]
    assert not find(load_knowledge(write_cards(db, trap_cards)).cards)


def test_section_requirements_music_and_type():
    exact = make_card(sample.NEAR_CARD)
    filler = make_card(sample.FILLER_CARD, section=sample.UNIVERSAL)
    wrong_section = make_card(sample.WEDDING_CARD, section=sample.WEDDING)
    wrong_tags = make_card(sample.NO_CHILD_CARD, tags=[sample.CONTEST])
    mus = make_card(sample.MUSIC_CARD, tags=[sample.CONTEST, sample.CHILDREN, sample.NEEDS_MUSIC])
    backup = make_card(sample.BACKUP_CARD, type=sample.RESERVE_TYPE)
    wrong_block = make_card(sample.WRONG_BLOCK_CARD, tags=[sample.DANCE, sample.CHILDREN])
    cards = [wrong_section, wrong_tags, exact, filler, mus, backup, wrong_block]
    assert find(cards, required_tags=[sample.CHILDREN]) == [exact, filler]
    assert find(cards, required_tags=[sample.CHILDREN], music_available=True) == [mus, exact, filler]


def test_title_text_threshold_limit_and_stable_order():
    title = make_card(sample.TITLE_MATCH_ID, title=sample.TREE_TITLE)
    full_text = make_card(sample.BODY_MATCH_ID, body=sample.TREE_BODY)
    no_hits = [make_card(key) for key in [sample.FILLER_F, sample.FILLER_A, sample.FILLER_C]]
    cards = [title, full_text, *no_hits]
    for order in (cards, list(reversed(cards))):
        assert [card[sample.ID_KEY] for card in find(order, query=sample.TREE_UPPER)] == [sample.TITLE_MATCH_ID, sample.BODY_MATCH_ID, sample.FILLER_A]
    stricter = CONFIG | {sample.RELEVANCE_THRESHOLD: 0.7}
    assert find(cards, query=sample.TREE_KEYWORD, config=stricter) == [title]
    assert not find(cards, query=sample.AQUARIUM, exact=True)
    assert not find(cards, query=sample.TREE_AND_AQUARIUM, exact=True)
    assert find(cards, query=sample.TREE_PHRASE, exact=True) == [title, full_text]


def test_other_base_with_same_schema_and_category_fallback(db):
    minimal = make_card(sample.OTHER_CARD, tags=[sample.CHILDREN])
    base = load_knowledge(write_cards(db, [minimal]))
    assert find(base.cards, required_tags=[sample.CHILDREN]) == [minimal]


def test_card_without_text_is_excluded_after_hash_verification(db):
    write_cards(db, [make_card(sample.EMPTY_CASE, body=sample.EMPTY_TEXT)])
    digest = hashlib.sha256(db.read_bytes()).hexdigest()
    base = load_knowledge(db, expected_sha256=digest)
    assert find(base.cards) == []


def test_loads_120_cards_under_two_seconds(db):
    write_cards(db, [make_card(sample.GENERATED_CARD_TEMPLATE.format(n)) for n in range(120)])
    started = perf_counter()
    base = load_knowledge(db)
    assert len(base.cards) == 120
    assert perf_counter() - started < 2.0
