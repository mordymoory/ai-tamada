"""Проверки загрузки и поиска карточек без сети."""

import hashlib
import json
from time import perf_counter

import pytest

from knowledge import KnowledgeError, load_knowledge, main, search_cards

CONFIG = {"tag_weight": 3, "title_weight": 2, "body_weight": 1, "relevance_threshold": 0.5}
SECTION = "день рождения"


def make_card(card_id, **changes):
    """Сделать одну маленькую карточку для проверки."""
    card = dict(id=card_id, type="конкурс", section=SECTION,
                tags=["конкурс", "дети", "без алкоголя", "без музыки"],
                title="Слова", body="Предложите по очереди назвать слово.", duration_min=3)
    card.update(changes)
    return card


@pytest.fixture
def db(tmp_path):
    return tmp_path / "knowledge.json"


def write_cards(path, records):
    path.write_text(json.dumps(records, ensure_ascii=False), encoding="utf-8")
    return path


def find(cards, **kwargs):
    options = dict(section=SECTION, block="конкурс", config=CONFIG)
    return search_cards(cards, **(options | kwargs))


def test_hash_matches_raw_bytes_and_detects_changes(db):
    write_cards(db, [make_card("ok")])
    digest = hashlib.sha256(db.read_bytes()).hexdigest()
    assert load_knowledge(db, expected_sha256=digest).sha256 == digest
    with db.open("ab") as stream:
        stream.write(b"\n")
    with pytest.raises(KnowledgeError, match="SHA-256 не совпадает"):
        load_knowledge(db, expected_sha256=digest)


def test_missing_file(db):
    with pytest.raises(KnowledgeError, match="файл не найден"):
        load_knowledge(db)


@pytest.mark.parametrize(
    ("raw", "message"),
    [(b"oops", "некорректный JSON"), (b"\xff", "UTF-8"), (b"{}", "массив")],
    ids=["bad-json", "bad-utf8", "wrong-root"],
)
def test_invalid_database(db, raw, message):
    db.write_bytes(raw)
    with pytest.raises(KnowledgeError, match=message):
        load_knowledge(db)


@pytest.mark.parametrize("key", ["id", "type", "section", "tags", "title", "body"])
def test_required_field(db, key):
    record = make_card("ok")
    del record[key]
    with pytest.raises(KnowledgeError, match=key):
        load_knowledge(write_cards(db, [record]))


@pytest.mark.parametrize(
    "changes", [{"duration_min": True}, {"duration_min": 0}, {"warning": 12}],
    ids=["bool-duration", "zero-duration", "nontext-warning"],
)
def test_invalid_optional_field(db, changes):
    with pytest.raises(KnowledgeError):
        load_knowledge(write_cards(db, [make_card("ok", **changes)]))


def test_duration_can_be_absent(db):
    card = make_card("ok")
    del card["duration_min"]
    assert load_knowledge(write_cards(db, [card])).cards == [card]


def test_duplicate_ids(db):
    with pytest.raises(KnowledgeError, match="повторяется id"):
        load_knowledge(write_cards(db, [make_card("one"), make_card("one")]))


def test_traps_do_not_break_file_and_never_appear_in_results(db):
    trap_cards = [make_card("empty", body=""), make_card("spaces", body=" \n "),
                  make_card("warn", title="Тост", warning="на грани")]
    valid = make_card("ok")
    base = load_knowledge(write_cards(db, trap_cards + [valid]))
    assert len(base.cards) == 4
    assert find(base.cards) == [valid]
    assert not find(load_knowledge(write_cards(db, trap_cards)).cards)


def test_section_requirements_music_and_type():
    exact = make_card("near")
    filler = make_card("filler", section="универсальное")
    wrong_section = make_card("wedding", section="свадьба")
    wrong_tags = make_card("no-child", tags=["конкурс"])
    mus = make_card("music", tags=["конкурс", "дети", "нужна музыка"])
    backup = make_card("backup", type="запасной")
    wrong_block = make_card("wrong-block", tags=["танец", "дети"])
    cards = [wrong_section, wrong_tags, exact, filler, mus, backup, wrong_block]
    assert find(cards, required_tags=["дети"]) == [exact, filler]
    assert find(cards, required_tags=["дети"], music_available=True) == [mus, exact, filler]


def test_title_text_threshold_limit_and_stable_order():
    title = make_card("z", title="За ёлкой")
    full_text = make_card("b", body="Пригласите гостей за ёлкой.")
    no_hits = [make_card(key) for key in ["f", "a", "c"]]
    cards = [title, full_text, *no_hits]
    for order in (cards, list(reversed(cards))):
        assert [card["id"] for card in find(order, query="ЕЛКОЙ!")] == ["z", "b", "a"]
    stricter = CONFIG | {"relevance_threshold": 0.7}
    assert find(cards, query="елкой", config=stricter) == [title]
    assert not find(cards, query="аквариум", exact=True)
    assert not find(cards, query="ёлкой аквариум", exact=True)
    assert find(cards, query="за ёлкой", exact=True) == [title, full_text]


def test_other_base_with_same_schema_and_category_fallback(db):
    minimal = make_card("other", tags=["дети"])
    base = load_knowledge(write_cards(db, [minimal]))
    assert find(base.cards, required_tags=["дети"]) == [minimal]


def test_cli_no_matches_and_verified_hash(db, tmp_path, capsys):
    write_cards(db, [make_card("empty", body="")])
    config = tmp_path / "config.json"
    config.write_text(json.dumps(CONFIG), encoding="utf-8")
    hash_file = tmp_path / "test.sha256"
    hash_file.write_text(hashlib.sha256(db.read_bytes()).hexdigest() + "  ignored.json")
    args = ["--db", str(db), "--config", str(config), "--hash-file", str(hash_file),
            "--section", SECTION, "--block", "конкурс"]
    assert main(args) == 0
    assert "В моей базе такого нет" in capsys.readouterr().out


def test_loads_120_cards_under_two_seconds(db):
    write_cards(db, [make_card(f"test-{n:03}") for n in range(120)])
    started = perf_counter()
    base = load_knowledge(db)
    assert len(base.cards) == 120
    assert perf_counter() - started < 2.0
