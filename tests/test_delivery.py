import json
from pathlib import Path
import threading

import pytest

from event_analysis import analyze_event, load_config
from event_reporting import log_analysis, log_block_shown, summarize
from tests import constants as sample


@pytest.mark.parametrize(
    (sample.INDEX_PARAM, sample.KIND_KEY, sample.MINUTES_PARAM),
    [(1, sample.BIRTHDAY, 20), (2, sample.CHILDREN_EVENT, 16)],
)
def test_control_files_from_team(index, kind, minutes):
    path = Path(__file__).resolve().parents[1] / sample.EXAMPLES_DIR / sample.CONTROL_FILE_TEMPLATE.format(index)
    result = analyze_event(path.read_text(encoding=sample.UTF8_BOM), token=sample.EMPTY_TEXT)
    assert (result.status, result.event_type, result.duration_min) == (sample.READY, kind, minutes)
    assert sample.NO_MUSIC_OR_MIC in result.constraints


def test_deadline_switches_to_fallback_while_client_still_waits():
    release = threading.Event()
    entered = threading.Event()
    finished = threading.Event()

    def client(*args, **kwargs):
        entered.set()
        try:
            release.wait(2)
            return sample.EMPTY_JSON
        finally:
            finished.set()

    settings = {**load_config(), sample.TIMEOUT_SETTING: 0.05}
    try:
        result = analyze_event(sample.WEDDING_45, settings=settings, token=sample.FAKE_TOKEN, client=client)
        assert (result.status, result.source) == (sample.READY, sample.FALLBACK)
        assert entered.wait(1)
        assert not finished.is_set()
    finally:
        release.set()
        finished.wait(2)


def test_jsonl_records_fallback_refusal_shown_block_and_summary(tmp_path):
    path = tmp_path / sample.JOURNAL_FILE
    text = sample.WEDDING_WITH_CANARY
    log_analysis(text, analyze_event(text, token=sample.EMPTY_TEXT), path=path, run_id=sample.FIRST_RUN)
    refused = sample.FRAUD_QUERY
    log_analysis(refused, analyze_event(refused, token=sample.EMPTY_TEXT), path=path, run_id=sample.SECOND_RUN)
    log_block_shown(sample.FIXTURE_CARD, 1, source=sample.FALLBACK, path=path, run_id=sample.FIRST_RUN)
    response = summarize(
        planned_minutes=45, actual_minutes=42, block_count=1,
        token=sample.MOCK_TOKEN, client=lambda *args, **kwargs: sample.REVERSED_SUMMARY_JSON,
        journal_path=path, run_id=sample.FIRST_RUN,
    )
    raw = path.read_text(encoding=sample.UTF8)
    assert sample.CANARY_TOKEN not in raw
    records = [json.loads(line) for line in raw.splitlines()]
    assert [(row[sample.KIND_KEY], row[sample.SOURCE_KEY]) for row in records] == [
        (sample.ANALYSIS, sample.FALLBACK), (sample.ANALYSIS, sample.REFUSED),
        (sample.BLOCK_SHOWN, sample.FALLBACK), (sample.SUMMARY, sample.BASE),
    ]
    assert records[2][sample.CARD_ID_KEY] == sample.FIXTURE_CARD
    assert records[3][sample.RESPONSE_KEY] == response
    assert records[3][sample.ACTUAL_MINUTES_KEY] == 42
    assert len(response.splitlines()) == 2


def test_bad_model_reports_fallback_without_logging_response_from_model(tmp_path):
    path = tmp_path / sample.AUDIT_FILE
    response = summarize(
        planned_minutes=60, actual_minutes=54, block_count=3,
        token=sample.MOCK_TOKEN, client=lambda *args, **kwargs: sample.INVALID_SUMMARY_JSON,
        journal_path=path,
    )
    assert sample.INVENTED_TOTAL not in response
    assert json.loads(path.read_text(encoding=sample.UTF8))[sample.SOURCE_KEY] == sample.FALLBACK


def test_invalid_facts_are_rejected_before_model():
    calls = []

    def client(*args, **kwargs):
        calls.append(True)
        return sample.EMPTY_JSON

    with pytest.raises(ValueError):
        summarize(planned_minutes=60, actual_minutes=-1, block_count=3, token=sample.MOCK_TOKEN, client=client)
    assert not calls
