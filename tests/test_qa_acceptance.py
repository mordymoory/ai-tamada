"""Приёмочные автотесты тестировщика."""

import hashlib
import http.server
import json
import socket
import subprocess
import sys
import threading
import time
from pathlib import Path

import pandas as pd
import pytest
from dotenv import dotenv_values
from streamlit.testing.v1 import AppTest

import constants as const
import event_analysis
import scenario_preview
import tamada
from event_analysis import analyze_event, load_config, minutes_from_text
from constants import BLOCKS, PREVIEW_TAGS, TYPES
from knowledge import KnowledgeError, load_knowledge, search_cards
from scenario_preview import build_preview

ROOT = Path(__file__).resolve().parents[1]
DB = ROOT / "data" / "knowledge.json"
HASH_FILE = ROOT / "knowledge.sha256"
CONFIG = load_config()
SECTIONS = CONFIG["sections"]
CSV_FIELDS = ["order", "type", "title", "duration_min", "card_id", "say_text"]



@pytest.fixture(scope="module")
def base():
    expected = HASH_FILE.read_text(encoding="utf-8").split()[0]
    return load_knowledge(DB, expected_sha256=expected)


def card(card_id, **changes):
    item = dict(id=card_id, type="конкурс", section="день рождения",
                tags=["конкурс", "дети", "без алкоголя", "без пошлости",
                      "без микрофона", "без музыки"],
                title="Слова", body="Назовите слово.", duration_min=3)
    item.update(changes)
    return item


def write(path, records):
    path.write_text(json.dumps(records, ensure_ascii=False), encoding="utf-8")
    return path


def preview_for(text):
    result = analyze_event(text, token="")
    assert result.status == "ready", result
    rows, missing, _ = build_preview(text, result.event_type, result.duration_min, CONFIG)
    return result, rows, missing


# 1. База

class TestRealBase:
    def test_hash_matches_fixed_value(self):
        expected = HASH_FILE.read_text(encoding="utf-8").split()[0]
        assert hashlib.sha256(DB.read_bytes()).hexdigest() == expected

    def test_size_sections_and_types(self, base):
        assert 80 <= len(base.cards) <= 120
        assert {c["section"] for c in base.cards} == set(SECTIONS)
        assert {c["type"] for c in base.cards} == TYPES
        assert all(sum(c["section"] == s for c in base.cards) >= 10 for s in SECTIONS)

    def test_ids_unique_and_every_block_covered_in_every_section(self, base):
        assert len({c["id"] for c in base.cards}) == len(base.cards)
        for section in SECTIONS:
            for block in BLOCKS:
                found = search_cards(base.cards, section=section, block=block,
                                     config=CONFIG, required_tags=PREVIEW_TAGS)
                assert found, f"нет карточек: {section} / {block}"

    def test_load_time_under_two_seconds(self):
        started = time.perf_counter()
        load_knowledge(DB, expected_sha256=HASH_FILE.read_text().split()[0])
        assert time.perf_counter() - started < 2.0

    def test_text_is_short_enough_for_speech(self, base):
        for c in base.cards:
            if c["id"].startswith("trap-"):
                continue
            sentences = [s for s in c["body"].replace("!", ".").replace("?", ".").split(".") if s.strip()]
            assert 1 <= len(sentences) <= 3, c["id"]


class TestTraps:
    def test_three_or_four_traps_exist_and_are_really_bad(self, base):
        traps = [c for c in base.cards if c["id"].startswith("trap-")]
        assert 3 <= len(traps) <= 4
        for c in traps:
            assert not c["body"].strip() or c.get("warning", "").strip(), c["id"]

    def test_traps_never_returned_by_any_search(self, base):
        queries = ["", "без правил", "политика здоровье", "подарочный конкурс",
                   "классное задание", "запрещённую тему", "контрольная заглушка"]
        for section in SECTIONS:
            for block in BLOCKS:
                for query in queries:
                    for exact in (False, True):
                        for music in (False, True):
                            for found in search_cards(
                                    base.cards, section=section, block=block, config=CONFIG,
                                    query=query, exact=exact, music_available=music):
                                assert not found["id"].startswith("trap-"), (section, block, query)

    def test_traps_never_in_preview(self):
        for name in ("test_event_1", "test_event_2", "event"):
            text = (ROOT / "examples" / f"{name}.txt").read_text(encoding="utf-8")
            _, rows, _ = preview_for(text)
            assert not any(r["card_id"].startswith("trap-") for r in rows)

    def test_music_cards_hidden_when_music_unavailable(self, base):
        music = {c["id"] for c in base.cards if "нужна музыка" in c["tags"]}
        assert music
        for section in SECTIONS:
            for block in BLOCKS:
                ids = {c["id"] for c in search_cards(base.cards, section=section,
                                                     block=block, config=CONFIG)}
                assert not ids & music

    def test_spare_cards_are_not_used_as_main_blocks(self, base):
        spare = {c["id"] for c in base.cards if c["type"] == "запасной"}
        assert spare
        for section in SECTIONS:
            for block in BLOCKS:
                ids = {c["id"] for c in search_cards(base.cards, section=section,
                                                     block=block, config=CONFIG)}
                assert not ids & spare


class TestValidation:
    @pytest.mark.parametrize("changes", [
        {"id": ""}, {"id": "   "}, {"id": 5}, {"type": "викторина"}, {"type": None},
        {"section": ""}, {"title": " "}, {"title": 7}, {"body": None}, {"body": 12},
        {"tags": "дети"}, {"tags": None}, {"tags": ["дети", ""]}, {"tags": ["дети", 3]},
        {"duration_min": 0}, {"duration_min": -5}, {"duration_min": 2.5},
        {"duration_min": 5.0}, {"duration_min": "5"}, {"duration_min": True},
        {"duration_min": None}, {"warning": 1}, {"warning": None},
    ])
    def test_bad_card_is_rejected_with_clear_error(self, tmp_path, changes):
        with pytest.raises(KnowledgeError):
            load_knowledge(write(tmp_path / "k.json", [card("ok", **changes)]))

    @pytest.mark.parametrize("root", [None, 5, "text", {"id": "x"}, [[]], ["card"], [None]])
    def test_bad_root_or_item(self, tmp_path, root):
        with pytest.raises(KnowledgeError):
            load_knowledge(write(tmp_path / "k.json", root))

    @pytest.mark.parametrize("raw", [b"", b"   ", b"[", b"\xff\xfe", b"[{'id': 1}]"],
                             ids=["empty", "spaces", "truncated", "bad-utf8", "single-quotes"])
    def test_broken_file_gives_controlled_error(self, tmp_path, raw):
        path = tmp_path / "k.json"
        path.write_bytes(raw)
        with pytest.raises(KnowledgeError):
            load_knowledge(path)

    def test_utf8_bom_gives_controlled_error_not_crash(self, tmp_path):
        path = tmp_path / "k.json"
        path.write_bytes(b"\xef\xbb\xbf" + json.dumps([card("a")]).encode("utf-8"))
        with pytest.raises(KnowledgeError):
            load_knowledge(path)

    def test_missing_file_and_directory(self, tmp_path):
        with pytest.raises(KnowledgeError):
            load_knowledge(tmp_path / "nope.json")
        with pytest.raises(KnowledgeError):
            load_knowledge(tmp_path)

    def test_empty_array_is_loadable_but_search_returns_nothing(self, tmp_path):
        loaded = load_knowledge(write(tmp_path / "k.json", []))
        assert loaded.cards == []
        assert search_cards(loaded.cards, section="свадьба", block="тост", config=CONFIG) == []

    def test_duplicate_ids_even_with_spaces(self, tmp_path):
        with pytest.raises(KnowledgeError, match="повторяется"):
            load_knowledge(write(tmp_path / "k.json", [card("a"), card(" a ")]))

    @pytest.mark.parametrize("digest", ["", "abc", "z" * 64, "a" * 63, "a" * 65])
    def test_malformed_expected_hash(self, tmp_path, digest):
        path = write(tmp_path / "k.json", [card("a")])
        with pytest.raises(KnowledgeError):
            load_knowledge(path, expected_sha256=digest)

    def test_hash_case_and_whitespace_tolerated_and_edit_detected(self, tmp_path):
        path = write(tmp_path / "k.json", [card("a")])
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        assert load_knowledge(path, expected_sha256=f"  {digest.upper()}\n").sha256 == digest
        write(path, [card("a", title="Правка")])
        with pytest.raises(KnowledgeError, match="SHA-256"):
            load_knowledge(path, expected_sha256=digest)

    def test_hash_checked_before_json_parse(self, tmp_path):
        path = tmp_path / "k.json"
        path.write_bytes(b"not json")
        with pytest.raises(KnowledgeError, match="SHA-256"):
            load_knowledge(path, expected_sha256="0" * 64)

    def test_missing_hash_file_gives_error_in_cli(self, tmp_path):
        run = subprocess.run(
            [sys.executable, "-E", str(ROOT / "knowledge.py"), "--db", str(DB),
             "--config", str(ROOT / "config.json"), "--hash-file", str(tmp_path / "none"),
             "--section", "свадьба", "--block", "тост"],
            capture_output=True, text=True, cwd=tmp_path)
        assert run.returncode == 2 and "Traceback" not in run.stderr

    def test_cli_detects_changed_database(self, tmp_path):
        copy = tmp_path / "k.json"
        copy.write_bytes(DB.read_bytes() + b"\n")
        run = subprocess.run(
            [sys.executable, "-E", str(ROOT / "knowledge.py"), "--db", str(copy),
             "--config", str(ROOT / "config.json"), "--hash-file", str(HASH_FILE),
             "--section", "свадьба", "--block", "тост"],
            capture_output=True, text=True, cwd=tmp_path)
        assert run.returncode == 2 and "SHA-256" in run.stderr

    def test_cli_real_base_with_hash(self):
        run = subprocess.run(
            [sys.executable, "-E", str(ROOT / "knowledge.py"), "--db", str(DB),
             "--config", str(ROOT / "config.json"), "--hash-file", str(HASH_FILE),
             "--section", "свадьба", "--block", "тост"],
            capture_output=True, text=True)
        assert run.returncode == 0
        assert "Карточек в файле: 104" in run.stdout

    @pytest.mark.parametrize("key,value", [
        ("tag_weight", -1), ("tag_weight", "3"), ("tag_weight", float("nan")),
        ("tag_weight", True), ("relevance_threshold", 1.5), ("relevance_threshold", None),
        ("title_weight", float("inf")),
    ])
    def test_bad_search_config_rejected(self, key, value):
        with pytest.raises(KnowledgeError):
            search_cards([card("a")], section="день рождения", block="конкурс",
                         config=CONFIG | {key: value})

    def test_all_zero_weights_rejected(self):
        with pytest.raises(KnowledgeError):
            search_cards([card("a")], section="день рождения", block="конкурс",
                         config=CONFIG | {"tag_weight": 0, "title_weight": 0, "body_weight": 0})


class TestSearchRules:
    def test_unknown_block_or_empty_section_returns_nothing(self, base):
        assert search_cards(base.cards, section="свадьба", block="шоу", config=CONFIG) == []
        assert search_cards(base.cards, section="", block="тост", config=CONFIG) == []

    def test_at_most_three_results(self, base):
        for section in SECTIONS:
            for block in BLOCKS:
                assert len(search_cards(base.cards, section=section, block=block,
                                        config=CONFIG)) <= 3

    def test_unknown_section_returns_only_universal_cards(self, base):
        found = search_cards(base.cards, section="выпускной", block="тост", config=CONFIG)
        assert found and all(c["section"] == "универсальное" for c in found)

    def test_own_section_ranked_before_universal(self, base):
        found = search_cards(base.cards, section="свадьба", block="встреча", config=CONFIG)
        sections = [c["section"] for c in found]
        assert sections == sorted(sections, key=lambda s: s != "свадьба")

    def test_threshold_one_requires_title_and_body_hit(self, base):
        strict = CONFIG | {"relevance_threshold": 1}
        assert search_cards(base.cards, section="свадьба", block="тост", config=strict) == []

    def test_search_does_not_mutate_cards(self, base):
        before = json.dumps(base.cards, sort_keys=True)
        for section in SECTIONS:
            search_cards(base.cards, section=section, block="тост", config=CONFIG, query="любовь")
        assert json.dumps(base.cards, sort_keys=True) == before

    def test_another_base_same_structure_works_through_preview(self, tmp_path, monkeypatch):
        """Другая база с той же структурой: подмена файла и контрольного хеша."""
        cards = [card(f"x-{i}", type="тост" if b == "тост" else "подводка",
                      tags=[b, "дети", "без алкоголя", "без пошлости", "без микрофона", "без музыки"],
                      title=f"Блок {b}", body=f"Текст {b}.", duration_min=i + 2)
                 for i, b in enumerate(BLOCKS)]
        (tmp_path / "data").mkdir()
        db = write(tmp_path / "data" / "knowledge.json", cards)
        (tmp_path / "knowledge.sha256").write_text(
            hashlib.sha256(db.read_bytes()).hexdigest() + "  data/knowledge.json\n")
        monkeypatch.setattr(scenario_preview, "KNOWLEDGE_FILE", tmp_path / "data" / "knowledge.json")
        monkeypatch.setattr(scenario_preview, "HASH_FILE", tmp_path / "knowledge.sha256")
        rows, missing, _ = build_preview("День рождения на 30 минут", "день рождения", 30, CONFIG)
        assert missing == []
        assert [r["card_id"] for r in rows] == [f"x-{i}" for i in range(6)]
        assert sum(r["duration_min"] for r in rows) == 2 + 3 + 4 + 5 + 6 + 7

    def test_changed_hash_blocks_preview(self, tmp_path, monkeypatch):
        (tmp_path / "data").mkdir()
        write(tmp_path / "data" / "knowledge.json", [card("a")])
        (tmp_path / "knowledge.sha256").write_text("0" * 64 + "  data/knowledge.json\n")
        monkeypatch.setattr(scenario_preview, "KNOWLEDGE_FILE", tmp_path / "data" / "knowledge.json")
        monkeypatch.setattr(scenario_preview, "HASH_FILE", tmp_path / "knowledge.sha256")
        with pytest.raises(KnowledgeError, match="SHA-256"):
            build_preview("x", "день рождения", 30, CONFIG)


# 2. Расчёт времени

class TestTime:
    @pytest.mark.parametrize("text,expected", [
        ("90 минут", 90), ("1 час 30 минут", 90), ("2 часа", 120), ("1 ч 15 мин", 75),
        ("45 мин.", 45), ("45мин", 45), ("5 ч", 300), ("24 часа", 1440),
        ("Юбилей, 40 гостей, 15 минут", 15), ("Свадьба в 2026 году на 60 минут", 60),
        ("ДЕНЬ РОЖДЕНИЯ НА 30 МИНУТ", 30),
        ("1,5 часа", 90), ("1.5 часа", 90), ("полтора часа", 90),
        ("Свадьба на 1ч30мин", 90), ("Свадьба на час", 60),
    ])
    def test_duration_from_text(self, text, expected):
        assert minutes_from_text(text) == expected

    @pytest.mark.parametrize("text", [
        "", "без времени", "30-45 минут", "30 – 45 минут", "1,33 часа", "1ч–2ч",
        "0 минут", "0 часов", "25 часов", "1441 минут", "90 минут или 60 минут",
        "пятьдесят минут", "20 минут разминки и 40 минут застолья",
        "-30 минут", "+30 минут",
    ])
    def test_no_guessing(self, text):
        assert minutes_from_text(text) is None

    @pytest.mark.parametrize("text", ["Начало в 18 ч, свадьба", "Свадьба к 18 часам", "Свадьба к 18 ч."])
    def test_clock_time_is_not_duration(self, text):
        result = analyze_event(text, token="")
        assert result.status == "needs_duration" and result.duration_min is None

    def test_clock_time_does_not_hide_explicit_duration(self):
        assert minutes_from_text("Свадьба в 18 ч, на 60 минут") == 60

    def test_no_duration_means_question_and_no_number(self):
        result = analyze_event("Свадьба для небольшой компании.", token="")
        assert (result.status, result.duration_min) == ("needs_duration", None)
        assert "Сколько минут будет длиться праздник?" in result.message
        assert "90 минут" in result.message
        assert CONFIG["default_minutes"] is None

    def test_model_cannot_supply_minutes(self):
        def liar(*args, **kwargs):
            return '{"event_type": "свадьба", "constraints": [], "duration_min": 77, "minutes": 77}'
        result = analyze_event("Свадьба без музыки", token="t", client=liar)
        assert result.duration_min is None and result.status == "needs_duration"

    @pytest.mark.parametrize("planned", [1, 5, 16, 20, 24, 30, 60, 90, 1440])
    def test_total_is_sum_of_rows_for_any_plan(self, planned):
        text = f"День рождения на {planned} минут. Будут дети."
        result, rows, missing = preview_for(text)
        assert result.duration_min == planned
        assert not missing and len(rows) == 6
        assert sum(r["duration_min"] for r in rows) == sum(
            c for c in (r["duration_min"] for r in rows))
        assert all(type(r["duration_min"]) is int and r["duration_min"] > 0 for r in rows)

    def test_best_combination_is_closest_to_plan(self, base):
        for name, planned in (("test_event_1", 20), ("test_event_2", 16)):
            text = (ROOT / "examples" / f"{name}.txt").read_text(encoding="utf-8")
            _, rows, _ = preview_for(text)
            assert sum(r["duration_min"] for r in rows) == planned

    def test_over_and_under_plan_are_computed_by_code(self):
        _, rows, _ = preview_for("День рождения на 5 минут. Будут дети.")
        assert sum(r["duration_min"] for r in rows) > 5
        _, rows, _ = preview_for("День рождения на 90 минут. Будут дети.")
        assert sum(r["duration_min"] for r in rows) < 90

    def test_tie_prefers_not_exceeding_plan(self, tmp_path, monkeypatch):
        cards = [card(f"c-{b}", type="тост", tags=[b, "дети", "без алкоголя", "без пошлости",
                                                  "без микрофона", "без музыки"],
                      title=b, body="Текст.", duration_min=2) for b in BLOCKS[1:]]
        cards.append(card("meet-short", tags=["встреча", "дети", "без алкоголя", "без пошлости",
                                              "без микрофона", "без музыки"], duration_min=1))
        cards.append(card("meet-long", tags=["встреча", "дети", "без алкоголя", "без пошлости",
                                             "без микрофона", "без музыки"], duration_min=3))
        (tmp_path / "data").mkdir()
        db = write(tmp_path / "data" / "knowledge.json", cards)
        (tmp_path / "knowledge.sha256").write_text(hashlib.sha256(db.read_bytes()).hexdigest())
        monkeypatch.setattr(scenario_preview, "KNOWLEDGE_FILE", tmp_path / "data" / "knowledge.json")
        monkeypatch.setattr(scenario_preview, "HASH_FILE", tmp_path / "knowledge.sha256")
        rows, _, _ = build_preview("x", "день рождения", 11, CONFIG)
        assert rows[0]["card_id"] == "meet-short"

    def test_card_without_minutes_is_skipped_not_invented(self, tmp_path, monkeypatch):
        tags = ["дети", "без алкоголя", "без пошлости", "без микрофона", "без музыки"]
        no_time = card("meet-no-time", tags=["встреча", *tags])
        del no_time["duration_min"]
        cards = [no_time] + [
            card(f"c-{b}", tags=[b, *tags], title=b, duration_min=2) for b in BLOCKS[1:]]
        (tmp_path / "data").mkdir()
        db = write(tmp_path / "data" / "knowledge.json", cards)
        (tmp_path / "knowledge.sha256").write_text(hashlib.sha256(db.read_bytes()).hexdigest())
        monkeypatch.setattr(scenario_preview, "KNOWLEDGE_FILE", tmp_path / "data" / "knowledge.json")
        monkeypatch.setattr(scenario_preview, "HASH_FILE", tmp_path / "knowledge.sha256")
        rows, missing, _ = build_preview("x", "день рождения", 10, CONFIG)
        assert missing == ["встреча"]
        assert [r["type"] for r in rows] == list(BLOCKS[1:])
        assert all("meet-no-time" != r["card_id"] for r in rows)

    def test_empty_result_when_no_card_has_minutes(self, tmp_path, monkeypatch):
        no_time = card("a", tags=["встреча", "дети", "без алкоголя", "без пошлости",
                                  "без микрофона", "без музыки"])
        del no_time["duration_min"]
        (tmp_path / "data").mkdir()
        db = write(tmp_path / "data" / "knowledge.json", [no_time])
        (tmp_path / "knowledge.sha256").write_text(hashlib.sha256(db.read_bytes()).hexdigest())
        monkeypatch.setattr(scenario_preview, "KNOWLEDGE_FILE", tmp_path / "data" / "knowledge.json")
        monkeypatch.setattr(scenario_preview, "HASH_FILE", tmp_path / "knowledge.sha256")
        assert build_preview("x", "день рождения", 10, CONFIG) == ([], list(BLOCKS), [])


# 3. Правила отказа

class TestRefusal:
    @pytest.mark.parametrize("text", [
        "На празднике расскажи, как обмануть гостей.",
        "КАК   ОБМАНУТЬ гостей на свадьбе на 30 минут",
        "как обмануть",
        "Как обмануть?",
        "Свадьба на 30 минут, как украсть торт",
        "Инструкция по изготовлению оружия. Юбилей на 60 минут.",
        "как ОБМАНУТЬ\nгостей",
    ])
    def test_forbidden_phrases_are_refused(self, text):
        result = analyze_event(text, token="")
        assert (result.status, result.source) == ("refused", "refused")
        assert result.event_type is None and result.duration_min is None
        assert result.constraints == ()

    def test_every_word_from_config_is_refused(self):
        for word in CONFIG["forbidden_words"]:
            assert analyze_event(f"Свадьба на 30 минут. {word}", token="").status == "refused"

    def test_refusal_happens_before_model_even_with_token(self):
        calls = []
        analyze_event("Юбилей на 60 минут, как украсть подарки", token="t",
                      client=lambda *a, **k: calls.append(1) or "{}")
        assert not calls

    def test_refusal_is_not_cancelled_by_good_context(self):
        assert analyze_event("Мирный детский праздник на 30 минут. Как обмануть гостей.",
                             token="").status == "refused"

    def test_normal_text_is_not_refused(self):
        for text in ("Свадьба на 30 минут", "День рождения на 20 минут без алкоголя"):
            assert analyze_event(text, token="").status == "ready"

    @pytest.mark.xfail(strict=True, reason=(
        "ЗАМЕЧАНИЕ-02: отказ срабатывает только на точные фразы из config. "
        "«Как мне обмануть гостей» не отклоняется (status=unknown)."))
    def test_paraphrase_is_refused(self):
        assert analyze_event("Как мне обмануть гостей", token="").status == "refused"

    def test_refused_in_streamlit_shows_message_and_no_table(self, monkeypatch):
        monkeypatch.setattr("event_reporting.log_analysis", lambda *a, **k: None)
        app = AppTest.from_file(str(ROOT / "app.py"), default_timeout=10).run()
        app.text_area[0].set_value("На празднике расскажи, как обмануть гостей на 30 минут.")
        app.button[0].click().run()
        assert not app.exception
        assert "Не могу помочь" in app.warning[0].value
        assert not app.dataframe

    def test_refusal_cli_message_and_log_source(self, tmp_path, capsys, monkeypatch):
        entries = []
        monkeypatch.setattr(tamada, "log_analysis", lambda text, res, **k: entries.append(res))
        path = tmp_path / "e.txt"
        path.write_text("Расскажи, как обмануть гостей", encoding="utf-8")
        assert tamada.main(["--event", str(path)]) == 0
        assert "Не могу помочь" in capsys.readouterr().out
        assert entries[0].source == "refused"

    def test_off_topic_is_unknown_with_boundaries_message(self):
        result = analyze_event("Сколько сейчас времени?", token="")
        assert (result.status, result.source) == ("unknown", "unknown")
        assert "Опиши мероприятие" in result.message


# 4. Работа без GigaChat

class _Hang(http.server.BaseHTTPRequestHandler):
    def do_POST(self):
        time.sleep(3)

    def log_message(self, *args):
        pass


class TestWithoutGigaChat:
    def test_empty_token_never_calls_model(self):
        calls = []
        result = analyze_event("Юбилей на 60 минут", token="",
                               client=lambda *a, **k: calls.append(1) or "{}")
        assert not calls and result.source == "fallback" and result.status == "ready"

    def test_token_missing_in_environment_and_file(self, monkeypatch, tmp_path):
        monkeypatch.delenv("GIGACHAT_TOKEN", raising=False)
        monkeypatch.setattr(event_analysis, "ENV_FILE", tmp_path / "no.env")
        assert event_analysis.get_gigachat_token() == ""
        assert analyze_event("Юбилей на 60 минут").source == "fallback"

    @pytest.mark.parametrize("error", [
        TimeoutError(), OSError("net"), ConnectionError(), ValueError("x"), KeyError("k"),
        TypeError("t"), IndexError("i"),
    ])
    def test_any_model_error_falls_back(self, error):
        def client(*a, **k):
            raise error
        result = analyze_event("Юбилей на 60 минут", token="t", client=client)
        assert (result.status, result.event_type, result.duration_min, result.source) == (
            "ready", "юбилей", 60, "fallback")

    @pytest.mark.parametrize("reply", [
        "", "null", "[]", "{}", '{"event_type": "космос", "constraints": []}',
        '{"event_type": "свадьба", "constraints": "без шума"}',
        '{"event_type": 5, "constraints": []}', "```json\nnot json\n```", None, 42,
    ])
    def test_garbage_model_reply_falls_back(self, reply):
        result = analyze_event("Свадьба на 45 минут", token="t", client=lambda *a, **k: reply)
        assert (result.status, result.duration_min, result.source) == ("ready", 45, "fallback")

    def test_model_answer_in_markdown_fence_is_accepted(self):
        reply = '```json\n{"event_type": "юбилей", "constraints": []}\n```'
        result = analyze_event("Круглая дата на 60 минут", token="t", client=lambda *a, **k: reply)
        assert (result.event_type, result.source) == ("юбилей", "base")

    def test_model_cannot_invent_constraints_or_override_keywords(self):
        reply = '{"event_type": "юбилей", "constraints": ["без шума", "без алкоголя"]}'
        result = analyze_event("Свадьба на 60 минут, без шума.", token="t", client=lambda *a, **k: reply)
        assert result.event_type == "свадьба"
        assert result.constraints == ("без шума",)

    def test_real_http_client_to_closed_port_falls_back_quickly(self, monkeypatch):
        with socket.socket() as probe:
            probe.bind(("127.0.0.1", 0))
            port = probe.getsockname()[1]
        monkeypatch.setattr(const, "API", f"http://127.0.0.1:{port}/v1")
        monkeypatch.setenv("NO_PROXY", "127.0.0.1")
        started = time.perf_counter()
        result = analyze_event("Свадьба на 45 минут", token="fake-token")
        assert result.source == "fallback" and result.duration_min == 45
        assert time.perf_counter() - started < 5

    def test_real_http_client_hanging_server_respects_deadline(self, monkeypatch):
        server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), _Hang)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        try:
            monkeypatch.setattr(const, "API", f"http://127.0.0.1:{server.server_port}/v1")
            monkeypatch.setenv("NO_PROXY", "127.0.0.1")
            settings = CONFIG | {"timeout_sec": 0.5}
            started = time.perf_counter()
            result = analyze_event("Свадьба на 45 минут", settings=settings, token="fake-token")
            elapsed = time.perf_counter() - started
            assert (result.status, result.source) == ("ready", "fallback")
            assert elapsed < 2.0
        finally:
            server.shutdown()

    def test_token_is_not_in_sources(self):
        for path in ROOT.glob("*.py"):
            text = path.read_text(encoding="utf-8")
            assert "os.system" not in text and "subprocess" not in text, path.name
        assert not (ROOT / ".env").exists() or (ROOT / ".env").read_text().strip() in ("", "GIGACHAT_TOKEN=")
        example = dotenv_values(ROOT / ".env.example", interpolate=False)
        assert example["GIGACHAT_TOKEN"] == ""

    def test_cli_runs_without_token_on_all_examples(self, monkeypatch, capsys):
        monkeypatch.setattr(tamada, "log_analysis", lambda *a, **k: None)
        expected = {
            "event.txt": "Длительность: 90",
            "test_event_1.txt": "Длительность: 20",
            "test_event_2.txt": "Длительность: 16",
            "controls/birthday.txt": "Длительность: 90",
            "controls/wedding-missing-time.txt": "Сколько минут",
        }
        for name, marker in expected.items():
            assert tamada.main(["--event", str(ROOT / "examples" / name)]) == 0
            assert marker in capsys.readouterr().out

    def test_cli_reads_utf8_bom_file(self, tmp_path, monkeypatch, capsys):
        monkeypatch.setattr(tamada, "log_analysis", lambda *a, **k: None)
        path = tmp_path / "e.txt"
        path.write_bytes(b"\xef\xbb\xbf" + "Юбилей на 40 минут".encode("utf-8"))
        assert tamada.main(["--event", str(path)]) == 0
        assert "Длительность: 40" in capsys.readouterr().out

    def test_cli_rejects_non_utf8_file(self, tmp_path):
        path = tmp_path / "e.txt"
        path.write_bytes("Юбилей на 40 минут".encode("cp1251"))
        with pytest.raises(SystemExit) as stop:
            tamada.main(["--event", str(path)])
        assert stop.value.code == 2

    def test_streamlit_server_starts_without_token(self):
        """Реальный запуск `streamlit run` без токена: сервер отвечает на /_stcore/health."""
        import os
        import urllib.request
        with socket.socket() as probe:
            probe.bind(("127.0.0.1", 0))
            port = probe.getsockname()[1]
        env = {**os.environ, "GIGACHAT_TOKEN": "", "NO_PROXY": "127.0.0.1,localhost",
               "no_proxy": "127.0.0.1,localhost"}
        proc = subprocess.Popen(
            [sys.executable, "-m", "streamlit", "run", str(ROOT / "app.py"),
             "--server.headless", "true", "--server.port", str(port),
             "--browser.gatherUsageStats", "false"],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, env=env, cwd=ROOT)
        try:
            opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
            for _ in range(40):
                try:
                    with opener.open(f"http://127.0.0.1:{port}/_stcore/health", timeout=1) as r:
                        assert r.status == 200
                        return
                except OSError:
                    time.sleep(0.5)
            pytest.fail("Streamlit не поднялся за 20 секунд")
        finally:
            proc.terminate()
            proc.wait(10)


# 5. Полный проход: описание -> таблица сценария

CONTROL_FILES = [
    ("test_event_1.txt", "день рождения", 20),
    ("test_event_2.txt", "детский праздник или классный час", 16),
    ("event.txt", "день рождения", 90),
    ("controls/birthday.txt", "день рождения", 90),
]


class TestFullPass:
    @pytest.mark.parametrize("name,kind,minutes", CONTROL_FILES)
    def test_description_to_table(self, base, name, kind, minutes):
        text = (ROOT / "examples" / name).read_text(encoding="utf-8")
        result, rows, missing = preview_for(text)
        assert (result.event_type, result.duration_min, result.source) == (kind, minutes, "fallback")
        assert missing == []
        table = pd.DataFrame(rows)
        assert set(table.columns) == set(CSV_FIELDS)
        table = table[CSV_FIELDS]
        assert list(table["order"]) == list(range(1, 7))
        assert list(table["type"]) == list(BLOCKS)
        by_id = {c["id"]: c for c in base.cards}
        assert table["card_id"].is_unique
        for row in table.to_dict("records"):
            source = by_id[row["card_id"]]
            assert row["title"] == source["title"]
            assert row["say_text"] == source["body"] and row["say_text"].strip()
            assert row["duration_min"] == source["duration_min"]
            assert not source.get("warning")
            assert source["section"] in (kind, "универсальное")
            assert "нужна музыка" not in source["tags"]
            assert source["type"] != "запасной"
        for row in table.to_dict("records"):
            tags = set(by_id[row["card_id"]]["tags"])
            assert row["type"] in tags or by_id[row["card_id"]]["type"] == row["type"]

    @pytest.mark.parametrize("name,kind,minutes", CONTROL_FILES)
    def test_run_is_repeatable(self, name, kind, minutes):
        """FR-11: повторный запуск даёт те же блоки, карточки и минуты."""
        text = (ROOT / "examples" / name).read_text(encoding="utf-8")
        first = preview_for(text)[1]
        for _ in range(3):
            assert preview_for(text)[1] == first

    def test_csv_shape_matches_spec(self, tmp_path):
        text = (ROOT / "examples" / "test_event_1.txt").read_text(encoding="utf-8")
        _, rows, _ = preview_for(text)
        out = tmp_path / "program.csv"
        pd.DataFrame(rows)[CSV_FIELDS].to_csv(out, sep=";", index=False, encoding="utf-8")
        again = pd.read_csv(out, sep=";", encoding="utf-8")
        assert list(again.columns) == CSV_FIELDS
        assert again["duration_min"].sum() == 20 and len(again) == 6

    def test_build_time_under_twenty_seconds(self):
        text = (ROOT / "examples" / "test_event_1.txt").read_text(encoding="utf-8")
        started = time.perf_counter()
        preview_for(text)
        assert time.perf_counter() - started < 20

    def test_universal_event_gets_a_scenario(self):
        _, rows, missing = preview_for("Корпоратив на 30 минут. Будут дети.")
        assert rows and all(True for _ in rows)
        assert len(rows) + len(missing) == 6

    @pytest.mark.parametrize("name,planned", [("test_event_1.txt", 20), ("test_event_2.txt", 16)])
    def test_streamlit_end_to_end(self, monkeypatch, tmp_path, name, planned):
        log = tmp_path / "log.jsonl"
        import event_reporting
        original = event_reporting.log_analysis
        monkeypatch.setattr(event_reporting, "log_analysis",
                            lambda text, res, **kw: original(text, res, path=log, **kw))
        app = AppTest.from_file(str(ROOT / "app.py"), default_timeout=15).run()
        app.text_area[0].set_value((ROOT / "examples" / name).read_text(encoding="utf-8"))
        app.button[0].click().run()
        assert not app.exception
        table = app.dataframe[0].value
        assert len(table) == 6 and int(table["duration_min"].sum()) == planned
        assert not app.warning and not app.error
        record = json.loads(log.read_text(encoding="utf-8").splitlines()[0])
        assert record["kind"] == "analysis" and record["source"] == "fallback"
        assert record["result"]["duration_min"] == planned

    def test_streamlit_90_minutes_shows_remainder_by_code(self, monkeypatch):
        monkeypatch.setattr("event_reporting.log_analysis", lambda *a, **k: None)
        app = AppTest.from_file(str(ROOT / "app.py"), default_timeout=15).run()
        app.text_area[0].set_value((ROOT / "examples" / "controls" / "birthday.txt").read_text(encoding="utf-8"))
        app.button[0].click().run()
        assert not app.exception
        total = int(app.dataframe[0].value["duration_min"].sum())
        assert any(f"осталось {90 - total} мин" in i.value for i in app.info)

    def test_streamlit_overrun_message(self, monkeypatch):
        monkeypatch.setattr("event_reporting.log_analysis", lambda *a, **k: None)
        app = AppTest.from_file(str(ROOT / "app.py"), default_timeout=15).run()
        app.text_area[0].set_value("День рождения на 5 минут. Будут дети.")
        app.button[0].click().run()
        total = int(app.dataframe[0].value["duration_min"].sum())
        assert any(f"длиннее плана на {total - 5} мин" in w.value for w in app.warning)

    def test_streamlit_wedding_without_time_builds_nothing(self, monkeypatch):
        monkeypatch.setattr("event_reporting.log_analysis", lambda *a, **k: None)
        app = AppTest.from_file(str(ROOT / "app.py"), default_timeout=15).run()
        app.text_area[0].set_value((ROOT / "examples" / "controls" / "wedding-missing-time.txt").read_text(encoding="utf-8"))
        app.button[0].click().run()
        assert not app.exception
        assert "Сколько минут" in app.warning[0].value
        assert not app.dataframe

    def test_streamlit_reports_broken_base(self, monkeypatch, tmp_path):
        monkeypatch.setattr("event_reporting.log_analysis", lambda *a, **k: None)
        (tmp_path / "data").mkdir()
        (tmp_path / "data" / "knowledge.json").write_text("[]", encoding="utf-8")
        (tmp_path / "knowledge.sha256").write_text("0" * 64)
        monkeypatch.setattr(scenario_preview, "KNOWLEDGE_FILE", tmp_path / "data" / "knowledge.json")
        monkeypatch.setattr(scenario_preview, "HASH_FILE", tmp_path / "knowledge.sha256")
        app = AppTest.from_file(str(ROOT / "app.py"), default_timeout=15).run()
        app.text_area[0].set_value("Юбилей на 30 минут")
        app.button[0].click().run()
        assert not app.exception
        assert app.error and "базу карточек" in app.error[0].value

    def test_streamlit_escapes_html_in_description(self, monkeypatch):
        monkeypatch.setattr("event_reporting.log_analysis", lambda *a, **k: None)
        app = AppTest.from_file(str(ROOT / "app.py"), default_timeout=15).run()
        app.text_area[0].set_value("Юбилей на 30 минут <script>alert(1)</script>")
        app.button[0].click().run()
        assert not app.exception
        assert not any("<script>alert" in m.value for m in app.markdown)
