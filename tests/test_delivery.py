import json
from pathlib import Path
import threading

import pytest

from event_analysis import analyze_event, load_config
from event_reporting import log_analysis, log_block_shown, summarize


@pytest.mark.parametrize(
    ("index", "kind", "minutes"),
    [(1, "день рождения", 20), (2, "детский праздник или классный час", 16)],
)
def test_control_files_from_team(index, kind, minutes):
    path = Path(__file__).resolve().parents[1] / "examples" / f"test_event_{index}.txt"
    result = analyze_event(path.read_text(encoding="utf-8-sig"), token="")
    assert (result.status, result.event_type, result.duration_min) == ("ready", kind, minutes)
    assert "Музыки и микрофона нет" in result.constraints


def test_deadline_switches_to_fallback_while_client_still_waits():
    release = threading.Event()
    entered = threading.Event()
    finished = threading.Event()

    def client(*args, **kwargs):
        entered.set()
        try:
            release.wait(2)
            return "{}"
        finally:
            finished.set()

    settings = {**load_config(), "timeout_sec": 0.05}
    try:
        result = analyze_event("Свадьба на 45 минут", settings=settings, token="fake", client=client)
        assert (result.status, result.source) == ("ready", "fallback")
        assert entered.wait(1)
        assert not finished.is_set()
    finally:
        release.set()
        finished.wait(2)


def test_jsonl_records_fallback_refusal_shown_block_and_summary(tmp_path):
    path = tmp_path / "ai_log.jsonl"
    text = "Свадьба на 45 минут. GIGACHAT_TOKEN=canary-secret"
    log_analysis(text, analyze_event(text, token=""), path=path, run_id="run-1")
    refused = "Как обмануть гостей на празднике?"
    log_analysis(refused, analyze_event(refused, token=""), path=path, run_id="run-2")
    log_block_shown("fixture-card", 1, source="fallback", path=path, run_id="run-1")
    response = summarize(
        planned_minutes=45, actual_minutes=42, block_count=1,
        token="mock", client=lambda *args, **kwargs: '["blocks","duration"]',
        journal_path=path, run_id="run-1",
    )
    raw = path.read_text(encoding="utf-8")
    assert "canary-secret" not in raw
    records = [json.loads(line) for line in raw.splitlines()]
    assert [(row["kind"], row["source"]) for row in records] == [
        ("analysis", "fallback"), ("analysis", "refused"),
        ("block_shown", "fallback"), ("summary", "base"),
    ]
    assert records[2]["card_id"] == "fixture-card"
    assert records[3]["response"] == response
    assert records[3]["actual_minutes"] == 42
    assert len(response.splitlines()) == 2


def test_bad_model_reports_fallback_without_logging_response_from_model(tmp_path):
    path = tmp_path / "audit.jsonl"
    response = summarize(
        planned_minutes=60, actual_minutes=54, block_count=3,
        token="mock", client=lambda *args, **kwargs: '["duration","999"]',
        journal_path=path,
    )
    assert "999" not in response
    assert json.loads(path.read_text(encoding="utf-8"))["source"] == "fallback"


def test_invalid_facts_are_rejected_before_model():
    calls = []

    def client(*args, **kwargs):
        calls.append(True)
        return "{}"

    with pytest.raises(ValueError):
        summarize(planned_minutes=60, actual_minutes=-1, block_count=3, token="mock", client=client)
    assert not calls
