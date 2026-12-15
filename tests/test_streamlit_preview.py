"""Проверки формы Streamlit через её элементы, без сетевого токена."""

import json
from pathlib import Path
import unittest
from unittest.mock import patch

from streamlit.testing.v1 import AppTest


ROOT = Path(__file__).resolve().parents[1]


class StreamlitPreviewTests(unittest.TestCase):
    def setUp(self):
        token = patch.dict("os.environ", {"GIGACHAT_TOKEN": ""})
        journal = patch("event_reporting.log_analysis")
        token.start()
        self.addCleanup(token.stop)
        journal.start()
        self.addCleanup(journal.stop)
        self.app = AppTest.from_file(str(ROOT / "app.py")).run()

    def submit(self, text):
        self.app.text_area[0].set_value(text)
        self.app.button[0].click().run()
        self.assertFalse(self.app.exception)

    def test_empty_input(self):
        self.submit("   ")
        self.assertIn("Добавьте описание", self.app.warning[0].value)
        self.assertFalse(self.app.dataframe)

    def test_missing_duration(self):
        self.submit("Семейный день рождения. Будут дети.")
        self.assertIn("Сколько минут", self.app.warning[0].value)
        self.assertFalse(self.app.dataframe)

    def test_unknown_event(self):
        self.submit("Сколько сейчас времени?")
        self.assertIn("Опиши мероприятие", self.app.warning[0].value)
        self.assertFalse(self.app.dataframe)

    def test_control_examples_use_real_cards_and_correct_totals(self):
        cards = {
            card["id"]: card
            for card in json.loads((ROOT / "data/knowledge.json").read_text(encoding="utf-8"))
        }
        for number, planned in [(1, 20), (2, 16)]:
            with self.subTest(example=number):
                event = (ROOT / f"examples/test_event_{number}.txt").read_text(encoding="utf-8")
                self.submit(event)
                table = self.app.dataframe[0].value
                self.assertEqual(len(table), 6)
                for row in table.to_dict("records"):
                    card = cards[row["card_id"]]
                    self.assertTrue(card["body"].strip())
                    self.assertFalse(card.get("warning"))
                    self.assertEqual(row["duration_min"], card["duration_min"])
                total = int(table["duration_min"].sum())
                self.assertEqual(total, planned)
                self.assertIn(
                    f"По плану: **{planned} мин.** · В сценарии: **{total} мин.**",
                    [element.value for element in self.app.markdown],
                )

    def test_invalid_submission_clears_previous_preview(self):
        self.submit("День рождения на 20 минут. Будут дети.")
        self.assertTrue(self.app.dataframe)
        self.submit("День рождения. Будут дети.")
        self.assertFalse(self.app.dataframe)


if __name__ == "__main__":
    unittest.main()
