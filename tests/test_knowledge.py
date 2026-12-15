"""Проверки загрузки и поиска карточек без сети и внешних зависимостей."""

import contextlib
import hashlib
import io
import json
import tempfile
import unittest
from pathlib import Path
from time import perf_counter

from knowledge import KnowledgeError, load_knowledge, main, search_cards


CONFIG = {"tag_weight": 3, "title_weight": 2, "body_weight": 1,
          "relevance_threshold": 0.5}
SECTION = "день рождения"


def make_card(card_id, **changes):
    """Сделать одну маленькую карточку для проверки."""
    card = dict(id=card_id, type="конкурс", section=SECTION,
                tags=["конкурс", "дети", "без алкоголя", "без музыки"],
                title="Слова", body="Предложите по очереди назвать слово.", duration_min=3)
    card.update(changes)
    return card


class KnowledgeTest(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.folder = Path(directory.name)
        self.path = self.folder / "knowledge.json"

    def write(self, records):
        self.path.write_text(json.dumps(records, ensure_ascii=False), encoding="utf-8")
        return self.path

    def find(self, cards, **kwargs):
        options = dict(section=SECTION, block="конкурс", config=CONFIG)
        return search_cards(cards, **(options | kwargs))

    def test_hash_matches_raw_bytes_and_detects_changes(self):
        self.write([make_card("ok")])
        digest = hashlib.sha256(self.path.read_bytes()).hexdigest()
        self.assertEqual(load_knowledge(self.path, expected_sha256=digest).sha256, digest)
        with self.path.open("ab") as stream:
            stream.write(b"\n")
        with self.assertRaisesRegex(KnowledgeError, "SHA-256 не совпадает"):
            load_knowledge(self.path, expected_sha256=digest)

    def test_missing_file(self):
        with self.assertRaisesRegex(KnowledgeError, "файл не найден"):
            load_knowledge(self.path)

    def test_bad_json_bad_utf8_wrong_root(self):
        for raw, message in [(b"oops", "некорректный JSON"),
                             (b"\xff", "UTF-8"), (b"{}", "массив")]:
            with self.subTest(message=message):
                self.path.write_bytes(raw)
                with self.assertRaisesRegex(KnowledgeError, message):
                    load_knowledge(self.path)

    def test_required_fields_and_optional_types(self):
        for key in ("id", "type", "section", "tags", "title", "body"):
            with self.subTest(key=key):
                record = make_card("ok")
                del record[key]
                with self.assertRaisesRegex(KnowledgeError, key):
                    load_knowledge(self.write([record]))
        for changes in ({"duration_min": True}, {"duration_min": 0}, {"warning": 12}):
            with self.subTest(changes=changes):
                with self.assertRaises(KnowledgeError):
                    load_knowledge(self.write([make_card("ok", **changes)]))
        card = make_card("ok")
        del card["duration_min"]
        self.assertEqual(load_knowledge(self.write([card])).cards, [card])

    def test_duplicate_ids(self):
        with self.assertRaisesRegex(KnowledgeError, "повторяется id"):
            load_knowledge(self.write([make_card("one"), make_card("one")]))

    def test_traps_do_not_break_file_and_never_appear_in_results(self):
        trap_cards = [make_card("empty", body=""), make_card("spaces", body=" \n "),
                      make_card("warn", title="Тост", warning="на грани")]
        valid = make_card("ok")
        base = load_knowledge(self.write(trap_cards + [valid]))
        self.assertEqual(len(base.cards), 4)
        self.assertEqual(self.find(base.cards), [valid])
        traps_only = load_knowledge(self.write(trap_cards))
        self.assertEqual(self.find(traps_only.cards), [])

    def test_section_requirements_music_and_type(self):
        exact = make_card("near")
        filler = make_card("filler", section="универсальное")
        wrong_section = make_card("wedding", section="свадьба")
        wrong_tags = make_card("no-child", tags=["конкурс"])
        mus = make_card("music", tags=["конкурс", "дети", "нужна музыка"])
        backup = make_card("backup", type="запасной")
        wrong_block = make_card("wrong-block", tags=["танец", "дети"])
        cards = [wrong_section, wrong_tags, exact, filler, mus, backup, wrong_block]
        self.assertEqual(self.find(cards, required_tags=["дети"]), [exact, filler])
        self.assertEqual(self.find(cards, required_tags=["дети"], music_available=True),
                         [mus, exact, filler])

    def test_title_text_threshold_limit_and_stable_order(self):
        title = make_card("z", title="За ёлкой")
        full_text = make_card("b", body="Пригласите гостей за ёлкой.")
        no_hits = [make_card(key) for key in ["f", "a", "c"]]
        cards = [title, full_text, *no_hits]
        for order in (cards, list(reversed(cards))):
            self.assertEqual([x["id"] for x in self.find(order, query="ЕЛКОЙ!")],
                             ["z", "b", "a"])
        stricter = CONFIG | {"relevance_threshold": 0.7}
        self.assertEqual(self.find(cards, query="елкой", config=stricter), [title])
        self.assertEqual(self.find(cards, query="аквариум", exact=True), [])
        self.assertEqual(self.find(cards, query="ёлкой аквариум", exact=True), [])
        self.assertEqual(self.find(cards, query="за ёлкой", exact=True), [title, full_text])

    def test_other_base_with_same_schema_and_category_fallback(self):
        minimal = make_card("other", tags=["дети"])
        result = self.find(load_knowledge(self.write([minimal])).cards, required_tags=["дети"])
        self.assertEqual(result, [minimal])

    def test_cli_no_matches_and_verified_hash(self):
        self.write([make_card("empty", body="")])
        config = self.folder / "config.json"
        config.write_text(json.dumps(CONFIG), encoding="utf-8")
        hash_file = self.folder / "test.sha256"
        hash_file.write_text(hashlib.sha256(self.path.read_bytes()).hexdigest() + "  ignored.json")
        args = ["--db", str(self.path), "--config", str(config), "--hash-file", str(hash_file),
                "--section", SECTION, "--block", "конкурс"]
        with contextlib.redirect_stdout(io.StringIO()) as output:
            self.assertEqual(main(args), 0)
        self.assertIn("В моей базе такого нет", output.getvalue())

    def test_loads_120_cards_under_two_seconds(self):
        self.write([make_card(f"test-{n:03}") for n in range(120)])
        started = perf_counter()
        base = load_knowledge(self.path)
        self.assertEqual(len(base.cards), 120)
        self.assertLess(perf_counter() - started, 2.0)


if __name__ == "__main__":
    unittest.main()
