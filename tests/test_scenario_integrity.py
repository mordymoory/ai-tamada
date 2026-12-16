"""Проверка связи сообщения, карточек и сценария без обращения к сети."""

import hashlib
import json
from pathlib import Path

import pytest

import scenario_preview
from event_analysis import analyze_event, load_config
from knowledge import KnowledgeError, load_knowledge
from constants import BLOCKS, PREVIEW_TAGS
from scenario_preview import build_preview


ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def cards():
    digest = (ROOT / "knowledge.sha256").read_text(encoding="utf-8").split()[0]
    base = load_knowledge(ROOT / "data/knowledge.json", expected_sha256=digest)
    return {card["id"]: card for card in base.cards}


@pytest.mark.parametrize("number", [1, 2])
def test_preview_is_repeatable_and_preserves_card_fields(cards, number):
    text = (ROOT / f"examples/test_event_{number}.txt").read_text(encoding="utf-8-sig")
    settings = load_config()
    result = analyze_event(text, settings=settings, token="")
    assert result.status == "ready"
    args = text, result.event_type, result.duration_min, settings
    rows, missing, extras = build_preview(*args)
    assert not missing
    assert build_preview(*args) == (rows, missing, extras)
    assert [row["type"] for row in rows] == list(BLOCKS)
    for order, row in enumerate(rows, start=1):
        card = cards[row["card_id"]]
        assert row["order"] == order
        assert row["title"] == card["title"]
        assert row["say_text"] == card["body"]
        assert row["duration_min"] == card["duration_min"]
        assert set(PREVIEW_TAGS) <= set(card["tags"])


@pytest.fixture
def small_base(tmp_path, monkeypatch):
    """Подменяем только каталог данных. Загрузка, контроль хеша и поиск настоящие."""
    path = tmp_path / "data/knowledge.json"
    monkeypatch.setattr(scenario_preview, "KNOWLEDGE_FILE", path)
    monkeypatch.setattr(scenario_preview, "HASH_FILE", tmp_path / "knowledge.sha256")
    path.parent.mkdir()

    def write(records):
        path.write_text(json.dumps(records, ensure_ascii=False), encoding="utf-8")
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        (tmp_path / "knowledge.sha256").write_text(digest, encoding="utf-8")
        return path

    return write


def test_equal_distance_favors_shorter_plan_even_if_longer_card_ranks_first(cards, small_base):
    # «Настроение в цвете» (4 мин) выше в поиске, «Приветствие…» (2 мин) укладывается.
    small_base([cards["dr-08"], cards["dr-01"]])
    rows, missing, extras = build_preview("Настроение в цвете", "день рождения", 3, load_config())
    assert [row["card_id"] for row in rows] == ["dr-01"]
    assert missing == list(BLOCKS[1:])


def test_no_timed_card_means_no_preview(cards, small_base):
    card = cards["dr-01"].copy()
    del card["duration_min"]
    small_base([card])
    rows, missing, extras = build_preview("День рождения", "день рождения", 20, load_config())
    assert not rows
    assert missing == list(BLOCKS)


def test_preview_rejects_modified_file_before_search(cards, small_base):
    path = small_base([cards["dr-01"]])
    path.write_text("[]", encoding="utf-8")
    with pytest.raises(KnowledgeError, match="SHA-256"):
        build_preview("День рождения", "день рождения", 20, load_config())
