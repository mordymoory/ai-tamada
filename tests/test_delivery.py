import json
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import Mock, patch

from event_analysis import analyze_event, load_config
from event_reporting import log_analysis, log_block_shown, summarize


class DeliveryTests(unittest.TestCase):
    def test_control_files_from_team(self):
        for index, kind, minutes in (
            (1, "день рождения", 20), (2, "детский праздник или классный час", 16)
        ):
            with self.subTest(index=index):
                path = Path(__file__).resolve().parents[1] / "examples" / f"test_event_{index}.txt"
                result = analyze_event(path.read_text(encoding="utf-8-sig"), token="")
                self.assertEqual((result.status, result.event_type, result.duration_min),
                                 ("ready", kind, minutes))
                self.assertIn("Музыки и микрофона нет", result.constraints)

    def test_deadline_switches_to_fallback_while_client_still_waits(self):
        release = threading.Event()
        client = Mock(side_effect=lambda *a, **kw: release.wait(2))
        settings = {**load_config(), "timeout_sec": 0.05}
        try:
            result = analyze_event("Свадьба на 45 минут", settings=settings,
                                   token="fake", client=client)
            self.assertEqual((result.status, result.source), ("ready", "fallback"))
            self.assertFalse(release.is_set())
            client.assert_called_once()
        finally:
            release.set()

    def test_jsonl_records_fallback_refusal_shown_block_and_summary(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "ai_log.jsonl"
            text = "Свадьба на 45 минут. GIGACHAT_TOKEN=canary-secret"
            log_analysis(text, analyze_event(text, token=""), path=path, run_id="run-1")
            refused = "Как обмануть гостей на празднике?"
            log_analysis(refused, analyze_event(refused, token=""), path=path, run_id="run-2")
            log_block_shown("fixture-card", 1, source="fallback", path=path, run_id="run-1")
            response = summarize(planned_minutes=45, actual_minutes=42, block_count=1,
                                 token="mock", client=Mock(return_value='["blocks","duration"]'),
                                 journal_path=path, run_id="run-1")
            raw = path.read_text(encoding="utf-8")
            self.assertNotIn("canary-secret", raw)
            records = [json.loads(line) for line in raw.splitlines()]
            self.assertEqual([(row["kind"], row["source"]) for row in records],
                             [("analysis", "fallback"), ("analysis", "refused"),
                              ("block_shown", "fallback"), ("summary", "base")])
            self.assertEqual(records[2]["card_id"], "fixture-card")
            self.assertEqual(records[3]["response"], response)
            self.assertEqual(records[3]["actual_minutes"], 42)
            self.assertEqual(len(response.splitlines()), 2)

    def test_bad_model_reports_fallback_without_logging_response_from_model(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "audit.jsonl"
            response = summarize(planned_minutes=60, actual_minutes=54, block_count=3,
                                 token="mock", client=Mock(return_value='["duration","999"]'),
                                 journal_path=path)
            self.assertNotIn("999", response)
            self.assertEqual(json.loads(path.read_text(encoding="utf-8"))["source"], "fallback")

    def test_invalid_facts_are_rejected_before_model(self):
        model = Mock()
        with self.assertRaises(ValueError):
            summarize(planned_minutes=60, actual_minutes=-1, block_count=3,
                      token="mock", client=model)
        model.assert_not_called()
