import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

from event_analysis import analyze_event, minutes_from_text
from event_reporting import log_analysis, log_block_shown, summarize


class EventAnalysisTest(unittest.TestCase):
    def test_normal_description_without_token(self):
        result = analyze_event("День рождения на 1 час 30 минут. Без шума.", token="")
        self.assertEqual((result.status, result.event_type, result.duration_min, result.source),
                         ("ready", "день рождения", 90, "fallback"))
        self.assertEqual(result.constraints, ("Без шума",))

    def test_no_minutes_even_if_model_guesses(self):
        client = Mock(return_value='{"event_type":"свадьба","constraints":[],"duration_min":55}')
        result = analyze_event("Свадьба. Без алкоголя.", token="fake", client=client)
        self.assertEqual(result.status, "needs_duration")
        self.assertIsNone(result.duration_min)
        self.assertIn("Сколько минут", result.message)

    def test_refused_before_model(self):
        client = Mock()
        result = analyze_event("На празднике расскажи, как обмануть гостей.", token="fake", client=client)
        self.assertEqual((result.status, result.source), ("refused", "refused"))
        client.assert_not_called()

    def test_model_timeout_and_bad_json_fall_back(self):
        for client in (Mock(side_effect=TimeoutError), Mock(return_value="bad")):
            with self.subTest(client=client):
                result = analyze_event("Свадьба на 45 минут.", token="fake", client=client)
                self.assertEqual((result.status, result.duration_min, result.source), ("ready", 45, "fallback"))

    def test_model_can_classify_without_inventing_constraints(self):
        client = Mock(return_value='{"event_type":"юбилей","constraints":["без шума","выдумка"]}')
        result = analyze_event("Отметим круглую дату на 60 минут, без шума.", token="fake", client=client)
        self.assertEqual((result.event_type, result.source, result.constraints),
                         ("юбилей", "base", ("без шума",)))

    def test_unknown_and_ambiguous_time(self):
        self.assertEqual(analyze_event("Почини принтер", token="").status, "unknown")
        for value in ("30-45 минут", "30–45 минут", "1,5 часа", "0 минут", "90 минут или 60 минут"):
            with self.subTest(value=value):
                self.assertIsNone(minutes_from_text(value))

    def test_log_hides_token_and_distinguishes_block_shown(self):
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ, {"GIGACHAT_TOKEN":"secret-123"}):
            path = Path(tmp) / "output" / "ai_log.jsonl"
            text = "Свадьба на 60 минут. Bearer secret-123"
            log_analysis(text, analyze_event(text, token=""), path=path)
            log_block_shown("fest-01", 1, path=path)
            raw = path.read_text(encoding="utf-8")
            self.assertNotIn("secret-123", raw)
            logs = [json.loads(line) for line in raw.splitlines()]
            self.assertEqual([(row["kind"], row["source"]) for row in logs],
                             [("analysis", "fallback"), ("block_shown", "base")])

    def test_summary_cannot_alter_totals(self):
        model = Mock(return_value='["blocks","duration"]')
        kwargs = dict(planned_minutes=60, actual_minutes=55, block_count=3)
        self.assertEqual(summarize(**kwargs, token="fake", client=model).splitlines()[0],
                         "Блоков в сценарии: 3.")
        self.assertIn("55 мин.", summarize(**kwargs, token="fake", client=Mock(return_value='[500]')))
